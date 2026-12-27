"""Control de cobertura. Ninguna extracción incompleta debe sustituir a la última válida."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from analysis.portal.operaciones import verificar_personas
from ingest.publicos import escribir_json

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
    return info


class PerdidaCobertura(ValueError):
    """Detalle publicable, exclusivamente con nombres de tablas y recuentos."""


def comprobar(actual, anterior, tabla=""):
    if not actual["filas"]:
        raise PerdidaCobertura(f"Tabla vacía · {tabla}")
    if tabla in {"infodana", "compras_sanidad"} and actual.get("hasta", "") < anterior.get(
        "hasta", ""
    ):
        raise PerdidaCobertura(f"Retroceso del último corte · {tabla}")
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
        for k in ("n", "entidades", "normas"):
            if original.get(k, 0) and nueva.get(k, 0) < original[k] * 0.95:
                raise ValueError(f"Pérdida de cobertura en {id_}")
        if id_ == "presupuesto_gva" and nueva.get("anio", 0) < original.get("anio", 0):
            raise ValueError("La ejecución ha retrocedido de ejercicio")


def basicas(resumen, previo, errores, elegidas):
    for key, (titulo, editor, url) in PRINCIPALES.items():
        f = resumen.get(key, {})
        si = EN_PIPELINE.get(key, key)
        actual = f.get("n", f.get("entidades", f.get("normas")))
        hasta = f.get("hasta")
        if "mes" in f:
            hasta = f"{f['anio']}-{f['mes']:02d}"
        estado = "parcial" if si in errores else "ok" if si in elegidas else "sin consultar"
        yield {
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
        if f["estado"] != vieja["estado"]:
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


def publicar_estado(base, viejo, fuentes, fecha, avisos):
    estado = {
        "fecha": fecha,
        "fuentes": fuentes,
        "avisos": sorted(set(avisos)),
        "historial": novedades(viejo, fuentes, fecha),
    }
    escribir_json(base / "estado.json", estado)
