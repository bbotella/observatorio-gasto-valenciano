"""Cotejo por edición del gasto consolidado de los ayuntamientos en CONPREL."""

import hashlib
import json

import polars as pl

CLAVES = ["codigo_ine", "capitulo"]
FASES = {"Presupuestos": ["inicial"], "Liquidaciones": ["definitivo", "reconocido"]}


def resumen(tabla, tipo):
    """Una huella estable por fase y municipio, sin población ni tramos demográficos."""
    campos = FASES[tipo]
    cifras = pl.col(campos)
    datos = (
        tabla.select(*CLAVES, (cifras * 100).round(0).cast(pl.Int64))
        .filter(pl.any_horizontal(cifras.is_not_null()))
        .sort(CLAVES)
    )
    if datos.is_empty() or datos.select(CLAVES).is_duplicated().any():
        raise ValueError("Gasto municipal sin capítulos o con claves repetidas")
    contenido = json.dumps(datos.rows(), separators=(",", ":"), allow_nan=False)
    return {
        "huella": hashlib.sha256(contenido.encode()).hexdigest(),
        "importes": sum(datos[c].count() for c in campos),
        "municipios": datos.filter(pl.col(campos[-1]).is_not_null())["codigo_ine"].n_unique(),
    }


def aplicar(fuente, registro, base):
    """El contraste de un año caduca por separado del de los demás.

    En los extractos antiguos no consta la huella de la descarga inicial. Se distingue
    el ZIP del segundo cotejo y nunca se reemplaza una huella de la primera descarga.
    """
    fuente.pop("cotejo_capitulos", None)
    archivos = [d for d in fuente.get("documentos", []) if not d.get("solo_contraste")]
    fuente["documentos"] = archivos
    if not base or not registro or not registro.get("ediciones"):
        return
    tabla = pl.read_parquet(base / "eell_capitulos.parquet")
    cantidad = importes = 0
    for ed in fuente.get("ediciones", []):
        tipo, anio = ed["tipo"], ed["anio"]
        nombre = f"{tipo}{anio}.zip"
        ref = registro["ediciones"].get(nombre)
        if (
            not ref
            or ed["url"] != ref["url"]
            or ed["avance"] != ref["avance"]
            or ed["municipios"] != ref["municipios"]
            or (ed.get("sha256") and ed["sha256"] != ref["sha256"])
        ):
            continue
        datos = tabla.filter(pl.col("anio") == anio)
        if datos.filter(pl.any_horizontal(pl.col(FASES[tipo]).is_not_null())).is_empty():
            continue
        cifras = resumen(datos, tipo)
        if any(cifras[k] != ref[k] for k in cifras):
            continue
        cantidad += 1
        importes += cifras["importes"]
        if not ed.get("sha256"):
            archivos.append(
                {
                    "archivo": nombre,
                    "url": ed["url"],
                    "fecha": registro["fecha"],
                    "sha256": ref["sha256"],
                    "solo_contraste": True,
                }
            )
    if cantidad:
        fuente["cotejo_capitulos"] = {
            "fecha": registro["fecha"],
            "ediciones": cantidad,
            "importes": importes,
        }
