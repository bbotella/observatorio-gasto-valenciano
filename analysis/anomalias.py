"""Anomalías estadísticas en los importes y características de los contratos.

1. **Ley de Benford** (``benford_organos``). En muchos conjuntos de importes reales, las dos
   primeras cifras siguen la ley de Benford. Por órgano de contratación con al menos
   ``MIN_CONTRATOS_BENFORD`` importes se calcula la desviación media absoluta (MAD) respecto
   a la distribución esperada de las dos primeras cifras. Los umbrales de Nigrini (2012)
   están pensados para miles de datos: con unos cientos, el azar ya los supera. Por eso se
   calcula además un p-valor por simulación (``p_valor``) y solo se marca la desviación si
   es muy improbable por azar (p < 0,001). Se excluyen los menores (se agolpan bajo los
   umbrales legales por diseño, lo que ya mide otro indicador) y se listan las cifras más
   sobrerrepresentadas.
   Es una señal débil: precios unitarios, tarifas o importes redondos también la rompen.

2. **Contratos atípicos** (``anomalias_contratos``). Bosque de aislamiento (Isolation Forest)
   sobre las licitaciones de cada tipo de contrato, con variables que describen cómo se
   adjudicó: importe (log), rebaja sobre el presupuesto, número de ofertas, plazo de
   presentación, modificaciones, lotes, procedimiento negociado y tramitación urgente o de
   emergencia. Se marca el 1 % más atípico de cada tipo y se conservan solo los que tienen
   algún rasgo extremo en la dirección de riesgo (importe muy alto, sin rebaja, plazo muy
   corto, muchas modificaciones, negociado o urgente; puntuación z robusta > 3): un plazo
   largo o muchas ofertas son raros, pero no preocupantes.

Uso:  uv run python -m analysis.anomalias
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from warehouse.build import connect

MIN_CONTRATOS_BENFORD = 300
SIMULACIONES = 2000
ALFA_BENFORD = 0.001  # muchas comparaciones: solo desviaciones muy improbables por azar
NIGRINI = ((0.0012, "conformidad estrecha"), (0.0018, "aceptable"), (0.0022, "marginal"))
CONTAMINACION = 0.01
SEMILLA = 2026
VARIABLES = {
    "log_importe": "importe",
    "rebaja": "rebaja sobre el presupuesto",
    "ofertas": "número de ofertas",
    "plazo_dias": "plazo de presentación",
    "modificaciones": "modificaciones",
    "lotes": "lotes",
    "negociado": "procedimiento negociado",
    "urgente": "tramitación urgente o de emergencia",
}


# Dirección de riesgo de cada variable (+1: valores altos; -1: bajos). Un plazo largo o
# muchas ofertas son atípicos, pero no señales de riesgo.
RIESGO = (
    ("log_importe", 1, "importe muy alto para su tipo"),
    ("rebaja", -1, "sin rebaja o por encima del presupuesto"),
    ("plazo_dias", -1, "plazo de presentación muy corto"),
    ("modificaciones", 1, "muchas modificaciones"),
    ("negociado", 1, "negociado"),
    ("urgente", 1, "urgente o de emergencia"),
)


def benford_esperado() -> pd.Series:
    d = np.arange(10, 100)
    return pd.Series(np.log10(1 + 1 / d), index=d)


def mad_benford(importes: pd.Series) -> tuple[float, pd.Series]:
    """MAD de las dos primeras cifras respecto a Benford y diferencia por cifra."""
    x = importes[importes >= 10].astype(float)
    dos = (x / 10 ** np.floor(np.log10(x) - 1)).astype(int).clip(10, 99)
    obs = dos.value_counts(normalize=True).reindex(range(10, 100), fill_value=0.0)
    dif = obs - benford_esperado()
    return float(dif.abs().mean()), dif


def clasificar(mad: float) -> str:
    """Umbrales de Nigrini: solo orientativos, pensados para muestras de miles de datos."""
    for umbral, nombre in NIGRINI:
        if mad < umbral:
            return nombre
    return "no conformidad"


def p_valor_mad(mad: float, n: int, simulaciones: int = SIMULACIONES) -> float:
    """Probabilidad de observar una MAD igual o mayor con ``n`` importes que sí siguen
    Benford (simulación de Monte Carlo): con pocos datos, el azar ya da MAD altas."""
    rng = np.random.default_rng(SEMILLA + n)
    p = benford_esperado().to_numpy()
    obs = rng.multinomial(n, p, size=simulaciones) / n
    mads = np.abs(obs - p).mean(axis=1)
    return float((mads >= mad).mean())


def benford(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    df = con.execute(
        """SELECT coalesce(organo_id, organo_nombre) AS organo_id,
                  any_value(organo_nombre) OVER (PARTITION BY coalesce(organo_id, organo_nombre))
                    AS organo_nombre, administracion, importe_adjudicacion_sin_iva AS importe
           FROM contratos
           WHERE feed = 'licitaciones' AND importe_adjudicacion_sin_iva >= 10
             AND fecha_ref BETWEEN DATE '2019-01-01' AND current_date"""
    ).df()
    filas = []
    for org, g in df.groupby("organo_id"):
        if len(g) < MIN_CONTRATOS_BENFORD:
            continue
        mad, dif = mad_benford(g["importe"])
        p = p_valor_mad(mad, len(g))
        top = dif.sort_values(ascending=False).head(3)
        filas.append(
            {
                "organo_id": org,
                "organo_nombre": g["organo_nombre"].iloc[0],
                "administracion": g["administracion"].iloc[0],
                "contratos": len(g),
                "mad": mad,
                "p_valor": p,
                "desviacion_significativa": p < ALFA_BENFORD,
                "conformidad_nigrini": clasificar(mad),
                "cifras_sobrerrepresentadas": ", ".join(
                    f"{d} (+{v * 100:.1f} pp)" for d, v in top.items() if v > 0
                ),
            }
        )
    return pd.DataFrame(filas).sort_values("mad", ascending=False)


def _z_robusta(x: pd.Series) -> pd.Series:
    med = x.median()
    mad = (x - med).abs().median() * 1.4826
    if not mad or np.isnan(mad):
        sd = x.std()
        return (x - x.mean()) / (sd if sd else 1)
    return (x - med) / mad


def atipicos(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    df = con.execute(
        """SELECT id, tipo_contrato, organo_nombre, administracion, objeto, procedimiento,
                  importe_adjudicacion_sin_iva AS importe, presupuesto_sin_iva,
                  n_ofertas_max, fecha_publicacion, fecha_fin_ofertas, n_modificaciones,
                  n_lotes, tramitacion_code, fecha_ref, link
           FROM contratos
           WHERE feed = 'licitaciones' AND importe_adjudicacion_sin_iva > 0
             AND fecha_ref BETWEEN DATE '2019-01-01' AND current_date
             AND tipo_contrato IN ('Obras', 'Servicios', 'Suministros')"""
    ).df()
    df["log_importe"] = np.log10(df["importe"])
    df["rebaja"] = (1 - df["importe"] / df["presupuesto_sin_iva"]).where(
        df["presupuesto_sin_iva"] > 0
    )
    df["ofertas"] = df["n_ofertas_max"]
    df["plazo_dias"] = (
        pd.to_datetime(df["fecha_fin_ofertas"]) - pd.to_datetime(df["fecha_publicacion"])
    ).dt.days.where(lambda s: s.between(0, 365))
    df["modificaciones"] = df["n_modificaciones"].fillna(0)
    df["lotes"] = df["n_lotes"].fillna(0)
    df["negociado"] = df["procedimiento"].fillna("").str.contains("(?i)negociad").astype(int)
    df["urgente"] = df["tramitacion_code"].isin(["2", "3"]).astype(int)
    salida = []
    for _tipo, g in df.groupby("tipo_contrato"):
        x = g[list(VARIABLES)].copy()
        x = x.fillna(x.median())  # valores ausentes: los del contrato típico del grupo
        modelo = IsolationForest(
            n_estimators=200, contamination=CONTAMINACION, random_state=SEMILLA
        ).fit(x)
        g = g.assign(puntuacion=-modelo.score_samples(x), atipico=modelo.predict(x) == -1)
        z = x.apply(_z_robusta)
        motivos = []
        for i in g.index:
            m = [
                texto
                for v, signo, texto in RIESGO
                if (v in ("negociado", "urgente") and x.loc[i, v] == 1)
                or (v not in ("negociado", "urgente") and signo * z.loc[i, v] > 3)
            ]
            motivos.append("; ".join(m))
        g = g.assign(motivos=motivos)
        # solo los atípicos con algún rasgo en la dirección de riesgo
        salida.append(g[g["atipico"] & (g["motivos"] != "")])
    cols = ["id", "tipo_contrato", "organo_nombre", "administracion", "objeto", "procedimiento",
            "importe", "presupuesto_sin_iva", "rebaja", "ofertas", "plazo_dias",
            "modificaciones", "lotes", "fecha_ref", "link", "puntuacion", "motivos"]  # fmt: skip
    return pd.concat(salida)[cols].sort_values("puntuacion", ascending=False)


def main() -> None:
    with connect(read_only=True) as con:
        b = benford(con)
        a = atipicos(con)
    with connect() as con:
        for nombre, df in (("benford_organos", b), ("anomalias_contratos", a)):
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
    pd.set_option("display.width", 200)
    print(b["desviacion_significativa"].value_counts())
    print(
        b.head(12)[["organo_nombre", "contratos", "mad", "p_valor", "cifras_sobrerrepresentadas"]]
    )
    print(a.groupby("tipo_contrato").size())
    print(a.head(10)[["tipo_contrato", "organo_nombre", "importe", "motivos"]])


if __name__ == "__main__":
    main()
