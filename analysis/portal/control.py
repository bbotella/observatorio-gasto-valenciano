"""Control de cobertura. Ninguna extracción incompleta debe sustituir a la última válida."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qsl, urlsplit

import polars as pl

from analysis.portal import conprel
from analysis.portal.operaciones import PARTES, verificar_personas
from ingest import dotaciones
from ingest.http import ROOT
from ingest.publicos import escribir_json

VERIFICACIONES = ROOT / "data" / "semillas" / "verificacion_fuentes.json"
BOLETINES = ROOT / "data/semillas/financiacion_publica_partidos/contrastes_bocv.json"

# Nada de mensajes de excepción originales en la web. Pueden incluir valores o rutas privadas.
PERSONAL = r"(?i)\b(?:[xyz][0-9]{7}|[0-9]{8})[a-z]\b|[\w.+-]+@[\w.-]+\.[\w.-]+"
PROHIBIDAS = {
    "tercero",
    "nombre_tercero",
    "factura",
    "cod_factura",
    "domicilio",
    "beneficiario_nombre",
    "adjudicatario_nombre",
    "telefono",
    "endosatario",
}
PRINCIPALES = {
    "placsp": ("Contratación estatal y local", "PLACSP", "https://contrataciondelestado.es/"),
    "regcon": ("Contratos de la Generalitat", "REGCON", "https://gvaoberta.gva.es/es/contratos"),
    "bdns": ("Concesiones", "BDNS", "https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones"),
    "borme": ("Inscripciones de sociedades", "BORME", "https://www.boe.es/diario_borme/"),
    "gva_oberta": ("Ayudas y pagos", "GVA Oberta", "https://gvaoberta.gva.es/es/subvenciones"),
    "ted": ("Contratos europeos", "TED", "https://ted.europa.eu/es/"),
    "regia": ("Registro de grupos de interés", "REGIA", "https://regia.gva.es/"),
    "eell": (
        "Presupuestos y liquidaciones",
        "CONPREL",
        "https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL/",
    ),
    "presupuesto_gva": ("Ejecución presupuestaria", "NEFIS", "https://dadesobertes.gva.es/"),
    "articulos": ("Artículos y normas", "BOE · DOGV", "https://www.boe.es/"),
}
EN_PIPELINE = {
    "gva_oberta": "gva_subvenciones",
    "presupuesto_gva": "nefis",
    "articulos": "legal",
    "eell": "hacienda",
    "regia": "regcon",
}


def leer(path):
    return json.loads(path.read_bytes()) if path.exists() else {}


def limpiar(df):
    verificar_personas(df)
    if PROHIBIDAS.intersection(df.columns):
        raise ValueError("La tabla conserva campos de uso interno")
    textos = [
        k
        for k, t in df.schema.items()
        if t == pl.String and k not in ("url", "d", "enlace", "pdf", "nif")
    ]
    if textos:
        df = df.with_columns(pl.col(textos).str.replace_all(PERSONAL, "[omitido]"))
    return df


def cobertura(df):
    info = {"filas": df.height}
    if "ine" in df.columns:
        info["municipios"] = df["ine"].drop_nulls().n_unique()
    if "nif" in df.columns:
        info["entidades"] = df["nif"].drop_nulls().n_unique()
    if "apuntes" in df.columns:
        info["apuntes"] = df["apuntes"].sum()
    if {"cci", "fondo", "corte", "version", "campo"} <= set(df.columns):
        campo = "periodo" if "comunicacion" in df.columns else "corte"
        info["ultimo_programa"] = dict(df.group_by("cci").agg(pl.col(campo).max()).iter_rows())
    if {"ambito", "eje", "indicadores", "primera_fila", "programa"} <= set(df.columns):
        info["operaciones_ambito"] = dict(df.group_by("ambito").len().iter_rows())
    # Fechas de corte y de observación de un índice vivo. El próximo
    # corte sustituye al anterior, sin constituir otro periodo contable.
    if "corte" in df.columns:
        info.update(desde=df["corte"].min(), hasta=df["corte"].max())
    if {"primera", "ultima"} <= set(df.columns):
        info.update(desde=df["primera"].min(), hasta=df["ultima"].max())
    if "anio" in df.columns:
        serie = pl.col("anio").cast(pl.String)
        if "mes" in df.columns:
            serie = serie + "-" + pl.col("mes").cast(pl.String).str.pad_start(2, "0")
    elif "periodo" in df.columns:
        serie = pl.col("periodo")
    elif "fecha" in df.columns:
        serie = pl.col("fecha").cast(pl.String).str.slice(0, 4)
    else:
        return info
    periodos = df.group_by(serie.alias("periodo")).len().drop_nulls("periodo").sort("periodo")
    if periodos.height:
        info.update(
            desde=periodos.item(0, 0),
            hasta=periodos.item(-1, 0),
            periodos=dict(periodos.iter_rows()),
        )
        if "apuntes" in df.columns:
            volumen = df.group_by(serie.alias("periodo")).agg(pl.sum("apuntes"))
            info["apuntes_por_periodo"] = dict(
                volumen.drop_nulls("periodo").sort("periodo").iter_rows()
            )
        if "anio" in df.columns and "trimestre" in df.columns:
            cortes = df.group_by(
                pl.concat_str(["anio", "trimestre"], separator="-T").alias("corte")
            ).len()
            info["trimestres"] = dict(cortes.drop_nulls("corte").sort("corte").iter_rows())
    return info


class PerdidaCobertura(ValueError):
    """Detalle publicable, exclusivamente con nombres de tablas y recuentos."""


def comprobar(actual, anterior, tabla=""):
    if not actual["filas"]:
        raise PerdidaCobertura(f"Tabla vacía · {tabla}")
    if tabla in {
        "infodana",
        "compras_sanidad",
        "compradores",
        "programas_plan",
        "feder_operaciones",
        "alcaldias",
        "escrutinio",
        "fisabio",
        "presidencia",
    } and actual.get("hasta", "") < anterior.get("hasta", ""):
        raise PerdidaCobertura(f"Retroceso del último corte · {tabla}")
    for k, n in anterior.get("operaciones_ambito", {}).items():
        if actual.get("operaciones_ambito", {}).get(k, 0) < n * 0.85:
            raise PerdidaCobertura(f"Pérdida de operaciones por ámbito · {tabla}")
    for cci, corte in anterior.get("ultimo_programa", {}).items():
        if actual.get("ultimo_programa", {}).get(cci, "") < corte:
            raise PerdidaCobertura(f"Retroceso de un programa europeo · {tabla}")
    for campo in ("filas", "municipios", "apuntes", "entidades"):
        if actual.get(campo, 0) < anterior.get(campo, 0) * 0.85:
            raise PerdidaCobertura(f"Pérdida de cobertura en {campo} · {tabla}")
    # Estas tablas dependen de la univocidad de los nombres. Las señales raras
    # de un mes pueden desaparecer al resolverse una ambigüedad. Los apuntes
    # completos se validan en su tabla mensual y por centro, en el mismo lote.
    if tabla in {
        "caja_repeticiones",
        "caja_entidades",
        "movimientos_entidades",
        "transferencias_aa",
        "apuntes_primaria",
        "sectores_terceros",
    }:
        return
    previos = anterior.get("periodos", {})
    nuevos = actual.get("periodos", {})
    if tabla == "ejecucion_pagos":
        # Cada año tiene una sola foto acumulada, cuyo mes avanza con el corte de NEFIS.
        if actual.get("hasta", "") < anterior.get("hasta", ""):
            raise PerdidaCobertura("Retroceso del último mes de ejecución")
        previos = {k[:4]: n for k, n in previos.items()}
        nuevos = {k[:4]: n for k, n in nuevos.items()}
    for periodo, n in previos.items():
        if nuevos.get(periodo, 0) < n * 0.8:
            raise PerdidaCobertura(f"Pérdida de cobertura por periodo · {tabla}")
    for campo in ("trimestres", "apuntes_por_periodo"):
        # La reconciliación contiene solo el último acumulado de cada año.
        if tabla == "ejecucion_pagos":
            continue
        for periodo, n in anterior.get(campo, {}).items():
            if actual.get(campo, {}).get(periodo, 0) < n * 0.8:
                raise PerdidaCobertura(f"Pérdida de {campo} · {tabla} · {periodo}")


def recuperar_saldos(base, tablas, anterior):
    """Conservar el comienzo de la serie si Hacienda desplaza la ventana de la 413.

    Se admite solo el desplazamiento del borde izquierdo al avanzar el corte.
    No completar huecos interiores ni reemplazar revisiones dentro de la ventana.
    """

    def orden():
        return pl.col("anio") * 10 + pl.when(pl.col("trimestre") == 0).then(5).otherwise(
            pl.col("trimestre")
        )

    arrastrado = {}
    for k in ("saldo", "saldo_provincial"):
        archivo = base / (k + ".parquet")
        if k not in anterior.get("tablas", {}) or not archivo.exists():
            continue
        viejo = pl.read_parquet(archivo)
        nuevo = tablas[k]
        inicio = nuevo.select(orden().min()).item()
        fin = nuevo.select(orden().max()).item()
        if not inicio or not fin or fin < viejo.select(orden().max()).item():
            raise PerdidaCobertura("Retroceso del último corte de la cuenta 413")
        previos = viejo.filter(orden() < inicio)
        if previos.height:
            if fin == viejo.select(orden().max()).item() and previos.height > anterior.get(
                "historicas", {}
            ).get(k, 0):
                raise PerdidaCobertura("Desaparecen cortes de la cuenta 413 sin avanzar el periodo")
            if not viejo.filter(orden() >= inicio).height:
                raise PerdidaCobertura("Las ventanas de la cuenta 413 no se solapan")
            tablas[k] = pl.concat([previos, nuevo], how="vertical_relaxed")
            arrastrado[k] = previos.height
    return arrastrado


def guardar(ruta: Path, df, previa=None):
    f = limpiar(df)
    res = cobertura(f)
    comprobar(res, previa or {}, ruta.stem)
    # Orden total para evitar reescrituras por el paralelismo de SQL/Polars.
    if not ruta.stem.startswith(("ficha_", "referencias_")):
        f = f.sort(f.columns, nulls_last=True)
    f.write_parquet(ruta, compression="zstd", compression_level=8)
    if pl.scan_parquet(ruta).select(pl.len()).collect().item() != f.height:
        raise ValueError("Parquet truncado")
    return res


def publicar_grupo(base, tablas, previa):
    """El único destino del proceso de despliegue es Git, después de todas las validaciones."""
    stats = {}
    if set(previa) - set(tablas):
        raise ValueError("Se perderían tablas publicadas")
    with TemporaryDirectory(dir=base) as tmp:
        for clave, df in tablas.items():
            path = Path(tmp) / (clave + ".parquet")
            stats[clave] = guardar(path, df, previa.get(clave))
        for path in Path(tmp).iterdir():
            path.replace(base / path.name)
    return stats


def proteger_resumen(antes, despues):
    for id_ in PRINCIPALES:
        original, nueva = antes.get(id_, {}), despues.get(id_, {})
        if not nueva:
            raise ValueError(f"Falta {id_} en el resumen")
        for k in ("n", "entidades", "normas", "reparto_lotes"):
            if original.get(k, 0) and nueva.get(k, 0) < original[k] * 0.95:
                raise ValueError(f"Pérdida de cobertura en {id_}")
        if id_ == "eell":
            cortes = {(e["tipo"], e["anio"]): e for e in nueva.get("ediciones", [])}
            for ed in original.get("ediciones", []):
                actual = cortes.get((ed["tipo"], ed["anio"]))
                if (
                    not actual
                    or actual["municipios"] < ed["municipios"] * 0.9
                    or (not ed["avance"] and actual["avance"])
                ):
                    raise PerdidaCobertura("Falta o retrocede una edición de Hacienda")
        if id_ == "presupuesto_gva":
            if (nueva.get("anio", 0), nueva.get("mes", 0)) < (
                original.get("anio", 0),
                original.get("mes", 0),
            ):
                raise PerdidaCobertura("La ejecución ha retrocedido de mes o ejercicio")


def volumen_anual(base):
    """Un crecimiento en otro año u otra plataforma no compensa la pérdida de un ejercicio."""
    series = {}
    for nombre in ("contratos_anual", "subv_bdns_anual", "subv_gva_anual", "ted_anual"):
        ruta = base / (nombre + ".parquet")
        if not ruta.exists():
            continue
        df = pl.read_parquet(ruta)
        if "fuente" not in df.columns:
            df = df.with_columns(fuente=pl.lit(nombre))
        for fuente, anio, filas in df.group_by("fuente", "anio").agg(pl.sum("n")).iter_rows():
            if anio is not None:
                series[fuente, anio] = filas
    return series


def comprobar_panel(base, anterior):
    actual = volumen_anual(base)
    for (fuente, anio), n in anterior.items():
        if actual.get((fuente, anio), 0) < n * 0.8:
            raise PerdidaCobertura(f"Falta parte de la serie de {fuente} de {anio}")

    por_anio = {}
    for fila in leer(base / "meta.json")["cobertura_contratos"]:
        a = fila["anio"]
        por_anio[a] = por_anio.get(a, 0) + fila["n"]
    contratos = {a: n for (f, a), n in actual.items() if f == "placsp"}
    if not contratos or por_anio != contratos:
        raise PerdidaCobertura("El panel de indicadores no cubre los expedientes de PLACSP")
    alertas = pl.read_parquet(base / "contratos_alertas.parquet", columns=["contrato_id", "anio"])
    resumen = leer(base / "resumen.json")
    if (
        alertas.height != alertas["contrato_id"].n_unique()
        or alertas.height != resumen["contratos_con_alertas"]
        or not set(alertas["anio"]).issubset(contratos)
        or sum(contratos.values()) != resumen["placsp"]["n"]
    ):
        raise PerdidaCobertura("El detalle de alertas no cuadra con el resumen")


def comprobar_clasificacion(base):
    """Los contadores y listas de contratos comparten año, ámbito y fuente."""
    anual = pl.read_parquet(base / "contratos_anual.parquet")
    panel = pl.DataFrame(leer(base / "meta.json")["cobertura_contratos"])
    grupos = ["fuente", "anio", "ambito"]

    def por_ambito(t):
        return t.group_by("ambito", "anio").agg(pl.sum("n")).sort("ambito", "anio")

    if not por_ambito(anual.filter(pl.col("fuente") == "placsp")).equals(por_ambito(panel)):
        raise PerdidaCobertura("Los ámbitos de PLACSP no coinciden con los del panel")
    cortes = set(anual.select(grupos).unique().iter_rows())
    grandes = pl.read_parquet(
        base / "contratos_grandes.parquet", columns=grupos + ["importe", "fecha"]
    )
    if (
        not set(grandes.select(grupos).unique().iter_rows()) <= cortes
        or grandes.filter(
            (pl.col("importe") < 1e6)
            | pl.col("importe").is_null()
            | pl.col("fecha").is_null()
            | (pl.col("anio") != pl.col("fecha").dt.year())
        ).height
    ):
        raise PerdidaCobertura("Hay contratos de un millón fuera de su corte")
    top = pl.read_parquet(base / "contratos_adjudicatarios.parquet")
    if (
        not top.height
        or top.select(*grupos, "nif").is_duplicated().any()
        or top.group_by(grupos).len()["len"].max() > 300
    ):
        raise PerdidaCobertura("Clasificación de proveedores duplicada o demasiado larga")
    presentes = set(top.select(grupos).unique().iter_rows())
    individuales = {(f, a, b) for f, a, b in presentes if a is not None and b is not None}
    # Puede no haber aún personas jurídicas adjudicatarias en un ejercicio recién abierto.
    esperados = {
        (f, anio, ambito) for f, a, b in individuales for anio in (a, None) for ambito in (b, None)
    }
    if (
        not individuales <= cortes
        or presentes != esperados
        or {f for f, _, _ in individuales} != {f for f, _, _ in cortes}
    ):
        raise PerdidaCobertura("Faltan clasificaciones de proveedores por año o administración")
    total = pl.col("importe").fill_null(0)
    partes = pl.col("importe_base").fill_null(0) + pl.col("importe_estudio").fill_null(0)
    if top.filter(
        ((total - partes).abs() >= 0.005)
        | (pl.col("sin_importe") > pl.col("contratos"))
        | (pl.col("organos") > pl.col("contratos"))
    ).height:
        raise PerdidaCobertura("La clasificación no cuadra con los importes o expedientes")


def comprobar_repartos_regcon(base, esperados):
    """El contrato solo se puede atribuir una vez, aunque tenga varios lotes."""
    if type(esperados) is not int or esperados < 0:
        raise PerdidaCobertura("Falta el recuento de inscripciones múltiples de REGCON")
    registros = pl.read_parquet(base / "regcon_repartos.parquet")
    personas = pl.read_parquet(base / "regcon_participantes.parquet")
    filas = pl.scan_parquet([base / f"ficha_{i:02d}.parquet" for i in range(PARTES)])
    fichas = (
        filas.filter(pl.col("fuente") == "REGCON", pl.col("filas_registro") > 1)
        .select(
            pl.col("identificador").alias("registro"),
            "nif",
            "importe",
            pl.col("filas_proveedor").alias("filas"),
            "fecha",
            "reparto",
        )
        .collect()
    )
    claves = ["registro", "nif"]
    por_empresa = personas.select(*claves, "importe", "filas").join(
        registros.select("registro", "fecha", "reparto"), on="registro", how="left"
    )
    if (
        registros.height != esperados
        or registros["registro"].n_unique() != esperados
        or personas.select(claves).is_duplicated().any()
        or not por_empresa.sort(claves).equals(fichas.sort(claves))
    ):
        raise PerdidaCobertura("Los repartos de REGCON no coinciden con las fichas")

    def centimos(n):
        return None if n is None else round(float(n) * 100)

    grupos = {}
    for p in personas.iter_rows(named=True):
        grupos.setdefault(p["registro"], []).append(p)
    for r in registros.iter_rows(named=True):
        grupo = grupos.get(r["registro"], [])
        if (
            r["fuente"] not in {"eco-gvo-contratos", "eco-contratos-dana"}
            or not str(r["registro"]).startswith(f"{r['inscripcion']}-")
            or not str(r["fecha"]).startswith(f"{r['anio']}-")
        ):
            raise PerdidaCobertura("Ejercicio o fichero de inscripción incorrecto en REGCON")
        modo = r["reparto"]
        total = centimos(r["total"])
        desglosado = modo in {"Por lotes", "Por adjudicatario"}
        asignable = desglosado or modo == "Único"
        lineas = sum(p["filas"] for p in grupo)
        importes = [centimos(p["importe"]) for p in grupo]
        if (
            r["filas"] < 2
            or len(grupo) > r["nifs"]
            or lineas > r["filas"] - r["sin_nif"]
            or (len(grupo) == r["nifs"] and lineas != r["filas"] - r["sin_nif"])
            or (modo == "Único" and r["nifs"] != 1)
            or (modo == "Por lotes" and r["lotes"] != r["filas"])
            or (modo == "Por adjudicatario" and (r["lotes"] or r["filas"] != r["nifs"]))
            or (desglosado and (r["nifs"] < 2 or centimos(r["suma_lotes"]) != total))
            or (desglosado and (total is None or total <= 0))
            or (asignable and (r["sin_nif"] or total is None))
            or any((v is not None) != asignable for v in importes)
            or (asignable and sum(importes) > total)
            or (asignable and len(grupo) == r["nifs"] and sum(importes) != total)
        ):
            raise PerdidaCobertura("Reparto de REGCON incompatible con el total del contrato")
        for p in grupo:
            partes = p["desglose"].split("|") if p["desglose"] else []
            if bool(partes) != desglosado or (
                partes
                and (
                    len(partes) != p["filas"]
                    or any(centimos(parte) < 0 for parte in partes)
                    or sum(map(centimos, partes)) != centimos(p["importe"])
                )
            ):
                raise PerdidaCobertura("El detalle de lotes de REGCON no suma la adjudicación")


def comprobar_menciones(menciones, anuales):
    """Una mención puede recoger solo una de las razones sociales de un NIF.

    Cada informe se comprueba por separado. Una misma adjudicación puede
    aparecer en varios procesos electorales y no se debe acumular entre ellos.
    """
    clave = ["fuente", "nif", "anio"]
    m = menciones.with_columns(
        pl.col("nifs_adjudicatario").alias("nif"),
        pl.col("registro").replace({"PLACSP": "placsp", "REGCON": "gva"}).alias("fuente"),
    ).join(anuales, on=clave, how="left", suffix="_ficha")
    conocidos = pl.col("contratos") - pl.col("sin_importe")
    disponibles = pl.col("contratos_ficha") - pl.col("sin_importe_ficha")
    if (
        not m.height
        or m.filter(
            ~pl.col("registro").is_in(["PLACSP", "REGCON"])
            | pl.col("contratos").is_null()
            | pl.col("sin_importe").is_null()
            | pl.col("contratos_ficha").is_null()
            | (pl.col("contratos") <= 0)
            | (pl.col("sin_importe") < 0)
            | (pl.col("sin_importe") > pl.col("sin_importe_ficha"))
            | (conocidos < 0)
            | (conocidos > disponibles)
            | ((conocidos == 0) != pl.col("importe").is_null())
            | (
                (conocidos == disponibles)
                & ((pl.col("importe") - pl.col("importe_ficha")).abs() >= 0.005)
            )
        ).height
    ):
        raise PerdidaCobertura("Las menciones electorales no cuadran con las fichas anuales")


def comprobar_fichas_bancos(bancos, totales):
    """Cuadrar cada fila con los contratos que permite abrir el enlace del banco.

    Se cuentan también las adjudicaciones sin reparto y sin gobierno. En este
    último caso solo conocemos la suma parcial de lo que entra en el cruce.
    """
    fichas = totales.filter(pl.col("fuente") == "placsp").select(
        "nif", "contratos", "sin_importe", "importe"
    )
    filas = bancos.join(fichas, on="nif", how="left")
    cuentas = [
        "contratos_gobierno_partido", "contratos_otros", "sin_reparto", "sin_gobierno"
    ]
    importes = ["importe_gobierno_partido", "importe_otros"]
    atribuido = pl.col(importes[0]) + pl.col(importes[1])
    if filas.filter(
        pl.any_horizontal(pl.col(*cuentas, *importes).is_null())
        | (pl.min_horizontal(cuentas) < 0)
        | (pl.sum_horizontal(cuentas) != pl.col("contratos").fill_null(0))
        | (pl.col("sin_reparto") != pl.col("sin_importe").fill_null(0))
        | (
            (pl.col("sin_gobierno") == 0)
            & ((atribuido - pl.col("importe").fill_null(0)).abs() >= 0.005)
        )
    ).height:
        raise PerdidaCobertura("Los contratos de un banco no cuadran con su ficha de PLACSP")


def contrastar_proveedores(base):
    """Rehacer los recuentos con las operaciones que realmente se pueden abrir.

    La ficha conserva el ámbito de PLACSP. La ausencia de código municipal
    no es suficiente para clasificar el órgano como estatal.
    """
    top = pl.read_parquet(base / "contratos_adjudicatarios.parquet")
    operaciones = (
        pl.scan_parquet([base / f"ficha_{i:02d}.parquet" for i in range(PARTES)])
        .select("fuente", "nif", "fecha", "ambito", "importe")
        .filter(pl.col("fuente").is_in(["PLACSP", "REGCON"]))
        .with_columns(
            pl.col("fuente").replace({"PLACSP": "placsp", "REGCON": "gva"}),
            pl.col("fecha").str.slice(0, 4).cast(pl.Int32).alias("anio"),
        )
        .collect()
    )
    if operaciones["ambito"].null_count() or operaciones["anio"].null_count():
        raise PerdidaCobertura("Faltan años o ámbitos en las adjudicaciones de las fichas")

    for corte in ([], ["anio"], ["ambito"], ["anio", "ambito"]):
        grupos = ["fuente", *corte]
        claves = [*grupos, "nif"]
        publicados = top.filter(pl.col(k).is_not_null() == (k in corte) for k in ("anio", "ambito"))
        totales = operaciones.group_by(claves).agg(
            pl.len().alias("contratos"),
            pl.col("importe").null_count().alias("sin_importe"),
            pl.when(pl.col("importe").count() > 0).then(pl.col("importe").sum()).alias("importe"),
        )
        if not corte and (base / "registro_bancos.parquet").is_file():
            comprobar_fichas_bancos(
                pl.read_parquet(base / "partidos_bancos_acreedores.parquet"), totales
            )
        if corte == ["anio"]:
            comprobar_menciones(
                pl.read_parquet(base / "partidos_proveedores_contratistas.parquet"), totales
            )
        filas = (
            # En el límite de 300 respetar los empates al céntimo. Dos motores
            # pueden acumular los mismos decimales en órdenes diferentes.
            totales.join(
                publicados.select(claves).with_columns(visible=pl.lit(True)), on=claves, how="left"
            )
            .sort(pl.col("importe").round(2), "visible", descending=True, nulls_last=True)
            .group_by(grupos)
            .head(300)
        )
        unidos = publicados.join(filas, on=claves, suffix="_ficha")
        if (
            unidos.height != publicados.height
            or unidos.height != filas.height
            or unidos.filter(
                (pl.col("contratos") != pl.col("contratos_ficha"))
                | (pl.col("sin_importe") != pl.col("sin_importe_ficha"))
                | (pl.col("importe").is_null() != pl.col("importe_ficha").is_null())
                | ((pl.col("importe") - pl.col("importe_ficha")).abs() >= 0.005)
            ).height
        ):
            raise PerdidaCobertura(
                f"Las fichas no reproducen la clasificación por {', '.join(grupos)}"
            )


def comprobar_publicacion(base):
    """Comprobar también las salidas antiguas y los ficheros recuperados de Git.

    Nunca registrar el contenido que disparó la alerta, ni siquiera en un error.
    No sustituye a la selección de campos y la anonimización en cada extracción.
    """
    for path in sorted(base.glob("*.json")):
        if re.search(PERSONAL, path.read_text()):
            raise ValueError(f"Posible identificador personal en {path.name}")
    for path in sorted(base.glob("*.parquet")):
        columnas = pl.read_parquet_schema(path)
        texto = [k for k, t in columnas.items() if t == pl.String]
        if not texto:
            continue
        df = pl.read_parquet(path, columns=texto)
        if any(df.select(pl.col(texto).str.contains(PERSONAL).any()).row(0)):
            raise ValueError(f"Posible identificador personal en {path.name}")
        for campo in texto:
            if not (
                campo in {"nif", "nifs_adjudicatario"}
                or campo.endswith("_nif")
                or campo.startswith("nif_")
            ):
                continue
            identificadores = df[campo].drop_nulls()
            if campo == "nifs_adjudicatario":
                identificadores = identificadores.str.split(", ").explode()
            verificar_personas(pl.DataFrame({"nif": identificadores}))


def comprobar_fiscalizacion(base, fallos):
    """Un modelo anterior y una muestra recién cambiada no son comparables."""
    if {"analysis.modelo_contratos", "analysis.validacion_contratos"}.intersection(fallos):
        raise PerdidaCobertura("Falta recalcular la validación con la Sindicatura")

    def leer_tabla(nombre):
        return pl.read_parquet(base / (nombre + ".parquet"))

    muestra = leer_tabla("validacion_contratos_muestra")
    unicos = muestra.filter(pl.col("emparejado"))
    n = unicos.height
    estimaciones = leer_tabla("modelo_contratos_auc")
    auc = leer_tabla("modelo_contratos_etiquetas")
    alertas = leer_tabla("validacion_contratos_indicadores")
    if (
        not n
        or not alertas.height
        or (unicos["coinciden"] != 1).any()
        or not unicos["en_muestra"].all()
        or set(estimaciones["n_contratos"]) != {n}
        or set(estimaciones["n_con_incidencia"]) != {unicos["con_incidencia"].sum()}
        or set(auc["n"]) != {n}
        or set(alertas["n_con_alerta"] + alertas["n_sin_alerta"]) != {n}
        or leer(base / "resumen.json")["validacion_contratos"]["n"] != n
    ):
        raise PerdidaCobertura("No coinciden las muestras de fiscalización y validación")


def situacion(previa, consultada, error, tipo="parcial"):
    """Un día sin consulta no subsana una descarga fallida."""
    if error:
        return tipo
    if consultada:
        return "ok"
    if previa.get("estado") in {"conservada", "parcial"}:
        return previa["estado"]
    return "sin consultar"


def basicas(resumen, previo, errores, elegidas):
    for key, (titulo, editor, url) in PRINCIPALES.items():
        f = resumen.get(key, {})
        si = EN_PIPELINE.get(key, key)
        actual = f.get("n", f.get("entidades", f.get("normas")))
        hasta = f.get("hasta")
        if "mes" in f:
            hasta = f"{f['anio']}-{f['mes']:02d}"
        estado = situacion(previo.get(key, {}), si in elegidas, si in errores)
        extras = {}
        if key == "eell" and "ediciones" in f:
            extras["ediciones"] = f["ediciones"]
            extras["documentos"] = [
                {
                    "archivo": e["tipo"] + str(e["anio"]) + ".zip",
                    "fecha": e["fecha"],
                    "url": e["url"],
                    "sha256": e["sha256"],
                }
                for e in f["ediciones"]
                if e["sha256"]
            ]
            # Detectar actualizaciones de una misma edición, aunque no varíe el número de entes.
            extras["huella"] = "|".join(e["sha256"] for e in f["ediciones"] if e["sha256"])
        yield {
            **extras,
            "id": key,
            "nombre": titulo,
            "organismo": editor,
            "url": url,
            "estado": estado,
            "filas": actual,
            "desde": f.get("desde"),
            "hasta": hasta,
            "verificado": (
                resumen["actualizado"] if estado == "ok" else previo.get(key, {}).get("verificado")
            ),
        }


def novedades(antes, fuentes, fecha):
    anterior = {s["id"]: s for s in antes.get("fuentes", [])}
    historial = antes.get("historial", [])
    cambios = []
    for f in fuentes:
        vieja = anterior.get(f["id"])
        if not vieja:
            cambios.append({"id": f["id"], "tipo": "alta", "hasta": f.get("hasta")})
            continue
        # Los turnos semanales y mensuales se alternan sin que cambie la salud de la serie.
        if f["estado"] != vieja["estado"] and {f["estado"], vieja["estado"]} != {
            "ok",
            "sin consultar",
        }:
            cambios.append({"id": f["id"], "tipo": "estado", "estado": f["estado"]})
        if f["estado"] not in ("ok", "parcial"):
            continue
        clave = "apuntes" if "apuntes" in f else "filas"
        delta = (f.get(clave) or 0) - (vieja.get(clave) or 0)
        if delta or f.get("hasta") != vieja.get("hasta") or f.get("huella") != vieja.get("huella"):
            cambios.append(
                {
                    "id": f["id"],
                    "tipo": "datos",
                    "delta": delta,
                    "desde": vieja.get("hasta"),
                    "hasta": f.get("hasta"),
                }
            )
    if cambios:
        historial = [{"fecha": fecha, "cambios": cambios}, *historial]
    return historial[:36]


def huella_documento(d):
    return d.get("sha256_contenido", d["sha256"])


def identidad_documentos(documentos):
    pares = sorted((d["url"], huella_documento(d)) for d in documentos)
    return hashlib.sha256(json.dumps(pares, separators=(",", ":")).encode()).hexdigest()


def huella_normativa(base):
    h = hashlib.sha256()
    for nombre in ["normas.json", "articulos.json"]:
        h.update(hashlib.sha256((base / nombre).read_bytes()).digest())
    return h.hexdigest()


def comprobar_copia(f, registro, base=None):
    f = dict(f)
    if f["id"] == "eell":
        conprel.aplicar(f, registro, base)
    f.pop("verificacion_externa", None)
    f.pop("verificacion_contenido", None)
    f.pop("cotejo_indice", None)
    if (
        registro
        and f["id"] == "borme"
        and f.get("hasta")
        and registro.get("ultimo") == f["hasta"]
        and registro.get("consultado_hasta", "") >= f["hasta"]
    ):
        f["cotejo_indice"] = registro
    if (
        registro
        and f["id"] == "articulos"
        and base
        and registro.get("articulos") == f.get("filas")
        and registro.get("huella") == huella_normativa(base)
    ):
        f["cotejo_indice"] = registro
    docs = f.get("documentos")
    if (
        docs
        and registro
        and len(docs) == registro.get("documentos")
        and identidad_documentos(docs) == registro["huella"]
    ):
        interior = any("sha256_contenido" in doc for doc in docs)
        f["verificacion_contenido" if interior else "verificacion_externa"] = registro["fecha"]
    return f


def publicar_estado(base, viejo, fuentes, fecha, avisos):
    comprobaciones = leer(VERIFICACIONES)
    fuentes = [comprobar_copia(f, comprobaciones.get(f["id"]), base) for f in fuentes]
    estado = {
        "fecha": fecha,
        "fuentes": fuentes,
        "avisos": sorted(set(avisos)),
        "historial": novedades(viejo, fuentes, fecha),
    }
    escribir_json(base / "estado.json", estado)


def series_dotaciones(consultadas=True):
    for s in dotaciones.resumen():
        r = {
            "id": "dotaciones_" + s["id"],
            "nombre": "Dotaciones a grupos · " + s["nombre"],
            "organismo": s["nombre"],
            "url": s["url"],
            "desde": s["desde"],
            "hasta": str(s["ejercicio"]),
            "filas": s["filas"],
            "estado": situacion(s, consultadas and s["estado"] == "ok", False),
            "verificado": s["fecha"],
            "documentos": s["documentos"],
            "huella": identidad_documentos(s["documentos"]),
            "importe_ultimo": s["euros"],
            "fuentes_ultimo": s["fuentes"],
        }
        if s["id"] == dotaciones.CORTS:
            # Una lectura de los apartados del boletín no acredita un PDF descargado.
            r["boletines"] = leer(BOLETINES)
        if s["estado"] == "conservada":
            r["aviso"] = "Se mantiene el último reparto tras no poder validar la publicación"
        yield r


def comprobar_dotaciones(base, fuentes):
    series = {
        f["id"].removeprefix("dotaciones_"): f for f in fuentes if f["id"].startswith("dotaciones_")
    }
    if not series:
        return
    tabla = pl.read_parquet(base / "partidos_dotaciones.parquet")
    for entidad, s in series.items():
        repartos = tabla.filter(
            (pl.col("administracion") == entidad) & pl.col("importe").is_not_null()
        )
        ultimo = repartos["ejercicio"].max()
        total = repartos.filter(pl.col("ejercicio") == ultimo)["importe"].sum()
        if str(ultimo) != s["hasta"] or round(total, 2) != s["importe_ultimo"]:
            raise PerdidaCobertura("No coincide el reparto de dotaciones de " + entidad)


def enlace_publico(direccion):
    """Evitar credenciales, URL de sesión y rutas privadas."""
    url = urlsplit(direccion)
    claves = {k.lower().replace("-", "_") for k, _ in parse_qsl(url.query)}
    sensibles = {"key", "api_key", "apikey", "signature", "password", "auth", "secret", "token"}
    return not (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or ";jsessionid=" in url.path.lower()
        or claves & sensibles
        or any(k.startswith("x_amz_") or k.endswith("_token") for k in claves)
    )


def comprobar_documento(doc):
    archivo = doc.get("archivo", "")
    if (
        not enlace_publico(doc.get("url", ""))
        or not archivo
        or archivo.startswith(("/", "\\"))
        or ".." in archivo
        or not re.fullmatch(r"[a-f0-9]{64}", doc.get("sha256", ""))
        or (
            ("sha256_contenido" in doc or "miembros" in doc)
            and (
                archivo != "cuentas-eell.zip"
                or not re.fullmatch(r"[a-f0-9]{64}", doc.get("sha256_contenido", ""))
                or type(doc.get("miembros")) is not int
                or doc["miembros"] <= 0
            )
        )
    ):
        raise PerdidaCobertura("Documento sin enlace público o huella válida")


def comprobar_boletines(reparto, boletines):
    """Contrastar únicamente ejercicios en los que se ha revisado el boletín."""
    origen = urlsplit(dotaciones.INDICES[dotaciones.CORTS]).netloc
    for b in boletines:
        f = reparto.filter(pl.col("ejercicio") == b["ejercicio"])
        reales = dict(f.select("partido", pl.col("importe").round(2)).iter_rows())
        if (
            not enlace_publico(b["url"])
            or urlsplit(b["url"]).netloc != origen
            or not f.height
            or f.height != len(reales)
            or reales != b["funcionamiento"]
        ):
            raise PerdidaCobertura("El reparto de Les Corts no coincide con el boletín revisado")


def comprobar_periodos(base, fuentes):
    """Cada suma de periodos debe reproducir el grupo y ejercicio del histórico."""
    series = {
        f["id"].removeprefix("dotaciones_"): f for f in fuentes if f["id"].startswith("dotaciones_")
    }
    if not series:
        return
    detalle = pl.read_parquet(base / "partidos_dotaciones_detalle.parquet")
    anuales = pl.read_parquet(base / "partidos_dotaciones.parquet")
    claves = ["administracion", "ejercicio", "partido"]
    importes = ["importe", "reintegrado"]
    if detalle.select(*claves, "periodo").is_duplicated().any():
        raise PerdidaCobertura("Desglose de dotaciones duplicado")
    for entidad, url in detalle.select("administracion", "url").unique().iter_rows():
        indice = dotaciones.INDICES.get(entidad)
        if not indice or not enlace_publico(url) or urlsplit(url).netloc != urlsplit(indice).netloc:
            raise PerdidaCobertura("Documento de dotaciones de origen desconocido")
    for entidad, s in series.items():
        reparto = detalle.filter(
            (pl.col("administracion") == entidad) & pl.col("importe").is_not_null()
        )
        if reparto.height != s["filas"] or str(reparto["ejercicio"].min()) != s["desde"]:
            raise PerdidaCobertura("La cobertura del desglose de dotaciones ha cambiado")
    conceptos = pl.col(importes)
    sumas = detalle.group_by(claves).agg(
        pl.when(conceptos.count() > 0).then(conceptos.sum()).name.keep()
    )

    def comparar(t):
        return t.select(*claves, conceptos.round(2)).sort(claves)

    if not comparar(sumas).equals(comparar(anuales)):
        raise PerdidaCobertura("Las dotaciones por periodo no reproducen los totales anuales")
    if dotaciones.CORTS in series:
        comprobar_boletines(
            detalle.filter(pl.col("administracion") == dotaciones.CORTS),
            series[dotaciones.CORTS].get("boletines", []),
        )


def comprobar_dana(base):
    """El BOE en HTML, el PDF y el reparto por proyecto han de coincidir."""
    a = pl.read_parquet(base / "dana_anexos.parquet")
    g = pl.read_parquet(base / "dana_estado.parquet")
    p = pl.read_parquet(base / "dana_proyectos.parquet")
    obras = pl.read_parquet(base / "reconstruccion.parquet").sort("ine")
    originales = a.filter((pl.col("bdns") == "813044") & pl.col("ine").is_not_null())
    if (
        not originales.select("ine", concesion="inicial")
        .sort("ine")
        .equals(obras.select("ine", "concesion"))
    ):
        raise PerdidaCobertura("El anexo de obras publicado y el adjunto de la BDNS discrepan")
    if (
        g["registro"].n_unique() != g.height
        or g.filter(
            (pl.col("discrepancia") != pl.col("adm").is_null())
            | (pl.col("discrepancia") & pl.col("ine").is_not_null())
            | (pl.col("anio") != pl.col("fecha").str.slice(0, 4).cast(pl.Int32))
        ).height
    ):
        raise PerdidaCobertura("Concesiones de la DANA duplicadas o mal atribuidas")
    enlaces = g.filter(~pl.col("discrepancia")).select("registro", "adm", "bdns", "importe")
    if (
        a.filter(pl.col("registro").is_not_null())
        .join(enlaces, on=enlaces.columns, how="anti")
        .height
    ):
        raise PerdidaCobertura("El contraste de ayudas estatales no reproduce la BDNS")
    financiados = p.filter(pl.col("estado") == "Financiado")
    sumas = financiados.group_by("adm", "registro").agg(
        pl.col("asignado").sum().round(2).alias("final")
    )
    reparto = a.filter(pl.col("bdns") == "816415").select("adm", "registro", "final")
    if (
        p["proyecto"].n_unique() != p.height
        or p.filter((pl.col("estado") == "Financiado") != pl.col("registro").is_not_null()).height
        or p.filter(pl.col("registro").is_not_null() != pl.col("asignado").is_not_null()).height
        or not sumas.sort("adm").equals(reparto.sort("adm"))
    ):
        raise PerdidaCobertura("El reparto provincial no cuadra con los proyectos de la DANA")


def comprobar_perceptores_mrr(base, fuente):
    """Cada puesto debe ser reproducible a partir de sus líneas y documentos."""
    from analysis.portal.perceptores_mrr import centimos

    lista = pl.read_parquet(base / "perceptores_mrr.parquet")
    detalle = pl.read_parquet(base / "perceptores_detalle.parquet")
    documentos = {d["archivo"]: d["url"] for d in fuente["documentos"]}
    if (
        not lista.height
        or len(documentos) != len(fuente["documentos"])
        or len(set(documentos.values())) != len(documentos)
        or any(urlsplit(url).netloc != "planderecuperacion.gob.es" for url in documentos.values())
        or lista.select("periodo", "puesto").is_duplicated().any()
        or lista.drop_nulls("nif").select("periodo", "nif").is_duplicated().any()
        or detalle.select("periodo", "puesto", "codigo").is_duplicated().any()
    ):
        raise PerdidaCobertura("Documentos o posiciones MRR ausentes, repetidos o no oficiales")

    importes = {}
    for d in detalle.iter_rows(named=True):
        clave = d["periodo"], d["puesto"]
        pagina = d["pagina"]
        pdf = f"mrr-100-{d['periodo']}.pdf" in documentos
        if pdf != (pagina is not None) or (pdf and pagina < 1):
            raise PerdidaCobertura("Referencia a la página del MRR incompleta")
        importes[clave] = importes.get(clave, 0) + centimos(d["importe"])

    for grupo in lista.partition_by("periodo"):
        periodo = grupo["periodo"][0]
        raiz = f"mrr-100-{periodo}."
        libros = [documentos.pop(raiz + e) for e in ("xlsx", "xls") if raiz + e in documentos]
        pdf = documentos.pop(raiz + "pdf", None)
        if (
            len(libros) != 1
            or sorted(grupo["puesto"]) != list(range(1, 101))
            or set(grupo["url"]) != set(libros)
            or set(grupo["pdf"]) != {pdf}
            or (not pdf and set(grupo["ranking_explicito"]) != {True})
            or not grupo.sort("puesto")["importe"].is_sorted(descending=True)
        ):
            raise PerdidaCobertura(f"Clasificación nacional MRR incompleta para {periodo}")
        for r in grupo.iter_rows(named=True):
            if r["importe"] <= 0 or importes.pop((periodo, r["puesto"]), None) != centimos(
                r["importe"]
            ):
                raise PerdidaCobertura(f"El total MRR difiere de sus componentes para {periodo}")
    if documentos or importes:
        raise PerdidaCobertura("Documento o desglose MRR sin clasificación")


def comprobar_cruces_financieros(base):
    """No publicar una tabla antigua tras cambiar el reparto por adjudicatario."""
    from ingest import entidades_credito

    registro, _ = entidades_credito.registro()
    entidades = pl.read_parquet(base / "registro_bancos.parquet")
    bancos = pl.read_parquet(base / "partidos_bancos_acreedores.parquet")
    comunicacion = pl.read_parquet(base / "partidos_instrumentales_comunicacion.parquet")
    claves = ["nif", "partido_acreedor"]
    if (
        not entidades.sort("nif").equals(pl.DataFrame(registro).sort("nif"))
        or not bancos.height
        or not {*claves, "sin_reparto", "sin_gobierno"} <= set(bancos.columns)
        or bancos.select(claves).is_duplicated().any()
        or bancos.join(entidades, on=["banco", "nif"], how="anti").height
        or "nif_ente" not in comunicacion.columns
        or comunicacion.select("nif_ente", "nif").is_duplicated().any()
    ):
        raise PerdidaCobertura("Revisar el cruce de bancos y proveedores por NIF")
    # Para un banco, la distribución por familia política cambia en cada fila,
    # pero el conjunto de sus contratos y el importe atribuible deben ser únicos.
    totales = bancos.group_by("nif").agg(
        (pl.col("importe_gobierno_partido") + pl.col("importe_otros"))
        .round(2).n_unique().alias("total"),
        (pl.col("contratos_gobierno_partido") + pl.col("contratos_otros"))
        .n_unique().alias("contratos"),
        pl.col("sin_reparto").n_unique(),
        pl.col("sin_gobierno").n_unique(),
    )
    if totales.drop("nif").max_horizontal().max() != 1:
        raise PerdidaCobertura("Los contratos de un banco cambian de una formación a otra")


def comprobar_manifiesto(base):
    """El estado, la portada y los índices deben describir exactamente lo servido."""
    from analysis.portal import documentales
    from analysis.portal.catalogo import catalogo

    fuentes = leer(base / "estado.json")["fuentes"]
    ids = {s["id"] for s in fuentes}
    esperadas = set(PRINCIPALES) | {"sindicatura", "indices"}
    esperadas.update(f.id for f in catalogo(None, None, None))
    esperadas.update(documentales.FUENTES)
    esperadas.update("dotaciones_" + k for k in dotaciones.INDICES)
    if len(ids) != len(fuentes) or ids != esperadas:
        raise PerdidaCobertura("El panel no contiene exactamente una entrada por fuente")

    def filas(nombre):
        archivo = base / (nombre + ".parquet")
        if not archivo.is_file():
            raise PerdidaCobertura(f"Falta la tabla {nombre}")
        return pl.scan_parquet(archivo).select(pl.len()).collect().item()

    vistas = set()
    for fuente in fuentes:
        for documento in fuente.get("documentos", []):
            comprobar_documento(documento)
        for nombre, datos in fuente.get("tablas", {}).items():
            if nombre in vistas or filas(nombre) != datos["filas"]:
                raise PerdidaCobertura(f"Tabla duplicada o con recuento incorrecto · {nombre}")
            vistas.add(nombre)

    comprobar_dotaciones(base, fuentes)
    if "registro_bancos" in ids:
        comprobar_cruces_financieros(base)
    comprobar_periodos(base, fuentes)
    if "placsp" in ids:
        comprobar_clasificacion(base)
        contrastar_proveedores(base)
    if "regcon" in ids:
        total = leer(base / "resumen.json")["regcon"].get("reparto_lotes")
        comprobar_repartos_regcon(base, total)
    if "dana_estado" in ids:
        comprobar_dana(base)
    if "sueldos_ley" in ids:
        from analysis.portal.retribuciones import comprobar as comprobar_retribuciones

        comprobar_retribuciones(pl.read_parquet(base / "sueldos_ley.parquet"))
    if "perceptores_mrr" in ids:
        comprobar_perceptores_mrr(base, next(s for s in fuentes if s["id"] == "perceptores_mrr"))
    indices = next(s for s in fuentes if s["id"] == "indices")
    if filas("directorio") != indices["filas"]:
        raise PerdidaCobertura("Directorio incompleto")
    for nombre in ("ficha", "referencias"):
        if sum(filas(f"{nombre}_{i:02d}") for i in range(PARTES)) != indices[nombre]:
            raise PerdidaCobertura(f"Índice incompleto · {nombre}")

    portada = leer(base / "portada.json")
    mapa = pl.read_parquet(base / "municipios_mapa.parquet", columns=["ine"])
    entidades = pl.read_parquet(base / "eell_entidades.parquet", columns=["codigo_ine"])
    codigos = sorted(entidades["codigo_ine"])
    if (
        len(codigos) != len(set(codigos))
        or sorted(mapa["ine"]) != codigos
        or sorted(m["ine"] for m in portada["municipios"]) != codigos
        or sum(m["valor"] is not None for m in portada["municipios"]) != portada["con_datos"]
        or sum(s["estado"] in {"parcial", "conservada"} for s in fuentes) != portada["avisos"]
    ):
        raise PerdidaCobertura("La portada no coincide con los municipios o los avisos")
