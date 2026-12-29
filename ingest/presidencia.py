"""Presidencia de la Generalitat en el BOE. Sumarios diarios a partir del histórico."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from collections import defaultdict
from xml.etree import ElementTree

from ingest import altos_cargos, http
from ingest.publicos import coincide, escribir_json, recibo

API = "https://www.boe.es/datosabiertos/api/boe/sumario/"
PATRON = "presidencia-boe-*.json"
SEMILLAS = http.ROOT / "data/semillas/altos_cargos"
SIN_ACTOS = "boe-sin-actos.json"
DIA = dt.timedelta(days=1)


def historico():
    return [
        r
        for r in altos_cargos._leer_jsonl(SEMILLAS / "nombramientos.jsonl")
        if r["fuente"] == "BOE" and r["categoria"] == "presidente"
    ]


def _sin_edicion(r):
    """El BOE señala los días sin boletín en XML incluso si se pidió JSON."""
    if r.status_code not in (200, 404) or not r.content.lstrip().startswith(b"<"):
        return False
    raiz = ElementTree.fromstring(r.content)
    return (
        raiz.tag == "response"
        and raiz.findtext("status/code", "").strip() == "404"
        and raiz.findtext("status/text", "").strip() == "La información solicitada no existe"
    )


def consultar(d, dia):
    r = d._pedir(API + dia.strftime("%Y%m%d"), headers={"Accept": "application/json"})
    if _sin_edicion(r):
        return None, []
    r.raise_for_status()
    return r, altos_cargos.actos_boe(r.content, dia)


def guardar(d, dia, *, respuesta=None, corte=False):
    clave = dia.strftime("%Y%m%d")
    url = API + clave
    nombre = "presidencia-boe-" + ("corte" if corte else clave) + ".json"
    return d.archivo(
        nombre,
        url,
        dias=1 if corte else 365,
        obtener=lambda: (
            respuesta
            if respuesta is not None
            else d._pedir(url, headers={"Accept": "application/json"})
        ),
        validar=lambda path: altos_cargos.actos_boe(path.read_bytes(), dia),
    )


def _negativos(path):
    if not path.is_file():
        return {}
    datos = json.loads(path.read_bytes())
    for k, valor in datos.items():
        dt.date.fromisoformat(k)
        if valor is not None and not re.fullmatch("[0-9a-f]{64}", valor):
            raise ValueError("Huella de sumario incorrecta")
    return datos


def archivos(d):
    """Guarda los boletines con actos y el último publicado como evidencia del corte.

    Solo se saltan días cerrados sin nombramiento ni cese. Un error de red o de
    análisis interrumpe el grupo antes de mover el corte; el portal conserva su copia.
    """
    anteriores = defaultdict(set)
    for r in historico():
        dia = dt.date.fromisoformat(r["fecha_efecto"])
        anteriores[dia].add(r["signatura"])
    if not anteriores:
        raise ValueError("Falta el histórico inicial de Presidencia")
    rutas = []
    for dia, ids in sorted(anteriores.items()):
        if dia > d.hoy:
            break
        path = guardar(d, dia)
        if {r["signatura"] for r in altos_cargos.actos_boe(path.read_bytes(), dia)} != ids:
            raise ValueError("El BOE ya no reproduce el histórico de Presidencia")
        rutas.append(path)
    if d.hoy <= max(anteriores):
        return rutas

    # El sumario de hoy puede estar pendiente. También se consultan fines de
    # semana y festivos: se publican ediciones extraordinarias.
    ultimo = d.hoy
    for _ in range(7):
        final, actos = consultar(d, ultimo)
        if final is not None:
            break
        ultimo -= DIA
    else:
        raise ValueError("No hay sumarios recientes del BOE")
    if ultimo <= max(anteriores):
        return rutas

    cache = d.base / SIN_ACTOS
    cerrados = _negativos(SEMILLAS / SIN_ACTOS)
    nuevos = _negativos(cache)
    dia = max(anteriores) + DIA
    while dia < ultimo:
        clave = dia.isoformat()
        nombre = "presidencia-boe-" + dia.strftime("%Y%m%d") + ".json"
        if (d.base / nombre).is_file():
            rutas.append(guardar(d, dia))
        elif clave not in cerrados and clave not in nuevos:
            r, filas = consultar(d, dia)
            if filas:
                rutas.append(guardar(d, dia, respuesta=r))
            elif r is not None or dia < d.hoy - 7 * DIA:
                # Un 404 reciente se consulta de nuevo por si hay retraso del BOE.
                nuevos[clave] = hashlib.sha256(r.content).hexdigest() if r is not None else None
                if len(nuevos) % 30 == 0:
                    escribir_json(cache, nuevos)
        dia += DIA
    escribir_json(cache, nuevos)
    rutas.append(guardar(d, ultimo, respuesta=final, corte=not actos))
    return rutas


def leer(rutas):
    filas, dias = [], set()
    for path in rutas:
        meta = recibo(path)
        if not coincide(path, meta) or not re.fullmatch(re.escape(API) + r"\d{8}", meta["url"]):
            raise ValueError("Origen o huella de sumario no verificados")
        dia = dt.date.fromisoformat(meta["url"][-8:])
        if dia in dias:
            raise ValueError("Sumario repetido")
        dias.add(dia)
        eventos = altos_cargos.actos_boe(path.read_bytes(), dia)
        if not eventos and not path.name.endswith("-corte.json"):
            raise ValueError("Desapareció un acto del BOE")
        filas.extend(eventos)
    if len({r["signatura"] for r in filas}) != len(filas):
        raise ValueError("Real decreto repetido")
    return filas, max(dias)
