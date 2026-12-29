"""Construye y comprueba la ampliación tras la salida ordinaria de analysis.export_site.

Prueba sin red sobre una copia de la web:
    uv run python -m analysis.portal.publicar --local --salida /tmp/portal
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import polars as pl

from analysis.portal import (
    campanas,
    canales,
    compradores,
    compras,
    control,
    dana_estado,
    documentales,
    estudios,
    feder,
    fondos,
    operaciones,
    perfiles,
    regimenes,
    resoluciones,
    transferencias,
)
from analysis.portal.catalogo import catalogo
from analysis.portal.comun import DATA, municipios, poblaciones
from analysis.portal.identidad import razones
from ingest import cuentas_locales
from ingest.publicos import Descargas, escribir_json, recibo
from ingest.semilla_fiscalizacion import DESTINO, META
from warehouse.build import connect


def _causa(error):
    if isinstance(error, control.PerdidaCobertura):
        return str(error)
    if isinstance(error, httpx.HTTPStatusError):
        return f"Respuesta HTTP {error.response.status_code}"
    if isinstance(error, httpx.TransportError):
        return "Sin conexión con el organismo"
    if isinstance(error, (KeyError, IndexError, pl.exceptions.PolarsError)):
        return "Estructura o tipos de datos inesperados"
    if isinstance(error, ValueError):
        return "Revisar el formato, la cobertura o los totales"
    return "Error de procesamiento"


# Columnas de las que dependen los cruces. En una actualización parcial hay que
# regenerar una serie si su última versión aún no exportaba el esquema necesario.
REQUISITOS = {
    "caja": {"caja_expedientes": {"expediente", "nif", "fila_csv"}},
    "fcm": {
        "fcm": {
            "recepcion",
            "programa",
            "presupuesto_bdns",
            "credito",
            "pag_credito",
            "dos_pagos",
            "archivo_bdns",
        },
    },
    "movimientos": {
        "transferencias_aa": {"anio", "mes", "centro", "nif", "fecha", "apuntes", "centimos"},
        "apuntes_primaria": {"anio", "mes", "nif", "fecha", "apuntes", "centimos", "url"},
        "creditos_aa": {
            "anio",
            "centro",
            "programa",
            "acumulado",
            "inicial",
            "definitivo",
            "obligaciones",
            "pagos_nefis",
        },
    },
}


def reutilizable(base, fuente, anterior, *, elegidas=()):
    if fuente in elegidas:
        return False
    tablas = anterior.get("tablas", {})
    if not tablas or any(not (base / (nombre + ".parquet")).is_file() for nombre in tablas):
        return False
    return all(
        nombre in tablas and columnas.issubset(pl.read_parquet_schema(base / (nombre + ".parquet")))
        for nombre, columnas in REQUISITOS.get(fuente, {}).items()
    )


def renovar(f, d, base, anterior, local):
    inicio = time.monotonic()
    try:
        rutas = f.archivos(d, local)
        recibos = [recibo(p) for p in rutas]
        documentos = [
            {"url": r["url"], "fecha": r["fecha"], "archivo": p.name, "sha256": r["sha256"]}
            | cuentas_locales.contenido(p)
            for p, r in zip(rutas, recibos, strict=True)
        ]
        firmas = [control.huella_documento(r) for r in documentos]
        huella = hashlib.sha256("".join(sorted(firmas)).encode()).hexdigest()
        tablas = f.procesar(rutas)
        if f.id == "compras_sanidad" and f.id in anterior.get("tablas", {}):
            tablas[f.id] = compras.historico(
                tablas[f.id], pl.read_parquet(base / (f.id + ".parquet"))
            )
        if f.id == "compradores":
            path = base / "compradores_historial.parquet"
            tablas["compradores_historial"] = compradores.historial(
                tablas[f.id], pl.read_parquet(path) if path.exists() else None
            )
        archivos = {}
        prefijo = "fcm-"
        if f.id == "dana_estado":
            prefijo = "dana-age-"
            path = base / "dana_estado.parquet"
            fechas = {
                doc["archivo"][len(prefijo) : -5]: doc["fecha"]
                for doc in anterior.get("documentos", [])
                if re.fullmatch(r"dana-age-\d+\.json", doc["archivo"])
            }
            archivos = dana_estado.contraste(
                tablas, pl.read_parquet(path) if path.exists() else None, fechas, d.hoy
            )
        if f.id == "fcm":
            path = base / "fcm.parquet"
            anterior_fcm = pl.read_parquet(path) if path.exists() else None
            fechas = {
                doc["archivo"][4:-5]: doc["fecha"]
                for doc in anterior.get("documentos", [])
                if re.fullmatch(r"fcm-\d+\.json", doc["archivo"])
            }
            tablas["fcm"], archivos = fondos.conservar_bdns(
                tablas["fcm"], anterior_fcm, fechas, d.hoy
            )
        recuperadas = control.recuperar_saldos(base, tablas, anterior) if f.id == "saldo" else {}
        info = control.publicar_grupo(base, tablas, anterior.get("tablas", {}))
        clave = {
            "icv": "municipios_riesgo",
            "movimientos": "movimientos_mes",
            "caja": "caja_mes",
        }.get(f.id, next(iter(tablas)))
        principal = {
            k: v
            for k, v in info[clave].items()
            if k not in {"periodos", "apuntes_por_periodo", "trimestres"}
        }
        res = {
            "id": f.id,
            "nombre": f.nombre,
            "organismo": f.organismo,
            "url": f.url,
            "estado": "ok",
            "verificado": max(x["fecha"] for x in recibos),
            "huella": huella,
            "tablas": info,
            **principal,
            "documentos": documentos,
        }
        if aviso := getattr(d, "avisos_indice", {}).get(f.url):
            res.update(estado="parcial", aviso=aviso)
        if archivos:
            res["archivo_bdns"] = archivos
            res["documentos"].extend(
                d
                for d in anterior.get("documentos", [])
                if d["archivo"].startswith(prefijo)
                and d["fecha"] == archivos.get(d["archivo"][len(prefijo) : -5])
            )
        if recuperadas:
            res["historicas"] = recuperadas
            vistos = {d["sha256"] for d in res["documentos"]}
            res["documentos"].extend(
                d for d in anterior.get("documentos", []) if d["sha256"] not in vistos
            )
    except Exception as e:
        # No dejar que un fallo de la primera carga se confunda con una actualización parcial.
        if not reutilizable(base, f.id, anterior):
            raise RuntimeError(f"No hay copia válida de {f.id}: {_causa(e)}") from e
        res = anterior | {"estado": "conservada", "aviso": _causa(e)}
        tb = e.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        donde = f"{Path(tb.tb_frame.f_code.co_filename).name}#{tb.tb_lineno}"
        print(f"::warning::{f.nombre} · {_causa(e)} ({type(e).__name__} · {donde})", flush=True)
    print(
        f"  {f.id} · {res['estado']} · {res['filas']} filas · {time.monotonic() - inicio:.1f} s",
        flush=True,
    )
    return res


def indices(con, base, nombres, anterior):
    operaciones.preparar(con)
    directorio = operaciones.indice(con, nombres)
    claves = [
        "fcm",
        "dogv_fcm",
        "dogv_asignaciones",
        "transferencias_aa",
        "creditos_aa",
        "deporte_registro",
        "docentes_titulares",
        "cooperativas",
        "laborales",
        "asociaciones_vinculos",
        "cooperacion",
        "gobierno_municipal",
        "partidos_proveedores_contratistas",
        "partidos_instrumentales_comunicacion",
        "ligate",
        "torrent",
        "vlc_nominativas",
        "encargos_alicante",
        "emp",
        "cpm",
        "campanas_alc",
        "compradores",
        "compras_sanidad",
        "cohesion",
        "feder_operaciones",
        "feder_beneficiarios",
        "fse_mas",
        "cordis",
        "ayudasestado",
        "minimis",
    ]
    tablas = {}
    for clave in claves:
        path = base / (clave + ".parquet")
        if not path.exists():
            path = DATA / path.name
        if path.exists():
            tablas[clave] = pl.read_parquet(path)
    etiquetas = estudios.clasificar(con, nombres, tablas)
    # Los nombres son de personas jurídicas y han pasado el control de univocidad.
    # Incluir también entidades conocidas solo por directorio o pagos.
    extras = (
        nombres.sort(["veces", "nombre"], descending=[True, False])
        .unique("nif", keep="first")
        .select("nif", "nombre")
        .join(directorio, on="nif", how="anti")
    )
    directorio = pl.concat([directorio, extras], how="diagonal")
    directorio = regimenes.directorio_ampliado(directorio, tablas)
    if "feder_beneficiarios" in tablas:
        directorio = feder.directorio(directorio, tablas["feder_beneficiarios"])
    historia = base / "revisiones_fcm.parquet"
    resumen = {
        "revisiones_fcm": fondos.revisiones(
            tablas["fcm"], pl.read_parquet(historia) if historia.exists() else None, dt.date.today()
        ),
        "directorio": directorio,
        "organismos": estudios.organismos(con),
        "financiacion_convocatorias": estudios.europeas(con),
        "convocatorias_gva": estudios.ayudas_concedidas(con),
        "dependencia": estudios.concentracion(con),
        "sectores": estudios.sectores(con, etiquetas),
        "alternancia": estudios.comparativa_gobierno(con, tablas["gobierno_municipal"]),
        "contraste_local": perfiles.cruzar(con, tablas["torrent"], tablas["ligate"]),
        "nominativas_bdns": perfiles.nominativas(con, tablas["vlc_nominativas"]),
        "encargos_contraste": canales.alicante(tablas["encargos_alicante"], tablas["emp"]),
        "regimen_contraste": regimenes.contrastar(con, tablas),
        "campanas_alc_contraste": campanas.contratos(con, tablas["campanas_alc"]),
        **resoluciones.enlazar(tablas["dogv_fcm"], tablas["dogv_asignaciones"], tablas["fcm"]),
        "seguimiento_fcm": transferencias.cotejar(
            tablas["fcm"], tablas["transferencias_aa"], tablas["creditos_aa"]
        ),
        "compradores_actividad": compradores.actividad(con, tablas["compradores"]),
        "compras_contraste": compras.contraste(con, tablas["compras_sanidad"]),
    }
    normales = {k: v for k, v in anterior.get("tablas", {}).items() if k not in documentales.CRUCES}
    info = control.publicar_grupo(base, resumen, normales)
    operaciones.preparar_expedientes(con, tablas)
    filas = {"ficha": 0, "referencias": 0}
    with TemporaryDirectory(dir=base) as tmp:
        for i in range(operaciones.PARTES):
            for clave, fn in (
                ("ficha", operaciones.ficha),
                ("referencias", operaciones.expedientes),
            ):
                f = fn(con, i)
                control.guardar(Path(tmp) / f"{clave}_{i:02d}.parquet", f)
                filas[clave] += f.height
        esperado = sum(directorio["n_" + tipo.lower()].sum() for tipo in operaciones.FUENTES)
        if filas["ficha"] != esperado:
            raise ValueError(f"No cuadran los índices por entidad ({filas['ficha']} de {esperado})")
        for clave, n in filas.items():
            if n < anterior.get(clave, 0) * 0.95:
                raise ValueError("Pérdida de cobertura en " + clave)
        for path in Path(tmp).iterdir():
            path.replace(base / path.name)
    print(
        f"  {directorio.height} entidades, {filas['ficha']} operaciones, "
        f"{filas['referencias']} referencias",
        flush=True,
    )
    return {
        "id": "indices",
        "nombre": "Buscador y fichas de personas jurídicas",
        "organismo": "Observatorio",
        "url": "explorar",
        "estado": "ok",
        "verificado": dt.date.today().isoformat(),
        "filas": directorio.height,
        "tablas": info,
        **filas,
    }


def portada(base, fuentes):
    """Un solo JSON de vista previa. La portada no necesita cargar un lector de Parquet."""

    def tabla(nombre):
        archivo = base / (nombre + ".parquet")
        return pl.read_parquet(archivo if archivo.exists() else DATA / archivo.name)

    geo = tabla("municipios_mapa").select("ine", "d", "ancho", "alto", "x", "y")
    nombres = tabla("eell_entidades").select(ine="codigo_ine", nombre="nombre")
    caps = tabla("eell_capitulos").filter(
        pl.col("reconocido").is_not_null() & (pl.col("poblacion") > 0)
    )
    anio = caps["anio"].max()
    gastos = (
        caps.filter(pl.col("anio") == anio)
        .group_by("codigo_ine")
        .agg((pl.col("reconocido").sum().round(2) / pl.col("poblacion").first()).alias("valor"))
        .rename({"codigo_ine": "ine"})
    )
    municipios = (
        nombres.join(geo, on="ine", validate="1:1")
        .join(gastos, on="ine", how="left", validate="1:1")
        .sort("ine")
    )
    if municipios.height != nombres.height or municipios.height != geo.height or not gastos.height:
        raise ValueError("No cuadra la base de municipios de portada")
    ediciones = next(f for f in fuentes if f["id"] == "eell").get("ediciones", [])
    avance = next(
        (e["avance"] for e in ediciones if e["anio"] == anio and e["tipo"] == "Liquidaciones"), None
    )
    escribir_json(
        base / "portada.json",
        {
            "anio": anio,
            "avance": avance,
            "municipios": municipios.to_dicts(),
            "con_datos": gastos.height,
            "avisos": sum(s["estado"] in ("parcial", "conservada") for s in fuentes),
        },
    )


def construir(base, local=False, elegidas=(), avisos=(), solo_series=False, red=True, antes=None):
    base.mkdir(exist_ok=True, parents=True)
    dia = dt.date.today().isoformat()
    viejo = control.leer(base / "estado.json")
    previo = {s["id"]: s for s in viejo.get("fuentes", [])}
    resumen = control.leer(DATA / "resumen.json")
    if antes:
        control.proteger_resumen(antes, resumen)
        if not previo:
            anteriores = list(control.basicas(antes, {}, [], []))
            viejo = {"fuentes": anteriores}
            previo = {s["id"]: s for s in anteriores}
    fuentes = list(control.basicas(resumen, previo, avisos, elegidas))
    fuentes.extend(control.series_dotaciones("dotaciones" in elegidas))
    if fiscalizacion := control.leer(DESTINO / META):
        fiscalizacion["estado"] = control.situacion(
            previo.get("sindicatura", {}),
            "sindicatura" in elegidas,
            "sindicatura" in avisos,
            "conservada",
        )
        if fiscalizacion["estado"] == "conservada":
            fiscalizacion["aviso"] = (
                "Se han utilizado los informes de la última revisión verificada"
            )
        fuentes.append(fiscalizacion)
    d = Descargas()
    try:
        with connect(read_only=True) as con:
            nombres = razones(con)
            for f in catalogo(municipios(), poblaciones(), nombres, con, base=base, previo=previo):
                anterior = previo.get(f.id, {})
                if not red and reutilizable(base, f.id, anterior, elegidas=elegidas):
                    fuentes.append(anterior | {"estado": control.situacion(anterior, False, False)})
                    continue
                fuentes.append(renovar(f, d, base, anterior, local))
            if not solo_series:
                fuentes.append(indices(con, base, nombres, previo.get("indices", {})))
                fuentes.extend(documentales.publicar(base, previo, fuentes[-1]))
                portada(base, fuentes)
    finally:
        d.sesion.close()
    control.publicar_estado(base, viejo, fuentes, dia, avisos)
    return [
        s["id"]
        for s in fuentes
        if s["estado"] == "conservada"
        and s["id"] not in avisos
        and not s["id"].startswith("dotaciones_")
    ]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--salida", type=Path, required=True)
    ap.add_argument(
        "--local", action="store_true", help="Leer descargas previas, sin solicitar red"
    )
    ap.add_argument("--solo-series", action="store_true")
    args = ap.parse_args()
    construir(args.salida, local=args.local, solo_series=args.solo_series)
