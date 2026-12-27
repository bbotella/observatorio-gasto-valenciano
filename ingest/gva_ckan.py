"""Generalitat Valenciana: portal de datos abiertos (CKAN) dadesobertes.gva.es.

Datasets relevantes para presupuestos y ejecución (ver docs/fuentes/presupuestos.md):

- ``sec-nefis-visor-{AAAA}`` (2024-): ejecución presupuestaria mensual acumulada de la
  Generalitat y sus OO.AA., gastos e ingresos, por orgánica x económica x programa.
- ``tes-mov-cont-nostd-{AAAA}`` (2025-): movimientos contables (pagos) con tercero.
- ``tes-caja-fija-{AAAA}`` (2007-): pagos por anticipos de caja fija, con factura y tercero.
- ``hac-pmp-proveedores`` / ``hac-pmp-proveedores-2014-2023``: periodo medio de pago.
- ``eco-pmp-subvenciones`` / ``-2015-2023``: periodo medio de pago de subvenciones.
- ``sec-mapets``: directorio de entidades locales de la CV (código INE, web, transparencia).
"""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from ingest.http import RAW_DIR, download, get_json

CKAN = "https://dadesobertes.gva.es/api/3/action"
RAW = RAW_DIR / "gva"

PRIMER_ANIO_NEFIS = 2024
DATASETS_PMP = ("hac-pmp-proveedores-2014-2023", "hac-pmp-proveedores")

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
    "nivel",
    "capitulo",
    "mes",
    "fuente",
]

FASES_GASTO = {
    "im_ci": "inicial",
    "im_cd": "definitivo",
    "im_comp": "comprometido",
    "im_recon": "reconocido",
    "im_pag": "pagado",
}
FASES_INGRESO = {
    "im_prev_i": "inicial",
    "im_prev_d": "definitivo",
    "im_recon": "reconocido",
    "im_ingres": "pagado",
}


# ---------------------------------------------------------------------------
# API CKAN
# ---------------------------------------------------------------------------


def _accion(nombre: str, cache: bool = True, **params):
    d = get_json(f"{CKAN}/{nombre}", params, cache=cache)
    if not d.get("success"):
        raise RuntimeError(f"CKAN {nombre} falló: {d.get('error')}")
    return d["result"]


def package_search(q: str, rows: int = 100, cache: bool = True) -> list[dict]:
    return _accion("package_search", cache=cache, q=q, rows=rows)["results"]


def package_show(nombre: str, cache: bool = True) -> dict:
    return _accion("package_show", cache=cache, id=nombre)


def datastore_search(
    resource_id: str, *, filtros: dict | None = None, limite: int = 32000, cache: bool = True
) -> pl.DataFrame:
    """Descarga paginada de un recurso con DataStore activo (datastore_active)."""
    import json

    registros, offset = [], 0
    while True:
        params = {"resource_id": resource_id, "limit": limite, "offset": offset}
        if filtros:
            params["filters"] = json.dumps(filtros)
        res = _accion("datastore_search", cache=cache, **params)
        registros.extend(res["records"])
        offset += limite
        if offset >= res.get("total", 0) or not res["records"]:
            break
    return pl.DataFrame(registros, infer_schema_length=None).drop("_id", strict=False)


def buscar_datasets(
    consultas=(
        "presupuesto",
        "pressupost",
        "ejecución presupuestaria",
        "deuda comercial",
        "periodo medio de pago",
        "movimientos contables",
        "caja fija",
        "entidades locales",
    ),
) -> pl.DataFrame:
    """Inventario de datasets candidatos: nombre, título, organismo, recursos, fechas."""
    vistos: dict[str, dict] = {}
    for q in consultas:
        for p in package_search(q):
            vistos.setdefault(
                p["name"],
                {
                    "nombre": p["name"],
                    "titulo": p["title"],
                    "organizacion": (p.get("organization") or {}).get("name"),
                    "licencia": p.get("license_title"),
                    "modificado": p.get("metadata_modified"),
                    "n_recursos": len(p.get("resources", [])),
                    "url": f"https://dadesobertes.gva.es/dataset/{p['name']}",
                },
            )
    return pl.DataFrame(list(vistos.values())).sort("nombre")


def recursos(nombre: str, formato: str | None = "CSV", *, cache: bool = True) -> pl.DataFrame:
    p = package_show(nombre, cache=cache)
    filas = [
        {
            "id": r["id"],
            "nombre": r.get("name"),
            "formato": r.get("format"),
            "url": r.get("url"),
            "datastore": bool(r.get("datastore_active")),
        }
        for r in p["resources"]
    ]
    if not filas:
        return pl.DataFrame(
            schema={
                "id": pl.String,
                "nombre": pl.String,
                "formato": pl.String,
                "url": pl.String,
                "datastore": pl.Boolean,
            }
        )
    df = pl.DataFrame(filas)
    return df.filter(pl.col("formato").str.to_uppercase() == formato) if formato else df


# ---------------------------------------------------------------------------
# Ejecución presupuestaria (NEFIS)
# ---------------------------------------------------------------------------


def descargar_ejecucion(anio: int, tipo: str = "gasto", *, actualizar: bool = False) -> Path:
    """Descarga el CSV de ejecución (``tipo`` 'gasto' | 'ingreso') del ejercicio."""
    if anio < PRIMER_ANIO_NEFIS:
        raise ValueError(f"Ejecución GVA en CKAN desde {PRIMER_ANIO_NEFIS}")
    dest = RAW / f"ejecucion_{tipo}s_{anio}.csv"
    if dest.exists() and not actualizar:
        return dest
    dataset = f"sec-nefis-visor-{anio}"
    clave = "GASTOS" if tipo == "gasto" else "INGRESOS"
    rec = recursos(dataset, cache=False).filter(pl.col("nombre").str.contains(clave))
    if rec.is_empty():
        raise RuntimeError(f"No hay CSV de {clave} en {dataset}")
    # El catálogo puede anunciar el nuevo CSV antes de que tenga datos. Un HTTP
    # 200 vacío o de otro ejercicio no debe sustituir la última copia utilizable.
    RAW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=RAW) as tmp:
        nuevo = download(rec["url"][0], Path(tmp) / dest.name, overwrite=actualizar)
        mes = ultimo_mes(nuevo, anio)
        if dest.exists() and mes < ultimo_mes(dest, anio):
            raise ValueError(f"{dataset}: la publicación de {tipo} retrocede al mes {mes}")
        return nuevo.replace(dest)


def leer_csv_ejecucion(path: Path) -> pl.DataFrame:
    return pl.read_csv(path, separator=";", infer_schema=False, encoding="utf8-lossy")


def ultimo_mes(path: Path, anio: int) -> int:
    """Valida la cobertura sin cargar el detalle de todas las partidas en memoria."""
    csv = pl.scan_csv(path, separator=";", infer_schema=False, encoding="utf8-lossy")
    campos = {
        "ejercicio",
        "ac_mes",
        "cd_org_ent",
        "ds_org_ent_c",
        "cd_sco",
        "ds_eco_sub_c",
        "im_recon",
    }
    if faltan := campos.difference(csv.collect_schema().names()):
        raise ValueError(f"NEFIS {anio}: faltan columnas {sorted(faltan)}")
    mes = pl.col("ac_mes").cast(pl.Int32)
    valido = (pl.col("ejercicio").cast(pl.Int32) == anio) & mes.is_between(1, 12)
    correcto, ultimo = csv.select(valido.fill_null(False).all(), mes.max()).collect().row(0)
    if not correcto or ultimo is None:
        raise ValueError(f"NEFIS {anio}: sin datos o con fechas incorrectas")
    return ultimo


def _sin_prefijo(col: str) -> pl.Expr:
    # cd_cap='G1', cd_sco='G10001', cd_con='I315' -> quitar la letra G/I
    return pl.col(col).str.replace(r"^[GI]", "")


def _descripcion(col: str) -> pl.Expr:
    # '10001-Altos Cargos:...' -> 'Altos Cargos:...'
    return pl.col(col).str.replace(r"^[0-9A-Z]+-", "")


def normalizar_ejecucion(
    df: pl.DataFrame, tipo: str = "gasto", *, mes: int | None = None, incluir_ceros: bool = False
) -> pl.DataFrame:
    """Formato largo normalizado de la ejecución NEFIS.

    Los importes son acumulados del 1 de enero al último día de ``ac_mes``. Por defecto
    se toma el último mes disponible (``mes=None``), que equivale a la ejecución anual
    al cierre. Se generan dos vistas de las mismas cifras:
    - clasificacion='economica' a nivel subconcepto (nivel 4), por ente;
    - clasificacion='programa' (solo gastos) a nivel programa GVA (p.ej. '311B', nivel 4)
      cruzado con capítulo.
    ``entidad_codigo`` es el código de ente de la GVA (cd_org_ent: Generalitat u OA).
    """
    df = df.with_columns(pl.col("ac_mes").cast(pl.Int32))
    mes = mes or df["ac_mes"].max()
    df = df.filter(pl.col("ac_mes") == mes)
    fases = FASES_GASTO if tipo == "gasto" else FASES_INGRESO
    fases = {k: v for k, v in fases.items() if k in df.columns}
    df = df.with_columns(
        [
            pl.col(c).str.replace(",", ".", literal=True).cast(pl.Float64, strict=False)
            for c in fases
        ]
    )

    base = [
        pl.col("cd_org_ent").alias("entidad_codigo"),
        pl.col("ds_org_ent_c").alias("entidad_nombre"),
        pl.col("ejercicio").cast(pl.Int32).alias("anio"),
        pl.col("ac_mes").alias("mes"),
    ]
    vistas = [
        df.select(
            *base,
            pl.lit("economica").alias("clasificacion"),
            _sin_prefijo("cd_sco").alias("codigo"),
            _descripcion("ds_eco_sub_c").alias("descripcion"),
            pl.lit(4, pl.Int8).alias("nivel"),
            pl.lit(None, pl.Utf8).alias("capitulo"),
            *[pl.col(c) for c in fases],
        )
    ]
    if tipo == "gasto" and "cd_prg" in df.columns:
        vistas.append(
            df.select(
                *base,
                pl.lit("programa").alias("clasificacion"),
                pl.col("cd_prg").alias("codigo"),
                _descripcion("ds_fun_prg_c").alias("descripcion"),
                pl.lit(4, pl.Int8).alias("nivel"),
                _sin_prefijo("cd_cap").alias("capitulo"),
                *[pl.col(c) for c in fases],
            )
        )
    claves = [
        "entidad_codigo",
        "entidad_nombre",
        "anio",
        "mes",
        "clasificacion",
        "codigo",
        "descripcion",
        "nivel",
        "capitulo",
    ]
    largo = (
        pl.concat(vistas)
        .group_by(claves)
        .agg([pl.col(c).sum() for c in fases])
        .unpivot(index=claves, on=list(fases), variable_name="col", value_name="importe")
        .with_columns(
            pl.col("col").replace_strict(fases).alias("fase"),
            pl.lit(tipo).alias("tipo"),
            pl.lit(None, pl.Utf8).alias("provincia"),
            pl.lit(f"gva_nefis_{tipo}s").alias("fuente"),
        )
    )
    if not incluir_ceros:
        largo = largo.filter(pl.col("importe").fill_null(0) != 0)
    return largo.select(COLUMNAS).sort(
        ["entidad_codigo", "clasificacion", "codigo", "capitulo", "fase"], nulls_last=True
    )


def cargar_ejecucion_gva(anio: int, tipo: str = "gasto", mes: int | None = None) -> pl.DataFrame:
    return normalizar_ejecucion(leer_csv_ejecucion(descargar_ejecucion(anio, tipo)), tipo, mes=mes)


# ---------------------------------------------------------------------------
# Periodo medio de pago a proveedores (deuda comercial)
# ---------------------------------------------------------------------------


def cargar_pmp_proveedores() -> pl.DataFrame:
    """PMP mensual de la GVA y su sector público (2014-), vía DataStore."""
    partes = []
    for ds in DATASETS_PMP:
        for rid in recursos(ds).filter(pl.col("datastore"))["id"]:
            partes.append(datastore_search(rid).with_columns(pl.all().cast(pl.Utf8)))
    df = pl.concat(partes, how="diagonal_relaxed")
    num = ["ratio_op_pagadas", "ratio_op_pend_pago", "periodo_medio_pm"]
    return df.with_columns(
        pl.col("ejercicio").cast(pl.Int32),
        pl.col("mes").cast(pl.Int32),
        *[
            pl.col(c).str.replace(",", ".", literal=True).cast(pl.Float64, strict=False)
            for c in num
            if c in df.columns
        ],
    )
