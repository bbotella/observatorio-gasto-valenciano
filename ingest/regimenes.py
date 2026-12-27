"""Regímenes de las concesiones y planes estratégicos publicados en el SNPSAP."""

from __future__ import annotations

import json
import time
from urllib.parse import urlencode

from ingest import bdns
from ingest.publicos import Descargas
from pipeline.periodos import PRIMER_ANIO

REGIMENES = {"ayudasestado": "Ayudas de Estado", "minimis": "De minimis"}
PES = "planesestrategicos"
API = bdns.BASE


def recurso(d, nombre, url, dias):
    # La BDNS devuelve a veces una página de mantenimiento con HTTP 200.
    # Respetar una pausa antes de repetir y no aceptar nunca ese HTML como dato.
    for pausa in (30, 90, None):
        try:
            return d.archivo(nombre, url, dias=dias)
        except ValueError as exc:
            if pausa is None or "HTML" not in str(exc):
                raise
            time.sleep(pausa)


def arbol(d, agrupado=False):
    recurso = "organos/agrupacion" if agrupado else "organos"
    prefijo = "agrupa" if agrupado else "org-pes"
    return [
        d.archivo(f"{prefijo}-{tipo}.json", f"{API}/{recurso}?vpd=GE&idAdmon={tipo}", dias=7)
        for tipo in "ALO"
    ]


def paginar(d: Descargas, vista, prefijo, params, dias=7):
    total = None
    n = 0
    i = 0
    while True:
        url = (
            API
            + "/"
            + vista
            + "/busqueda?"
            + urlencode({"page": i, "pageSize": 500 if vista == PES else 5000, **params})
        )
        p = recurso(d, f"{prefijo}-{i:03}.json", url, dias=dias)
        res = json.loads(p.read_bytes())
        if total is None:
            total = res["totalElements"]
        if res["number"] != i or res["totalElements"] != total:
            raise ValueError(f"El total de {vista} cambió durante la lectura")
        yield p
        n += len(res["content"])
        if res["last"]:
            if n != total:
                raise ValueError(f"Faltan registros en {vista}")
            break
        if not res["content"] or n >= total:
            raise ValueError(f"Paginación no reconocida en {vista}")
        i += 1


def regimen(d: Descargas, vista, tipos="ALO"):
    paths = arbol(d)
    organos = bdns.parse_organos_cv(*[json.loads(p.read_bytes()) for p in paths])
    for tipo in tipos:
        ids = sorted({o.id for o in organos if o.tipo == tipo})
        if not ids:
            raise ValueError("Árbol de órganos vacío")
        for j, lote in enumerate(bdns._lotes(ids, bdns.ORGANOS_POR_PETICION)):
            # El identificador de concesión es ordenable en ayudas de Estado.
            # En minimis la ordenación más estable disponible es la fecha de registro.
            orden = "codConcesion" if vista == "ayudasestado" else "fechaRegistro"
            params = {
                "vpd": "GE",
                "tipoAdministracion": tipo,
                "organos": ",".join(map(str, lote)),
                "order": orden,
                "direccion": "asc",
                "fechaDesde": f"01/01/{PRIMER_ANIO}",
            }
            paths.extend(paginar(d, vista, f"reg-{vista}-{tipo}{j:02}", params))
    return paths


def ambitos(arboles):
    a, locales, o = arboles
    return {
        "A": {r["id"]: r["descripcion"] for r in a if r["descripcion"] == "COMUNITAT VALENCIANA"},
        "L": {
            m["id"]: m["descripcion"]
            for p in locales
            if any(k in p["descripcion"] for k in bdns.PROVINCIAS_CV)
            for m in p["children"]
        },
        "O": {
            r["id"]: r["descripcion"]
            for r in o
            if r["descripcion"].startswith(bdns.OTROS_CV_PATRONES)
        },
    }


def planes(d):
    # La búsqueda de planes exige el árbol de agrupaciones. El árbol de órganos
    # de concesiones devuelve una lista vacía con HTTP 200 para esta consulta.
    paths = arbol(d, True)
    fichas = set()
    for tipo, identificadores in ambitos([json.loads(p.read_bytes()) for p in paths]).items():
        if not identificadores:
            raise ValueError("No hay ámbitos para planes de la Comunitat")
        for j, lote in enumerate(bdns._lotes(sorted(identificadores), 40)):
            params = {"tipoAdministracion": tipo, "organos": ",".join(lote)}
            for path in paginar(d, PES, f"indice-pes-{tipo}{j:02}", params, dias=14):
                paths.append(path)
                fichas.update(r["id"] for r in json.loads(path.read_bytes())["content"])
    for identificador in sorted(fichas, reverse=True):
        paths.append(
            recurso(
                d, f"plan-pes-{identificador}.json", f"{API}/{PES}?idPES={identificador}", dias=28
            )
        )
    return paths
