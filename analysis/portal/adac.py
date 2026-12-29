"""Publica las series de actividad de altos cargos a la escala de cada fuente."""

from __future__ import annotations

import datetime as dt
import json
import re
from urllib.parse import urlsplit

import polars as pl

from analysis.portal.comun import unico
from ingest.adac import DESTINO, organismo

COSTES = ("coste", "transporte", "alojamiento", "manutencion", "otros")
MARCAS = ("marca_actividades", "marca_viajes", "marca_obsequios")
RECUENTOS = ("con_coste", "discordantes", "recibidos", "entregados", *MARCAS)


def preparar(ruta=DESTINO):
    d = json.loads(ruta.read_bytes())
    edicion = d["consulta"]
    filas, documentos = [], []
    for f in d["archivos"]:
        tema, leg = f["tema"], f["legislatura"]
        u = urlsplit(f["url"])
        if (
            u.scheme != "https"
            or u.netloc != "gvaoberta.gva.es"
            or not (u.path.startswith("/documents/") or u.path == f"/es/{tema}/buscador")
            or tema not in ("viajes", "obsequios", "agenda")
            or not re.fullmatch("[IVXL]+", leg)
            or not re.fullmatch("[a-f0-9]{64}", f["sha256"])
            or sum(v["registros"] for v in f["datos"]) != f["registros"]
        ):
            raise ValueError("Edición de ADAC no identificada o incompleta")
        documentos.append(
            dict(archivo=f"{tema.title()} · {leg}", url=f["url"], sha256=f["sha256"], fecha=edicion)
        )
        for fila in f["datos"]:
            n = fila["registros"]
            if (
                n < 1
                or not 0 <= fila["repetidas"] < n
                or fila["unidad"] not in {"Registros", "Líneas de gasto"}
                or dt.date.fromisoformat(fila["desde"]).year != fila["anio"]
                or dt.date.fromisoformat(fila["hasta"]).year != fila["anio"]
                or not fila["desde"] <= fila["hasta"] <= edicion
                or any(not 0 <= fila[k] <= n for k in RECUENTOS if k in fila)
                or any(
                    (k in fila) != (tema == "agenda" and u.path.endswith("/buscador"))
                    for k in MARCAS
                )
                or ("recibidos" in fila and fila["recibidos"] + fila["entregados"] != n)
                or ("coste" in fila and (not 0 < fila["con_coste"] <= n or tema != "viajes"))
                or (
                    "coste" in fila
                    and fila["unidad"] == "Líneas de gasto"
                    and sum(fila.get(c, 0) for c in COSTES[1:]) != fila["coste"]
                )
            ):
                raise ValueError("Control de líneas o desglose incorrecto en ADAC")
            filas.append(
                {
                    "tema": tema,
                    "legislatura": leg,
                    "consulta": edicion,
                    "url": f["url"],
                    "entidad": organismo(fila["entidad"]) if fila["entidad"] else None,
                    **{
                        k: fila[k]
                        for k in ("anio", "unidad", "registros", "repetidas", "desde", "hasta")
                    },
                    **{k: fila.get(k) for k in RECUENTOS},
                    **{k: fila[k] / 100 if k in fila else None for k in COSTES},
                }
            )
    t = unico(
        pl.DataFrame(filas, infer_schema_length=None), "tema", "legislatura", "anio", "entidad"
    )
    return t, documentos
