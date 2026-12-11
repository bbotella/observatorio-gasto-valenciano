"""Verificación automática de las listas de cruces (para no tener que revisar a mano).

1. **TED** (``verificacion_sara_ted``): cada contrato SARA de PLACSP sin anuncio en la
   descarga de TED de la CV se busca en la API de TED **sin filtro territorial**:
   por expediente exacto, por expediente en el texto y por palabras del objeto con ventana
   de fechas. Un candidato se acepta si el comprador se parece al órgano o el anuncio está
   en la CV. Resultado: ``encontrado`` (con el anuncio y por qué no estaba en la descarga)
   o ``no_encontrado`` (omisión probable).
2. **REGCON × PLACSP** (``verificacion_regcon_placsp``): cada contrato del REGCON sin PLACSP
   se busca en **todo** PLACSP (cualquier órgano) por expediente contenido en el otro y por
   objeto parecido + importe (±5 %) + fecha (±180 días).

Las búsquedas en TED se guardan en ``data/raw/ted/verificacion.jsonl`` (reanudable).

Uso:  uv run python -m analysis.verificaciones [--solo ted|regcon]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import time
import unicodedata

import duckdb
import pandas as pd
from rapidfuzz import fuzz

from ingest.http import RAW_DIR
from warehouse.build import connect

CACHE_TED = RAW_DIR / "ted" / "verificacion.jsonl"
CAMPOS_TED = [
    "publication-number",
    "buyer-name",
    "buyer-country-sub",
    "place-of-performance",
    "internal-identifier-proc",
    "publication-date",
    "notice-type",
]
PAUSA = 0.4
UMBRAL_NOMBRE = 75
UMBRAL_NOMBRE_OBJETO = 90
UMBRAL_OBJETO = 80
UMBRAL_OBJETO_EXP = 70  # si además coincide el expediente
VACIAS = set(
    """de del la las el los y e o u en a al para por con sin sobre su sus un una que se
    servicio servicios suministro suministros contrato contratacion obra obras lote lotes
    generalitat valenciana comunitat ayuntamiento ajuntament conselleria valencia diversos
    mantenimiento centro centros""".split()
)


def _norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def palabras_clave(objeto: str | None, n: int = 4) -> list[str]:
    """Las ``n`` palabras más largas y distintivas del objeto (sin vacías ni números)."""
    ps = [p for p in _norm(objeto).split() if len(p) >= 5 and p not in VACIAS and not p.isdigit()]
    vistas: list[str] = []
    for p in sorted(ps, key=len, reverse=True):
        if p not in vistas:
            vistas.append(p)
    return vistas[:n]


def _texto(v) -> str:
    if isinstance(v, dict):
        v = next(iter(v.values()), "")
    if isinstance(v, list):
        v = " ".join(map(str, v))
    return str(v or "")


def _en_cv(n: dict) -> bool:
    codigos = _texto(n.get("buyer-country-sub")) + " " + _texto(n.get("place-of-performance"))
    return "ES52" in codigos


def aceptar(n: dict, organo: str, metodo: str = "expediente_exacto") -> tuple[bool, str]:
    """Con el expediente basta con que el comprador se parezca o el anuncio sea de la CV.
    Por palabras del objeto se exige un comprador muy parecido: si no, se aceptarían otros
    contratos del mismo ámbito (p. ej. la licitación del año siguiente del mismo servicio)."""
    sim = fuzz.token_set_ratio(_norm(_texto(n.get("buyer-name"))), _norm(organo))
    if metodo == "objeto":
        return (
            (True, f"comprador parecido ({sim:.0f})")
            if sim >= UMBRAL_NOMBRE_OBJETO
            else (
                False,
                "",
            )
        )
    if sim >= UMBRAL_NOMBRE:
        return True, f"comprador parecido ({sim:.0f})"
    if _en_cv(n):
        return True, "anuncio en la CV"
    return False, ""


def consultas(fila: dict) -> list[tuple[str, str]]:
    exp = (fila["expediente"] or "").replace('"', "")
    f = fila["fecha_publicacion"]
    desde = (f - dt.timedelta(days=120)).strftime("%Y%m%d")
    hasta = (f + dt.timedelta(days=400)).strftime("%Y%m%d")
    ventana = f"publication-date>={desde} AND publication-date<={hasta}"
    qs = []
    if exp:
        qs.append(("expediente_exacto", f'internal-identifier-proc="{exp}"'))
    if len(exp) >= 6:
        qs.append(("expediente_texto", f'FT~"{exp}" AND {ventana}'))
    ps = palabras_clave(fila["objeto"])
    if len(ps) >= 2:
        # Ventana más corta: el anuncio de licitación precede o sigue de cerca a PLACSP.
        corta = (
            f"publication-date>={(f - dt.timedelta(days=60)).strftime('%Y%m%d')} AND "
            f"publication-date<={(f + dt.timedelta(days=120)).strftime('%Y%m%d')}"
        )
        q = " AND ".join(f'FT~"{p}"' for p in ps[:3])
        qs.append(("objeto", f"{q} AND buyer-country=ESP AND {corta}"))
    return qs


def _post(query: str) -> list[dict]:
    from ingest import ted

    return ted._post({"query": query, "fields": CAMPOS_TED, "limit": 20}).get("notices") or []


def verificar_ted_uno(fila: dict, post=_post) -> dict:
    for metodo, q in consultas(fila):
        try:
            notices = post(q)
        except Exception as e:  # noqa: BLE001 - consulta mal formada para TED: se sigue
            notices = []
            print(f"  {fila['id']}: {metodo}: {type(e).__name__}", flush=True)
        for n in notices:
            ok, motivo = aceptar(n, fila["organo_nombre"], metodo)
            if ok:
                return {
                    "id": fila["id"],
                    "estado": "encontrado",
                    "metodo": metodo,
                    "motivo": motivo,
                    "publicacion": n.get("publication-number"),
                    "en_cv": _en_cv(n),
                    "nuts": _texto(n.get("buyer-country-sub")) or None,
                    "expediente_ted": _texto(n.get("internal-identifier-proc")) or None,
                }
        time.sleep(PAUSA)
    return {"id": fila["id"], "estado": "no_encontrado"}


def verificar_ted(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    hechos = {}
    if CACHE_TED.exists():
        for linea in CACHE_TED.open():
            r = json.loads(linea)
            hechos[r["id"]] = r
    filas = con.execute(
        """SELECT id, expediente, objeto, organo_nombre, fecha_publicacion
           FROM placsp_sara_ted WHERE sin_ted"""
    ).df()
    pendientes = [f for f in filas.to_dict("records") if f["id"] not in hechos]
    CACHE_TED.parent.mkdir(parents=True, exist_ok=True)
    with CACHE_TED.open("a") as out:
        for i, f in enumerate(pendientes, 1):
            r = verificar_ted_uno(f)
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
            out.flush()
            hechos[r["id"]] = r
            if i % 25 == 0:
                print(f"  TED: {i}/{len(pendientes)}", flush=True)
    ids = set(filas["id"])
    return pd.DataFrame([r for k, r in hechos.items() if k in ids])


def verificar_regcon(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Busca en todo PLACSP los contratos del REGCON sin PLACSP."""
    sin = con.execute(
        """SELECT registro_id, expediente, objeto, imp_adjud_sin_iva AS importe,
                  fecha_adjudicacion
           FROM regcon_placsp WHERE NOT en_placsp"""
    ).df()
    # 1) Expediente: el del REGCON contenido en el de PLACSP o al revés (≥ 6 caracteres),
    #    con objeto al menos algo parecido: el expediente solo da falsos positivos
    #    ("635/2020" contiene "35/2020" de otro órgano).
    con.register("_sin", sin)
    pares = con.execute(
        """WITH s AS (SELECT registro_id, objeto,
                             regexp_replace(upper(expediente), '[^A-Z0-9]', '', 'g') AS e
                      FROM _sin),
                p AS (SELECT id, organo_nombre, ambito, objeto,
                             regexp_replace(upper(expediente), '[^A-Z0-9]', '', 'g') AS e
                      FROM contratos WHERE expediente IS NOT NULL)
           SELECT s.registro_id, s.objeto AS objeto_regcon, p.id AS placsp_id,
                  p.objeto AS objeto_placsp, p.organo_nombre AS organo_placsp, p.ambito
           FROM s JOIN p ON length(s.e) >= 6 AND length(p.e) >= 6
                        AND (contains(p.e, s.e) OR contains(s.e, p.e))"""
    ).df()
    pares["sim"] = [
        fuzz.token_set_ratio(_norm(a), _norm(b))
        for a, b in zip(pares["objeto_regcon"], pares["objeto_placsp"], strict=True)
    ]
    por_exp = (
        pares[pares["sim"] >= UMBRAL_OBJETO_EXP]
        .sort_values("sim", ascending=False)
        .drop_duplicates("registro_id")[["registro_id", "placsp_id", "organo_placsp", "ambito"]]
    )
    # 2) Objeto parecido con importe y fecha próximos.
    cand = con.execute(
        """SELECT s.registro_id, s.objeto AS objeto_regcon, c.id AS placsp_id,
                  c.objeto AS objeto_placsp, c.organo_nombre AS organo_placsp, c.ambito
           FROM _sin s JOIN contratos c
             ON c.importe_adjudicacion_sin_iva BETWEEN s.importe * 0.95 AND s.importe * 1.05
            AND abs(c.fecha_ref - s.fecha_adjudicacion::DATE) <= 180
           WHERE s.importe > 0"""
    ).df()
    con.unregister("_sin")
    if len(cand):
        cand["sim"] = [
            fuzz.token_set_ratio(_norm(a), _norm(b))
            for a, b in zip(cand["objeto_regcon"], cand["objeto_placsp"], strict=True)
        ]
        por_obj = (
            cand[cand["sim"] >= UMBRAL_OBJETO]
            .sort_values("sim", ascending=False)
            .drop_duplicates("registro_id")
        )
    else:
        por_obj = cand.assign(sim=[])
    res = sin[["registro_id"]].copy()
    res = res.merge(por_exp.assign(metodo="expediente"), on="registro_id", how="left")
    resto = res["placsp_id"].isna()
    obj = por_obj.set_index("registro_id")
    for col in ("placsp_id", "organo_placsp", "ambito"):
        res.loc[resto, col] = res.loc[resto, "registro_id"].map(obj[col])
    res.loc[resto & res["placsp_id"].notna(), "metodo"] = "objeto_importe_fecha"
    res["estado"] = res["placsp_id"].notna().map({True: "encontrado", False: "no_encontrado"})
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", choices=["ted", "regcon"])
    a = ap.parse_args()
    res = {}
    with connect(read_only=True) as con:
        if a.solo in (None, "regcon"):
            res["verificacion_regcon_placsp"] = verificar_regcon(con)
        if a.solo in (None, "ted"):
            res["verificacion_sara_ted"] = verificar_ted(con)
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
            print(nombre)
            print(df.groupby("estado").size())
            if "metodo" in df:
                print(df.groupby(["estado", "metodo"], dropna=False).size())


if __name__ == "__main__":
    main()
