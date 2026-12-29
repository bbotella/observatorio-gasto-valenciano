"""Ediciones manuales. La reconstrucción del portal no cambia su fecha de consulta."""

from __future__ import annotations

import datetime as dt
from urllib.parse import unquote

import polars as pl

from analysis.portal import (
    actividad_local,
    adac,
    alcaldias,
    ambulatoria,
    cobertura,
    control,
    convenios,
    convenios_bdns,
    fisabio,
    planifica_bdns,
    recursos,
    sociales,
)
from ingest import encomiendas, entidades_credito, publicidad_institucional
from ingest.sociales import PORTAL

FUENTES = {
    "escrutinio": (
        "Elecciones municipales · contraste de las actas de proclamación",
        "Junta Electoral Central · GVA · INE",
        "https://www.juntaelectoralcentral.es/",
    ),
    "convenios_registro": (
        "Registro de Convenios · consulta desde un euro",
        "GVA Oberta",
        encomiendas.REGISTRO,
    ),
    "convenios_ayudas": (
        "Convenios y concesiones · selección documental",
        "BDNS · GVA Oberta",
        "https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias",
    ),
    "encomiendas": (
        "Encomiendas de gestión · Registro de Convenios",
        "GVA Oberta",
        "https://gvaoberta.gva.es/es/comandes-de-gestio",
    ),
    "contratos_programa": (
        "Contratos programa y modificaciones",
        "Servicios Sociales · GVA",
        PORTAL,
    ),
    "adac": (
        "Agenda, viajes y obsequios · agregados",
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
    "registro_bancos": (
        "Entidades de crédito · selección para contratos y financiación política",
        "Banco de España",
        "https://www.bde.es/wbe/es/punto-informacion/contenidos/registros/registros-entidades/",
    ),
    "planifica_actos": (
        "Planifica · ampliación de obras y resoluciones",
        "Diputación de Alicante · BDNS",
        "https://www.infosubvenciones.es/bdnstrans/api/convocatorias?vpd=GE&numConv=688275",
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


def contrastar_encomiendas(datos, convenios):
    encomiendas.comprobar(datos)
    registros = pl.DataFrame([f for p in datos["paginas"] for f in p["filas"]])
    ids = convenios.select(
        "id",
        "numero_registro",
        "fecha_firma",
        centimos_convenio=(pl.col("importe") * 100).round().cast(pl.Int64),
    )
    return (
        registros.with_columns(
            anio=pl.col("fecha").str.to_date().dt.year(),
            importe=pl.col("centimos") / 100,
            url=pl.lit(encomiendas.REGISTRO + "?verDetalle=") + pl.col("id"),
            consulta=pl.lit(datos["consulta"]),
        )
        .join(ids, on="id", how="left", validate="1:1")
        .with_columns(
            contraste=pl.when(pl.col("centimos_convenio").is_null())
            .then(pl.lit("Sin ficha en la tabla de convenios"))
            .when(
                (pl.col("centimos_convenio") == pl.col("centimos"))
                & (pl.col("fecha_firma") == pl.col("fecha").str.to_date())
            )
            .then(pl.lit("Misma fecha e importe"))
            .otherwise(pl.lit("Revisar fecha o importe")),
            importe_convenio=pl.col("centimos_convenio") / 100,
        )
        .drop("centimos", "centimos_convenio")
        .sort("fecha", "id", descending=True)
    )


def publicar(base, previo, indice):
    """Los cruces requieren las fichas y referencias de esta misma publicación."""

    def guardar(clave, tablas):
        return control.publicar_grupo(base, tablas, previo.get(clave, {}).get("tablas", {}))

    cuentas = cobertura.preparar(base)
    altas, contraste, documentos = planifica_bdns.preparar(base)
    cruces = {
        "planifica_contraste": contraste,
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

    yield serie(
        "planifica_actos",
        documentos,
        altas["fecha"].min(),
        altas["fecha"].max(),
        altas.height,
        guardar("planifica_actos", {"planifica_ampliacion": altas}),
    )

    bancos, registros = entidades_credito.registro()
    t = pl.DataFrame(bancos)
    yield serie(
        "registro_bancos",
        registros,
        t["edicion"].min(),
        t["edicion"].max(),
        t.height,
        guardar("registro_bancos", {"registro_bancos": t}),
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
    yield resultado_electoral(base, previo)
    yield publicidad(base, previo.get("publicidad_gva", {}).get("tablas", {}))
    registro = control.leer(encomiendas.DESTINO)
    t, ds = convenios.registro(base, registro)
    cotejo = fisabio.cruzar(
        pl.read_parquet(base / "fisabio.parquet"),
        t,
        pl.read_parquet(base / "convenios_abiertos.parquet"),
    )
    indice["tablas"].update(
        control.publicar_grupo(
            base,
            {"fisabio_cruce": cotejo},
            {k: v for k, v in previo_indice.items() if k == "fisabio_cruce"},
        )
    )
    yield serie(
        "convenios_registro",
        ds,
        t["anio"].min(),
        t["anio"].max(),
        t.height,
        guardar(
            "convenios_registro",
            {
                "convenios_registro": t,
                "sanidad_convenios": ambulatoria.preparar(base, t, ds),
            },
        ),
    )
    ayudas, docs = convenios_bdns.preparar(base, t)
    yield serie(
        "convenios_ayudas",
        docs,
        ayudas["anio"].min(),
        ayudas["anio"].max(),
        ayudas.height,
        guardar("convenios_ayudas", {"convenios_ayudas": ayudas}),
    )
    t = contrastar_encomiendas(registro, t.with_columns(fecha_firma=pl.col("fecha").str.to_date()))
    ds = [
        documento(
            {**r, "consulta": registro["consulta"]}, f"Encomiendas {r['primero']}–{r['ultimo']}"
        )
        for r in registro["paginas"]
    ]
    yield serie(
        "encomiendas",
        ds,
        t["anio"].min(),
        t["anio"].max(),
        t.height,
        guardar("encomiendas", {"encomiendas": t}),
    )


def resultado_electoral(base, previo):
    censados = pl.read_parquet(base / "alcaldias.parquet", columns=["ine"])
    t, ds = alcaldias.actas(censados["ine"].unique())
    return serie(
        "escrutinio",
        ds,
        t["anio"].min(),
        t["anio"].max(),
        t.height,
        control.publicar_grupo(
            base, {"escrutinio": t}, previo.get("escrutinio", {}).get("tablas", {})
        ),
    )


CRUCES = {
    "planifica_contraste",
    "fisabio_cruce",
    "bdgel_invens",
    "actividad_entes",
    "cuentas_municipios",
    "hacienda_individual",
}
