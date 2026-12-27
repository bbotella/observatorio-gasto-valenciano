"""Presupuestos y liquidaciones de las entidades locales (Ministerio de Hacienda, CONPREL).

Fuente: https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL
Cada ejercicio se publica como un ZIP con una base de datos Access (.accdb) nacional
"al máximo nivel de desglose". Este módulo:

1. descarga el ZIP (``descargar_conprel``) y extrae el .accdb;
2. lee las tablas del .accdb (``leer_tabla_accdb``) con ``mdb-export`` si está instalado
   (``brew install mdbtools``, rápido) o, en su defecto, con la librería pura Python
   ``access-parser`` (``uv add access-parser``; ~1-2 min y ~2 GB de RAM por fichero);
3. filtra las entidades de la Comunitat Valenciana (provincias 03, 12, 46) y guarda
   un extracto en parquet (``extraer_cv``), que es lo que se reutiliza después;
4. normaliza a formato largo (``normalizar``).

También incluye ``entidades_cv`` (maestro de municipios: código INE, población del
padrón y código DIR3).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl
from lxml import html

from ingest.http import RAW_DIR, download, get, get_json
from pipeline.periodos import ejercicios_cerrados

CONPREL_BASE = "https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL"
PROVINCIAS_CV = ("03", "12", "46")
RAW = RAW_DIR / "hacienda_eell"

TIPOS = ("Presupuestos", "Liquidaciones")
TABLAS_DATOS = ("tb_economica", "tb_economica_cons", "tb_funcional", "tb_funcional_cons")
TABLAS_AUX = ("tb_inventario", "tb_cuentasEconomica", "tb_cuentasProgramas")

COLUMNAS = [
    "entidad_codigo",
    "entidad_nombre",
    "provincia",
    "anio",
    "fase",
    "tipo",
    "clasificacion",
    "codigo",
    "descripcion",
    "importe",
    # extras útiles para cruces y para evitar dobles conteos
    "nivel",
    "capitulo",
    "codigo_ine",
    "ente_codigo",
    "ente_nombre",
    "poblacion",
    "fuente",
]

# Columnas de importe de las liquidaciones (metodología Access SGFAL) -> fase normalizada
FASES_LIQ = {
    "imported": "definitivo",  # previsiones / créditos definitivos
    "importer": "reconocido",  # derechos / obligaciones reconocidas netas
    "importel": "pagado",  # recaudación / pagos líquidos del ejercicio corriente
    "importec": "pagado_cerrados",  # recaudación / pagos líquidos de ejercicios cerrados
}

# Tipos de entidad (posiciones 6-7 del código BDGEL) de la administración general
TIPOS_ENTIDAD = {
    "AA": "ayuntamiento",
    "DD": "diputacion",
    "MM": "mancomunidad",
    "GG": "agrupacion",
    "RR": "comarca",
    "TT": "area_metropolitana",
    "AE": "entidad_menor",
    "ZZ": "ciudad_autonoma",
}


# ---------------------------------------------------------------------------
# Descarga
# ---------------------------------------------------------------------------


def url_access(anio: int, tipo: str = "Liquidaciones") -> str:
    """URL del ZIP Access nacional. ``tipo``: 'Presupuestos' o 'Liquidaciones'."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo debe ser uno de {TIPOS}")
    return (
        f"{CONPREL_BASE}/Consulta/DescargaFichero?CCAA=&TipoDato={tipo}"
        f"&Ejercicio={anio}&TipoPublicacion=Access"
    )


def url_resumen_ccaa(anio: int, tipo: str = "Liquidaciones", ccaa: int = 17) -> str:
    """XLS agregado por CCAA (17 = Comunitat Valenciana). Útil solo para validar totales."""
    return (
        f"{CONPREL_BASE}/Consulta/DescargaFichero?CCAA={ccaa}&TipoDato={tipo}"
        f"&Ejercicio={anio}&TipoPublicacion=Definitiva"
    )


def ejercicios_disponibles(tipo: str = "Liquidaciones") -> list[int]:
    """Ejercicios publicados (consulta el combo de la propia web)."""
    import httpx

    from ingest.http import client

    r = client().post(
        f"{CONPREL_BASE}/Consulta/RecargarComboEjercicioPorPublicacion", data={"tipoDato": tipo}
    )
    try:
        r.raise_for_status()
        return sorted(int(x["Value"]) for x in r.json())
    except (httpx.HTTPError, ValueError, KeyError):
        return []


def descargar_conprel(anio: int, tipo: str = "Liquidaciones", destino: Path = RAW) -> Path:
    """Descarga el ZIP (50-60 MB) y devuelve la ruta del .accdb extraído."""
    zpath = download(url_access(anio, tipo), destino / f"{tipo}{anio}.zip")
    outdir = destino / f"{tipo.lower()[:3]}{anio}"
    with zipfile.ZipFile(zpath) as z:
        nombres = [n for n in z.namelist() if n.lower().endswith((".accdb", ".mdb"))]
        if not nombres:
            raise RuntimeError(f"{zpath} no contiene ningún .accdb/.mdb")
        nombre = Path(nombres[0]).name
        target = outdir / nombre
        if not target.exists():
            outdir.mkdir(parents=True, exist_ok=True)
            with z.open(nombres[0]) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
    return target


# ---------------------------------------------------------------------------
# Lectura del Access
# ---------------------------------------------------------------------------


def _limpiar(df: pl.DataFrame) -> pl.DataFrame:
    """Todo a texto sin espacios de relleno; los ids numéricos vienen como '123.'."""
    df = df.with_columns(pl.all().cast(pl.Utf8).str.strip_chars())
    ids = [c for c in ("id", "idente", "nsec", "poblacion") if c in df.columns]
    return df.with_columns([pl.col(c).str.strip_suffix(".").str.strip_suffix(".0") for c in ids])


def leer_tabla_accdb(path: Path, tabla: str, *, motor: str | None = None) -> pl.DataFrame:
    """Lee una tabla de un .accdb como DataFrame de texto.

    ``motor``: 'mdbtools' | 'access_parser' | None (auto: mdbtools si está en el PATH).
    """
    motor = motor or ("mdbtools" if shutil.which("mdb-export") else "access_parser")
    if motor == "mdbtools":
        out = subprocess.run(
            ["mdb-export", str(path), tabla], check=True, capture_output=True
        ).stdout
        df = pl.read_csv(io.BytesIO(out), infer_schema=False)
        return _limpiar(df.rename({c: c.lower() for c in df.columns}))
    try:
        from access_parser import AccessParser
    except ImportError as e:  # pragma: no cover - depende del entorno
        raise ImportError(
            "Para leer .accdb hace falta `brew install mdbtools` o `uv add access-parser`"
        ) from e
    data = AccessParser(str(path)).parse_table(tabla)
    df = pl.DataFrame(
        {k.lower(): [None if v is None else str(v) for v in vals] for k, vals in data.items()}
    )
    return _limpiar(df)


def ids_provincias(inventario: pl.DataFrame, provincias=PROVINCIAS_CV) -> list[str]:
    """Ids de entidad principal cuyo código BDGEL empieza por una de ``provincias``."""
    inv = inventario.filter(pl.col("codbdgel").str.slice(0, 2).is_in(list(provincias)))
    return inv["id"].unique().to_list()


def filtrar_provincias(
    tablas: dict[str, pl.DataFrame], provincias=PROVINCIAS_CV
) -> dict[str, pl.DataFrame]:
    """Filtra en memoria todas las tablas con columna ``id`` a las provincias dadas."""
    ids = ids_provincias(tablas["tb_inventario"], provincias)
    return {
        k: (v.filter(pl.col("id").is_in(ids)) if "id" in v.columns else v)
        for k, v in tablas.items()
    }


def extraer_cv(
    anio: int,
    tipo: str = "Liquidaciones",
    *,
    provincias=PROVINCIAS_CV,
    accdb: Path | None = None,
    motor: str | None = None,
    destino: Path | None = None,
) -> Path:
    """Extrae del Access nacional las tablas filtradas a la CV y las guarda en parquet.

    Devuelve el directorio ``data/raw/hacienda_eell/{tipo}{anio}_cv/``. Idempotente.
    """
    outdir = (destino or RAW) / f"{tipo}{anio}_cv"
    marker = outdir / "_ok"
    if marker.exists():
        return outdir
    accdb = accdb or descargar_conprel(anio, tipo)
    outdir.mkdir(parents=True, exist_ok=True)

    inv = leer_tabla_accdb(accdb, "tb_inventario", motor=motor)
    ids = ids_provincias(inv, provincias)
    inv.filter(pl.col("id").is_in(ids)).write_parquet(outdir / "tb_inventario.parquet")
    for t in ("tb_cuentasEconomica", "tb_cuentasProgramas"):
        leer_tabla_accdb(accdb, t, motor=motor).write_parquet(outdir / f"{t}.parquet")
    for t in TABLAS_DATOS:  # se leen de una en una para limitar memoria
        df = leer_tabla_accdb(accdb, t, motor=motor)
        df.filter(pl.col("id").is_in(ids)).write_parquet(outdir / f"{t}.parquet")
        del df
    marker.write_text("ok")
    return outdir


def cargar_tablas(directorio: Path) -> dict[str, pl.DataFrame]:
    """Carga un extracto (parquet o csv, p.ej. fixtures) como dict tabla -> DataFrame."""
    tablas = {}
    for p in sorted(Path(directorio).iterdir()):
        if p.suffix == ".parquet":
            tablas[p.stem] = pl.read_parquet(p)
        elif p.suffix == ".csv":
            tablas[p.stem] = pl.read_csv(p, infer_schema=False)
    return {k: _limpiar(v) for k, v in tablas.items()}


# ---------------------------------------------------------------------------
# Normalización
# ---------------------------------------------------------------------------


def _nivel_economica(col: str) -> pl.Expr:
    c = pl.col(col)
    return (pl.when(c.str.contains(r"\.")).then(4).otherwise(c.str.len_chars().clip(1, 3))).cast(
        pl.Int8
    )


def _importe(col: str) -> pl.Expr:
    return pl.col(col).str.replace(",", ".", literal=True).cast(pl.Float64, strict=False)


def normalizar(
    tablas: dict[str, pl.DataFrame],
    anio: int,
    tipo: str = "Liquidaciones",
    *,
    consolidado: bool = True,
    incluir_ceros: bool = False,
) -> pl.DataFrame:
    """Convierte las tablas CONPREL a formato largo normalizado (ver ``COLUMNAS``).

    - ``consolidado=True`` usa ``tb_*_cons`` (entidad + organismos autónomos, sin
      transferencias internas): una fila por entidad principal. Con ``False`` usa los
      datos por ente (``ente_codigo`` identifica OO.AA., EPE…).
    - Los códigos son jerárquicos (capítulo/artículo/concepto/subconcepto y
      área/política/grupo/programa/subprograma) y todos los niveles vienen informados:
      filtrar por ``nivel`` antes de sumar para no duplicar.
    - Presupuestos: fase 'inicial'. Liquidaciones: 'definitivo', 'reconocido', 'pagado',
      'pagado_cerrados' (económica) y 'reconocido' (programas).
    """
    sufijo = "_cons" if consolidado else ""
    fuente = f"conprel_{tipo.lower()}"

    inv = tablas["tb_inventario"]
    if "nsec" in inv.columns:  # quedarse con la versión más reciente de cada ente
        inv = inv.sort(pl.col("nsec").cast(pl.Int32, strict=False)).unique("idente", keep="last")
    ppal = inv.filter(pl.col("id") == pl.col("idente")).select(
        pl.col("id"),
        pl.col("codbdgel").alias("entidad_codigo"),
        pl.col("nombreppal").alias("entidad_nombre"),
        pl.col("poblacion").cast(pl.Int64, strict=False).alias("poblacion"),
    )
    entes = inv.select(
        pl.col("idente"),
        pl.col("codente").alias("ente_codigo"),
        pl.col("nombreente").alias("ente_nombre"),
    )

    ctas_eco = tablas["tb_cuentasEconomica"].select(
        pl.col("tipreig"), pl.col("cdcta"), pl.col("nombre").alias("descripcion")
    )
    ctas_prg = tablas["tb_cuentasProgramas"].select(
        pl.col("cdfgr"), pl.col("nombre").alias("descripcion")
    )

    # --- clasificación económica (ingresos y gastos)
    eco = tablas[f"tb_economica{sufijo}"]
    if tipo == "Presupuestos":
        valores = {"importe": "inicial"}
    else:
        valores = {k: v for k, v in FASES_LIQ.items() if k in eco.columns}
    id_cols = ["id", "tipreig", "cdcta"] + (["idente"] if not consolidado else [])
    eco = (
        eco.unpivot(index=id_cols, on=list(valores), variable_name="col", value_name="v")
        .with_columns(
            pl.col("col").replace_strict(valores).alias("fase"), _importe("v").alias("importe")
        )
        .join(ctas_eco, on=["tipreig", "cdcta"], how="left")
        .with_columns(
            pl.lit("economica").alias("clasificacion"),
            pl.when(pl.col("tipreig") == "I")
            .then(pl.lit("ingreso"))
            .otherwise(pl.lit("gasto"))
            .alias("tipo"),
            pl.col("cdcta").alias("codigo"),
            _nivel_economica("cdcta").alias("nivel"),
            pl.lit(None, pl.Utf8).alias("capitulo"),
        )
        .drop("col", "v", "tipreig", "cdcta")
    )

    # --- clasificación por programas (solo gastos, cruzada con capítulo)
    fun = tablas[f"tb_funcional{sufijo}"]
    fun = (
        fun.with_columns(
            pl.lit("inicial" if tipo == "Presupuestos" else "reconocido").alias("fase"),
            _importe("importe").alias("importe"),
        )
        .join(ctas_prg, on="cdfgr", how="left")
        .with_columns(
            pl.lit("programa").alias("clasificacion"),
            pl.lit("gasto").alias("tipo"),
            pl.col("cdfgr").alias("codigo"),
            pl.col("cdfgr").str.len_chars().cast(pl.Int8).alias("nivel"),
            pl.col("cdcta").alias("capitulo"),
        )
        .drop("cdfgr", "cdcta")
    )

    largo = pl.concat([eco, fun], how="diagonal_relaxed").join(ppal, on="id", how="inner")
    if consolidado:
        largo = largo.with_columns(
            pl.col("entidad_codigo").alias("ente_codigo"),
            pl.col("entidad_nombre").alias("ente_nombre"),
        )
    else:
        largo = largo.join(entes, on="idente", how="left")
    if not incluir_ceros:
        largo = largo.filter(pl.col("importe").fill_null(0) != 0)

    largo = largo.with_columns(
        pl.col("entidad_codigo").str.slice(0, 2).alias("provincia"),
        pl.lit(int(anio), pl.Int32).alias("anio"),
        pl.when(pl.col("entidad_codigo").str.slice(5, 2) == "AA")
        .then(pl.col("entidad_codigo").str.slice(0, 5))
        .alias("codigo_ine"),
        pl.lit(fuente).alias("fuente"),
    )
    return largo.select(COLUMNAS).sort(
        ["entidad_codigo", "clasificacion", "tipo", "codigo", "fase"]
    )


def cargar_presupuestos_eell(
    anio: int, tipo: str = "Liquidaciones", *, consolidado: bool = True, motor: str | None = None
) -> pl.DataFrame:
    """Atajo: descarga + extracto CV + normalización."""
    return normalizar(
        cargar_tablas(extraer_cv(anio, tipo, motor=motor)), anio, tipo, consolidado=consolidado
    )


def tipo_entidad(entidad_codigo: str) -> str | None:
    """'46250AA000' -> 'ayuntamiento'."""
    return TIPOS_ENTIDAD.get(entidad_codigo[5:7])


# ---------------------------------------------------------------------------
# Maestro de entidades (INE + padrón + DIR3)
# ---------------------------------------------------------------------------

INE_TABLAS_PADRON = {"03": 2856, "12": 2865, "46": 2903}  # Cifras oficiales por municipio
INE_TEMPUS = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{tabla}"
DIR3_EELL = (
    "https://administracionelectronica.gob.es/ctt/resources/Soluciones/238/Descargas/"
    "Listado%20Unidades%20EELL.xlsx?idIniciativa=238&idElemento=2744"
)


def padron_ine(ultimos: int | None = None) -> pl.DataFrame:
    """Población oficial (padrón, total) por municipio CV y año, vía API Tempus del INE.

    Columnas: codigo_ine (5 dígitos, sin dígito de control), nombre, provincia, anio, poblacion.
    (Se usa la API Tempus en vez del diccionario XLSX de www.ine.es porque ese servidor no
    envía la cadena de certificados intermedia FNMT y httpx falla al verificar TLS.)
    """
    if ultimos is None:
        # Conservar la línea base al incorporar cada padrón. El parámetro nult forma
        # parte de la clave de caché, por lo que también se renueva la consulta anual.
        ultimos = len(ejercicios_cerrados()) + 1
    filas = []
    for tabla in INE_TABLAS_PADRON.values():
        series = get_json(INE_TEMPUS.format(tabla=tabla), {"nult": ultimos, "tip": "AM"})
        for s in series:
            meta = {m["T3_Variable"]: m for m in s.get("MetaData", [])}
            mun = meta.get("Municipios")
            if not mun or meta.get("Sexo", {}).get("Codigo") != "0":
                continue
            for d in s["Data"]:
                filas.append(
                    {
                        "codigo_ine": mun["Codigo"],
                        "nombre": mun["Nombre"],
                        "provincia": mun["Codigo"][:2],
                        "anio": int(d["Anyo"]),
                        "poblacion": None if d["Valor"] is None else int(d["Valor"]),
                    }
                )
    return pl.DataFrame(
        filas,
        schema={
            "codigo_ine": pl.Utf8,
            "nombre": pl.Utf8,
            "provincia": pl.Utf8,
            "anio": pl.Int32,
            "poblacion": pl.Int64,
        },
    )


def dir3_eell(path: Path | None = None) -> pl.DataFrame:
    """Unidades raíz (nivel 1) de EELL de la CV en DIR3, con NIF."""
    import pandas as pd

    path = path or download(DIR3_EELL, RAW_DIR / "entidades" / "Listado_Unidades_EELL.xlsx")
    df = pd.read_excel(path, sheet_name=0, header=1, dtype=str).iloc[:, 1:]
    df = df.loc[:, ~df.columns.duplicated()]
    df = pl.from_pandas(df)
    return df.filter(
        pl.col("C_ID_AMB_PROVINCIA").is_in(list(PROVINCIAS_CV))
        & (pl.col("N_NIVEL_JERARQUICO") == "1")
    ).select(
        pl.col("C_ID_UD_ORGANICA").alias("dir3"),
        pl.col("C_DNM_UD_ORGANICA").alias("nombre_dir3"),
        pl.col("C_ID_TIPO_ENT_PUBLICA").alias("tipo_dir3"),
        pl.col("C_ID_AMB_PROVINCIA").alias("provincia"),
        pl.col("NIF_CIF").alias("nif"),
        pl.col("C_ID_ESTADO").alias("estado_dir3"),
    )


def entidades_cv(anio_padron: int | None = None) -> pl.DataFrame:
    """Maestro de los municipios de la CV: codigo_ine, nombre, provincia, poblacion, dir3, nif.

    El DIR3 de un ayuntamiento es 'L01' + código INE de 6 dígitos (con dígito de control).
    """
    pad = padron_ine()
    if anio_padron is None:
        # Las tres tablas provinciales pueden actualizarse en días diferentes.
        por_anio = pad.group_by("anio").agg(pl.col("provincia").n_unique().alias("provincias"))
        anio_padron = por_anio.filter(pl.col("provincias") == len(PROVINCIAS_CV))["anio"].max()
        if anio_padron is None:
            raise ValueError("El INE no ofrece un ejercicio común a las tres provincias")
    mun = pad.filter(pl.col("anio") == anio_padron).drop("anio")
    dir3 = (
        dir3_eell()
        .filter(pl.col("dir3").str.starts_with("L01"))
        .with_columns(
            pl.col("dir3").str.slice(3, 5).alias("codigo_ine"),
            pl.col("dir3").str.slice(8, 1).alias("dc"),
        )
        .drop("provincia")
    )
    return (
        mun.join(dir3, on="codigo_ine", how="left")
        .with_columns(pl.lit(anio_padron).alias("anio_padron"))
        .sort("codigo_ine")
    )


def avances(pagina: bytes) -> dict[tuple[str, int], str]:
    """Los avances de Access se anuncian fuera del selector de años definitivos."""
    doc = html.fromstring(pagina, parser=html.HTMLParser(encoding="UTF-8"))
    accesos = {}
    for a in doc.xpath("//a[@onclick]"):
        accion = a.get("onclick", "")
        if "DescargarFicheroAccess" not in accion:
            continue
        enlace = re.search(
            r"""DescargarFicheroAccess\(\s*['"](20\d\d)['"]\s*,\s*['"](Presupuestos|Liquidaciones)['"]\s*\)""",
            accion,
        )
        fecha = re.search(r"\b\d{1,2}/\d{1,2}/20\d\d\b", a.text_content())
        # Hay otro botón de acceso general para las ediciones definitivas.
        if not enlace and not re.search(r"20\d\d", accion):
            continue
        if not enlace or not fecha:
            raise ValueError("Ha cambiado el formato de los avances CONPREL")
        clave = enlace[2], int(enlace[1])
        corte = dt.datetime.strptime(fecha[0], "%d/%m/%Y").date().isoformat()
        if accesos.setdefault(clave, corte) != corte:
            raise ValueError("Dos avances de un mismo ejercicio en CONPREL")
    if not accesos and "datos avance" in doc.text_content().lower():
        raise ValueError("No se pudieron identificar los anuncios de avance CONPREL")
    return accesos


def publicaciones():
    """Una sola edición por fase y año. None identifica la definitiva."""
    publicadas = avances(get(CONPREL_BASE + "/", cache=False))
    for tipo in TIPOS:
        cerrados = ejercicios_disponibles(tipo)
        if not cerrados:
            raise ValueError("Hacienda no ha devuelto los ejercicios definitivos")
        for anio in cerrados:
            publicadas[tipo, anio] = None
    return publicadas


def edicion(directorio: Path):
    archivo = directorio / "edicion.json"
    return json.loads(archivo.read_text()) if archivo.exists() else {}


def necesita_renovacion(directorio: Path, avance: str | None):
    if not (directorio / "_ok").exists():
        return True
    anterior = edicion(directorio).get("avance")
    if avance and anterior and avance < anterior:
        raise ValueError("El corte publicado por Hacienda ha retrocedido")
    # Los extractos anteriores a edicion.json vienen del selector definitivo.
    if avance and not anterior:
        return False
    return avance != anterior


def actualizar_edicion(anio: int, tipo: str, avance: str | None):
    """Actualizar tras verificar el Access. Durante la transición no se suman ediciones."""
    RAW.mkdir(exist_ok=True, parents=True)
    actual = RAW / f"{tipo}{anio}_cv"
    if not necesita_renovacion(actual, avance):
        return False
    with TemporaryDirectory(dir=RAW) as tmp:
        base = Path(tmp)
        accdb = descargar_conprel(anio, tipo, base)
        nuevo = extraer_cv(anio, tipo, accdb=accdb, destino=base)
        datos = normalizar(cargar_tablas(nuevo), anio, tipo)
        volumen = contar_ayuntamientos(datos, tipo)
        previo = edicion(actual).get("municipios", 0)
        if not volumen or volumen < previo * 0.9:
            raise ValueError("Descenso de municipios en CONPREL")
        with (base / f"{tipo}{anio}.zip").open("rb") as f:
            huella = hashlib.file_digest(f, "sha256").hexdigest()
        ficha = {
            "avance": avance,
            "municipios": volumen,
            "sha256": huella,
            "fecha": dt.date.today().isoformat(),
            "url": url_access(anio, tipo),
        }
        (nuevo / "edicion.json").write_text(json.dumps(ficha, sort_keys=True))
        anterior = base / "anterior"
        if actual.exists():
            actual.rename(anterior)
        try:
            nuevo.rename(actual)
        except OSError:
            if anterior.exists():
                anterior.rename(actual)
            raise
    return True


def contar_ayuntamientos(datos, tipo):
    return (
        datos.filter(
            (pl.col("tipo") == "gasto")
            & (pl.col("nivel") == 1)
            & (pl.col("clasificacion") == "economica")
            & pl.col("entidad_codigo").str.ends_with("AA000")
            & (pl.col("fase") == ("inicial" if tipo == "Presupuestos" else "reconocido"))
        )["codigo_ine"]
        .drop_nulls()
        .n_unique()
    )
