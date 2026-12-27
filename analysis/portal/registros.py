"""Proyección mínima de directorios públicos. No se exportan domicilios ni contactos."""

from __future__ import annotations

import polars as pl

from analysis.portal.comun import marco, tabla, texto, unico
from analysis.portal.identidad import PATRON_PJ, clave_empresa, directorio_univoco


def csv_publico(path, **opciones):
    return pl.read_csv(path, separator=";", infer_schema=False, encoding="utf8-lossy", **opciones)


def nif(col):
    valor = pl.col(col).str.strip_chars().str.to_uppercase()
    return pl.when(~valor.str.contains("^[A-Z](00000000|99999999)$")).then(valor).alias("nif")


def _municipio():
    return pl.concat_str(
        pl.col("cod_provincia").str.pad_start(2, "0"), pl.col("cod_municipio").str.pad_start(3, "0")
    ).alias("ine")


def deporte(path, municipios):
    bruto = unico(csv_publico(path), "n_reg").with_columns(nif("nif"), _municipio())
    entidades = (
        bruto.filter(pl.col("nif").str.contains(PATRON_PJ))
        .group_by("nif")
        .agg(
            pl.col("fecha_reg").str.to_date("%d/%m/%Y", strict=False).min().alias("alta"),
            pl.len().alias("inscripciones"),
            pl.when(pl.col("ine").n_unique() == 1).then(pl.col("ine").first()).alias("ine"),
            pl.col("tipo_entidad").unique().sort().str.join(" · ").alias("tipo"),
            pl.col("federacion").unique().sort().str.join(" · ").alias("federacion"),
        )
        .with_columns(
            pl.col("alta").cast(pl.String),
            pl.when(pl.col("ine").is_in(list(municipios))).then("ine").alias("ine"),
        )
    )
    por_municipio = bruto.group_by("ine").agg(
        pl.len().alias("inscripciones"),
        pl.col("nif")
        .filter(pl.col("nif").str.contains(PATRON_PJ))
        .n_unique()
        .alias("identificadas"),
    )
    return {"deporte_registro": entidades, "deporte_local": por_municipio}


def educacion(path):
    centros = unico(csv_publico(path), "codigo").with_columns(nif("cif"))
    titulares = (
        centros.filter(pl.col("cif").str.contains(PATRON_PJ))
        .group_by("nif")
        .agg(
            pl.len().alias("centros"),
            (pl.col("regimen") == "PRIV. CONC.").sum().alias("concertados"),
            (pl.col("regimen") == "PÚB.").sum().alias("publicos"),
            pl.col("localidad").n_unique().alias("localidades"),
        )
    )
    oferta = centros.group_by("regimen", "provincia", "localidad").agg(
        pl.len().alias("centros"),
        pl.col("nif").str.contains(PATRON_PJ).sum().alias("con_nif"),
    )
    return {"docentes_titulares": titulares, "docentes_oferta": oferta}


def asociaciones(path, nombres):
    activas = csv_publico(path).filter(pl.col("situacion") == "ACTIVA")
    candidatas = (
        activas.with_columns(clave_empresa("denominacion_asociacion"), _municipio())
        .filter(~pl.col("clave").is_duplicated() & (pl.col("clave").str.len_chars() >= 12))
        .join(directorio_univoco(nombres), on="clave")
        .filter(pl.col("nif").str.starts_with("G"))
        .select(
            "nif",
            "ine",
            "actividad",
            pl.col("fecha_inscripcion")
            .str.to_date("%d/%m/%Y", strict=False)
            .cast(pl.String)
            .alias("alta"),
        )
        .filter(~pl.col("nif").is_duplicated())
    )
    return {"asociaciones_vinculos": candidatas}


def economia_social(path):
    # Comillas literales sin pareja en las denominaciones. No se usa la columna de domicilio.
    df = csv_publico(path, quote_char=None, truncate_ragged_lines=True).with_columns(nif("CD_NIF"))
    return (
        df.filter(pl.col("nif").str.contains(PATRON_PJ))
        .group_by("nif")
        .agg(pl.col("CD_CLAVE_REGISTRAL").n_unique().alias("inscripciones"))
    )


def salud(path, municipios):
    f = pl.read_csv(path, infer_schema=False)
    if not set(f["cod_ine_mun"]).issubset(municipios.keys()):
        raise ValueError("Hay códigos de centro de salud sin municipio")
    return (
        f.group_by("cod_ine_mun", "nombre_departamento")
        .agg(pl.col("cen_cod").n_unique().alias("centros"))
        .rename({"cod_ine_mun": "ine", "nombre_departamento": "departamento"})
    )


def investigacion(path):
    f = csv_publico(path)
    # Hay presupuestos con dos cifras, textos y monedas. Sin una cifra simple no se imputa.
    return f.select(
        pl.col("Fecha de actualización").alias("corte"),
        pl.col("Tipo de Proyecto").alias("tipo"),
        pl.col("Área del grupo").alias("area"),
        pl.col("Ámbito de la financiación").alias("ambito"),
        pl.col("Código/Referencia oficial").alias("referencia"),
        pl.col("Presupuesto Total").cast(pl.Float64, strict=False).alias("presupuesto"),
        pl.col("Fecha de Inicio").str.slice(0, 4).cast(pl.Int32, strict=False).alias("anio"),
        pl.col("Fecha de Fin").str.slice(0, 4).cast(pl.Int32, strict=False).alias("fin"),
    ).with_columns(
        pl.col("referencia")
        .is_not_null()
        .and_(~pl.col("referencia").is_duplicated())
        .alias("referencia_unica")
    )


def feder(path):
    cab, *filas = tabla(path)
    if "COSTE GASTO TOTAL" not in cab[11] or "COFINANCIACIÓN" not in cab[12]:
        raise ValueError("Verificar las unidades de las operaciones FEDER")
    return unico(
        marco(
            (
                (
                    texto(r[0]),
                    texto(r[4]),
                    texto(r[5]),
                    str(r[9]),
                    str(r[10]),
                    float(r[11]),
                    float(r[12]),
                    texto(r[14]),
                )
                for r in filas
                if r[5] and r[11] != ""
            ),
            "programa",
            "beneficiario",
            "operacion",
            "inicio",
            "fin",
            "subvencionable",
            "cofinanciacion",
            "municipio",
        ),
        "operacion",
    )


def plazos(paths):
    partes = []
    for path in paths:
        f = csv_publico(path)
        if "cod_ambito" in f:
            parte = f.filter(pl.col("cod_ambito") == "TOTAL").select(
                pl.col("cd_ejercicio").alias("anio"),
                "mes",
                pl.lit("Ayudas").alias("serie"),
                pl.col("pmp_administracion_en_dias").alias("dias"),
            )
        else:
            # En enero de 2025 también se etiquetó GLOBAL la Administración sin sus entes.
            parte = f.filter(
                (pl.col("tipo") == "GLOBAL") & (pl.col("nombre_entidad").str.strip_chars() == "CV")
            ).select(
                pl.col("ejercicio").alias("anio"),
                "mes",
                pl.lit("Proveedores").alias("serie"),
                pl.col("periodo_medio_pm").alias("dias"),
            )
        partes.append(parte)
    return unico(
        pl.concat(partes).with_columns(
            pl.col("anio", "mes").cast(pl.Int32),
            pl.col("dias").str.replace(",", ".").cast(pl.Float64),
        ),
        "anio",
        "mes",
        "serie",
    )


def cooperacion(path, nombres):
    df = unico(csv_publico(path), "expediente").with_columns(clave_empresa("nombre_entidad"))
    return df.join(directorio_univoco(nombres), on="clave", how="left").select(
        "expediente",
        pl.col("periodo").cast(pl.Int32).alias("anio"),
        "ambito",
        "pais",
        "sector",
        "estado",
        "nif",
    )
