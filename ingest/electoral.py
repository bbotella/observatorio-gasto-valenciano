"""Contexto político municipal: partido gobernante y resultados de elecciones locales.

Fuentes (ver docs/fuentes/electoral.md):

- **Partido gobernante al inicio de cada legislatura (1979-2023)**: servicio WFS del ICV
  ``https://terramapas.icv.gva.es/2001_PartidoGobernante`` (dataset de dadesobertes
  ``mapa-electoral-municipal-de-la-comunitat-valenciana-partidos-gobernantes-al-inicio-legislatura``).
  El partido es un código numérico (``p_AAAA``). La tabla código -> partido no está en el
  dataset ni en el WFS: sale de la plantilla HTML del ``GetFeatureInfo`` del propio WMS
  (un ``switch`` JavaScript), ver ``CODIGOS_PARTIDO_ICV``.
- **Resultados de elecciones locales por mesa** (dadesobertes.gva.es, CC-BY):
  ``pre-result-elec-local-2015`` y ``-2019`` (CSV) y ``pre-result-elec-local-2023`` (ODS).
  No incluyen concejales: se calculan con D'Hondt (art. 180 LOREG) sobre el tamaño del
  pleno según población oficial (art. 179 LOREG, padrón INE a 1 de enero del año anterior).

Salidas en ``data/raw/electoral/``:

- ``locales.csv``: municipio x elección x candidatura (votos, %, concejales calculados,
  censo, participación).
- ``partido_gobernante.csv``: municipio x legislatura (partido del alcalde al inicio de la
  legislatura, familia, mayoría absoluta, margen en concejales, cambio de partido).
"""

from __future__ import annotations

import io
import math
import re
import sys
import zipfile
from pathlib import Path

import polars as pl

from ingest.http import RAW_DIR, download, get, get_json

RAW = RAW_DIR / "electoral"

WFS_GOBERNANTE = "https://terramapas.icv.gva.es/2001_PartidoGobernante"
INE_TABLA = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{}"
# Tablas INE "Cifras oficiales de población de los municipios españoles" por provincia
INE_TABLAS_POBLACION = {"03": 2856, "12": 2865, "46": 2903}

RESULTADOS = {
    2015: (
        "https://dadesobertes.gva.es/dataset/686cf1e9-5990-4583-abcf-2486f641bea7/resource/"
        "3a80470c-2ff1-42ad-9d79-09b9425bb666/download/resultados-elecciones-locales-1-2015.csv"
    ),
    2019: (
        "https://dadesobertes.gva.es/dataset/808af71e-a732-43b4-96fa-d1a763ce07ed/resource/"
        "5a90c175-2f1f-470d-a455-d3cc052bda45/download/resultados-elecciones-locales-1-2019.csv"
    ),
    2023: (
        "https://dadesobertes.gva.es/dataset/99285778-0da9-48bb-be19-cde1630b8a45/resource/"
        "c05778c0-9ca4-4274-a5bb-fa48c514184d/download/resultados-elecciones-locales_2023.ods"
    ),
}

PROVINCIAS = {"03": "Alicante/Alacant", "12": "Castellón/Castelló", "46": "Valencia/València"}

LEGISLATURAS = (1979, 1983, 1987, 1991, 1995, 1999, 2003, 2007, 2011, 2015, 2019, 2023)
LEGISLATURAS_CON_RESULTADOS = tuple(RESULTADOS)

# Tabla de códigos de partido del servicio ICV. Fuente: plantilla HTML de la respuesta
# GetFeatureInfo (info_format=text/html) del WMS 2001_PartidoGobernante, que traduce el
# código con un ``switch`` JavaScript (mismo switch en las capas 2015, 2019 y 2023; las
# capas 1979-2011 solo listan 11, 12, 13 y 16). Coincide con la leyenda (GetLegendGraphic):
# PSOE, COMPROMÍS, PP, Cs, EUPV, OTROS. El código 1156 aparece solo en 2023 (un municipio,
# Nàquera) y no está en la plantilla ni en la leyenda: se ha asignado a Vox por cruce con
# los resultados (Vox fue la lista más votada, 4 de 13 concejales). El 921 (Cs) también se
# ha contrastado: en los 24 casos 2015-2023 hay lista de Cs con concejales.
CODIGOS_PARTIDO_ICV = {
    "10": "COMPROMÍS",
    "11": "EUPV",
    "12": "PP",
    "13": "PSOE",
    "16": "OTROS",
    "921": "Cs",
    "1156": "VOX",  # inferido (ver arriba)
}

# Familia normalizada a partir del código ICV
FAMILIA_CODIGO_ICV = {
    "10": "Compromís",
    "11": "EUPV/Podem",
    "12": "PP",
    "13": "PSOE/PSPV",
    "16": "Otros/locales",
    "921": "Cs",
    "1156": "Vox",
}

FAMILIAS = (
    "PP",
    "PSOE/PSPV",
    "Compromís",
    "Vox",
    "Cs",
    "EUPV/Podem",
    "Independientes/locales",
    "Otros",
)

# Reglas de familia sobre "siglas | denominación | agrupación" (en mayúsculas).
# El orden importa: Compromís antes que EUPV/Podem (hay coaliciones Compromís-EUPV,
# que se asignan a Compromís porque así las clasifica también el ICV).
_REGLAS_FAMILIA: list[tuple[str, str]] = [
    ("Compromís", r"COMPROM[IÍ]S|BLOC NACIONALISTA|\bBNV\b"),
    ("PP", r"^PP\b|PARTIDO POPULAR|PARTIT POPULAR"),
    (
        "PSOE/PSPV",
        r"PSOE|PSPV|P\.S\.P\.V|PARTIDO SOCIALISTA OBRERO|"
        r"PARTI[TD]O? SOCIALISTA DEL PA[IÍ]S VALENCI",
    ),
    ("Vox", r"^VOX\b|\| ?VOX\b"),
    # Solo la marca estatal; las listas locales "Ciutadans per X" no son Cs
    ("Cs", r"^C[\'´]?S$|^C[\'´]?S \||CIUDADANOS-PARTIDO DE LA CIUDADAN|CIUTADANS-PARTIT"),
    (
        "EUPV/Podem",
        r"EUPV|ESQUERRA UNIDA|IZQUIERDA UNIDA|PODEM|PODEMOS|UNIDES|UNIDAS|\bIU\b|"
        r"SUMAR|ESQUERRA REPUBLICANA|\bERPV\b|ACORD CIUTAD|ACUERDO CIUDADANO|: ?AC\b",
    ),
    (
        "Otros",
        r"PACMA|ANIMALISTA|UPYD|UNI[OÓ]N PROGRESO Y DEMOCRACIA|ESPAÑA 2000|FALANGE|"
        r"\bPCPE\b|\bPCOE\b|\bPCTE\b|PARTIDO COMUNISTA|RECORTES CERO|ESCAÑOS EN BLANCO|"
        r"MUNDO M[AÁ]S JUSTO|ENS UNEIX|PARTIDO HUMANISTA|COALICI[OÓ]N VALENCIANA|"
        r"UNI[OÓ]N VALENCIANA|ESPAÑA VACIADA|CONTIGO SOMOS|LOS VERDES|EQUO|PARTIDO VERDE|"
        r"CENTRO DEMOCR|UNI[OÓ]N DE CIUDADANOS INDEPENDIENTES|^UCIN\b",
    ),
]
_REGLAS_FAMILIA_RE = [(f, re.compile(p)) for f, p in _REGLAS_FAMILIA]


def familia_candidatura(*textos: str | None) -> str:
    """Familia política normalizada de una candidatura a partir de siglas y nombres.

    Lo que no casa con ningún partido de ámbito autonómico o estatal se considera
    agrupación de electores o partido local (``Independientes/locales``).
    """
    t = " | ".join((x or "").strip().upper() for x in textos if x)
    for familia, rx in _REGLAS_FAMILIA_RE:
        if rx.search(t):
            return familia
    return "Independientes/locales"


# ---------------------------------------------------------------------------
# Reglas electorales (LOREG)
# ---------------------------------------------------------------------------


def concejales_por_poblacion(poblacion: int) -> int:
    """Número de concejales según la escala del art. 179.1 LOREG."""
    escala = [
        (100, 3),
        (250, 5),
        (1000, 7),
        (2000, 9),
        (5000, 11),
        (10000, 13),
        (20000, 17),
        (50000, 21),
        (100000, 25),
    ]
    for tope, n in escala:
        if poblacion <= tope:
            return n
    # De 100.001 en adelante, un concejal más por cada 100.000 residentes o fracción,
    # añadiendo uno más cuando el resultado sea par.
    n = 25 + math.ceil((poblacion - 100000) / 100000)
    return n + 1 if n % 2 == 0 else n


def dhondt(
    votos: dict[str, int], escanos: int, validos: int | None = None, umbral: float = 0.05
) -> dict[str, int]:
    """Reparto D'Hondt (art. 180 LOREG).

    Se excluyen las candidaturas con menos del ``umbral`` de los votos válidos (que incluyen
    los votos en blanco; si no se da ``validos`` se usa la suma de ``votos``). Los empates
    de cociente se resuelven a favor de la candidatura con más votos totales; si también
    empatan, la ley prevé sorteo y aquí se resuelve por orden alfabético (determinista).
    """
    total = validos if validos is not None else sum(votos.values())
    elegibles = {k: v for k, v in votos.items() if v > 0 and v >= umbral * total}
    resultado = dict.fromkeys(votos, 0)
    if not elegibles or escanos <= 0:
        return resultado
    cocientes = [(v / d, v, k) for k, v in elegibles.items() for d in range(1, escanos + 1)]
    cocientes.sort(key=lambda c: (-c[0], -c[1], c[2]))
    for _, _, k in cocientes[:escanos]:
        resultado[k] += 1
    return resultado


# ---------------------------------------------------------------------------
# Partido gobernante (WFS ICV)
# ---------------------------------------------------------------------------


def descargar_partido_gobernante(cache: bool = True) -> bytes:
    """CSV del WFS (capa ``PartidoGobernante.WFS``, todas las legislaturas, sin geometría)."""
    params = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typename": "PartidoGobernante.WFS",
        "outputformat": "csv",
    }
    contenido = get(WFS_GOBERNANTE, params, cache=cache)
    RAW.mkdir(parents=True, exist_ok=True)
    df = pl.read_csv(io.BytesIO(contenido), infer_schema=False).drop("WKT", strict=False)
    df.write_csv(RAW / "icv_partido_gobernante_wfs.csv")
    return contenido


def leer_partido_gobernante(contenido: bytes) -> pl.DataFrame:
    """Formato largo: un registro por municipio y legislatura.

    Acepta el CSV del WFS (con o sin columna ``WKT``) o el GML de ``GetFeature``.
    """
    if contenido.lstrip()[:1] == b"<":
        df = _gml_a_df(contenido)
    else:
        df = pl.read_csv(io.BytesIO(contenido), infer_schema=False).drop("WKT", strict=False)
    cols = [f"p_{a}" for a in LEGISLATURAS if f"p_{a}" in df.columns]
    largo = (
        df.select(
            pl.col("cod_ine").str.zfill(5),
            pl.col("noms_mun").alias("municipio"),
            pl.col("cod_ine")
            .str.zfill(5)
            .str.slice(0, 2)
            .replace_strict(PROVINCIAS)
            .alias("provincia"),
            pl.col("comarca"),
            *cols,
        )
        .unpivot(
            index=["cod_ine", "municipio", "provincia", "comarca"],
            on=cols,
            variable_name="legislatura",
            value_name="codigo_icv",
        )
        .with_columns(
            pl.col("legislatura").str.replace("p_", "").cast(pl.Int32),
            pl.col("codigo_icv").str.strip_chars(),
        )
        .with_columns(
            pl.col("codigo_icv")
            .replace_strict(CODIGOS_PARTIDO_ICV, default="OTROS")
            .alias("partido_gobernante"),
            pl.col("codigo_icv")
            .replace_strict(FAMILIA_CODIGO_ICV, default="Otros/locales")
            .alias("familia_gobernante"),
        )
        .with_columns(
            pl.when(pl.col("codigo_icv").is_null()).then(None).otherwise(pl.col(c)).alias(c)
            for c in ("partido_gobernante", "familia_gobernante")
        )
    )
    return largo.sort("cod_ine", "legislatura")


def _gml_a_df(contenido: bytes) -> pl.DataFrame:
    from lxml import etree

    raiz = etree.fromstring(contenido)
    filas = []
    for miembro in raiz.iter("{http://www.opengis.net/wfs/2.0}member"):
        feat = miembro[0]
        fila = {}
        for el in feat:
            nombre = etree.QName(el).localname
            if nombre in ("boundedBy", "msGeometry"):
                continue
            fila[nombre] = el.text
        filas.append(fila)
    return pl.DataFrame(filas, infer_schema_length=None)


# ---------------------------------------------------------------------------
# Resultados de elecciones locales (dadesobertes)
# ---------------------------------------------------------------------------


def descargar_resultados(anio: int) -> Path:
    url = RESULTADOS[anio]
    ext = url.rsplit(".", 1)[-1]
    return download(url, RAW / f"resultados_locales_{anio}.{ext}")


_CLAVE_MESA = ["cod_ine", "distrito", "seccion", "mesa"]


def leer_resultados_csv(path: Path | io.BytesIO) -> tuple[pl.DataFrame, pl.DataFrame]:
    """CSV por mesa y candidatura (2015, 2019). Devuelve (mesas, votos)."""
    df = pl.read_csv(path, separator=";", infer_schema=False, encoding="utf8-lossy")
    df = df.with_columns(
        pl.col("COD_MUNICIPIO").str.zfill(5).alias("cod_ine"),
        pl.col("DISTRITO").alias("distrito"),
        pl.col("SECCION").alias("seccion"),
        pl.col("MESA").alias("mesa"),
    )
    num = ["CENSO", "VOTANTES", "VALIDOS", "BLANCOS", "NULOS"]
    mesas = df.select(
        *_CLAVE_MESA,
        pl.col("MUNICIPIO").alias("municipio"),
        pl.col("PROVINCIA").alias("provincia"),
        *[pl.col(c).cast(pl.Int64).alias(c.lower()) for c in num],
    ).unique(subset=_CLAVE_MESA, keep="first")
    votos = df.select(
        *_CLAVE_MESA,
        pl.col("CANDIDATO_SIGLAS").str.strip_chars().alias("siglas"),
        pl.col("CANDIDATO_DESC").str.strip_chars().alias("candidatura"),
        pl.lit(None, pl.String).alias("agrupacion"),
        pl.col("VOTOS").cast(pl.Int64).alias("votos"),
    )
    return mesas, votos


def _filas_ods(path: Path | io.BytesIO) -> dict[str, list[list[str | None]]]:
    """Lee todas las hojas de un ODS (streaming sobre content.xml) como listas de celdas."""
    from lxml import etree

    t = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
    o = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
    hojas: dict[str, list[list[str | None]]] = {}
    actual: list[list[str | None]] = []
    with zipfile.ZipFile(path) as z, z.open("content.xml") as f:
        for ev, el in etree.iterparse(f, events=("start", "end")):
            if ev == "start" and el.tag == f"{{{t}}}table":
                actual = hojas.setdefault(el.get(f"{{{t}}}name"), [])
            elif ev == "end" and el.tag == f"{{{t}}}table-row":
                celdas: list[str | None] = []
                for c in el.iterchildren(f"{{{t}}}table-cell", f"{{{t}}}covered-table-cell"):
                    rep = int(c.get(f"{{{t}}}number-columns-repeated", "1"))
                    v = c.get(f"{{{o}}}value")
                    if v is None:
                        v = "".join(c.itertext()) or None
                    celdas.extend([v] * min(rep, 64))
                while celdas and celdas[-1] is None:
                    celdas.pop()
                if celdas:
                    actual.append(celdas)
                el.clear()
    return hojas


def _hoja_df(filas: list[list[str | None]], cabecera: str) -> pl.DataFrame:
    """DataFrame desde la primera fila cuyo primer valor es ``cabecera``."""
    i = next(i for i, f in enumerate(filas) if f and f[0] == cabecera)
    cols = [c for c in filas[i] if c]
    datos = [(f + [None] * len(cols))[: len(cols)] for f in filas[i + 1 :]]
    return pl.DataFrame(datos, schema=dict.fromkeys(cols, pl.String), orient="row")


def leer_resultados_ods(path: Path | io.BytesIO) -> tuple[pl.DataFrame, pl.DataFrame]:
    """ODS de 2023: hojas ``Datos_Comunes_Mesas``, ``Votos_Candidaturas_Mesas`` y
    ``Candidaturas``. Devuelve (mesas, votos) con el mismo esquema que el CSV."""
    hojas = _filas_ods(path)
    m = _hoja_df(hojas["Datos_Comunes_Mesas"], "PROVINCIA")
    v = _hoja_df(hojas["Votos_Candidaturas_Mesas"], "PROVINCIA")
    c = _hoja_df(hojas["Candidaturas"], "SIGLAS").unique(subset=["SIGLAS", "CANDIDATURA"])

    def clave(df: pl.DataFrame) -> list[pl.Expr]:
        return [
            pl.col("CÓDIGO").str.zfill(5).alias("cod_ine"),
            pl.col("DISTRITO").alias("distrito"),
            pl.col("SECCIÓN").alias("seccion"),
            pl.col("MESA").alias("mesa"),
        ]

    num = ["CENSO", "VOTANTES", "VALIDOS", "BLANCOS", "NULOS"]
    mesas = m.filter(pl.col("CÓDIGO").is_not_null()).select(
        *clave(m),
        pl.col("MUNICIPIO").alias("municipio"),
        pl.col("PROVINCIA").alias("provincia"),
        *[pl.col(x).cast(pl.Float64).cast(pl.Int64).alias(x.lower()) for x in num],
    )
    votos = (
        v.filter(pl.col("CÓDIGO").is_not_null())
        .join(
            c.select("SIGLAS", "CANDIDATURA", pl.col("CANDIDATURA_AGRUPACIÓN").alias("agr")),
            on=["SIGLAS", "CANDIDATURA"],
            how="left",
        )
        .select(
            *clave(v),
            pl.col("SIGLAS").str.strip_chars().alias("siglas"),
            pl.col("CANDIDATURA").str.strip_chars().alias("candidatura"),
            pl.col("agr").str.strip_chars().alias("agrupacion"),
            pl.col("VOTOS").cast(pl.Float64).cast(pl.Int64).alias("votos"),
        )
    )
    return mesas, votos


def leer_resultados(path: Path) -> tuple[pl.DataFrame, pl.DataFrame]:
    if path.suffix.lower() == ".ods":
        return leer_resultados_ods(path)
    return leer_resultados_csv(path)


def agregar_municipio(mesas: pl.DataFrame, votos: pl.DataFrame, anio: int) -> pl.DataFrame:
    """Agrega por municipio y candidatura: votos, % sobre válidos, censo y participación."""
    mun = mesas.group_by("cod_ine").agg(
        pl.col("municipio").first(),
        # Nombre de provincia homogéneo entre años (cada fichero lo escribe distinto)
        pl.col("cod_ine").first().str.slice(0, 2).replace_strict(PROVINCIAS).alias("provincia"),
        pl.col("censo").sum(),
        pl.col("votantes").sum(),
        pl.col("validos").sum(),
        pl.col("blancos").sum(),
        pl.col("nulos").sum(),
        pl.len().alias("n_mesas"),
    )
    cand = votos.group_by("cod_ine", "siglas", "candidatura").agg(
        pl.col("agrupacion").drop_nulls().first(), pl.col("votos").sum()
    )
    df = cand.join(mun, on="cod_ine", how="left").with_columns(
        pl.lit(anio, pl.Int32).alias("anio"),
        (100 * pl.col("votantes") / pl.col("censo")).round(2).alias("participacion_pct"),
        (100 * pl.col("votos") / pl.col("validos")).round(2).alias("pct_validos"),
        pl.struct("siglas", "candidatura", "agrupacion")
        .map_elements(
            lambda s: familia_candidatura(s["siglas"], s["candidatura"], s["agrupacion"]),
            return_dtype=pl.String,
        )
        .alias("familia"),
    )
    return df


# ---------------------------------------------------------------------------
# Población oficial (INE) y concejales
# ---------------------------------------------------------------------------


def poblacion_oficial(anios: tuple[int, ...]) -> pl.DataFrame:
    """Cifras oficiales de población (padrón a 1 de enero) por municipio: cod_ine, anio."""
    filas = []
    rango = f"{min(anios)}0101:{max(anios)}0101"
    for tabla in INE_TABLAS_POBLACION.values():
        series = get_json(INE_TABLA.format(tabla), {"date": rango, "tip": "AM"})
        for s in series:
            meta = {m["T3_Variable"]: m for m in s.get("MetaData", [])}
            mun = meta.get("Municipios")
            if not mun or len(mun.get("Codigo") or "") != 5:
                continue
            if meta.get("Sexo", {}).get("Nombre") != "Total":
                continue
            for d in s["Data"]:
                if d["Anyo"] in anios and d["Valor"] is not None:
                    filas.append(
                        {"cod_ine": mun["Codigo"], "anio": d["Anyo"], "poblacion": int(d["Valor"])}
                    )
    return pl.DataFrame(filas).unique(subset=["cod_ine", "anio"])


def asignar_concejales(df: pl.DataFrame) -> pl.DataFrame:
    """Añade ``concejales_total``, ``concejales`` (D'Hondt) y ``metodo_concejales``.

    Requiere ``poblacion`` por municipio. En municipios de hasta 250 habitantes se vota con
    listas abiertas (art. 184 LOREG): el reparto D'Hondt por candidatura es solo una
    aproximación y se marca como tal.
    """
    partes = []
    for (_cod,), g in df.group_by("cod_ine"):
        pob = g["poblacion"][0]
        if pob is None:
            partes.append(
                g.with_columns(
                    pl.lit(None, pl.Int32).alias("concejales_total"),
                    pl.lit(None, pl.Int32).alias("concejales"),
                    pl.lit("sin_poblacion").alias("metodo_concejales"),
                )
            )
            continue
        n = concejales_por_poblacion(int(pob))
        claves = [f"{s}\x1f{c}" for s, c in zip(g["siglas"], g["candidatura"], strict=True)]
        reparto = dhondt(dict(zip(claves, g["votos"].to_list(), strict=True)), n, g["validos"][0])
        partes.append(
            g.with_columns(
                pl.lit(n, pl.Int32).alias("concejales_total"),
                pl.Series("concejales", [reparto[k] for k in claves], dtype=pl.Int32),
                pl.lit("dhondt" if pob > 250 else "aprox_listas_abiertas").alias(
                    "metodo_concejales"
                ),
            )
        )
    return pl.concat(partes)


COLUMNAS_LOCALES = [
    "anio",
    "cod_ine",
    "municipio",
    "provincia",
    "poblacion",
    "concejales_total",
    "censo",
    "votantes",
    "participacion_pct",
    "validos",
    "blancos",
    "nulos",
    "n_mesas",
    "siglas",
    "candidatura",
    "agrupacion",
    "familia",
    "votos",
    "pct_validos",
    "concejales",
    "metodo_concejales",
]


def construir_locales(anios=LEGISLATURAS_CON_RESULTADOS) -> pl.DataFrame:
    pob = poblacion_oficial(tuple(a - 1 for a in anios))
    partes = []
    for anio in anios:
        mesas, votos = leer_resultados(descargar_resultados(anio))
        df = agregar_municipio(mesas, votos, anio)
        df = df.join(pob.filter(pl.col("anio") == anio - 1).drop("anio"), on="cod_ine", how="left")
        partes.append(asignar_concejales(df))
    return (
        pl.concat(partes, how="diagonal_relaxed")
        .select(COLUMNAS_LOCALES)
        .sort(["anio", "cod_ine", "votos"], descending=[False, False, True])
    )


# ---------------------------------------------------------------------------
# Derivados por municipio y legislatura
# ---------------------------------------------------------------------------

# Familias de resultados que corresponden a cada familia de código ICV
_FAMILIAS_ICV_A_RESULTADOS = {
    "Otros/locales": ("Independientes/locales", "Otros"),
}
# Si con la regla anterior no hay candidatura, segunda opción (p. ej. el ICV marca "OTROS"
# una lista local que lleva "Esquerra Unida" en el nombre)
_FAMILIAS_ICV_RESPALDO = {
    "Otros/locales": ("Independientes/locales", "Otros", "EUPV/Podem", "Vox"),
}


def derivar_gobierno(gob: pl.DataFrame, locales: pl.DataFrame) -> pl.DataFrame:
    """Une partido gobernante (ICV) con concejales calculados.

    - ``candidatura_gobernante``: la candidatura de la familia del alcalde con más
      concejales (y votos) en ese municipio; con código ICV "OTROS", la mayor entre
      independientes/locales y otros (y, si no hay, EUPV/Podem o Vox). Es una inferencia.
    - ``concejales_gobernante``, ``mayoria_absoluta`` (la lista del alcalde tiene sola la
      mitad más uno), ``margen_mayoria`` (concejales del gobernante menos la mayoría
      absoluta; negativo = necesita apoyos), ``margen_segundo`` (sobre la segunda lista).
    - ``gobierna_mas_votada``: la lista del alcalde es la más votada.
    - ``cambio_partido``: el código ICV difiere del de la legislatura anterior.
    """
    gob = gob.sort("cod_ine", "legislatura").with_columns(
        pl.col("codigo_icv").shift(1).over("cod_ine").alias("codigo_icv_anterior"),
        pl.col("partido_gobernante").shift(1).over("cod_ine").alias("partido_anterior"),
    )
    gob = gob.with_columns(
        pl.when(pl.col("codigo_icv").is_null() | pl.col("codigo_icv_anterior").is_null())
        .then(None)
        .otherwise(pl.col("codigo_icv") != pl.col("codigo_icv_anterior"))
        .alias("cambio_partido")
    )

    filas = []
    loc = locales.rename({"anio": "legislatura"})
    por_mun = {k: g for k, g in loc.group_by("legislatura", "cod_ine")}
    for r in gob.iter_rows(named=True):
        extra = {
            "concejales_total": None,
            "candidatura_gobernante": None,
            "concejales_gobernante": None,
            "mayoria_absoluta": None,
            "margen_mayoria": None,
            "margen_segundo": None,
            "lista_mas_votada": None,
            "familia_mas_votada": None,
            "gobierna_mas_votada": None,
            "metodo_concejales": None,
        }
        g = por_mun.get((r["legislatura"], r["cod_ine"]))
        if g is not None and r["familia_gobernante"]:
            g = g.sort(["concejales", "votos"], descending=True)
            fams = _FAMILIAS_ICV_A_RESULTADOS.get(
                r["familia_gobernante"], (r["familia_gobernante"],)
            )
            cand = g.filter(pl.col("familia").is_in(fams))
            if cand.is_empty() and r["familia_gobernante"] in _FAMILIAS_ICV_RESPALDO:
                resp = _FAMILIAS_ICV_RESPALDO[r["familia_gobernante"]]
                cand = g.filter(pl.col("familia").is_in(resp))
            total = g["concejales_total"][0]
            mayoria = total // 2 + 1 if total else None
            extra["concejales_total"] = total
            extra["metodo_concejales"] = g["metodo_concejales"][0]
            mas = g.sort("votos", descending=True).row(0, named=True)
            extra["lista_mas_votada"] = mas["siglas"]
            extra["familia_mas_votada"] = mas["familia"]
            if not cand.is_empty():
                c0 = cand.row(0, named=True)
                otros = g.filter(
                    (pl.col("siglas") != c0["siglas"])
                    | (pl.col("candidatura") != c0["candidatura"])
                )
                seg = otros["concejales"].max() if not otros.is_empty() else 0
                extra.update(
                    candidatura_gobernante=c0["siglas"],
                    concejales_gobernante=c0["concejales"],
                    mayoria_absoluta=c0["concejales"] >= mayoria,
                    margen_mayoria=c0["concejales"] - mayoria,
                    margen_segundo=c0["concejales"] - (seg or 0),
                    gobierna_mas_votada=(
                        c0["siglas"] == mas["siglas"] and c0["candidatura"] == mas["candidatura"]
                    ),
                )
        filas.append({**r, **extra})
    out = pl.DataFrame(filas, infer_schema_length=None)
    return out.select(
        "cod_ine",
        "municipio",
        "provincia",
        "comarca",
        "legislatura",
        "codigo_icv",
        "partido_gobernante",
        "familia_gobernante",
        "partido_anterior",
        "cambio_partido",
        "candidatura_gobernante",
        "concejales_gobernante",
        "concejales_total",
        "mayoria_absoluta",
        "margen_mayoria",
        "margen_segundo",
        "lista_mas_votada",
        "familia_mas_votada",
        "gobierna_mas_votada",
        "metodo_concejales",
    )


# ---------------------------------------------------------------------------
# Validación y CLI
# ---------------------------------------------------------------------------

# Concejales oficiales conocidos (actas de proclamación / prensa) para validar D'Hondt
CASOS_CONOCIDOS = {
    (2023, "46250"): {"PP": 13, "Compromís": 9, "PSOE/PSPV": 7, "Vox": 4},
    (2019, "46250"): {"Compromís": 10, "PP": 8, "PSOE/PSPV": 7, "Cs": 6, "Vox": 2},
    (2019, "03014"): {"PP": 9, "PSOE/PSPV": 9, "Cs": 5, "Compromís": 2, "EUPV/Podem": 2, "Vox": 2},
}


def validar(locales: pl.DataFrame) -> list[str]:
    errores = []
    for (anio, cod), esperado in CASOS_CONOCIDOS.items():
        g = locales.filter((pl.col("anio") == anio) & (pl.col("cod_ine") == cod))
        obtenido = {
            f: int(n)
            for f, n in g.group_by("familia").agg(pl.col("concejales").sum()).iter_rows()
            if n
        }
        if obtenido != esperado:
            errores.append(f"{anio} {cod}: esperado {esperado}, obtenido {obtenido}")
    return errores


def main(argv: list[str] | None = None) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    gob = leer_partido_gobernante(descargar_partido_gobernante())
    locales = construir_locales()
    locales.write_csv(RAW / "locales.csv")
    errores = validar(locales)
    derivado = derivar_gobierno(gob, locales)
    derivado.write_csv(RAW / "partido_gobernante.csv")
    print(f"locales.csv: {locales.height} filas")
    print(f"partido_gobernante.csv: {derivado.height} filas")
    for leg in LEGISLATURAS_CON_RESULTADOS:
        d = derivado.filter(pl.col("legislatura") == leg)
        print(
            leg,
            "municipios:",
            d.height,
            "con partido:",
            d["codigo_icv"].is_not_null().sum(),
            "con concejales:",
            d["concejales_gobernante"].is_not_null().sum(),
        )
    for e in errores:
        print("VALIDACIÓN FALLIDA:", e, file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
