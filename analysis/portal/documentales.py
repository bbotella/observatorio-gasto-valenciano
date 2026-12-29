"""Ediciones manuales. La reconstrucción del portal no cambia su fecha de consulta."""

from __future__ import annotations

import datetime as dt
from urllib.parse import unquote

import polars as pl

from analysis.portal import actividad_local, adac, cobertura, control, recursos, sociales
from ingest import publicidad_institucional
from ingest.sociales import PORTAL

FUENTES = {
    "contratos_programa": (
        "Contratos programa y modificaciones",
        "Servicios Sociales · GVA",
        PORTAL,
    ),
    "adac": (
        "Viajes y obsequios · agregados",
        "GVA Oberta",
        "https://gvaoberta.gva.es/es/viajes/buscador",
    ),
    "publicidad_gva": (
        "Publicidad institucional · informes y archivo",
        "GVA Oberta",
        "https://gvaoberta.gva.es/es/publicidad-y-promocion-institucional",
    ),
    "tacrc": (
        "Recursos de contratación · selección",
        "TACRC",
        "https://www.hacienda.gob.es/es-ES/Areas%20Tematicas/Contratacion/TACRC/Paginas/Resoluciones.aspx",
    ),
    "expedientes_locales": (
        "Presupuestos y cierres locales · selección",
        "Boletines y cuentas locales",
        "https://www.rendiciondecuentas.es/",
    ),
}


def documento(r, archivo):
    return {
        "archivo": archivo,
        "url": r["url"],
        "sha256": r.get("huella", r.get("sha256")),
        "fecha": r["consulta"],
    }


def serie(clave, docs, desde, hasta, n, tablas):
    nombre, organismo, url = FUENTES[clave]
    for d in docs:
        control.comprobar_documento(d)
        dt.date.fromisoformat(d["fecha"])
    ultima = max(d["fecha"] for d in docs)
    return {
        "id": clave,
        "nombre": nombre,
        "organismo": organismo,
        "url": url,
        "desde": str(desde),
        "hasta": str(hasta),
        "filas": n,
        "estado": control.situacion({}, ultima == dt.date.today().isoformat(), False),
        "manual": True,
        "verificado": ultima,
        "documentos": docs,
        "huella": control.identidad_documentos(docs),
        "tablas": tablas,
    }


def publicidad(base, anterior):
    docs = []
    ediciones = publicidad_institucional.SEMILLAS
    importes = {}
    for p in sorted(ediciones.glob("20??.json")):
        d = control.leer(p)
        for f in d["informes"]:
            docs.append(documento({**f, "consulta": d["fecha"]}, f["fichero"]))
            importes[f["url"]] = (int(p.stem), f["filas"], f["centimos"])
    acciones = pl.read_parquet(base / "pi_acciones.parquet")
    medios = pl.read_parquet(base / "pi_medios.parquet")
    campos = ["url", "anio", "pagina", "importe"]
    datos = pl.concat(
        [acciones.select(campos), medios.select(campos)],
        how="vertical_relaxed",
    ).filter(pl.col("url").is_not_null())
    vistos = datos.group_by("url", "anio").agg(
        pl.len(), (pl.col("importe") * 100).round().cast(pl.Int64).sum()
    )
    if (
        len(importes) != len(docs)
        or vistos.height != len(importes)
        or datos["pagina"].null_count()
        or datos["pagina"].min() < 1
        or {url: (a, n, c) for url, a, n, c in vistos.iter_rows()} != importes
    ):
        raise ValueError("La publicidad publicada difiere del cotejo de los originales")
    archivo = pl.DataFrame(control.leer(ediciones.parent / "archivo_publicidad.json"))
    if (
        archivo["url"].n_unique() != archivo.height
        or archivo["carpeta"].max() >= datos["anio"].min()
    ):
        raise ValueError("Revisar el archivo de publicidad anterior a la serie")
    for r in archivo.iter_rows(named=True):
        docs.append(documento(r, f"{r['carpeta']} · {r['titulo']}.{r['formato'].lower()}"))
    tablas = {"pi_acciones": control.cobertura(acciones), "pi_medios": control.cobertura(medios)}
    for k, info in tablas.items():
        control.comprobar(info, anterior.get(k, {}), k)
    tablas["pi_archivo"] = control.guardar(
        base / "pi_archivo.parquet", archivo, anterior.get("pi_archivo")
    )
    return serie(
        "publicidad_gva",
        docs,
        archivo["carpeta"].min(),
        datos["anio"].max(),
        datos.height + archivo.height,
        tablas,
    )


def publicar(base, previo, indice):
    """Los cruces requieren las fichas y referencias de esta misma publicación."""

    def guardar(clave, tablas):
        return control.publicar_grupo(base, tablas, previo.get(clave, {}).get("tablas", {}))

    cuentas = cobertura.preparar(base)
    cruces = {
        **actividad_local.preparar(base),
        "cuentas_municipios": cuentas.pop("cuentas_municipios"),
        "hacienda_individual": cuentas.pop("hacienda_individual"),
    }
    # Se validan junto a los índices ordinarios pero después de publicar las fichas.
    previo_indice = previo.get("indices", {}).get("tablas", {})
    indice["tablas"].update(
        control.publicar_grupo(
            base, cruces, {k: v for k, v in previo_indice.items() if k in cruces}
        )
    )

    t = cuentas["documentos_municipales"]
    ds = [documento(r, f"{r['fase']} · {r['ine']} · {r['anio']}") for r in t.iter_rows(named=True)]
    yield serie(
        "expedientes_locales",
        ds,
        t["anio"].min(),
        t["anio"].max(),
        t.height,
        guardar("expedientes_locales", cuentas),
    )

    programas = sociales.preparar(base)
    t = programas["programa_documentos"]
    ds = [
        documento(r, r["tipo"] + " · " + unquote(r["url"].rsplit("/", 1)[1]).strip())
        for r in t.iter_rows(named=True)
    ]
    yield serie(
        "contratos_programa",
        ds,
        t["inicio"].min(),
        t["fin"].max(),
        t.height,
        guardar("contratos_programa", programas),
    )
    t = recursos.preparar(base)
    ds = [documento(r, "Resolución " + r["resolucion"]) for r in t.iter_rows(named=True)]
    yield serie(
        "tacrc", ds, t["anio"].min(), t["anio"].max(), t.height, guardar("tacrc", {"recursos": t})
    )
    t, ds = adac.preparar()
    yield serie(
        "adac",
        ds,
        t["anio"].min(),
        t["anio"].max(),
        t["registros"].sum(),
        guardar("adac", {"adac": t}),
    )
    yield publicidad(base, previo.get("publicidad_gva", {}).get("tablas", {}))


CRUCES = {"bdgel_invens", "actividad_entes", "cuentas_municipios", "hacienda_individual"}
