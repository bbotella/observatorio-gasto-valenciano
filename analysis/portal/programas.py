"""Cohesión 2021–2027. Cada comunicación es acumulada y tiene su propio plan."""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter, defaultdict
from decimal import Decimal

import polars as pl

from ingest.europa import COSTE, GASTO, INFORMES, REGIONALES

IMPORTES = {
    "total_amount": "previsto",
    "eu_amount": "previsto_ue",
    COSTE: "seleccionado",
    GASTO: "declarado",
    "total_eligible_cost": "seleccionado",
    "total_eligible_expend": "declarado",
}
CAMPOS = ["cci", "periodo", "eje", "objetivo", "campo"]
ENVIOS = ["cci", "periodo", "comunicacion"]


def _centimos(valor):
    n = Decimal(valor) * 100
    if not n.is_finite() or n != int(n):
        raise ValueError("Cuantía del programa sin precisión de céntimos")
    return int(n)


def _leer(archivos, nombre):
    _, campos, _, importes = INFORMES[nombre]

    def clave(r):
        return tuple(r[k] for k in campos.split(","))

    def importes_fila(r):
        return {IMPORTES[k]: _centimos(r[k]) for k in importes}

    def cargar(sufijo):
        return json.loads(archivos["cohesion-ue-" + nombre + sufijo].read_bytes())

    controles = cargar("-control")
    esperados = {clave(r): dict(importes_fila(r), apuntes=int(r["filas"])) for r in controles}
    if len(esperados) != len(controles) or {k[0] for k in esperados} != REGIONALES.keys():
        raise ValueError("Control de programas incompleto o repetido")
    totales = defaultdict(Counter)
    filas = []
    for r in cargar(""):
        fondo = REGIONALES[r["cci"]]
        codigo = {"FEDER": "ERDF", "FSE+": "ESF" if nombre == "territorio" else "ESF+"}[fondo]
        if r["ms"] != "ES" or r["fund"] != codigo:
            raise ValueError("El programa no corresponde al fondo")
        cantidades = dict(importes_fila(r), apuntes=1)
        totales[clave(r)].update(cantidades)
        filas.append(_fila(nombre, r, fondo) | cantidades)
    if dict(totales) != esperados:
        raise ValueError("Recuento o sumas distintos al control europeo")

    # Asistencia técnica a tanto alzado (999) puede repetirse una vez por
    # intervención. Conservar todas sus fracciones, incluso si son idénticas.
    medidas = [IMPORTES[k] for k in importes] + ["apuntes"]
    t = pl.DataFrame(filas)
    claves = [k for k in t.columns if k not in medidas]
    t = t.group_by(claves).agg(pl.col(medidas).sum()).sort(claves)
    if nombre != "territorio":
        cortes = ["cci"] if nombre == "plan" else ["cci", "periodo"]
        if t.select(*cortes, "version", "corte").unique().select(cortes).is_duplicated().any():
            raise ValueError("Planes incompatibles para un mismo programa y corte")
        if t.filter((pl.col("campo") != "999") & (pl.col("apuntes") > 1)).height:
            raise ValueError("Hay intervenciones duplicadas")
        if t.select([c for c in CAMPOS if c in t.columns]).is_duplicated().any():
            raise ValueError("Se mezclan versiones de un mismo corte")
    return t


def _fila(nombre, r, fondo):
    f = {"cci": r["cci"], "fondo": fondo}
    if nombre != "plan":
        ciclo = r["tod_cycle"]
        fecha = dt.datetime.strptime(ciclo, "%Y%m").date()
        if fecha.strftime("%Y%m") != ciclo:
            raise ValueError("Corte de comunicación inválido")
        version = r["tod_url" if nombre == "territorio" else "tod_reference_version"]
        if version.split(".")[0] != ciclo:
            raise ValueError("La versión de la comunicación no coincide con su corte")
        f.update(
            anio=fecha.year,
            mes=fecha.month,
            periodo=ciclo[:4] + "-" + ciclo[4:],
            comunicacion=version.removesuffix(".0"),
        )
    if nombre == "territorio":
        if r["location_code"] not in {"ES52", "ES521", "ES522", "ES523"}:
            raise ValueError("Área territorial fuera del programa")
        return f | {
            "eje": r["priority"],
            "prioridad": r["pri_description"],
            "objetivo": r["objective"],
            "campo": r.get("interv_field_code"),
            "nuts": r["location_code"],
        }
    if r["dimension_type"] != "Intervention Field":
        raise ValueError("Mezcla de dimensiones financieras")
    plan = nombre == "plan"
    if not plan:
        f["estado"] = r["tod_status_short_name"]
    return f | {
        "version": r["programme_version"],
        "corte": dt.date.fromisoformat(r["programme_adoption_date"][:10]).isoformat(),
        "eje": r["priority_code"],
        "prioridad": r["priority_name"],
        "objetivo": r["specific_objective_code" if plan else "spec_obj_code"],
        "campo": r["category_code"],
        "intervencion": r["category_title_short" if plan else "category_short_title"],
    }


def _contrastar(ejecucion, territorio):
    """Contrastar por revisión y código con la tabla 2, sin sumar ciclos."""
    for datos in (ejecucion, territorio):
        if datos.select(ENVIOS).unique().select("cci", "periodo").is_duplicated().any():
            raise ValueError("Varias comunicaciones para el mismo ciclo")
    comunes = territorio.select(ENVIOS).unique().join(ejecucion.select(ENVIOS).unique(), on=ENVIOS)
    if not comunes.height:
        raise ValueError("No hay comunicaciones del mismo periodo y versión")
    ejecucion = ejecucion.join(comunes, on=ENVIOS, how="semi")
    territorio = territorio.join(comunes, on=ENVIOS, how="semi")
    for t in (ejecucion, territorio):
        if t.filter(
            pl.col("campo").is_null() & ((pl.col("seleccionado") != 0) | (pl.col("declarado") != 0))
        ).height:
            raise ValueError("Importe sin intervención en las comunicaciones")

    def comparar(t):
        return (
            t.group_by(CAMPOS)
            .agg(pl.col("seleccionado", "declarado").sum())
            .filter((pl.col("seleccionado") != 0) | (pl.col("declarado") != 0))
            .sort(CAMPOS)
        )

    if not comparar(ejecucion).equals(comparar(territorio)):
        raise ValueError("El desglose territorial no reproduce la comunicación")
    return comunes.with_columns(contrastado=pl.lit(True))


def programas(rutas):
    archivos = {p.stem: p for p in rutas}
    ejecucion = _leer(archivos, "ejecucion")
    plan = _leer(archivos, "plan")
    territorio = _leer(archivos, "territorio")
    comunes = _contrastar(ejecucion, territorio)

    def euros(t):
        medidas = sorted(set(IMPORTES.values()) & set(t.columns))
        return t.with_columns(pl.col(medidas) / 100)

    def marcar(t):
        return t.join(comunes, on=ENVIOS, how="left").with_columns(
            pl.col("contrastado").fill_null(False)
        )

    return {
        "programas_ue": euros(marcar(ejecucion)),
        "programas_plan": euros(plan),
        "programas_nuts": euros(marcar(territorio)),
    }
