"""GVA Oberta (portal de transparencia de la Generalitat) vía dadesobertes.gva.es (CKAN).

GVA Oberta (gvaoberta.gva.es) publica muchas secciones solo en HTML/PDF, pero las que
tienen datos estructurados se vuelcan como datasets CKAN en dadesobertes.gva.es (prefijos
``gob-``, ``eco-gvo-``, ``sec-regia-``). Este módulo descarga y normaliza esos datasets:

* ``gob-convenios-{AAAA}`` (desde 2013): Registro de Convenios de la Generalitat
  (Decreto 176/2014). Una fila por convenio y parte. Se consultan los años publicados.
* ``eco-gvo-contratos-{AAAA}`` (2013-): Registro Oficial de Contratos de la Generalitat
  (REGCON), una fila por contrato x lote x adjudicatario, con NIF del adjudicatario.
  ``eco-contratos-dana``: subconjunto DANA (desde 29/10/2024).
* ``sec-regia-actividades``: actividades de influencia del Registro de Grupos de Interés
  (REGIA): reuniones de grupos de interés (con NIF) con altos cargos (solo el cargo).

Encargos a medios propios, fichas de altos cargos, retribuciones, declaraciones de bienes y
agendas solo están en HTML/PDF en gvaoberta.gva.es, cuyo robots.txt bloquea agentes de IA:
no se automatizan aquí (ver docs/fuentes/gva_oberta.md).

robots.txt de dadesobertes.gva.es pide ``Crawl-Delay: 10``: se pausa ``PAUSA`` segundos
entre descargas de ficheros no cacheados.

Uso:
    uv run python -m ingest.gva_oberta inventario
    uv run python -m ingest.gva_oberta convenios
    uv run python -m ingest.gva_oberta contratos
    uv run python -m ingest.gva_oberta regia
"""

from __future__ import annotations

import datetime as dt
import io
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urljoin

import httpx
import polars as pl

from ingest import gva_ckan
from ingest.http import RAW_DIR, download
from ingest.publicos import GVA, Descargas, recursos_gva
from pipeline.periodos import PRIMER_ANIO

RAW = RAW_DIR / "gva_oberta"
PAUSA = 10.0  # Crawl-Delay de dadesobertes.gva.es

ANIO_MIN_CONVENIOS = 2013
INDICE_CONVENIOS = (
    GVA.rstrip("/") + "?q=convenios+suscritos+por+la+generalitat+y+su+sector"
    "+p%C3%BAblico+instrumental&tags=Convenios&sort=title_string+desc"
)
ANIO_MIN_CONTRATOS = 2013
DATASET_CONTRATOS_DANA = "eco-contratos-dana"
DATASET_REGIA = "sec-regia-actividades"

NULOS = {"", "SIN DATOS", "SENSE SENYES", "-1", "NO CONSTA"}

_ENTIDAD_NUM = re.compile(r"&#(x[0-9a-fA-F]+|\d+);")


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #


def dataset_convenios(anio: int) -> str:
    if anio < ANIO_MIN_CONVENIOS:
        raise ValueError(f"Convenios en CKAN desde {ANIO_MIN_CONVENIOS}")
    return f"gob-convenios-{anio}"


def dataset_contratos(anio: int) -> str:
    if anio < ANIO_MIN_CONTRATOS:
        raise ValueError(f"REGCON en CKAN desde {ANIO_MIN_CONTRATOS}")
    return f"eco-gvo-contratos-{anio}"


def _desescapar(texto: str) -> str:
    """Sustituye entidades HTML numéricas (``&#769;``, que rompen el CSV por su ';') y
    recompone a NFC (``O&#769;`` -> ``Ó``)."""

    def rep(m: re.Match) -> str:
        v = m.group(1)
        return chr(int(v[1:], 16) if v[0] in "xX" else int(v))

    return unicodedata.normalize("NFC", _ENTIDAD_NUM.sub(rep, texto))


def leer_csv_gva(fuente: Path | str | bytes) -> pl.DataFrame:
    """Lee un CSV ';' de dadesobertes como texto, tolerando sus defectos conocidos.

    - Entidades HTML numéricas con ';' dentro de un campo (convenios).
    - Comillas sueltas en campos no entrecomillados (convenios): se reintenta sin
      ``quote_char``.
    """
    if isinstance(fuente, bytes):
        texto = fuente.decode("utf-8-sig", errors="replace")
    else:
        texto = Path(fuente).read_text(encoding="utf-8-sig", errors="replace")
    texto = _desescapar(texto)
    try:
        df = pl.read_csv(io.StringIO(texto), separator=";", infer_schema=False)
    except pl.exceptions.ComputeError:
        df = pl.read_csv(io.StringIO(texto), separator=";", infer_schema=False, quote_char=None)
    return df.rename({c: c.strip() for c in df.columns})


def _txt(col: str) -> pl.Expr:
    """Texto limpio: recorta espacios y convierte marcadores de vacío en null."""
    e = pl.col(col).str.strip_chars().str.replace_all(r"\s+", " ")
    return pl.when(e.is_in(list(NULOS)) | e.is_null()).then(None).otherwise(e).alias(col)


def _num(col: str) -> pl.Expr:
    """Importe con coma decimal ('1.234,5' o '1234,5') -> Float64."""
    e = _txt(col)
    e = pl.when(e.str.contains(",")).then(e.str.replace_all(".", "", literal=True)).otherwise(e)
    return e.str.replace(",", ".", literal=True).cast(pl.Float64, strict=False).alias(col)


def _fecha(col: str) -> pl.Expr:
    """Fechas en 'dd/mm/aaaa' o 'aaaa/mm/dd hh:mm:ss.nnnnnnnnn' o 'aaaa-mm-dd ...'."""
    e = _txt(col).str.slice(0, 10)
    return pl.coalesce(
        e.str.strptime(pl.Date, "%d/%m/%Y", strict=False),
        e.str.strptime(pl.Date, "%Y/%m/%d", strict=False),
        e.str.strptime(pl.Date, "%Y-%m-%d", strict=False),
    ).alias(col)


def normalizar_nif(col: str) -> pl.Expr:
    """NIF en mayúsculas sin separadores; null si no parece un NIF/CIF/NIE."""
    e = _txt(col).str.to_uppercase().str.replace_all(r"[\s.\-/]", "")
    return (
        pl.when(e.str.contains(r"^[A-Z0-9*]{8,10}$") & e.str.contains(r"\d{5}")).then(e).alias(col)
    )


# --------------------------------------------------------------------------- #
# Descarga
# --------------------------------------------------------------------------- #


def recursos_csv(dataset: str, *, cache: bool = True) -> list[dict]:
    p = gva_ckan.package_show(dataset, cache=cache)
    return [
        {"id": r["id"], "nombre": r.get("name"), "url": r["url"]}
        for r in p["resources"]
        if (r.get("format") or "").upper() == "CSV"
    ]


def descargar_dataset(dataset: str, *, overwrite: bool = False) -> list[Path]:
    """Descarga los CSV de un dataset a data/raw/gva_oberta/<dataset>/ con pausa cortés."""
    rutas = []
    for r in recursos_csv(dataset, cache=not overwrite):
        dest = RAW / dataset / r["url"].rsplit("/", 1)[-1]
        if overwrite or not dest.exists():
            download(r["url"], dest, overwrite=overwrite)
            time.sleep(PAUSA)
        rutas.append(dest)
    return rutas


# --------------------------------------------------------------------------- #
# Convenios (gob-convenios-AAAA)
# --------------------------------------------------------------------------- #

COLS_CONVENIOS = [
    "convenio_id",
    "anio",
    "cod_convenio",
    "numero_registro",
    "tipo_convenio",
    "organo_codigo",
    "organo_nombre",
    "organo_tipo",
    "objeto",
    "materias",
    "fecha_firma",
    "fecha_fin_vigencia",
    "plazo_vigencia",
    "fecha_cierre",
    "importe",
    "obligaciones_economicas",
    "entidad_externa",
    "partes_externas",
    "n_partes",
    "cod_convenio_marco",
    "cod_adenda",
    "fecha_publicacion",
    "url_publicacion",
    "fichero",
    "activo",
    "fuente",
]

COLS_PARTES = [
    "convenio_id",
    "anio",
    "cod_convenio",
    "cod_parte",
    "externa",
    "parte_nombre",
    "parte_tipo",
    "organo_codigo",
    "importe_parte",
    "obligaciones_economicas_parte",
    "fecha_firma_parte",
    "lugar_firma",
]


def normalizar_partes(df: pl.DataFrame) -> pl.DataFrame:
    """Una fila por convenio x parte firmante (órgano GVA o entidad externa)."""
    ext = _txt("DESC_ENTIDAD_EXTERNA_C_PARTE")
    org = _txt("DESC_ORGANO_C_PARTE")
    return (
        df.select(
            _txt("EJERCICIO_CONV").cast(pl.Int32).alias("anio"),
            _txt("COD_CONVENIO").alias("cod_convenio"),
            _txt("COD_PARTE").alias("cod_parte"),
            ext.is_not_null().alias("externa"),
            pl.coalesce(ext, org).alias("parte_nombre"),
            pl.coalesce(
                _txt("DESC_TIPO_ENTIDAD_EXTERNA_C_PARTE"), _txt("DESC_TIPO_ENTIDAD_C_PARTE")
            ).alias("parte_tipo"),
            _txt("COD_ORGANO_PARTE").alias("organo_codigo"),
            _num("IMPORTE_PARTE").alias("importe_parte"),
            _txt("DESC_OBLIGACIONES_ECONOMICAS_C_PARTE").alias("obligaciones_economicas_parte"),
            _fecha("FECHA_FIRMA_PARTE").alias("fecha_firma_parte"),
            _txt("DESC_LUGAR_FIRMA_PARTE").alias("lugar_firma"),
        )
        .with_columns(
            pl.format("{}-{}", "anio", "cod_convenio").alias("convenio_id"),
        )
        .filter(pl.col("parte_nombre").is_not_null() | pl.col("cod_parte").is_not_null())
        .unique(subset=["convenio_id", "cod_parte", "parte_nombre"], keep="first")
        .select(COLS_PARTES)
        .sort(["anio", "cod_convenio", "cod_parte"], nulls_last=True)
    )


def normalizar_convenios(df: pl.DataFrame) -> pl.DataFrame:
    """Una fila por convenio con la lista de partes externas agregada.

    ``convenio_id`` = ``{anio}-{COD_CONVENIO}``. No hay NIF de las partes: el cruce con
    otras fuentes ha de hacerse por nombre (``entidad_externa`` / ``partes_externas``).
    """
    partes = normalizar_partes(df)
    externas = partes.group_by("convenio_id").agg(
        pl.col("parte_nombre")
        .filter(pl.col("externa"))
        .unique(maintain_order=True)
        .alias("partes_externas"),
        pl.len().alias("n_partes"),
    )
    base = df.select(
        _txt("EJERCICIO_CONV").cast(pl.Int32).alias("anio"),
        _txt("COD_CONVENIO").alias("cod_convenio"),
        _txt("NUMERO_REGISTRO_CONV").alias("numero_registro"),
        _txt("DESC_TIPODOCV_C_CONV").alias("tipo_convenio"),
        _txt("COD_ORGANO_CONV").alias("organo_codigo"),
        _txt("DESC_ORGANO_C_CONV").alias("organo_nombre"),
        _txt("DESC_TIPO_ENTIDAD_C_CONV").alias("organo_tipo"),
        _txt("DESC_CONVENIO_C").alias("objeto"),
        _txt("DESC_MATERIAS_C_CONV").alias("materias"),
        _fecha("FECHA_FIRMA_CONV").alias("fecha_firma"),
        _fecha("FECHA_FIN_VIGENCIA_MAX_CONV").alias("fecha_fin_vigencia"),
        _txt("DESC_VIGENCIA_PLAZO_C_CONV").alias("plazo_vigencia"),
        _fecha("FECHA_CIERRE_CONV").alias("fecha_cierre"),
        _num("IMPORTE_CONV").alias("importe"),
        _txt("DESC_OBLIGACIONES_ECONOMICAS_C_CONV").alias("obligaciones_economicas"),
        _txt("DESC_ENTIDAD_EXTERNA_C_CONV").alias("entidad_externa"),
        _txt("COD_ENMARCADO_CONV").alias("cod_convenio_marco"),
        _txt("COD_ADENDA_CONV").alias("cod_adenda"),
        _fecha("FECHA_PUB_OFICIAL_CONV").alias("fecha_publicacion"),
        _txt("DESC_URL_PUBLICACION_OFICIAL_CONV").alias("url_publicacion"),
        _txt("DESC_FICHERO_C_CONV").alias("fichero"),
        (_txt("INDICADOR_ACTIVO_CONV") == "S").alias("activo"),
    ).with_columns(pl.format("{}-{}", "anio", "cod_convenio").alias("convenio_id"))
    return (
        base.unique(subset=["convenio_id"], keep="first", maintain_order=True)
        .join(externas, on="convenio_id", how="left")
        .with_columns(pl.lit("gob-convenios").alias("fuente"))
        .select(COLS_CONVENIOS)
        .sort(["anio", "cod_convenio"])
    )


def ejercicios_convenios(d: Descargas) -> list[int]:
    """Leer los años efectivamente enlazados. El catálogo no siempre es continuo."""
    publicados = set()
    pagina = 1
    while True:
        url = INDICE_CONVENIOS + (f"&page={pagina}" if pagina > 1 else "")
        indice = d.pagina(url)
        nuevos = {
            int(m[1])
            for href in indice.xpath("//a/@href")
            if (m := re.fullmatch(re.escape(GVA) + r"gob-convenios-(\d{4})", urljoin(GVA, href)))
            and ANIO_MIN_CONVENIOS <= int(m[1]) <= d.hoy.year
        }
        if not nuevos - publicados:
            raise ValueError("Sin nuevos ejercicios en el catálogo de convenios")
        publicados.update(nuevos)
        enlaces = indice.xpath('//ul[contains(@class,"pagination")]//a/@href')
        if not any(re.search(rf"[?&]page={pagina + 1}(?:&|$)", u) for u in enlaces):
            return sorted(publicados)
        pagina += 1


def archivos_convenios(d: Descargas, anios=None):
    publicados = ejercicios_convenios(d)
    pedidos = sorted(anios) if anios is not None else publicados
    if not pedidos or set(pedidos) - set(publicados):
        raise ValueError(f"Ejercicios disponibles en Dades Obertes: {publicados}")
    archivos = []
    for anio in pedidos:
        nombre = dataset_convenios(anio)
        recursos = recursos_gva(d.pagina(GVA + nombre))
        csv = [u for u in recursos if u.lower().endswith(".csv")]
        if len(csv) != 1:
            raise ValueError(f"Se esperaba un CSV de convenios para {anio}")
        archivos.append(
            d.archivo(nombre + ".csv", csv[0], dias=1 if anio >= d.hoy.year - 1 else 90)
        )
    return archivos


def reparar_convenios(df: pl.DataFrame) -> pl.DataFrame:
    """Cuatro fichas del CSV de 2018 contienen dos separadores dentro del texto bilingüe.

    El original trunca el final de las nueve filas afectadas. No se pueden recuperar
    los últimos campos. Se dejan en blanco, sin atribuirles importes por parte.
    """
    fichas = {"3892": 9, "4608": 18, "4609": 18, "4627": 18}
    if "2018" not in df["EJERCICIO_CONV"]:
        return df
    filas = []
    for r in df.iter_rows():
        if (
            r[0] == "2018"
            and r[1] in fichas
            and len(r) == 67
            and r[43:45] == ("Convenio singular", "Conveni singular")
            and r[42] == "3"
            and r[64:] == (None, None, None)
            and r[48]
            and r[48].isdigit()
            and r[24] in ("0.0", "30000.0")
        ):
            i = fichas[r[1]]
            par = (";".join(r[i : i + 2]), ";".join(r[i + 2 : i + 4]))
            r = r[:i] + par + r[i + 4 : 64] + (None,) * 5
        filas.append(r)
    df = pl.DataFrame(filas, schema=df.schema, orient="row")
    return df.with_columns(
        pl.col(c)
        .str.replace(
            r"^\w{3} (\w{3}) (\d{2}) \d\d:\d\d:\d\d CES?T (\d{4})$",
            r"${2} ${1} ${3}",
        )
        .str.strptime(pl.Date, "%d %b %Y", strict=False)
        .dt.to_string("%Y-%m-%d")
        .fill_null(pl.col(c))
        .alias(c)
        for c in df.columns
        if c.startswith("FECHA_")
    )


def leer_convenios(rutas: list[Path]) -> tuple[pl.DataFrame, pl.DataFrame]:
    crudos = []
    for ruta in rutas:
        df = reparar_convenios(leer_csv_gva(ruta))
        if df["EJERCICIO_CONV"].unique().to_list() != [ruta.stem.rsplit("-", 1)[-1]]:
            raise ValueError("El ejercicio del fichero de convenios no coincide con su contenido")
        crudos.append(df)
    df = pl.concat(crudos, how="diagonal_relaxed")
    conv, partes = normalizar_convenios(df), normalizar_partes(df)
    if (
        partes.height != df.height
        or conv["fecha_firma"].null_count()
        or conv["importe"].null_count()
        or not conv["cod_convenio"].str.contains(r"^\d+$").all()
        or df.group_by("EJERCICIO_CONV", "COD_CONVENIO")
        .agg(pl.struct("IMPORTE_CONV", "FECHA_FIRMA_CONV", "NUMERO_REGISTRO_CONV").n_unique())
        .select((pl.col("IMPORTE_CONV") != 1).any())
        .item()
    ):
        raise ValueError("Identificadores, fechas, importes o partes de convenio incompatibles")
    return conv, partes


def cargar_convenios(anios=None) -> tuple[pl.DataFrame, pl.DataFrame]:
    d = Descargas()
    try:
        return leer_convenios(archivos_convenios(d, anios))
    finally:
        d.sesion.close()


# --------------------------------------------------------------------------- #
# Registro Oficial de Contratos (eco-gvo-contratos-AAAA)
# --------------------------------------------------------------------------- #

FECHAS_CONTRATOS = [
    "FECHA_ADJUDICACION",
    "FECHA_FORMALIZACION",
    "FECHA_PREV_FINALIZACION",
    "FECHA_PREV_SIN_GARANTIA",
    "FECHA_PUBL_LICIT_DOCV",
    "FECHA_PUBL_LICIT_BOE",
    "FECHA_PUBL_LICIT_DOUE",
    "FECHA_PUBL_LICIT_PERFIL",
    "FECHA_PUBL_ADJ_FORM_DOCV",
    "FECHA_PUBL_ADJ_FORM_BOE",
    "FECHA_PUBL_ADJ_FORM_DOUE",
    "FECHA_PUBL_ADJ_FORM_PERFIL",
    "FECHA_DE_INCIDENCIA_IDE",
    "FECHA_DE_INCIDENCIA_MPI",
    "FECHA_DE_CONCLUSION",
    "FECHA_EMERGENCIA",  # solo DANA
    "FECHA_INI_EJECUCION",  # solo DANA
]
IMPORTES_CONTRATOS = [
    "VALOR_ESTIMADO_SIN_IVA",
    "IMPORTE_LICIT_SIN_IVA",
    "IMPORTE_LICIT_IVA",
    "IMPORTE_TOTAL_LICIT",
    "IMP_ADJUD_SIN_IVA",
    "IMP_ADJUD_IVA",
    "IMP_TOTAL_ADJUD",
    "IMP_DEFINITIVO_CONTRATO",
    "IMP_UNITARIOS_SIN_IVA",
    "IMPORTE_LOTE_SIN_IVA",
    "IMPORTE_LOTE_IVA",
    "IMPORTE_TOTAL_LOTE",
    "IMPORTE_DEFINITIVO_LOTE",
    "IMP_TOTAL_FINAL_CONTRATO",
]
ENTEROS_CONTRATOS = [
    "EJERCICIO",
    "NUMERO_DE_LOTES",
    "NUM_EMPRESAS_INVITADAS",
    "NUM_LICITADORES",
    "NUM_ANUALIDADES_PREV",
]
RENOMBRES_CONTRATOS = {
    "CONSELLERIA_ENT_ADJUD": "organo",
    "UNIDAD": "unidad",
    "CIF_NIF_ENMASCARADO": "adjudicatario_nif_original",
    "NOMBRE_O_RAZON_SOCIAL": "adjudicatario_nombre",
    "EJERCICIO": "anio",
}


def normalizar_contratos(df: pl.DataFrame, fuente: str = "eco-gvo-contratos") -> pl.DataFrame:
    """Normaliza REGCON: columnas en snake_case, fechas, importes y claves de cruce.

    Una fila por contrato x lote x adjudicatario. Claves añadidas:
    - ``registro_id`` = ``{anio}-{NUMERO_DE_REGISTRO}`` (identificador REGCON);
    - ``adjudicatario_nif`` normalizado (null si vacío o no parece NIF);
    - ``url_placsp`` solo si ``URL_LICITACION`` es una URL (si no: 'No encontrada'...);
    - ``expediente`` sin espacios extremos, para cruzar con PLACSP junto al órgano.
    """
    cols = []
    for c in df.columns:
        k = c.strip().upper()  # eco-contratos-dana trae las cabeceras en minúsculas
        nombre = RENOMBRES_CONTRATOS.get(k, k.lower())
        if k in FECHAS_CONTRATOS:
            cols.append(_fecha(c).alias(nombre))
        elif k in IMPORTES_CONTRATOS:
            cols.append(_num(c).alias(nombre))
        elif k in ENTEROS_CONTRATOS:
            cols.append(_num(c).cast(pl.Int64, strict=False).alias(nombre))
        else:
            cols.append(_txt(c).alias(nombre))
    out = df.select(cols)
    url = pl.col("url_licitacion") if "url_licitacion" in out.columns else pl.lit(None, pl.Utf8)
    return out.with_columns(
        pl.format("{}-{}", "anio", "numero_de_registro").alias("registro_id"),
        normalizar_nif("adjudicatario_nif_original").alias("adjudicatario_nif")
        if "adjudicatario_nif_original" in out.columns
        else pl.lit(None, pl.Utf8).alias("adjudicatario_nif"),
        pl.when(url.str.starts_with("http")).then(url).alias("url_placsp"),
        pl.lit(fuente).alias("fuente"),
    )


def cargar_contratos(
    anios, *, dana: bool = False, actualizar_desde: int | None = None
) -> pl.DataFrame:
    partes = []
    for a in anios:
        dataset = dataset_contratos(a)
        actualizar = actualizar_desde is not None and a >= actualizar_desde
        sin_publicar = (
            a == dt.date.today().year and bool(partes) and not any((RAW / dataset).glob("*.csv"))
        )
        try:
            rutas = descargar_dataset(dataset, overwrite=actualizar)
        except httpx.HTTPStatusError as exc:
            # A principios de año el catálogo del nuevo ejercicio puede no existir aún.
            # Un fichero roto o una caída del servidor sí deben avisar al pipeline.
            if (
                not sin_publicar
                or exc.response.status_code != 404
                or not exc.request.url.path.endswith("/package_show")
            ):
                raise
            rutas = []
        if not rutas:
            if sin_publicar:
                print(f"REGCON {a}: ejercicio aún no publicado", file=sys.stderr)
                continue
            raise RuntimeError(f"REGCON {a}: el catálogo no contiene CSV")
        for p in rutas:
            partes.append(normalizar_contratos(leer_csv_gva(p)))
    if dana:
        for p in descargar_dataset(DATASET_CONTRATOS_DANA, overwrite=actualizar_desde is not None):
            partes.append(normalizar_contratos(leer_csv_gva(p), fuente=DATASET_CONTRATOS_DANA))
    return pl.concat(partes, how="diagonal_relaxed")


# --------------------------------------------------------------------------- #
# REGIA: actividades de influencia (reuniones grupos de interés - altos cargos)
# --------------------------------------------------------------------------- #


def normalizar_regia(
    actividades: pl.DataFrame, cargos: pl.DataFrame, grupos: pl.DataFrame
) -> pl.DataFrame:
    """Una fila por reunión, con listas de cargos asistentes y grupos (nombre + NIF)."""
    c = (
        cargos.select(_txt("id_reunion").alias("id_reunion"), _txt("cargo").alias("cargo"))
        .group_by("id_reunion")
        .agg(pl.col("cargo").drop_nulls().unique().sort().alias("cargos"))
    )
    g = (
        grupos.select(
            _txt("id_reunion").alias("id_reunion"),
            _txt("nombre_gi").alias("nombre"),
            normalizar_nif("num_doc_identidad").alias("nif"),
            _txt("num_regia").alias("num_regia"),
        )
        .unique()
        .group_by("id_reunion")
        .agg(pl.struct("nombre", "nif", "num_regia").alias("grupos"))
    )
    a = actividades.select(
        _txt("id_reunion").alias("id_reunion"),
        _txt("tipo").alias("tipo"),
        _txt("asuntos_tratados").alias("asuntos"),
        _fecha("fecha").alias("fecha"),
        _txt("huella").alias("huella_normativa"),
    )
    return (
        a.join(c, on="id_reunion", how="left")
        .join(g, on="id_reunion", how="left")
        .with_columns(
            pl.col("id_reunion").cast(pl.Int64, strict=False),
            pl.lit(DATASET_REGIA).alias("fuente"),
        )
        .sort("id_reunion")
    )


def cargar_regia() -> pl.DataFrame:
    rutas = {p.name: p for p in descargar_dataset(DATASET_REGIA, overwrite=True)}

    def buscar(sufijo: str) -> pl.DataFrame:
        (p,) = [v for k, v in rutas.items() if k.endswith(sufijo)]
        return leer_csv_gva(p)

    return normalizar_regia(
        buscar("_actividades.csv"), buscar("_altos_cargos.csv"), buscar("_grupos.csv")
    )


# --------------------------------------------------------------------------- #
# Inventario y CLI
# --------------------------------------------------------------------------- #


def inventario() -> pl.DataFrame:
    return gva_ckan.buscar_datasets(
        ("convenios", "registro de contratos", "gvaoberta", "grupos de interés", "encargos")
    )


def _guardar(df: pl.DataFrame, nombre: str) -> Path:
    dest = RAW / f"{nombre}.jsonl"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if df.is_empty():
        raise ValueError(f"{nombre} sin datos")
    tmp = dest.with_suffix(".part")
    df.write_ndjson(tmp)
    tmp.replace(dest)
    return dest


def main(argv: list[str]) -> None:
    if not argv:
        print(__doc__)
        return
    cmd, *args = argv
    if cmd == "inventario":
        with pl.Config(tbl_rows=100, fmt_str_lengths=80):
            print(inventario())
    elif cmd == "convenios":
        pedidos = range(int(args[0]), int(args[1]) + 1) if args else None
        conv, partes = cargar_convenios(pedidos)
        a0, a1 = conv["anio"].min(), conv["anio"].max()
        print(_guardar(conv, f"convenios_{a0}_{a1}"), conv.height)
        print(_guardar(partes, f"convenios_partes_{a0}_{a1}"), partes.height)
    elif cmd == "contratos":
        a0, a1 = (int(args[0]), int(args[1])) if args else (PRIMER_ANIO, dt.date.today().year)
        desde = int(args[2]) if len(args) > 2 else None
        df = cargar_contratos(range(a0, a1 + 1), dana=True, actualizar_desde=desde)
        print(_guardar(df, f"regcon_{a0}_{a1}"), df.height)
    elif cmd == "regia":
        df = cargar_regia()
        print(_guardar(df, "regia_actividades"), df.height)
    else:
        raise SystemExit(f"Comando desconocido: {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
