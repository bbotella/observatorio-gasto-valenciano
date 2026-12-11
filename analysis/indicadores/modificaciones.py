"""Modificaciones por lote y prórrogas (docs/analisis/revision_ejecucion.md).

**Por lote.** En un contrato con varios lotes, el porcentaje modificado sobre el importe del
contrato diluye el modificado de un lote, y el de cada registro sobre el total lo exagera
cuando ``importe_final`` es acumulado. Cada registro se asigna a un lote:

1. por el número de contrato (``ContractID``) si en los resultados identifica un solo lote;
2. si no, encadenando importes: un registro sigue a un lote si
   ``importe_final − importe_modificación`` coincide con el importe vigente del lote (su
   importe adjudicado o el ``importe_final`` del registro anterior);
3. en un contrato de un solo lote, a ese lote (y entonces no hace falta: el porcentaje sobre
   el contrato ya es el del lote).

Si todos los registros con importe se asignan, el valor del indicador es el mayor porcentaje
modificado de un lote (M1 por lote). Si solo se asignan algunos y lo encadenado no pasa del
50 %, los demás tienen un importe final incoherente y el contrato se descarta (M3).

**Prórrogas (LCSP, art. 29.4).** Los contratos de servicios y suministros de prestación
sucesiva duran como máximo cinco años con las prórrogas, más nueve meses de continuidad si el
nuevo contrato no se ha formalizado por causas imprevisibles. Las duraciones de PLACSP tienen
muchos errores de unidad (meses por días, duración final por incremento), así que se estiman de
tres formas y se exige que al menos dos superen el límite:

- duración inicial + Σ duraciones de las prórrogas distintas del lote más prorrogado (por
  número de contrato: las de lotes distintos no se suman);
- la mayor ``duracion_final`` de las prórrogas;
- duración inicial × (1 + Σ importes de las prórrogas / importe adjudicado).

Una estimación de más de 15 años se trata como error de unidad y no cuenta. No se evalúan
los servicios a las personas (CPV 85) ni los de arquitectura e ingeniería ligados a una obra
(CPV 71, art. 29.7).
"""

from __future__ import annotations

from typing import Any

import duckdb
import pandas as pd

LIMITE_MESES = 60  # art. 29.4: cinco años, prórrogas incluidas
CONTINUIDAD_MESES = 9  # art. 29.4, último párrafo
MAX_PLAUSIBLE_MESES = 180  # más de 15 años: error de unidad
LOTE_MINIMO = 100  # € por debajo de los cuales el importe de un lote es un precio unitario


def _igual(x: float, y: float) -> bool:
    return abs(x - y) <= max(1.0, 0.005 * abs(y))


def asignar_lotes(
    mods: list[dict[str, Any]], lotes: list[dict[str, Any]], adjudicado: float = 0.0
) -> dict[str, Any]:
    """Asigna los registros con importe a lotes y devuelve el porcentaje por lote.

    ``mods``: dicts con ``numero_contrato``, ``imp``, ``fin`` y ``modificado`` (cuenta como
    modificado: no es prórroga ni revisión de precios ni registro incoherente).
    ``lotes``: dicts con ``lote``, ``importe`` y ``numeros`` (ContractID de sus resultados).
    """
    # Lotes con importe simbólico (precio unitario: menos de 100 € o del 1 % del contrato) no
    # sirven de base: sus registros quedan sin asignar y cuenta el porcentaje del contrato.
    minimo = max(LOTE_MINIMO, 0.01 * (adjudicado or 0))
    unico = len(lotes) == 1
    lotes = [x for x in lotes if x["importe"] and x["importe"] >= minimo]
    mods = [m for m in mods if m["imp"] is not None]
    estado = {
        x["lote"]: {"inicial": x["importe"], "vigente": x["importe"], "total": 0.0, "mod": 0.0}
        for x in lotes
    }
    por_numero: dict[str, list[str]] = {}
    for x in lotes:
        for n in x["numeros"] or []:
            por_numero.setdefault(n, []).append(x["lote"])

    def anota(m: dict[str, Any], lote: str) -> None:
        e = estado[lote]
        e["total"] += m["imp"]
        if m["modificado"]:
            e["mod"] += m["imp"]
        if m["fin"] is not None:
            e["vigente"] = m["fin"]

    pendientes = []
    for m in mods:
        cand = por_numero.get(m["numero_contrato"] or "", [])
        if unico and estado:
            anota(m, next(iter(estado)))
        elif len(set(cand)) == 1:
            anota(m, cand[0])
        else:
            pendientes.append(m)
    # Encadenado: varias pasadas, los registros no siempre vienen en orden.
    avance = True
    while pendientes and avance:
        avance = False
        for m in list(pendientes):
            if m["fin"] is None:
                continue
            prev = m["fin"] - m["imp"]
            lote = next((k for k, e in estado.items() if _igual(prev, e["vigente"])), None)
            if lote is None:
                lote = next((k for k, e in estado.items() if _igual(prev, e["inicial"])), None)
            if lote is None:
                continue
            anota(m, lote)
            pendientes.remove(m)
            avance = True
    usados = [e for e in estado.values() if e["total"] or e["mod"]]
    return {
        "n_asignados": len(mods) - len(pendientes),
        "n_sin_asignar": len(pendientes),
        "pct_lote": max((100 * e["mod"] / e["inicial"] for e in usados), default=None),
        "pct_lote_total": max((100 * e["total"] / e["inicial"] for e in usados), default=None),
    }


def build_lotes(con: duckdb.DuckDBPyConnection) -> None:
    """Tabla temporal ``_mod_lote`` (contrato_id, n_asignados, n_sin_asignar, pct_lote,
    pct_lote_total) para los contratos con modificaciones y resultados."""
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _mod_lote (contrato_id VARCHAR, n_asignados INTEGER,
           n_sin_asignar INTEGER, pct_lote DOUBLE, pct_lote_total DOUBLE)"""
    )
    tablas = {t for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    if "resultados" not in tablas:
        return
    cols = {
        c for (c,) in con.execute(
            "SELECT column_name FROM duckdb_columns() WHERE table_name = 'modificaciones'"
        ).fetchall()
    }  # fmt: skip
    numero = "m.numero_contrato" if "numero_contrato" in cols else "NULL"
    mods = con.execute(
        f"""SELECT m.contrato_id, {numero} AS numero_contrato,
                   c.importe_adjudicacion_sin_iva AS adj,
                   m.importe_modificacion_sin_iva AS imp, m.importe_final_sin_iva AS fin,
                   NOT coalesce(m.es_prorroga, FALSE) AND NOT coalesce(m.es_revision_precios, FALSE)
                   -- M3: el registro repite el importe adjudicado con un final incoherente
                   AND NOT coalesce(abs(m.importe_modificacion_sin_iva
                                        - c.importe_adjudicacion_sin_iva) < 1
                                    AND abs(m.importe_final_sin_iva
                                            - (c.importe_adjudicacion_sin_iva
                                               + m.importe_modificacion_sin_iva))
                                        > 0.01 * c.importe_adjudicacion_sin_iva, FALSE)
                     AS modificado
            FROM modificaciones m JOIN contratos c ON c.id = m.contrato_id
            WHERE m.importe_modificacion_sin_iva IS NOT NULL"""
    ).df()
    if mods.empty:
        return
    con.register("_ids_mod", mods[["contrato_id"]].drop_duplicates())
    lotes = con.execute(
        """SELECT r.contrato_id, coalesce(r.lote, '_') AS lote, max(r.importe_sin_iva) AS importe,
                  list(DISTINCT r.numero_contrato) FILTER (WHERE r.numero_contrato IS NOT NULL)
                    AS numeros
           FROM resultados r JOIN _ids_mod i USING (contrato_id)
           WHERE coalesce(r.resultado_code, '') NOT IN ('3', '4', '5', '6', '7')
           GROUP BY ALL"""
    ).df()
    con.unregister("_ids_mod")
    por_contrato = {k: g.to_dict("records") for k, g in lotes.groupby("contrato_id")}
    filas = []
    for cid, g in mods.groupby("contrato_id"):
        ms = [
            {
                "numero_contrato": r["numero_contrato"],
                "imp": float(r["imp"]),
                "fin": None if pd.isna(r["fin"]) else float(r["fin"]),
                "modificado": bool(r["modificado"]),
            }
            for r in g.to_dict("records")
        ]
        ls = [
            {
                "lote": x["lote"],
                "importe": x["importe"],
                "numeros": [] if x["numeros"] is None else list(x["numeros"]),
            }
            for x in por_contrato.get(cid, [])
            if not pd.isna(x["importe"])
        ]
        if len(ls) < 2:  # un solo lote: el porcentaje sobre el contrato ya es el del lote
            continue
        r = asignar_lotes(ms, ls, float(g["adj"].iloc[0] or 0))
        filas.append(
            (cid, r["n_asignados"], r["n_sin_asignar"], r["pct_lote"], r["pct_lote_total"])
        )
    if filas:
        con.executemany("INSERT INTO _mod_lote VALUES (?, ?, ?, ?, ?)", filas)


def sql_prorroga(cx: str = "_cx") -> str:
    """Contratos de servicios y suministros cuya duración con prórrogas supera el límite del
    art. 29.4 según al menos dos de las tres estimaciones (ver el docstring del módulo)."""
    lim = LIMITE_MESES + CONTINUIDAD_MESES
    plaus = MAX_PLAUSIBLE_MESES
    return f"""
    WITH p AS (
        -- Una prórroga por identificador (PLACSP la repite por lote).
        SELECT contrato_id, id, coalesce(numero_contrato, '_') AS lote,
               max(duracion_modificacion_meses) AS d,
               max(duracion_final_meses) AS f, max(importe_modificacion_sin_iva) AS imp
        FROM modificaciones WHERE es_prorroga GROUP BY ALL),
    -- Las duraciones se suman por lote (número de contrato) y se toma el lote más prorrogado:
    -- sumar las prórrogas de lotes distintos duplica la duración (socorrismo de Borriana).
    pl AS (SELECT contrato_id, max(s) AS s
           FROM (SELECT contrato_id, lote, sum(d) AS s FROM p GROUP BY ALL) GROUP BY 1),
    q AS (SELECT contrato_id, pl.s, max(f) AS f, sum(imp) AS imp
          FROM p JOIN pl USING (contrato_id) GROUP BY ALL),
    e AS (
        SELECT c.id, c.duracion_meses + q.s AS t_dur, q.f AS t_fin,
               c.duracion_meses * (1 + q.imp / nullif(c.importe_adjudicacion_sin_iva, 0))
                 AS t_imp
        FROM {cx} c JOIN q ON q.contrato_id = c.id
        WHERE c.tipo_contrato IN ('Servicios', 'Suministros')
          AND c.duracion_meses BETWEEN 1 AND {LIMITE_MESES}
          -- art. 29.4: los servicios a las personas pueden durar más (continuidad asistencial)
          AND coalesce(c.cpv_principal, '') NOT LIKE '85%'
          -- art. 29.7: los servicios de arquitectura e ingeniería ligados a una obra (dirección
          -- de obra, CPV 71) duran lo que la obra
          AND coalesce(c.cpv_principal, '') NOT LIKE '71%'),
    v AS (
        SELECT id, list_filter([t_dur, t_fin, t_imp],
                               lambda x: x IS NOT NULL AND x <= {plaus}) AS est
        FROM e)
    SELECT id, list_min(list_filter(est, lambda x: x > {lim})), {lim}
    FROM v WHERE len(list_filter(est, lambda x: x > {lim})) >= 2"""
