"""Resoluciones del fondo municipal, incluidas las líneas sin convocatoria en BDNS."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import defaultdict
from decimal import Decimal

import polars as pl
from lxml import html

from analysis.conciliacion_fondo import PROV, _anexo, _unico
from analysis.portal.comun import clave, texto, unico
from analysis.portal.fondos import VARIANTES
from ingest.fondos import PREVIOS, resoluciones
from ingest.hacienda_eell import dir3_eell
from ingest.http import ROOT
from ingest.publicos import recibo
from ingest.sindicatura_control import claves_desde_nombres, mapear_ine
from legal.dogv import url_oficial

NOMBRES = VARIANTES | {
    "NOVELE": "Novetlè",
    "TORREMANZANA": "Torremanzanas",
    "TORREMANZANAS": "Torremanzanas",
    "PERELLO": "Perelló, El (*)",
}
PROVINCIAS = {clave(v): p for p in PROV for v in [p, *p.split("/")]}


def linea(titulo):
    t = clave(titulo)
    if "COMPLEMENTARI" in t:
        return "Complementaria"
    if "TURISTIC" in t:
        return "Turismo"
    if "DESPOBLA" in t:
        return "Despoblamiento"
    if "LINEAESPECIFICA" in t:
        raise ValueError("Revisar nueva línea de asignación")
    return "General"


def cuantia(disposicion):
    """El ordinal primero puede desglosar la dotación por grupos de población."""
    t = texto(html.fromstring(disposicion).text_content())
    primero = re.split(r"\bprimero\b", t, flags=re.I)
    if len(primero) < 2:
        raise ValueError("No se reconoce la parte dispositiva")
    cuerpo = re.split(r"\bsegundo\b", primero[-1], maxsplit=1, flags=re.I)[0]
    # Los tramos de población y la tarifa por habitante también son cifras.
    # Solo se extrae el global explícito y, si figura, su desglose por anexos.
    cifra = r"(\d{1,3}(?:\.\d{3})+(?:,\d{2})?)(?![\d.,]\d)"

    def valores(patron):
        return [
            Decimal(k.replace(".", "").replace(",", ".")) for k in re.findall(patron, cuerpo, re.I)
        ]

    globales = valores(
        r"\b(?:cuantía global (?:máxima )?|importe (?:total )?)de (?!los importes)[^\d.]{0,135}"
        + cifra
    )
    if re.search(r"anexo I\b.+anexo II\b", cuerpo, re.I):
        partes = valores(cifra + r"\s*(?:euros|€)\s*\([^)]*\),?\s*para los municipios")
        if len(partes) != 2 or (globales and sum(partes) != globales[0]):
            raise ValueError("Desglose incompatible con el importe global del fondo")
        euros = sum(partes)
    elif len(globales) == 1:
        euros = globales[0]
    else:
        raise ValueError("Importe global del fondo ambiguo")
    codigos = set(re.findall(r"\bT\d{4,7}\b", cuerpo))
    return {
        "dotacion": float(euros),
        "maximo": "máxima" in cuerpo.lower(),
        "partida": next(iter(codigos)) if len(codigos) == 1 else None,
    }


def filas_texto(t):
    if not t or "ANEXO" not in t:
        return []
    parte = t.rsplit("ANEXO", 1)[1]
    if "\t" not in parte:
        return []
    cabecera, *filas = [
        s.replace("\t(*)", " (*)").split("\t") for s in parte.strip().splitlines() if s.strip()
    ]
    orden = clave(cabecera[0]) == "PROVINCIA"
    if not any(clave(k) == "PROVINCIA" for k in cabecera) or len(cabecera) != 3:
        raise ValueError("Encabezado de anexo no reconocido")
    lineas = []
    for fila in filas:
        if len(fila) == 1 and fila[0].startswith("(*)"):
            continue
        a, b, v = map(texto, fila)
        nombre, provincia = (b, a) if orden else (a, b)
        valor = re.fullmatch(r"(\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s*[-€]?", v)
        if not nombre or not valor:
            raise ValueError("Fila de asignación sin nombre o importe")
        lineas.append((nombre, PROVINCIAS[clave(provincia)], valor[1]))
    if not lineas:
        raise ValueError("Anexo sin asignaciones")
    return lineas


def repartir(datos, mun, directorio):
    """No trasladar a otra provincia una fila con topónimo incompatible."""
    claves = claves_desde_nombres(list(mun.items()))
    validas = []
    resultado = []
    for i, (origen, provincia, importe) in enumerate(datos, 1):
        nombre = re.sub(r", l-$", ", l'", origen, flags=re.I)
        nombre = NOMBRES.get(clave(nombre), nombre)
        importe_num = float(importe.replace(".", "").replace(",", "."))
        registro = {
            "orden": i,
            "literal": origen,
            "provincia": provincia,
            "anexo": importe_num,
            "municipio": origen,
            "ine": None,
            "dir3": None,
            "nif": None,
            "vinculo": None,
        }
        resultado.append(registro)
        if not nombre.endswith("(*)") and not mapear_ine(
            nombre, PROV[provincia], "ayuntamiento", claves
        ):
            existe = any(mapear_ine(nombre, p, "ayuntamiento", claves) for p in PROV.values())
            if not existe:
                raise ValueError(f"No se reconoce el municipio {nombre}")
            registro["vinculo"] = "Provincia incompatible"
            continue
        validas.append((registro, f"{nombre}  {provincia}  {importe} €"))
    identificadas = _anexo(["\n".join(s for _, s in validas)], 1, mun, directorio)
    if len(identificadas) != len(validas):
        raise ValueError("No se recuperaron todas las filas válidas")
    for nif, (ine, nombre, dir3, i, _, euros) in identificadas.items():
        registro = validas[i - 1][0]
        if float(euros) != registro["anexo"]:
            raise ValueError("Cambio de orden del reparto")
        registro.update(
            ine=ine or None,
            municipio=nombre,
            dir3=dir3,
            nif=nif,
            vinculo="Municipio" if ine else "Entidad local menor",
        )
    return resultado


def escaneado(base, identificador, dotacion, mun, directorio):
    """Una transcripción solo es válida para el anexo que se revisó."""
    codigo, _, huella = PREVIOS[identificador]
    archivo = base / f"legado-fondo-{codigo}.pdf"
    documento = recibo(archivo)
    if (
        documento.get("sha256") != huella
        or hashlib.sha256(archivo.read_bytes()).hexdigest() != huella
    ):
        raise ValueError("Ha cambiado el anexo escaneado del fondo")
    with (ROOT / "data" / "semillas" / "fcm" / f"{codigo}.csv").open() as f:
        filas = list(csv.DictReader(f, delimiter=";"))
    if sum(int(r["euros"]) for r in filas) != dotacion:
        raise ValueError("La transcripción no coincide con la dotación")
    datos = [
        (r["municipio"], r["provincia"], f"{int(r['euros']):,}".replace(",", ".")) for r in filas
    ]
    asignaciones = repartir(datos, mun, directorio)
    for a, r in zip(asignaciones, filas, strict=True):
        if not a["dir3"]:
            raise ValueError("Hay una entidad sin identificar en la transcripción")
        a.update(pdf=documento["url"], pagina=int(r["pagina"]))
    return asignaciones


# Validación de los anexos que solo están en la edición impresa del DOGV.
# Cada signatura identifica un documento histórico. Las cifras de control
# incluyen la suma de las filas, que puede diferir en céntimos del subtotal.
TURISMO = {
    "2021/11317": (
        "https://dogv.gva.es/datos/2021/11/09/pdf/2021_11317.pdf",
        {"03": (64, 256037872), "12": (86, 155944888), "46": (102, 188017240)},
    ),
    "2023/5774": (
        "https://dogv.gva.es/datos/2023/05/26/pdf/2023_5774.pdf",
        {"03": (20, 230056390), "12": (23, 116528550), "46": (16, 103415060)},
    ),
    "2024/9486": (
        "https://dogv.gva.es/datos/2024/09/20/pdf/2024_9486_es.pdf",
        {"03": (25, 215119611), "12": (26, 93153535), "46": (19, 91726865)},
    ),
}


def turismo(documento, mun, directorio):
    """Solo lectura de cifras revisadas. No se descargan PDF de /datos/."""
    signatura = documento["codigoInsercion"]
    if str(documento.get("version")) != "0":
        raise ValueError("Revisar la versión del anexo de turismo")
    pdf, esperados = TURISMO[signatura]
    with (ROOT / "data" / "semillas" / "fcm" / "turismo.csv").open() as f:
        filas = [r for r in csv.DictReader(f, delimiter=";") if r["signatura"] == signatura]

    provincias = {codigo: p for p, codigo in PROV.items()}
    conteos = {}
    unidades = {}
    for r in directorio:
        if r["dir3"].startswith("L01") and r["estado_dir3"] == "V":
            _unico(unidades, r["dir3"][3:8], r)
    asignaciones = []
    for i, fila in enumerate(filas, 1):
        ine = fila["ine"]
        provincia = ine[:2]
        n, suma = conteos.get(provincia, (0, 0))
        valor = int(fila["centimos"])
        unidad = unidades[ine]
        if unidad["provincia"] != provincia or valor <= 0:
            raise ValueError("Revisar el municipio o la asignación del anexo de turismo")
        conteos[provincia] = n + 1, suma + valor
        asignaciones.append(
            {
                "orden": i,
                "provincia": provincias[provincia],
                "anexo": valor / 100,
                "municipio": mun[ine],
                "ine": ine,
                "dir3": unidad["dir3"],
                "nif": unidad["nif"],
                "vinculo": "Municipio",
                "pdf": pdf,
                "pagina": int(fila["pagina"]),
            }
        )
    if conteos != esperados or len({a["dir3"] for a in asignaciones}) != len(filas):
        raise ValueError("No cuadra el reparto provincial del anexo de turismo")
    return asignaciones


def diario(base, mun):
    grupos = defaultdict(list)
    for r in resoluciones(base / "indice-asignaciones.json"):
        x = json.loads((base / f"dogv-fondo-{int(r['id'])}.json").read_bytes())
        if x["codigoInsercion"] != r["codigoInsercion"] or x["id"] != r["id"]:
            raise ValueError("La disposición no coincide con el índice")
        (ejercicio,) = re.findall(
            r"\bejercicio (?:presupuestario )?(?:de )?(\d{4})\b", texto(x["titulo"]), re.I
        )
        grupos[int(ejercicio), linea(x["titulo"])].append(x)
    directorio = dir3_eell(base / "dir3-eell.xlsx").to_dicts()
    ediciones = []
    historico = []
    for (anio, tipo), docs in sorted(grupos.items()):
        (principal,) = [d for d in docs if clave(d["titulo"]).startswith("RESOLUCION")]
        cambios = sorted([d for d in docs if d != principal], key=lambda d: d["fechaPublicacion"])
        if len(cambios) > 1 or (
            cambios and cambios[-1]["fechaPublicacion"] < principal["fechaPublicacion"]
        ):
            raise ValueError("Revisar secuencia de correcciones")
        ultima = cambios[-1] if cambios else principal
        ficha = {
            "anio": anio,
            "linea": tipo,
            "signatura": principal["codigoInsercion"],
            "fecha": principal["fechaPublicacion"],
            "url": url_oficial(principal["codigoInsercion"]),
            "correccion": ultima["codigoInsercion"] if cambios else None,
            "rectificada": ultima["fechaPublicacion"] if cambios else None,
            "url_cambio": url_oficial(ultima["codigoInsercion"]) if cambios else None,
            **cuantia(principal["texto"]),
        }
        filas = filas_texto(ultima["texto"])
        if cambios and filas and "ANEXOCOMPLETO" not in clave(ultima["texto"]):
            raise ValueError("Revisar si la corrección incluye todo el anexo")
        asignaciones = repartir(filas, mun, directorio) if filas else []
        if not filas and tipo == "Turismo" and ultima["codigoInsercion"] in TURISMO:
            asignaciones = turismo(ultima, mun, directorio)
        if not filas and ultima["codigoInsercion"] in PREVIOS:
            asignaciones = escaneado(
                base, ultima["codigoInsercion"], ficha["dotacion"], mun, directorio
            )
        if (
            asignaciones
            and tipo == "General"
            and len({r["ine"] for r in asignaciones if r["ine"]}) != len(mun)
        ):
            raise ValueError("Anexo general con municipios ausentes")
        for a in asignaciones:
            historico.append(
                {
                    "anio": anio,
                    "linea": tipo,
                    "signatura": ultima["codigoInsercion"],
                    "url": url_oficial(ultima["codigoInsercion"]),
                    **a,
                }
            )
        ediciones.append(ficha)
    return {
        "dogv_fcm": unico(pl.DataFrame(ediciones, infer_schema_length=None), "anio", "linea"),
        "dogv_asignaciones": unico(
            pl.DataFrame(historico, infer_schema_length=None), "signatura", "orden"
        ),
    }


def enlazar(ediciones, anexos, convocatorias):
    """Una convocatoria y su anexo solo se presentan una vez por línea y ejercicio."""
    periodos = {r[:2] for r in ediciones.select("anio", "linea").iter_rows()}
    evaluadas = {}
    for (anio, tipo), v in convocatorias.group_by("anio", "linea"):
        if (anio, tipo) not in periodos:
            # Una entrega del DOGV puede tener otra fecha de verificación.
            continue
        (codigo,) = v["bdns"].unique().to_list()
        evaluadas[anio, tipo] = codigo, v
    tablas, totales = [], []
    columnas = ["anio", "linea", "ine", "municipio", "dir3", "nif", "orden", "anexo"]
    for r in ediciones.iter_rows(named=True):
        k = r["anio"], r["linea"]
        s = r["correccion"] or r["signatura"]
        html_ = anexos.filter(pl.col("signatura") == s)
        bdns, anexo = evaluadas.get(k, (None, None))
        if bdns and not html_.is_empty():
            claves = ["dir3", "nif", "anexo"]
            if not html_.select(claves).sort("dir3").equals(anexo.select(claves).sort("dir3")):
                raise ValueError(f"No coinciden las dos ediciones del anexo del fondo {s}")
        procedencia = "Sin anexo extraído"
        if bdns:
            procedencia = "DOGV y PDF" if not html_.is_empty() else "PDF de la convocatoria"
            filas = anexo.select(
                *columnas,
                "pdf",
                "pagina",
                "bdns",
                pl.lit(s).alias("signatura"),
                pl.lit(r["url_cambio"] or r["url"]).alias("url"),
                pl.when(pl.col("ine").is_null())
                .then(pl.lit("Entidad local menor"))
                .otherwise(pl.lit("Municipio"))
                .alias("vinculo"),
            )
        else:
            filas = html_
            if not filas.is_empty():
                procedencia = "Texto del DOGV"
                if "pdf" in filas.columns and filas["pdf"].is_not_null().all():
                    procedencia = "Anexo del DOGV" if s in TURISMO else "PDF histórico de la BDNS"
        total = round(filas["anexo"].sum(), 2) if not filas.is_empty() else None
        if not filas.is_empty():
            tablas.append(filas)
        totales.append(
            {
                **r,
                "origen": procedencia,
                "bdns": bdns,
                "filas": filas.height or None,
                "reparto": total,
                "desfase": round(total - r["dotacion"], 2) if total is not None else None,
                "sin_identificar": filas["dir3"].null_count() if total is not None else None,
            }
        )
    return {
        "ediciones_fcm": unico(pl.DataFrame(totales, infer_schema_length=None), "anio", "linea"),
        "historico_fcm": unico(pl.concat(tablas, how="diagonal_relaxed"), "signatura", "orden"),
    }
