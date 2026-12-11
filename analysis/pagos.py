"""Diagnóstico automático de convocatorias de GVA Oberta con «pagado» mayor que lo concedido.

Para cada convocatoria de ``gva_pago_superior`` (más de 100 concesiones con exceso):

- ``patron``: ``multiplo_exacto`` si al menos el 80 % de las concesiones con exceso tienen un
  pagado múltiplo entero (2, 3…) de lo concedido (sugiere pagos duplicados en los datos o un
  importe registrado por plazo); ``variable`` en otro caso (pagos de varios ejercicios o
  ampliaciones imputados a una concesión).
- ``dotacion_decreto`` e ``importe_unitario_decreto``: si la convocatoria cita un decreto del
  DOGV, se leen del texto («la dotación… asciende a X euros», «el importe de la ayuda será de
  X euros»). ``supera_dotacion``: el pagado supera la dotación total del decreto.
- ``pagado_nefis``: pagos del mismo ejercicio y capítulo de la entidad gestora en la ejecución
  presupuestaria (NEFIS), si la entidad se identifica por nombre. ``incoherente_ejecucion``:
  GVA Oberta atribuye a esa entidad más pagos que todo lo que la entidad pagó según NEFIS.
- ``diagnostico``: ``error_probable_datos`` si supera la dotación o es incoherente con la
  ejecución; ``revisar`` en otro caso.

Uso:  uv run python -m analysis.pagos
"""

from __future__ import annotations

import re
import unicodedata

import duckdb
import pandas as pd
from rapidfuzz import fuzz, process

from ingest.http import RAW_DIR
from warehouse.build import connect

UMBRAL_MULTIPLO = 0.8
PATRON_DECRETO = re.compile(r"DECRETO\s+(\d+)/(20\d\d)", re.IGNORECASE)
PATRON_DOTACION = re.compile(
    r"dotaci[oó]n[^.]{0,120}?asciende\s+a\s+([\d.]+(?:,\d+)?)\s*euros", re.IGNORECASE
)
PATRON_UNITARIO = re.compile(
    r"importe\s+de\s+la\s+ayuda\s+ser[aá]\s+de\s+([\d.]+(?:,\d+)?)\s*euros", re.IGNORECASE
)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def _euros(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def importes_decreto(texto: str) -> tuple[float | None, float | None]:
    d = PATRON_DOTACION.search(texto)
    u = PATRON_UNITARIO.search(texto)
    return (_euros(d.group(1)) if d else None, _euros(u.group(1)) if u else None)


def _texto_decreto(con: duckdb.DuckDBPyConnection, convocatoria: str) -> str | None:
    m = PATRON_DECRETO.search(convocatoria or "")
    if not m:
        return None
    decreto = f"{int(m.group(1))}/{m.group(2)}"
    fila = con.execute("SELECT url FROM dana_decretos WHERE decreto = ?", [decreto]).fetchall()
    if not fila:
        return None
    from legal import dogv

    try:
        return " ".join(a.get("texto", "") for a in dogv.articulos(fila[0][0]))
    except Exception:  # noqa: BLE001 - sin texto no se diagnostica por decreto
        return None


def patrones(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """SELECT s.cod_bdns,
                  avg((s.pagado / s.importe = round(s.pagado / s.importe)
                       AND s.pagado / s.importe >= 2)::INT) AS cuota_multiplo,
                  mode(round(s.pagado / s.importe, 2)) AS ratio_mas_frecuente,
                  any_value(s.programa) AS entidad, any_value(s.capitulo) AS capitulo,
                  any_value(s.ejercicio) AS ejercicio
           FROM subvenciones_gva s JOIN gva_pago_superior g USING (cod_bdns)
           WHERE s.importe > 0 AND s.pagado > s.importe * 1.01
           GROUP BY 1"""
    ).df()


def nefis_entidades(anio: int) -> pd.DataFrame:
    """Pagado por entidad y capítulo en NEFIS (último mes disponible del ejercicio)."""
    f = RAW_DIR / "gva" / f"ejecucion_gastos_{anio}.csv"
    if not f.exists():
        return pd.DataFrame(columns=["entidad", "capitulo", "pagado"])
    return duckdb.sql(
        f"""WITH n AS (SELECT * FROM read_csv('{f}', delim=';', all_varchar=true))
            SELECT ds_org_ent_c AS entidad, ds_eco_cap_c AS capitulo,
                   sum(replace(im_pag, ',', '.')::DOUBLE) AS pagado
            FROM n WHERE ac_mes::INT = (SELECT max(ac_mes::INT) FROM n)
            GROUP BY 1, 2"""
    ).df()


def _capitulo_nefis(capitulo: str | None) -> str | None:
    return {"Transferencias corrientes": "4-", "Transferencias de capital": "7-"}.get(
        capitulo or ""
    )


def diagnosticar(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    g = con.execute("SELECT * FROM gva_pago_superior").df()
    d = g.merge(patrones(con), on="cod_bdns", how="left")
    d["patron"] = (d["cuota_multiplo"] >= UMBRAL_MULTIPLO).map(
        {True: "multiplo_exacto", False: "variable"}
    )
    dot, uni = [], []
    for conv in d["convocatoria"]:
        t = _texto_decreto(con, conv)
        a, b = importes_decreto(t) if t else (None, None)
        dot.append(a)
        uni.append(b)
    d["dotacion_decreto"], d["importe_unitario_decreto"] = dot, uni
    d["supera_dotacion"] = d["pagado"] > d["dotacion_decreto"]

    # Coherencia con la ejecución: todo lo que GVA Oberta dice que pagó la entidad en ese
    # ejercicio y capítulo frente a lo que la entidad pagó según NEFIS.
    oberta = con.execute(
        """SELECT programa AS entidad, ejercicio, capitulo, sum(pagado) AS pagado_oberta
           FROM subvenciones_gva GROUP BY ALL"""
    ).df()
    pn, po = [], []
    for _, r in d.iterrows():
        cap = _capitulo_nefis(r["capitulo"])
        n = nefis_entidades(int(r["ejercicio"])) if pd.notna(r["ejercicio"]) else None
        if cap is None or n is None or n.empty or not isinstance(r["entidad"], str):
            pn.append(None)
            po.append(None)
            continue
        n = n[n["capitulo"].str.startswith(cap)]
        m = process.extractOne(
            _norm(r["entidad"]),
            n["entidad"].tolist(),
            scorer=fuzz.token_set_ratio,
            processor=_norm,
        )
        if not m or m[1] < 80:
            pn.append(None)
            po.append(None)
            continue
        pn.append(float(n.loc[n["entidad"] == m[0], "pagado"].sum()))
        o = oberta[
            (oberta["entidad"] == r["entidad"])
            & (oberta["ejercicio"] == r["ejercicio"])
            & (oberta["capitulo"] == r["capitulo"])
        ]
        po.append(float(o["pagado_oberta"].sum()))
    d["pagado_nefis_entidad"], d["pagado_oberta_entidad"] = pn, po
    d["incoherente_ejecucion"] = d["pagado_oberta_entidad"] > d["pagado_nefis_entidad"] * 1.01
    d["diagnostico"] = (d["supera_dotacion"].fillna(False) | d["incoherente_ejecucion"]).map(
        {True: "error_probable_datos", False: "revisar"}
    )
    return d


def main() -> None:
    with connect(read_only=True) as con:
        d = diagnosticar(con)
    with connect() as con:
        con.register("_d", d)
        con.execute("CREATE OR REPLACE TABLE gva_pago_superior_diagnostico AS SELECT * FROM _d")
    pd.set_option("display.width", 220)
    print(
        d[
            [
                "cod_bdns", "concesiones", "con_exceso", "exceso", "patron", "dotacion_decreto",
                "pagado", "pagado_oberta_entidad", "pagado_nefis_entidad", "diagnostico",
            ]
        ].round(0).to_string(index=False)
    )  # fmt: skip


if __name__ == "__main__":
    main()
