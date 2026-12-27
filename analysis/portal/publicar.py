"""Construye y comprueba la ampliación tras la salida ordinaria de analysis.export_site.

Prueba sin red sobre una copia de la web:
    uv run python -m analysis.portal.publicar --local --salida /tmp/portal
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import polars as pl

from analysis.portal import canales, compras, control, estudios, operaciones, perfiles, regimenes
from analysis.portal.catalogo import catalogo
from analysis.portal.comun import DATA, municipios, poblaciones
from analysis.portal.identidad import razones
from ingest.publicos import Descargas, recibo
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


def renovar(f, d, base, anterior, local):
    inicio = time.monotonic()
    try:
        rutas = f.archivos(d, local)
        recibos = [recibo(p) for p in rutas]
        huella = hashlib.sha256("".join(sorted(x["sha256"] for x in recibos)).encode()).hexdigest()
        tablas = f.procesar(rutas)
        if f.id == "compras_sanidad" and f.id in anterior.get("tablas", {}):
            tablas[f.id] = compras.historico(
                tablas[f.id], pl.read_parquet(base / (f.id + ".parquet"))
            )
        recuperadas = control.recuperar_saldos(base, tablas, anterior) if f.id == "saldo" else {}
        info = control.publicar_grupo(base, tablas, anterior.get("tablas", {}))
        clave = {
            "icv": "municipios_riesgo",
            "movimientos": "movimientos_mes",
            "caja": "caja_mes",
        }.get(f.id, next(iter(tablas)))
        principal = {k: v for k, v in info[clave].items() if k != "periodos"}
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
            "documentos": [
                {"url": r["url"], "fecha": r["fecha"], "archivo": p.name, "sha256": r["sha256"]}
                for p, r in zip(rutas, recibos, strict=True)
            ],
        }
        if recuperadas:
            res["historicas"] = recuperadas
            vistos = {d["sha256"] for d in res["documentos"]}
            res["documentos"].extend(
                d for d in anterior.get("documentos", []) if d["sha256"] not in vistos
            )
    except Exception as e:
        # No dejar que un fallo de la primera carga se confunda con una actualización parcial.
        if not anterior.get("tablas") or any(
            not (base / (nombre + ".parquet")).is_file() for nombre in anterior["tablas"]
        ):
            raise RuntimeError(f"No hay copia válida de {f.id}: {_causa(e)}") from e
        res = anterior | {"estado": "conservada", "aviso": _causa(e)}
        print(f"::warning::{f.nombre} · {_causa(e)} ({type(e).__name__})", flush=True)
    print(
        f"  {f.id} · {res['estado']} · {res['filas']} filas · {time.monotonic() - inicio:.1f} s",
        flush=True,
    )
    return res


def indices(con, base, nombres, anterior):
    operaciones.preparar(con)
    directorio = operaciones.indice(con, nombres)
    claves = [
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
        "compras_sanidad",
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
    resumen = {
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
        "compras_contraste": compras.contraste(con, tablas["compras_sanidad"]),
    }
    info = control.publicar_grupo(base, resumen, anterior.get("tablas", {}))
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
    if fiscalizacion := control.leer(DESTINO / META):
        fiscalizacion["estado"] = (
            "conservada"
            if "sindicatura" in avisos
            else "ok"
            if "sindicatura" in elegidas
            else "sin consultar"
        )
        if "sindicatura" in avisos:
            fiscalizacion["aviso"] = (
                "Se han utilizado los informes de la última revisión verificada"
            )
        fuentes.append(fiscalizacion)
    d = Descargas()
    try:
        with connect(read_only=True) as con:
            nombres = razones(con)
            for f in catalogo(municipios(), poblaciones(), nombres):
                anterior = previo.get(f.id, {})
                if not red and anterior:
                    fuentes.append(anterior)
                    continue
                fuentes.append(renovar(f, d, base, anterior, local))
            if not solo_series:
                fuentes.append(indices(con, base, nombres, previo.get("indices", {})))
    finally:
        d.sesion.close()
    control.publicar_estado(base, viejo, fuentes, dia, avisos)
    return [s["id"] for s in fuentes if s["estado"] == "conservada" and s["id"] not in avisos]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--salida", type=Path, required=True)
    ap.add_argument(
        "--local", action="store_true", help="Leer descargas previas, sin solicitar red"
    )
    ap.add_argument("--solo-series", action="store_true")
    args = ap.parse_args()
    construir(args.salida, local=args.local, solo_series=args.solo_series)
