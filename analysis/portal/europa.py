"""Fondos europeos. Diferenciar operación, ubicación y participación de una entidad."""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
import zipfile
from collections import Counter, defaultdict
from decimal import Decimal
from functools import cache

import polars as pl
import shapely
from lxml import etree

from analysis.portal.comun import clave, marco, tabla, texto, unico
from analysis.portal.identidad import OCULTO, PATRON_PJ
from analysis.portal.planes import _local
from ingest.europa import FEDER, FSE, MARCOS
from ingest.municipal import MESES
from ingest.sindicatura_control import claves_desde_nombres


def _fecha(s):
    return dt.date.fromisoformat(s[:10]).isoformat() if s else None


def _periodo(s):
    t = texto(s).lower()
    m = re.search(r"\b(" + "|".join(MESES) + r")\s+(?:de\s+)?(20\d{2})\b", t)
    if not m:
        raise ValueError("No figura el mes de la última revisión")
    return f"{m[2]}-{MESES.index(m[1]) + 1:02d}"


def _encontrar(filas, titulos):
    for i, fila in enumerate(filas):
        if all(j < len(fila) and clave(fila[j]).startswith(k) for j, k in titulos.items()):
            return i
    raise ValueError("Han cambiado las columnas de la lista de operaciones")


def fse_mas(path):
    libro = tabla(path)
    i = _encontrar(
        libro,
        {
            0: "CODIGOOPERACION",
            1: "NOMBREOPERACION",
            2: "BENEFICIARIO",
            6: "FECHAINICIO",
            7: "FECHAFINALIZACION",
            9: "OBJETIVO",
            11: "PORCENTAJEDECOFINANCIACION",
            15: "COSTETOTAL",
        },
    )
    corte = _periodo(
        " ".join(str(v) for r in libro[:i] for v in r if "actualiza" in str(v).lower())
    )
    filas = []
    for n, r in enumerate(libro[i + 1 :], i + 2):
        if not any(r):
            continue
        if not (
            re.fullmatch("[A-Z0-9.]+", r[0])
            and r[8] == "ESF"
            and r[12:14] == ["ES52", "ES"]
            and 0 <= r[11] <= 1
            and r[6] <= r[7]
            and r[15] >= 0
        ):
            raise ValueError("Revisar el programa regional FSE+")
        filas.append(
            (
                r[0],
                texto(r[1]),
                texto(r[2]),
                r[6].year,
                r[6].isoformat(),
                r[7].isoformat(),
                r[9],
                int(r[14]),
                r[11],
                r[15],
                corte,
                n,
            )
        )
    return unico(
        marco(
            filas,
            "codigo",
            "operacion",
            "organismo",
            "anio",
            "inicio",
            "fin",
            "objetivo",
            "campo",
            "tasa",
            "coste",
            "edicion",
            "fila",
        ),
        "codigo",
    )


def _clave_ue(cci, nombre, inicio, fin, campo):
    """No se usa el importe como criterio. Las diferencias no deben ocultarse."""
    titulo = clave(nombre)
    if not titulo or not inicio or not fin:
        raise ValueError("Clave incompleta de operación")
    return cci, titulo, inicio, fin, int(campo)


def _nacional(rutas, municipios):
    claves = claves_desde_nombres(list(municipios.items()))
    fed = tabla(rutas["europa-feder14"])
    i = _encontrar(
        fed,
        {
            2: "CCI",
            6: "OPERACION",
            10: "FECHAINICIO",
            11: "FECHAFIN",
            12: "COSTEGASTOTOTAL",
            13: "COFINANCIACION",
            15: "MUNICIPIO",
            18: "CAMPODEINTERVENCION",
            19: "TIPODEFINANCIACION",
        },
    )
    corte = _periodo(" ".join(str(s) for r in fed[:i] for s in r if "actualiza" in str(s).lower()))
    codigos = set()
    for n, r in enumerate(fed[i + 1 :], i + 2):
        if not any(r):
            continue
        codigo, nombre = texto(r[6]).split(" ", 1)
        if (
            r[2] != FEDER
            or r[17] != "ES"
            or not re.fullmatch(r"[a-zA-Z0-9_-]+", codigo)
            or codigo in codigos
        ):
            raise ValueError("Revisar identidad de la operación FEDER")
        codigos.add(codigo)
        ine, mun = texto(r[15]).split(" ", 1)
        if ine in municipios and _local(mun, ine[:2], claves) != ine:
            raise ValueError("Discrepancia entre topónimo y código FEDER")
        if ine not in municipios:
            if ine not in {"99009", "03999", "12999", "46999"}:
                raise ValueError("Municipio de la operación no reconocido")
            ine = None
        yield FEDER, n, codigo, nombre, r[10], r[11], r[12], r[13], r[18], r[19], ine, mun, corte

    fse = tabla(rutas["europa-fse14"])
    i = _encontrar(
        fse,
        {
            1: "NOMBREDELAOPERACION",
            3: "FECHAINICIO",
            4: "FECHAFIN",
            5: "GASTOTOTALSUBVENCIONABLE",
            6: "PORCENTAJE",
            8: "NOMBREDELACATEGORIA",
        },
    )
    corte = _periodo(" ".join(str(s) for r in fse[:i] for s in r if "actualiza" in str(s).lower()))
    for n, r in enumerate(fse[i + 1 :], i + 2):
        if not any(r):
            continue
        # FSE 2014 no publica código ni localización municipal. La hoja y la fila
        # permiten volver al dato, incluso cuando el título aparece varias veces.
        if r[7] != "ES":
            raise ValueError("Ámbito distinto en FSE")
        yield FSE, n, None, r[1], r[3], r[4], r[5], r[6], r[8], None, None, None, corte


def _kohesio(rutas):
    datos = unico(
        pl.read_csv(rutas["europa-kohesio"], infer_schema=False), "operation_unique_identifier"
    )
    control = pl.read_csv(rutas["europa-control"])
    recuento = Counter(datos["programme_code"])
    if (
        set(recuento) != {FEDER, FSE}
        or set(control["programme_code"]) != set(recuento)
        or any(recuento[p] != n or n != m for p, n, m in control.iter_rows())
    ):
        raise ValueError("Descarga parcial de Kohesio")
    grupos = defaultdict(list)
    for r in datos.iter_rows(named=True):
        cci = r["programme_code"]
        id_ = r["operation_unique_identifier"].rsplit("/", 1)[-1]
        coste = r["total_eligible_expenditure_amount"]
        if not re.fullmatch(r"Q\d+", id_) or r["total_eligible_expenditure_currency"] != "EUR":
            raise ValueError("Cambios en la moneda o el identificador de Kohesio")
        key = _clave_ue(
            cci,
            r["operation_name_programme_language"],
            _fecha(r["operation_start_date"]),
            _fecha(r["operation_end_date"]),
            Decimal(r["category_of_intervention"]),
        )
        grupos[key].append((id_, Decimal(coste) if coste else None))
    return grupos, recuento


def cohesion(paths, municipios):
    rutas = {p.stem: p for p in paths}
    koh, cuenta = _kohesio(rutas)
    nacionales = []
    frecuencia = Counter()
    for r in _nacional(rutas, municipios):
        cci, fila, codigo, nombre, ini, fin, euros, tasa, campo, tipo, ine, municipio, edicion = r
        key = _clave_ue(cci, nombre, ini.isoformat(), fin.isoformat(), str(campo)[:3])
        if not (0 <= tasa <= 1 and ini <= fin and euros >= 0):
            raise ValueError("Operación de cohesión fuera de rango")
        frecuencia[key] += 1
        # No publicar los títulos libres, que pueden incluir el nombre del destinatario.
        nacionales.append(
            (
                key,
                (
                    cci,
                    fila,
                    codigo,
                    ini.year,
                    key[2],
                    key[3],
                    euros,
                    tasa,
                    texto(campo),
                    tipo,
                    ine,
                    municipio,
                    edicion,
                ),
            )
        )
    filas = []
    for k, fila in nacionales:
        candidatos = koh.get(k, [])
        id_, importe = candidatos[0] if len(candidatos) == frecuencia[k] == 1 else (None, None)
        delta = None if importe is None else round(Decimal(str(fila[6])) - importe, 2)
        if not candidatos:
            estado = "Sin coincidencia"
        elif not id_:
            estado = "Varias filas"
        elif delta is None:
            estado = "Sin cifra europea"
        else:
            estado = "Distinto coste" if delta else "Coincide"
        filas.append(
            (
                *fila,
                frecuencia[k],
                len(candidatos),
                id_,
                float(importe) if importe is not None else None,
                float(delta) if delta is not None else None,
                estado,
            )
        )
    detalle = unico(
        marco(
            filas,
            "cci",
            "fila",
            "codigo",
            "anio",
            "inicio",
            "fin",
            "coste",
            "tasa",
            "intervencion",
            "tipo",
            "ine",
            "municipio",
            "edicion",
            "nacional",
            "europeas",
            "kohesio",
            "coste_ue",
            "diferencia",
            "contraste",
        ),
        "cci",
        "fila",
    )
    resumen = []
    for p, n in cuenta.items():
        v = detalle.filter(pl.col("cci") == p)
        if not v.height:
            raise ValueError("Falta un programa de cohesión")
        resumen.append((p, v.height, n, v["kohesio"].count(), (v["contraste"] == "Coincide").sum()))
    return {
        "cohesion": detalle,
        "cohesion_resumen": marco(resumen, "cci", "lista", "kohesio", "unicos", "iguales"),
    }


def ubicaciones(rutas, municipios):
    """El punto es una ubicación, no una operación económicamente independiente."""
    por_nombre = {p.name: p for p in rutas}
    xml = etree.parse(
        por_nombre["ue-icv.xml"], etree.XMLParser(resolve_entities=False, no_network=True)
    )
    puntos = unico(pl.read_csv(por_nombre["ue-icv.csv"], infer_schema=False), "id")
    if int(xml.getroot().get("numberMatched")) != puntos.height:
        raise ValueError("WFS de fondos europeos incompleto")
    plano = pl.read_csv(por_nombre["icv-despoblamiento.csv"], infer_schema=False)
    if set(unico(plano, "cod_ine_mun")["cod_ine_mun"]) != municipios.keys():
        raise ValueError("Faltan límites municipales")
    formas = shapely.make_valid(
        shapely.from_wkt(plano["WKT"].to_numpy()), method="structure", keep_collapsed=False
    )
    geometria = shapely.from_wkt(puntos["WKT"].to_numpy())
    indices = shapely.STRtree(formas).query(geometria, predicate="intersects").T
    concuerdan = defaultdict(set)
    for i, j in indices:
        concuerdan[i].add(plano["cod_ine_mun"][int(j)])
    if len(concuerdan) < puntos.height * 0.95:
        raise ValueError("Revisar el sistema de coordenadas del ICV")
    provincias = {"Valencia/València": "46", "Castellón/Castelló": "12", "Alicante/Alacant": "03"}
    claves = claves_desde_nombres(list(municipios.items()))

    @cache
    def municipio(prov, nombre):
        return _local(nombre, provincias[prov], claves)

    grupos = defaultdict(Counter)
    nombres = set()
    for i, r in enumerate(puntos.iter_rows(named=True)):
        fondo = re.search(r"\b(FEDER|FSE)\b", r["programa_nombre"])
        ine = municipio(r["provincia"], r["municipio"])
        if not fondo or not ine:
            raise ValueError("Actuación sin programa o municipio")
        k = (ine, fondo[1], texto(r["act_eje"]))
        grupo = grupos[k]
        grupo["puntos"] += 1
        if not concuerdan[i]:
            grupo["fuera"] += 1
        elif ine not in concuerdan[i]:
            grupo["otro"] += 1
        nombre = (k, clave(r["oper_nombre"]))
        if nombre not in nombres:
            nombres.add(nombre)
            grupo["titulos"] += 1
    return marco(
        [(*k, v["puntos"], v["titulos"], v["otro"], v["fuera"]) for k, v in grupos.items()],
        "ine",
        "fondo",
        "eje",
        "apuntes",
        "titulos",
        "otro_municipio",
        "fuera",
    )


def _proyectos(z, marco):
    """Solo el bloque inicial. El resumen de texto libre contiene separadores y comillas.

    Comprobar la posición de cada dato usado y las relaciones con la tabla de socios,
    sin deducir valores de las columnas libres finales.
    """
    with io.TextIOWrapper(z.open("project.csv"), encoding="utf-8-sig", newline="") as stream:
        r = csv.reader(stream, delimiter=";")
        campos = next(r)[:12]
        if (
            campos
            != (
                "id acronym status title startDate endDate terminationDate totalCost "
                "ecMaxContribution topics ecSignatureDate frameworkProgramme"
            ).split()
        ):
            raise ValueError("Revisar columnas de proyectos CORDIS")
        proyectos = {}
        for fila in r:
            if len(fila) < 12 or fila[11] != marco or not fila[0].isdigit() or fila[0] in proyectos:
                raise ValueError("Identificador o programa CORDIS no válido")
            proyectos[fila[0]] = (
                texto(fila[1]),
                fila[2],
                _fecha(fila[4]),
                _fecha(fila[5]),
                _fecha(fila[10]),
            )
    return proyectos


def _participaciones(path, programa):
    with zipfile.ZipFile(path) as z:
        proyectos = _proyectos(z, programa)
        f = pl.read_csv(z.read("organization.csv"), separator=";", infer_schema=False)
    if set(f["projectID"]) != proyectos.keys():
        raise ValueError("Proyectos y participaciones en versiones distintas")
    for r in f.filter(
        (pl.col("country") == "ES") & pl.col("nutsCode").str.starts_with("ES52")
    ).iter_rows(named=True):
        zona = r["nutsCode"]
        if zona not in {"ES521", "ES522", "ES523", "ES52"}:
            raise ValueError("Código NUTS desconocido")
        id_ = r["projectID"]
        acronimo, estado, inicio, fin, firma = proyectos[id_]
        vat = r.get("vatNumber") or ""
        nif = vat[2:] if vat.startswith("ES") else None
        if (
            not nif
            or not re.fullmatch(PATRON_PJ, nif)
            or re.fullmatch("[A-Z](00000000|99999999)", nif)
        ):
            nif = None
        nombre = texto(r["name"]) if nif and r.get("name") else None
        if nombre and (re.search(OCULTO, nombre) or "@" in nombre):
            nombre = None
        # La contribución neta ya descuenta las sumas transferidas a terceros vinculados.
        # No sumar ecContribution o el máximo del proyecto a las cantidades por socio.
        neta = Decimal(r["netEcContribution"].replace(",", "."))
        if not neta.is_finite() or r["endOfParticipation"] not in ("true", "false"):
            raise ValueError("Estado o aportación no válidos")
        yield (
            programa,
            id_,
            acronimo,
            estado,
            firma,
            int(firma[:4]) if firma else None,
            inicio,
            fin,
            r["organisationID"] if nif else None,
            int(r["order"]),
            zona,
            nif,
            nombre,
            r["role"],
            r["activityType"] or None,
            r["endOfParticipation"] == "true",
            float(neta),
            _fecha(r["contentUpdateDate"]),
        )


def cordis(paths):
    archivos = {p.stem.removeprefix("cordis-"): p for p in paths}
    if set(archivos) != MARCOS.keys():
        raise ValueError("Falta un programa de investigación")
    filas = []
    for programa, path in archivos.items():
        inicio = len(filas)
        filas.extend(_participaciones(path, programa))
        if inicio == len(filas):
            raise ValueError("Sin socios valencianos en CORDIS")
    # Puede cambiar el papel del mismo socio en el mismo proyecto.
    return unico(
        marco(
            filas,
            "programa",
            "proyecto",
            "acronimo",
            "estado",
            "firma",
            "anio",
            "inicio",
            "fin",
            "socio",
            "orden",
            "nuts",
            "nif",
            "nombre",
            "papel",
            "actividad",
            "salida",
            "neta",
            "revision",
        ),
        "programa",
        "proyecto",
        "socio",
        "orden",
    )
