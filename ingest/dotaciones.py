"""Sigue los índices de dotaciones sin sustituir el histórico revisado de cada órgano.

Usa los lectores de financiación pública del proyecto. El archivo publicado guarda las
asignaciones o abonos, no la identidad de personas ni el detalle de las facturas.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from collections import defaultdict
from urllib.parse import urljoin, urlsplit

import polars as pl
from python_calamine import CalamineWorkbook

from ingest import financiacion_publica_partidos as f
from ingest.publicos import Descargas, escribir_json, recibo

CORTS = "CORTS"
VLC = "46250"
ALC = "03014"
DIPA = "DIP03"
INDICES = {
    VLC: next(iter(f.VLC_PAGINAS.values())),
    DIPA: f.DIPA_PAGINA,
    ALC: "https://www.alicante.es/es/documentos/el-ayuntamiento",
    CORTS: f.CORTS + "/es/parlament-obert/transparencia/economica/presupuesto/subvenciones",
}
PRESUPUESTOS_CORTS = INDICES[CORTS].removesuffix("/subvenciones") + "/presupuesto"
ORGANOS = {
    VLC: "Ayuntamiento de València",
    DIPA: "Diputación de Alicante",
    ALC: "Ayuntamiento de Alicante",
    CORTS: "Les Corts",
}
CONCEPTO = {VLC: "asignado", ALC: "asignado", DIPA: "abonado", CORTS: "total"}
ESTADO = "lecturas_grupos.json"
PATRONES = {
    VLC: r"informe de la intervencion municipal.*?(20\d\d)",
    DIPA: r"ano\s+(20\d\d)\b",
    ALC: r"subvencion a grupos politicos municipales(?: en el ano)?\s+(20\d\d)",
    CORTS: r"subvenciones recibidas por los grupos parlamentarios.*?(20\d\d)",
}


def enlaces(html, indice):
    for a in html.xpath("//a[@href]"):
        url = urljoin(indice, a.get("href").strip()).replace(" ", "%20")
        if urlsplit(url).scheme == "https" and urlsplit(url).netloc == urlsplit(indice).netloc:
            nombre = f._plano(a.text_content())
            yield url, nombre, f._sin_acentos(nombre).lower()


def publicaciones(html, entidad, desde, hasta):
    """El año se lee de la etiqueta, no de la fecha de subida del PDF."""
    vistos = {}
    for url, nombre, texto in enlaces(html, INDICES[entidad]):
        ruta = urlsplit(url).path.lower()
        m = re.match(PATRONES[entidad], texto)
        if not m or not desde <= (ej := int(m[1])) <= hasta:
            continue
        if entidad == DIPA and not (
            ruta.endswith(".xlsx") and re.search(r"\bdot(?:aciones|\W)", ruta)
        ):
            continue
        if entidad == VLC and not ruta.startswith("/documents/"):
            continue
        if entidad == ALC and not ruta.startswith("/es/documentos/"):
            continue
        if entidad == CORTS and not (ruta.startswith("/sites/") and ruta.endswith(".pdf")):
            continue
        vistos[ej, url] = nombre
    if not vistos:
        raise ValueError("El índice de subvenciones no incluye el último ejercicio conocido")
    return [(e, u, t) for (e, u), t in sorted(vistos.items())]


def certificado(html, url):
    candidatos = {
        u
        for u, _, texto in enlaces(html, url)
        if "junta de gobierno" in texto and u.lower().endswith(".pdf")
    }
    # Alicante publica el mismo archivo en el directorio por fecha y en uno por título.
    preferentes = {u for u in candidatos if re.search(r"/documentos/\d{6}/", u)}
    if len(preferentes or candidatos) != 1:
        raise ValueError("Certificado municipal ambiguo")
    return (preferentes or candidatos).pop()


class ExtractoSinTexto(ValueError):
    """El PDF del índice solo contiene gráficos, como en la edición de 2026."""


def bases_corts(pagina, ejercicio):
    """Usar las bases completas del mismo año, nunca el documento de otro ejercicio."""
    documentos = {
        url
        for url, _, nombre in enlaces(pagina, PRESUPUESTOS_CORTS)
        if re.fullmatch(rf"presupuesto de l[ae]s corts valencianes {ejercicio}", nombre)
        and urlsplit(url).path.lower().startswith("/sites/")
        and urlsplit(url).path.lower().endswith(".pdf")
    }
    if len(documentos) != 1:
        raise ValueError("No se identifica un único presupuesto de Les Corts para el ejercicio")
    return documentos.pop()


def leer(entidad, ej, archivo, titulo, url):
    if entidad == DIPA:
        with CalamineWorkbook.from_path(archivo) as libro:
            filas = [
                r
                for hoja in libro.sheet_names
                for r in f.parse_xlsx_dipa(libro.get_sheet_by_name(hoja).to_python())
            ]
        fuente = "Portal de transparencia (Presidencia)"
    else:
        texto = f.texto_pdf(archivo)
        if entidad == CORTS:
            if not texto.strip():
                raise ExtractoSinTexto("El PDF de dotaciones de Les Corts no contiene texto")
            filas = f.parse_subvenciones_grupos(texto)
            fuente = "Bases de ejecución del presupuesto de Les Corts"
        elif entidad == ALC:
            filas = f.parse_reparto_alicante(texto)
            fuente = "Junta de Gobierno Local: subvención a grupos políticos municipales"
        else:
            if not re.search(rf"(?i)presupuesto municipal (?:de |para )?{ej}\b", f._plano(texto)):
                raise ValueError("Ejercicio del informe de intervención sin confirmar")
            filas = f.parse_informe_valencia(texto, ej, titulo)
            fuente = "Intervención General: " + titulo
    if not filas or any(r["ejercicio"] != ej for r in filas):
        raise ValueError("El documento no corresponde al ejercicio del índice")
    for r in filas:
        r.update(fuente=fuente, url=url)
        if entidad != CORTS:
            r.update(
                administracion=entidad,
                nombre_administracion=ORGANOS[entidad],
                codigo_ine=entidad if entidad.isdigit() else None,
            )
    return filas


def principal(entidad, tabla):
    t = tabla if entidad == CORTS else tabla.filter(pl.col("administracion") == entidad)
    return t.filter(pl.col("concepto") == CONCEPTO[entidad])


def validar(entidad, filas):
    # Ninguna denominación nueva se publica sin poder identificar el grupo. La
    # asignación de Valencia y el abono provincial se contrastan por separado.
    c = "importe_periodo" if entidad == CORTS else "importe"
    desgloses = defaultdict(dict)
    for r in filas:
        clave = r["ejercicio"], r["periodo"], r["partido"]
        if not r["partido"] or r["concepto"] in desgloses[clave]:
            raise ValueError("Hay un grupo sin identificar o conceptos duplicados")
        desgloses[clave][r["concepto"]] = round(r[c] * 100)
    grupos = defaultdict(set)
    asignados = {
        (ej, partido)
        for (ej, _, partido), cifras in desgloses.items()
        if CONCEPTO[entidad] in cifras
    }
    for (ej, periodo, partido), cifras in desgloses.items():
        # En un cambio de mandato el segundo informe puede incluir la devolución
        # de un grupo que solo recibió una asignación en el primero.
        if entidad == VLC and cifras.keys() == {"reintegro"} and (ej, partido) in asignados:
            continue
        total = cifras.get(CONCEPTO[entidad])
        if total is None or total < 0:
            raise ValueError("Reparto sin total por grupo")
        if entidad == CORTS and ("fija" not in cifras or abs(sum(cifras.values()) - 2 * total) > 1):
            raise ValueError("Los componentes del presupuesto no suman el total")
        if entidad == ALC and (total != cifras["asignado_fijo"] + cifras["asignado_variable"]):
            raise ValueError("Los componentes de la asignación municipal no cuadran")
        if entidad == DIPA and abs(cifras["solicitado"] - cifras["reintegrado"] - total) > 1:
            raise ValueError("Las solicitudes y los reintegros no coinciden con el abono")
        grupos[ej, periodo].add(partido)
    if not grupos or min(map(len, grupos.values())) < 2:
        raise ValueError("Faltan grupos en el documento")


def semilla(entidad, base):
    return base / (
        "grupos_parlamentarios.parquet" if entidad == CORTS else "dotaciones_grupos_locales.parquet"
    )


_MESES = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()


def ejercicio_completo(ejercicio, periodos):
    """Aceptar un periodo anual o tramos consecutivos, sin huecos ni solapamientos."""
    if set(periodos) == {"anual"}:
        return True

    def fecha(valor):
        s = valor.strip().lower()
        if " de " in s:
            dia, mes = s.split(" de ", 1)
            return dt.date(ejercicio, _MESES.index(mes) + 1, int(dia))
        dia, mes, *anios = map(int, s.split("/"))
        if anios and anios != [ejercicio]:
            raise ValueError("Fecha de otro ejercicio")
        return dt.date(ejercicio, mes, dia)

    try:
        tramos = sorted(tuple(map(fecha, p.split("-"))) for p in set(periodos))
        siguiente = dt.date(ejercicio, 1, 1)
        for inicio, fin in tramos:
            if inicio != siguiente or fin < inicio:
                return False
            siguiente = fin + dt.timedelta(days=1)
        return siguiente == dt.date(ejercicio + 1, 1, 1)
    except (ValueError, AttributeError):
        return False


def incorporar(entidad, anterior, filas):
    """Una rectificación del ejercicio ya validado exige contraste antes de cambiarlo."""
    validar(entidad, filas)
    nuevo = f._df(filas, f.COLS_GRUPOS if entidad == CORTS else f.COLS_LOCALES)
    comparables = ["periodo", "partido", "importe_periodo" if entidad == CORTS else "importe"]
    vigentes = principal(entidad, anterior)
    hasta = vigentes["ejercicio"].max()
    recibidos = principal(entidad, nuevo)
    for ej in recibidos["ejercicio"].unique():
        if ej <= hasta:

            def reparto(datos, ej=ej):
                return datos.filter(pl.col("ejercicio") == ej).select(comparables).sort(comparables)

            if not reparto(vigentes).equals(reparto(recibidos)):
                raise ValueError("Se ha revisado una dotación ya publicada")
    altas = nuevo.filter(pl.col("ejercicio") > hasta)
    if not altas.height:
        return anterior
    # El PDF de una legislatura puede cubrir solo su primera mitad de año. Evitar
    # presentar una dotación de un mandato como si fuese el ejercicio completo.
    for (ej,), datos in principal(entidad, altas).partition_by("ejercicio", as_dict=True).items():
        if not ejercicio_completo(ej, datos["periodo"]):
            raise ValueError(f"El periodo de dotaciones de {ej} es parcial o se solapa")
    for r in altas.to_dicts():
        if r["nif"] and not re.fullmatch(r"[A-HJNPQRSUVW]\d{7}[\dA-J]", r["nif"]):
            raise ValueError("Identificador de grupo no válido")
        if any(re.search(r"(?i)\b(?:[XYZ]\d{7}|\d{8})[A-Z]\b|@", str(v)) for v in r.values()):
            raise ValueError("Posibles datos de contacto o identificadores personales")
    return pl.concat([anterior, altas.sort(["ejercicio", "periodo", "partido", "concepto"])])


def archivo_dotacion(d, entidad, url):
    sufijo = ".xlsx" if entidad == DIPA else ".pdf"
    nombre = entidad + "-" + hashlib.sha256(url.encode()).hexdigest()[:16] + sufijo
    return d.archivo(nombre, url, dias=5)


def renovar(d, entidad, base):
    ruta = semilla(entidad, base)
    previo = pl.read_parquet(ruta)
    ultimo = principal(entidad, previo)["ejercicio"].max()
    enlaces = publicaciones(d.pagina(INDICES[entidad]), entidad, ultimo, d.hoy.year)
    filas, documentos = [], []
    for ej, url, titulo in enlaces:
        if entidad == ALC:
            url = certificado(d.pagina(url), url)
        path = archivo_dotacion(d, entidad, url)
        try:
            datos = leer(entidad, ej, path, titulo, url)
        except ExtractoSinTexto:
            url = bases_corts(d.pagina(PRESUPUESTOS_CORTS), ej)
            path = archivo_dotacion(d, entidad, url)
            datos = leer(entidad, ej, path, titulo, url)
        filas.extend(datos)
        documentos.append({"ejercicio": ej, "archivo": path.name, **recibo(path)})
    resultado = incorporar(entidad, previo, filas)
    if resultado.height > previo.height:
        temporal = ruta.with_suffix(".part")
        resultado.write_parquet(temporal)
        if not pl.read_parquet(temporal).equals(resultado):
            raise ValueError("No se ha podido comprobar el archivo de asignaciones")
        temporal.replace(ruta)
    return {
        "estado": "ok",
        "fecha": d.hoy.isoformat(),
        "documentos": documentos,
    }


def actualizar(entidades=(), base=f.SEMILLAS, destino=f.RAW / "seguimiento"):
    d = Descargas(destino)
    archivo = base / ESTADO
    info = json.loads(archivo.read_bytes()) if archivo.exists() else {}
    fallos = []
    try:
        for entidad in entidades or INDICES:
            try:
                info[entidad] = renovar(d, entidad, base)
            except Exception as e:
                info[entidad] = info.get(entidad, {}) | {"estado": "conservada"}
                fallos.append(entidad)
                print(f"::warning::{ORGANOS[entidad]} · dotaciones a grupos ({type(e).__name__})")
            escribir_json(archivo, info)
    finally:
        d.sesion.close()
    if fallos:
        raise RuntimeError("Sin actualizar las dotaciones de " + ", ".join(fallos))


def resumen(base=f.SEMILLAS):
    """El año mostrado procede de lo que se incorpora al almacén, no del título del índice."""
    archivo = base / ESTADO
    info = json.loads(archivo.read_bytes()) if archivo.exists() else {}
    series = []
    for entidad, url in INDICES.items():
        path = semilla(entidad, base)
        if not path.is_file():
            continue
        t = principal(entidad, pl.read_parquet(path))
        # La carga de warehouse.build_partidos incluye también los informes escaneados.
        ocr = base.parent / "ocr" / f"fpp_{path.stem}_ocr.jsonl"
        if ocr.is_file():
            complemento = principal(entidad, pl.read_ndjson(ocr))
            t = pl.concat([t, complemento], how="diagonal_relaxed")
        ultimo = t["ejercicio"].max()
        ultimas = t.filter(pl.col("ejercicio") == ultimo)
        if not ultimas.height:
            continue
        lectura = info.get(entidad, {})
        docs = [r for r in lectura.get("documentos", []) if r["ejercicio"] == ultimo]
        series.append(
            {
                "id": entidad,
                "nombre": ORGANOS[entidad],
                "url": url,
                "ejercicio": ultimo,
                "desde": str(t["ejercicio"].min()),
                "filas": t.height,
                "concepto": CONCEPTO[entidad],
                "euros": round(
                    ultimas["importe_periodo" if entidad == CORTS else "importe"].sum(), 2
                ),
                "fuentes": sorted(set(ultimas["url"].drop_nulls())),
                "documentos": docs,
                "fecha": lectura.get("fecha") if docs else None,
                "estado": lectura.get("estado", "sin consultar"),
            }
        )
    return series
