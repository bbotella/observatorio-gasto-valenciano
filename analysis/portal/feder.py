"""Operaciones FEDER 2021–2027 del listado de Hacienda (art. 49).

La misma operación aparece una vez por indicador y puede desglosarse en varias
líneas por indicador. Se compara cada suma en céntimos antes de contar el coste.
El NIF de un beneficiario no determina la ubicación de una operación.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from decimal import Decimal

import openpyxl
import polars as pl

from analysis.portal.comun import unico
from analysis.portal.identidad import PATRON_PJ

CABECERA = (
    "Fondo",
    "Programa",
    "Prioridad",
    "Objetivo específico",
    "Organismo Intermedio",
    "Organismo Beneficiario",
    "NIF Organismo Beneficiario",
    "Adjudicatarios",
    "Código Operación",
    "Nombre Operación",
    "Descripción Operación",
    "Operación Contribuye NEB",
    "Coste Total Operación",
    "% cofinanciación de la UE",
    "Fecha Inicio Operación",
    "Fecha Fin Prevista Operación",
    "Localización Operación",
    "Localización NUTS2",
    "Ámbito de intervención",
    "Código Indicador",
    "Nombre Indicador",
    "Unidad de medida",
    "Valor del indicador (previsión en selección)",
    "Logro del indicador (ejecución)",
)
PROVINCIAS = {"ES521": "Alicante", "ES522": "Castellón", "ES523": "Valencia"}


def corte(texto):
    # El filtro es exclusivo. El libro no indica cuándo se firmó cada DECA.
    m = re.search(r"Fecha firma DECA \[19\.1\] antes del (\d{2}/\d{2}/\d{4}) 0:00:00", texto)
    if not m:
        raise ValueError("Se desconoce el corte del listado de operaciones FEDER")
    return (dt.datetime.strptime(m[1], "%d/%m/%Y").date() - dt.timedelta(days=1)).isoformat()


def texto(s):
    return " ".join(s.split()) if s else None


def fecha(d):
    if d is None:
        return None
    if isinstance(d, dt.datetime):
        d = d.date()
    if not isinstance(d, dt.date):
        raise ValueError("Revisar las fechas de la operación FEDER")
    return d.isoformat()


def codigos(lugar):
    return set(re.findall(r"\bES[A-Z0-9]{2,3}\b", lugar or ""))


def territorio(programa, regiones, lugar):
    if programa == "CV" and regiones != {"ES52"}:
        raise ValueError("El programa CV tiene otra región")
    if len(regiones) > 1:
        return "Compartido", "Varias comunidades"
    zonas = codigos(lugar)
    if not zonas or zonas - (set(PROVINCIAS) | {"ES52"}):
        raise ValueError("Revisar la localización valenciana de la operación")
    if len(zonas) > 1:
        return programa, "Varias provincias"
    return programa, PROVINCIAS.get(next(iter(zonas)), "Sin reparto provincial")


def agrupar(filas):
    seleccion = defaultdict(list)
    excluidos = set()
    for i, valores in enumerate(filas, 4):
        if not any(valores):
            continue
        # Al restablecer las dimensiones de la hoja, las celdas vacías al
        # final de una fila pueden desaparecer. Las columnas extra son un error.
        if len(valores) < CABECERA.index("Localización NUTS2") + 1:
            raise ValueError("Fila truncada en el listado nacional de FEDER")
        completas = tuple(valores) + (None,) * (len(CABECERA) - len(valores))
        r = dict(zip(CABECERA, completas, strict=True))
        programa = r["Programa"]
        codigo = r["Código Operación"]
        regiones = codigos(r["Localización NUTS2"])
        if programa != "CV" and "ES52" not in regiones:
            excluidos.add(codigo)
            continue
        if (
            r["Fondo"] != "FEDER"
            or programa not in ("CV", "PE")
            or not re.fullmatch(programa + r"_OP\d+", codigo or "")
        ):
            raise ValueError("Operación FEDER no reconocida")
        seleccion[codigo].append((i, r))
    if excluidos.intersection(seleccion):
        raise ValueError("La misma operación tiene varias asignaciones NUTS2")
    return seleccion


def centimos(valor):
    c = Decimal(str(valor)) * 100
    if not c.is_finite() or c < 0 or int(c) != c:
        raise ValueError("Coste FEDER sin precisión de céntimos")
    return int(c)


def desglose(filas, codigo):
    # La suma por operación e indicador es independiente del orden y de cómo
    # se han repartido sus líneas. Dos tramos de igual importe pueden ser reales.
    indicadores = set()
    importes = defaultdict(lambda: defaultdict(int))
    entidades = {}
    detalle = []
    for i, r in filas:
        nif = r["NIF Organismo Beneficiario"]
        entidad = texto(r["Organismo Beneficiario"])
        if not nif or not entidad or entidades.setdefault(nif, entidad) != entidad:
            raise ValueError("Beneficiario ambiguo en el listado FEDER")
        ind = r["Código Indicador"]
        indicadores.add(ind)
        coste = centimos(r["Coste Total Operación"])
        importes[nif][ind] += coste
        detalle.append(
            {
                "codigo": codigo,
                "fila": i,
                "nif": nif if re.fullmatch(PATRON_PJ, nif) else None,
                "indicador": ind,
                "descripcion": texto(r["Nombre Indicador"]),
                "unidad": texto(r["Unidad de medida"]),
                "prevision": r["Valor del indicador (previsión en selección)"],
                "logro": r["Logro del indicador (ejecución)"],
                "coste_fila": coste / 100,
                "tasa_fila": r["% cofinanciación de la UE"],
            }
        )
    if None in indicadores and len(indicadores) > 1:
        raise ValueError("Se mezclan filas con y sin indicador")
    partes = []
    for nif, totales in importes.items():
        if totales.keys() != indicadores or len(set(totales.values())) != 1:
            raise ValueError("Los indicadores FEDER no dan el mismo coste por beneficiario")
        es_pj = bool(re.fullmatch(PATRON_PJ, nif))
        partes.append(
            {
                "codigo": codigo,
                "nif": nif if es_pj else None,
                "nombre": re.sub(r"^ES[A-Z0-9]+\s*-\s*", "", entidades[nif]) if es_pj else None,
                "centimos": next(iter(totales.values())),
            }
        )
    return partes, detalle, len(indicadores - {None})


def operacion(codigo, filas, hasta):
    def comun(k):
        valores = {r[k] for _, r in filas}
        if len(valores) != 1:
            raise ValueError("Datos contradictorios en una operación FEDER")
        return valores.pop()

    partes, indicadores, n = desglose(filas, codigo)
    programa = comun("Programa")
    regiones = comun("Localización NUTS2")
    lugar = comun("Localización Operación")
    ambito, zona = territorio(programa, codigos(regiones), lugar)
    tasas = {r["tasa_fila"] for r in indicadores}
    tasa = next(iter(tasas)) if len(tasas) == 1 else None
    revision = (
        "Varias tasas"
        if len(tasas) > 1
        else "Sin tasa"
        if tasa is None
        else "Fuera de rango"
        if not 0 <= tasa <= 1
        else "Tasa única"
    )
    inicio = fecha(comun("Fecha Inicio Operación"))
    fin = fecha(comun("Fecha Fin Prevista Operación"))
    anio = int(inicio[:4]) if inicio else None
    eje, prioridad = comun("Prioridad").split(" - ", 1)
    objetivo, finalidad = comun("Objetivo específico").split(" - ", 1)
    unica = partes[0] if len(partes) == 1 else {}
    publica = all(p["nif"] for p in partes)
    total = sum(p["centimos"] for p in partes)
    fila = {
        "codigo": codigo,
        "corte": hasta,
        "programa": programa,
        "ambito": ambito,
        "zona": zona,
        "localizacion": lugar,
        "regiones": regiones,
        "eje": eje,
        "prioridad": prioridad,
        "objetivo": "RSO" + objetivo,
        "finalidad": finalidad,
        "organismo": texto(comun("Organismo Intermedio")),
        "nif": unica.get("nif"),
        "nombre": unica.get("nombre"),
        "beneficiarios": len(partes),
        "titulo": texto(comun("Nombre Operación")) if publica else None,
        "anio_inicio": anio,
        "inicio": inicio,
        "fin": fin,
        "coste": total / 100,
        "tasa": tasa if revision == "Tasa única" else None,
        "revision": revision,
        "intervencion": texto(comun("Ámbito de intervención")),
        "filas": len(filas),
        "indicadores": n,
        "primera_fila": filas[0][0],
    }
    for p in partes:
        p["anio"] = anio
        p["importe"] = p.pop("centimos") / 100
    return fila, partes, indicadores


def preparar(filas, hasta):
    operaciones = []
    entidades = []
    detalle = []
    for codigo, grupo in agrupar(filas).items():
        op, partes, indicadores = operacion(codigo, grupo, hasta)
        operaciones.append(op)
        entidades.extend(p for p in partes if p["nif"])
        detalle.extend(indicadores)
    if not operaciones or not any(f["ambito"] == "CV" for f in operaciones):
        raise ValueError("No hay operaciones del programa valenciano")
    tabla = pl.DataFrame(operaciones, infer_schema_length=None)
    desgloses = pl.DataFrame(detalle, infer_schema_length=None)
    return {
        "feder_operaciones": unico(tabla, "codigo").sort("codigo"),
        "feder_beneficiarios": unico(
            pl.DataFrame(entidades, infer_schema_length=None), "codigo", "nif"
        ).sort("codigo", "nif"),
        "feder_indicadores": unico(desgloses, "fila").sort("fila"),
    }


def operaciones(path):
    libro = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        (hoja,) = libro.worksheets
        # Power BI declara A1 como única celda, aunque hay miles de filas.
        hoja.reset_dimensions()
        filas = iter(hoja.values)
        hasta = corte(next(filas)[0])
        if any(next(filas)) or tuple(next(filas)) != CABECERA:
            raise ValueError("Han cambiado las columnas de la lista FEDER")
        return preparar(filas, hasta)
    finally:
        libro.close()


def directorio(base, beneficiarios):
    """Una participación por operación y NIF. Mantener los recuentos nacionales separados."""
    grupo = (
        beneficiarios.sort(["anio", "nombre"], descending=[True, False], nulls_last=True)
        .group_by("nif")
        .agg(
            pl.col("nombre").first().alias("beneficiario_feder"),
            pl.col("anio").min().alias("primero"),
            pl.col("anio").max().alias("ultimo"),
            pl.len().alias("n_feder"),
        )
    )
    return unico(
        base.join(grupo, on="nif", how="full", coalesce=True)
        .with_columns(
            pl.coalesce("nombre", "beneficiario_feder", "nif").alias("nombre"),
            pl.min_horizontal("desde", "primero").alias("desde"),
            pl.max_horizontal("hasta", "ultimo").alias("hasta"),
        )
        .drop("beneficiario_feder", "primero", "ultimo"),
        "nif",
    )


def referencias(tabla):
    return tabla.select(
        pl.col("codigo").alias("referencia"),
        pl.lit("FEDER 21–27").alias("fuente"),
        pl.col("organismo").alias("organo"),
        pl.col("inicio").alias("fecha"),
        pl.col("coste").alias("importe"),
        pl.lit(None, dtype=pl.String).alias("enlace"),
        pl.when(pl.col("ambito") == "Compartido")
        .then(pl.lit("Varias comunidades"))
        .otherwise(pl.col("objetivo"))
        .alias("clase"),
        "nif",
    )
