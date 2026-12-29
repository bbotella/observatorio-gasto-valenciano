"""Gasto presupuestario y anticipos. Jamás se exportan terceros o facturas en bruto."""

from __future__ import annotations

import zipfile

import polars as pl

from analysis.portal import rastro, transferencias
from analysis.portal.identidad import clave_empresa, directorio_univoco
from ingest.gva_ckan import RAW as NEFIS
from ingest.publicos import recibo

GRUPO = ["serie", "anio", "mes", "seccion", "organo", "capitulo"]
CENTRO = [*GRUPO, "centro", "unidad"]
CAJA = ["anio", "mes", "seccion", "organo", "centro", "unidad", "caja", "economica", "concepto"]


def _csv(path):
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            (nombre,) = [n for n in z.namelist() if n.lower().endswith(".csv")]
            origen = z.read(nombre)
    else:
        origen = path
    return pl.read_csv(origen, separator=";", infer_schema=False, encoding="utf8-lossy")


def normalizar(df, caja):
    def col(mov, cf):
        return pl.col(cf if caja else mov)

    if not caja:
        # I = ingresos y E = extrapresupuestario. No son pagos presupuestarios de gasto.
        df = df.filter(pl.col("tipo_movimiento") == "G")
    return (
        df.select(
            pl.lit("Caja fija" if caja else "Movimientos").alias("serie"),
            pl.col("ejercicio").cast(pl.Int32).alias("anio"),
            pl.col("mes").cast(pl.Int32),
            (pl.lit(None, dtype=pl.String) if caja else pl.col("cd_org_ent")).alias("ente"),
            col("cd_org_sec", "cod_conselleria").alias("seccion"),
            col("cd_org_sec_c", "desc_conselleria_c").alias("organo"),
            col("cd_org_cge", "cod_centro_gestor").alias("centro"),
            col("cd_org_cge_c", "desc_centro_gestor_c").alias("unidad"),
            col("cd_sco", "cod_economica").alias("economica"),
            col("ds_eco_sub_c", "desc_economica_c").alias("concepto"),
            col("im_pag", "importe").str.replace(",", ".").cast(pl.Decimal(20, 2)).alias("importe"),
            pl.col("nombre_tercero").str.strip_chars().alias("tercero"),
            col("fecha_registro_factura", "fecha_registro")
            .str.to_date("%d/%m/%Y", strict=False)
            .alias("registro"),
            (pl.col("cod_caja_fija") if caja else pl.lit(None, dtype=pl.String)).alias("caja"),
            (pl.col("cod_factura") if caja else pl.lit(None, dtype=pl.String)).alias("factura"),
            (
                pl.lit(None, dtype=pl.Date)
                if caja
                else pl.col("fecha_movimiento").str.to_date("%d/%m/%Y", strict=False)
            ).alias("fecha"),
            (
                pl.lit(False)
                if caja
                else pl.col("endosatario").str.strip_chars().fill_null("").ne("")
            ).alias("endoso"),
        )
        .with_columns(
            pl.col("economica").str.slice(0, 1).fill_null("–").alias("capitulo"),
            (pl.col("fecha") - pl.col("registro")).dt.total_days().alias("dias"),
            (pl.col("importe") * 100).cast(pl.Int64).alias("centimos"),
        )
        .drop("importe")
    )


def vincular(df, directorio):
    # La normalización se hace una vez por grafía, no una por cada apunte de la nómina.
    etiquetas = df.select("tercero").unique().with_columns(clave_empresa("tercero"))
    etiquetas = etiquetas.join(directorio, on="clave", how="inner").select("tercero", "nif")
    return df.join(etiquetas, on="tercero", how="left", validate="m:1", maintain_order="left")


def _euros(col="centimos"):
    return (pl.col(col).sum() / 100).round(2)


def mensual(df):
    return df.group_by(GRUPO).agg(
        pl.len().alias("apuntes"),
        _euros().alias("euros"),
        (pl.col("centimos").clip(lower_bound=0).sum() / 100).alias("positivos"),
        (
            pl.col("centimos")
            .filter(pl.col("nif").is_not_null() & ~pl.col("endoso"))
            .clip(lower_bound=0)
            .sum()
            / 100
        ).alias("vinculado"),
        pl.col("nif").filter(~pl.col("endoso")).count().alias("con_entidad"),
        pl.col("endoso").sum().alias("endosos"),
        (pl.col("dias") < 0).sum().alias("fechas_invertidas"),
        pl.col("dias").filter(pl.col("dias") >= 0).count().alias("con_plazo"),
        pl.col("dias").filter(pl.col("dias") >= 0).median().alias("mediana_dias"),
        pl.col("dias").filter(pl.col("dias") >= 0).sum().alias("suma_dias"),
    )


def proveedores(df):
    # Sin imputar el pago a un adjudicatario si hay un endosatario.
    return (
        df.filter(pl.col("nif").is_not_null() & ~pl.col("endoso"))
        .group_by([*GRUPO, "nif"])
        .agg(
            pl.len().alias("apuntes"),
            _euros().alias("euros"),
            pl.col("centimos").clip(lower_bound=0).sum().alias("positivos"),
            pl.col("registro").min().cast(pl.String).alias("desde"),
            pl.col("registro").max().cast(pl.String).alias("hasta"),
        )
    )


def concentracion(resumen, pj):
    claves = ["serie", "anio", "seccion", "organo", "capitulo"]
    base = resumen.group_by(claves).agg(pl.col("positivos").sum().round(2).alias("total_positivo"))
    por_pj = pj.group_by([*claves, "nif"]).agg(pl.col("positivos").sum())
    return (
        por_pj.filter(pl.col("positivos") > 0)
        .sort(["positivos", "nif"], descending=[True, False])
        .group_by(claves, maintain_order=True)
        .agg(
            pl.col("nif").first(),
            pl.len().alias("entidades"),
            (pl.col("positivos").first() / 100).alias("primero"),
            (pl.col("positivos").sum() / 100).alias("reconocido"),
            ((pl.col("positivos") / pl.col("positivos").sum()).pow(2).sum() * 10000)
            .round(0)
            .alias("hhi"),
        )
        .join(base, on=claves, nulls_equal=True)
        .with_columns(
            (100 * pl.col("primero") / pl.col("total_positivo")).round(2).alias("cuota"),
            (100 * pl.col("reconocido") / pl.col("total_positivo")).round(2).alias("cobertura"),
        )
    )


def repeticion(df):
    # Un código puede repetirse en varias líneas, conceptos o terceros. Solo se usan
    # conjuntos de líneas que compartan caja, ejercicio, centro, código, tercero y fecha.
    conocidos = df.filter(
        pl.col("nif").is_not_null()
        & pl.col("registro").is_not_null()
        & pl.col("factura").str.strip_chars().fill_null("").ne("")
        & pl.col("caja").is_not_null()
        & pl.col("economica").is_not_null()
    )
    claves = ["anio", "centro", "seccion", "caja", "factura", "nif", "registro"]
    return (
        conocidos.group_by(claves)
        .agg(
            pl.col("organo", "unidad", "economica", "concepto", "mes").first(),
            pl.col("economica").n_unique().alias("conceptos"),
            pl.col("mes").n_unique().alias("meses"),
            pl.col("centimos").sum(),
        )
        .filter((pl.col("conceptos") == 1) & (pl.col("meses") == 1))
        .group_by([*CAJA, "nif"])
        .agg(
            pl.len().alias("grupos"),
            pl.col("factura").n_unique().alias("codigos"),
            _euros().alias("euros"),
            (pl.col("centimos").max() / 100).alias("maximo"),
            (pl.col("centimos").min() / 100).alias("minimo"),
            pl.col("registro").min().cast(pl.String).alias("desde"),
            pl.col("registro").max().cast(pl.String).alias("hasta"),
        )
        .filter(
            (pl.col("codigos") >= 3)
            & (pl.col("minimo") > 0)
            & (pl.col("maximo") < 5000)
            & (pl.col("euros") >= 5000)
        )
    )


def primaria(df, url):
    """Apuntes a entidades locales en el concepto 22699. Sin imputación a convenios.

    El NIF procede del directorio unívoco, no del fichero de Tesorería. Además de
    comprobar la partida, se exige la denominación de una corporación local.
    """
    elegidos = df.filter(
        (pl.col("ente") == "G001")
        & (pl.col("seccion") == "G0110")
        & (pl.col("centro") == "G01100204")
        & (pl.col("economica") == "22699")
        & pl.col("unidad").str.contains(r"(?i)\batenci[oó]n\s+primaria\b")
        & pl.col("nif").str.contains(r"^P\d{7}[A-J]$")
        & pl.col("tercero").str.contains(
            r"(?i)^(?:EXCM[OA]?\.?\s+)?(?:AYUNTAMIENTO|AJUNTAMENT|"
            r"ENTIDAD LOCAL MENOR|ENTITAT LOCAL MENOR|E\.A\.T\.I\.M\.)\s+"
        )
        & ~pl.col("endoso")
        & pl.col("fecha").is_not_null()
        & (pl.col("centimos") > 0)
    )
    return (
        elegidos.group_by("anio", "mes", "fecha", "nif", "centimos")
        .agg(pl.len().alias("apuntes"))
        .with_columns(pl.col("fecha").cast(pl.String), url=pl.lit(url))
        .sort("anio", "mes", "fecha", "nif", "centimos")
    )


def tesoreria(paths, nombres, caja=False, con=None):
    directorio = directorio_univoco(nombres)
    resumen, vinculados, alertas, centros = [], [], [], []
    partidas, sanidad, receptores = [], [], []
    municipales, atencion_primaria = [], []
    registros = rastro.seleccion(rastro.contratos(con)) if caja and con is not None else None
    rastros = []
    for path in sorted(paths):
        bruto = _csv(path)
        datos = normalizar(bruto, caja)
        partes = path.stem.split("-")
        if not datos.height or datos["anio"].unique().to_list() != [int(partes[1])]:
            raise ValueError(f"Ejercicio sin verificar en {path.name}")
        if not caja and datos["mes"].unique().to_list() != [int(partes[2])]:
            raise ValueError(f"Mes incorrecto en {path.name}")
        if datos["centimos"].null_count():
            raise ValueError(f"Apunte sin importe en {path.name}")
        df = vincular(datos, directorio)
        url = recibo(path)["url"]
        resumen.append(mensual(df).with_columns(url=pl.lit(url)))
        vinculados.append(proveedores(df))
        centros.append(df.group_by(CENTRO).agg(pl.len().alias("apuntes"), _euros().alias("euros")))
        if caja:
            alertas.append(repeticion(df).with_columns(url=pl.lit(url)))
            if registros is not None:
                rastros.append(rastro.vinculos(bruto, df, registros, url))
        else:
            municipales.append(transferencias.movimientos(df))
            atencion_primaria.append(primaria(df, url))
            partidas.append(
                df.group_by(["mes", *PARTIDA]).agg(
                    pl.col("organo", "unidad", "concepto").drop_nulls().first(),
                    pl.len().alias("apuntes"),
                    pl.col("centimos").sum(),
                )
            )
            agregado, detalle = sectores(df)
            sanidad.append(agregado)
            receptores.append(detalle)
        del bruto, datos, df
    mes = pl.concat(resumen)
    pj = pl.concat(vinculados)
    pref = "caja" if caja else "movimientos"
    return {
        pref + "_mes": mes,
        pref + "_centros": pl.concat(centros),
        pref + "_concentracion": concentracion(mes, pj),
        pref + "_entidades": pj.drop("positivos"),
        **({"caja_expedientes": rastro.verificar(rastros)} if rastros else {}),
        **(
            {"caja_repeticiones": pl.concat(alertas)}
            if caja
            else {
                "ejecucion_pagos": conciliar(pl.concat(partidas)),
                "transferencias_aa": pl.concat(municipales),
                "apuntes_primaria": pl.concat(atencion_primaria).sort(
                    "anio", "mes", "fecha", "nif", "centimos"
                ),
                "creditos_aa": transferencias.creditos(),
                "sectores_pagos": pl.concat(sanidad),
                "sectores_terceros": pl.concat(receptores),
            }
        ),
    }


PARTIDA = ["anio", "ente", "seccion", "centro", "economica"]
FASES = {
    "im_ci": "inicial",
    "im_cd": "definitivo",
    "im_comp": "comprometido",
    "im_recon": "reconocido",
    "im_pag": "pagado",
}


def ejecucion(path, corte):
    bruto = pl.scan_csv(path, separator=";", infer_schema=False, encoding="utf8-lossy")
    ultimo = bruto.select(pl.col("ac_mes").cast(pl.Int32).max()).collect().item()
    mes = min(corte, ultimo)
    return mes, (
        bruto.filter(pl.col("ac_mes").cast(pl.Int32) == mes)
        .select(
            pl.col("ejercicio").cast(pl.Int32).alias("anio"),
            pl.col("cd_org_ent").alias("ente"),
            pl.col("cd_org_sec").alias("seccion"),
            pl.col("cd_org_cge").alias("centro"),
            pl.col("cd_sco").str.replace("^G", "").alias("economica"),
            pl.col("ds_org_sec_c").str.replace(r"^[A-Z0-9]+-", "").alias("organo"),
            pl.col("ds_org_cge_c").str.replace(r"^[A-Z0-9]+-", "").alias("unidad"),
            pl.col("ds_eco_sub_c").str.replace(r"^[A-Z0-9]+-", "").alias("concepto"),
            *(
                pl.col(c).str.replace(",", ".").cast(pl.Decimal(20, 2)).alias(v)
                for c, v in FASES.items()
            ),
        )
        .group_by(PARTIDA)
        .agg(
            pl.col("organo", "unidad", "concepto").drop_nulls().first(),
            pl.col(*FASES.values()).sum().cast(pl.Float64),
        )
        .collect()
    )


def conciliar(mov, base=NEFIS):
    """Acumulado NEFIS frente a suma del flujo en el mismo ejercicio y al mismo corte."""
    resultado = []
    for (anio,), parte in mov.partition_by("anio", as_dict=True).items():
        path = base / f"ejecucion_gastos_{anio}.csv"
        if not path.exists():
            continue
        meses = set(parte["mes"])
        corte, nefis = ejecucion(path, max(meses))
        if set(range(1, corte + 1)) - meses:
            raise ValueError(f"No hay continuidad en los movimientos de {anio}")
        suma = (
            parte.filter(pl.col("mes") <= corte)
            .group_by(PARTIDA)
            .agg(
                pl.col("apuntes").sum(),
                _euros().alias("material"),
                pl.col("organo", "unidad", "concepto").drop_nulls().first(),
            )
        )
        # Cada lado se ha agrupado por PARTIDA. Las claves incompletas no se enlazan.
        df = nefis.join(suma, on=PARTIDA, how="full", coalesce=True, nulls_equal=False)
        if df["material"].count() != suma.height or df["pagado"].count() != nefis.height:
            raise ValueError("El cruce de pagos ha multiplicado partidas")
        descripciones = ["organo", "unidad", "concepto"]
        resultado.append(
            df.with_columns(
                pl.lit(corte).alias("mes"),
                *(pl.coalesce(c, c + "_right").alias(c) for c in descripciones),
                (pl.col("material") - pl.col("pagado")).round(2).alias("diferencia"),
            ).drop(*(c + "_right" for c in descripciones))
        )
    return pl.concat(resultado)


def sectores(df):
    sanitario = pl.col("organo").str.contains(r"(?i)sanidad|sanitat|salud")
    educacion = pl.col("organo").str.contains(r"(?i)educaci")
    especial = (
        pl.when(pl.col("concepto").str.contains(r"(?i)\bDANA\b"))
        .then(pl.lit("DANA"))
        .when(
            sanitario
            & pl.col("economica").str.starts_with("25")
            & pl.col("concepto").str.contains(r"(?i)^(conciertos?|servicios concertados)")
        )
        .then(pl.lit("Conciertos sanitarios"))
        .when(sanitario & pl.col("economica").str.starts_with("25"))
        .then(pl.lit("Otra asistencia sanitaria"))
        .when(sanitario & pl.col("economica").str.starts_with("221"))
        .then(pl.lit("Suministros de Sanidad"))
        .when(educacion & pl.col("capitulo").is_in(["4", "7"]))
        .then(pl.lit("Transferencias de Educación"))
        .otherwise(None)
    )
    filtrado = df.with_columns(especial.alias("sector")).filter(pl.col("sector").is_not_null())
    grupo = ["sector", "anio", "mes", "economica", "concepto"]
    total = filtrado.group_by(grupo).agg(
        _euros().alias("euros"),
        pl.len().alias("apuntes"),
        pl.col("endoso").sum().alias("endosos"),
    )
    receptores = (
        filtrado.filter(pl.col("nif").is_not_null() & ~pl.col("endoso"))
        .group_by(*grupo, "nif")
        .agg(_euros().alias("euros"), pl.len().alias("apuntes"))
    )
    return total, receptores
