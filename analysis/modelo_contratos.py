"""¿Se puede predecir mejor qué contratos tienen incidencias de la Sindicatura?

La puntuación del observatorio suma pesos fijados a mano a partir de la precisión de cada
indicador en revisiones manuales (``docs/analisis/reevaluacion_contratos.md``). Frente a
«el contrato tiene alguna incidencia en un informe de fiscalización» su AUC ronda 0,54.
Este módulo comprueba si unos pesos **ajustados a esas etiquetas** lo mejoran fuera de la
muestra:

- ``puntuacion``: la puntuación publicada (sin ajuste);
- ``logit_alertas``: regresión logística con L2 sobre las alertas (0/1);
- ``logit_alertas_contexto``: lo mismo más rasgos del contrato que no son alertas: importe
  (log), menor o licitación, tipo de contrato, procedimiento y administración;
- ``logit_contexto``: solo los rasgos del contrato (referencia: ¿aportan algo las alertas?).

Validación cruzada **agrupada por informe**. La Sindicatura elige los contratos de cada
informe con su propio criterio, así que mezclar un mismo informe en entrenamiento y prueba
inflaría el resultado. Son 5 particiones repetidas 20 veces. El AUC de cada modelo se
calcula sobre las predicciones fuera de la muestra, con un IC 95 % por *bootstrap* de la
diferencia frente a la puntuación.

Tablas: ``modelo_contratos_auc`` (modelo, AUC, IC) y ``modelo_contratos_coef``
(coeficientes del modelo de alertas ajustado con todos los datos, solo orientativos).

Cautelas: unos 340 contratos, de los que una mayoría tiene alguna incidencia; la muestra
de la Sindicatura no es aleatoria. Un modelo ajustado a estas etiquetas solo sustituiría a
los pesos si mejora claramente fuera de la muestra.

Uso:  uv run python -m analysis.modelo_contratos
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from analysis import validacion_contratos as vc
from warehouse.build import connect

PARTICIONES = 5
REPETICIONES = 20
BOOTSTRAP = 2000
SEMILLA = 2026
C_L2 = 0.5  # regularización: muestra pequeña, coeficientes encogidos
MIN_ALERTAS = 5  # indicadores presentes en menos contratos: fuera del modelo


def datos(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(etiquetas, alertas 0/1, contexto) por contrato fiscalizado emparejado."""
    d = vc.emparejar(con).reset_index(drop=True)
    d["contrato_id"] = d["contratos"].map(lambda v: sorted(v)[0])
    con.register("_ids", d[["iid", "contrato_id"]])
    ctx = con.execute(
        """SELECT i.iid, c.feed, c.tipo_contrato, c.procedimiento, c.ambito,
                  ln(1 + greatest(coalesce(c.importe_adjudicacion_sin_iva, 0), 0)) AS log_importe
           FROM _ids i JOIN contratos c ON c.id = i.contrato_id"""
    ).df()
    con.unregister("_ids")
    d = d.merge(ctx, on="iid", how="left")
    alertas = d["alertas"].apply(vc._conjunto)
    inds = sorted(set().union(*alertas))
    x_al = pd.DataFrame({i: alertas.map(lambda s, i=i: int(i in s)) for i in inds})
    x_al = x_al.loc[:, x_al.sum() >= MIN_ALERTAS]
    proc = d["procedimiento"].fillna("otro")
    x_ctx = pd.concat(
        [
            d[["log_importe"]].fillna(0) - d["log_importe"].mean(),
            pd.get_dummies(d["feed"].fillna("otro"), prefix="feed", drop_first=True),
            pd.get_dummies(d["tipo_contrato"].fillna("otro"), prefix="tipo", drop_first=True),
            pd.get_dummies(proc.where(proc.map(proc.value_counts()) >= 10, "otro"),
                           prefix="proc", drop_first=True),
            pd.get_dummies(d["ambito"].fillna("otro"), prefix="ambito", drop_first=True),
        ],
        axis=1,
    ).astype(float)  # fmt: skip
    return d, x_al.astype(float), x_ctx


def predicciones_cv(x: pd.DataFrame, y: np.ndarray, grupos: np.ndarray) -> np.ndarray:
    """Media de las predicciones fuera de la muestra en ``REPETICIONES`` validaciones
    cruzadas agrupadas (grupos barajados en cada repetición)."""
    rng = np.random.default_rng(SEMILLA)
    pred = np.zeros(len(y))
    unicos = np.unique(grupos)
    for _ in range(REPETICIONES):
        mapa = dict(zip(unicos, rng.permutation(len(unicos)), strict=True))
        g = np.array([mapa[v] for v in grupos])
        p = np.zeros(len(y))
        for tr, te in GroupKFold(n_splits=PARTICIONES).split(x, y, g):
            if len(np.unique(y[tr])) < 2:
                p[te] = y[tr].mean()
                continue
            m = LogisticRegression(C=C_L2, max_iter=2000).fit(x.iloc[tr], y[tr])
            p[te] = m.predict_proba(x.iloc[te])[:, 1]
        pred += p / REPETICIONES
    return pred


def bootstrap_dif(y: np.ndarray, a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """IC 95 % de AUC(a) − AUC(b) por remuestreo de contratos."""
    rng = np.random.default_rng(SEMILLA)
    difs = []
    n = len(y)
    for _ in range(BOOTSTRAP):
        i = rng.integers(0, n, n)
        if len(np.unique(y[i])) < 2:
            continue
        difs.append(roc_auc_score(y[i], a[i]) - roc_auc_score(y[i], b[i]))
    return float(np.percentile(difs, 2.5)), float(np.percentile(difs, 97.5))


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    d, x_al, x_ctx = datos(con)
    y = d["incidencia"].to_numpy().astype(int)
    grupos = d["informe"].fillna("sin_informe").to_numpy()
    base = d["puntuacion"].to_numpy().astype(float)
    modelos = {
        "puntuacion": base,
        "logit_alertas": predicciones_cv(x_al, y, grupos),
        "logit_alertas_contexto": predicciones_cv(pd.concat([x_al, x_ctx], axis=1), y, grupos),
        "logit_contexto": predicciones_cv(x_ctx, y, grupos),
    }
    filas = []
    for nombre, p in modelos.items():
        lo, hi = (np.nan, np.nan) if nombre == "puntuacion" else bootstrap_dif(y, p, base)
        filas.append(
            {
                "modelo": nombre,
                "auc_fuera_de_muestra": roc_auc_score(y, p),
                "dif_vs_puntuacion": roc_auc_score(y, p) - roc_auc_score(y, base),
                "ic95_dif_inf": lo,
                "ic95_dif_sup": hi,
                "n_contratos": len(y),
                "n_con_incidencia": int(y.sum()),
                "n_informes": len(np.unique(grupos)),
                "n_variables": {"puntuacion": 1, "logit_alertas": x_al.shape[1],
                                "logit_alertas_contexto": x_al.shape[1] + x_ctx.shape[1],
                                "logit_contexto": x_ctx.shape[1]}[nombre],
            }
        )  # fmt: skip
    m = LogisticRegression(C=C_L2, max_iter=2000).fit(x_al, y)
    coef = pd.DataFrame(
        {
            "indicador": x_al.columns,
            "coeficiente": m.coef_[0],
            "n_contratos_con_alerta": x_al.sum().astype(int).to_numpy(),
        }
    ).sort_values("coeficiente", ascending=False)
    return {"modelo_contratos_auc": pd.DataFrame(filas), "modelo_contratos_coef": coef}


def main() -> None:
    with connect(read_only=True) as con:
        res = calcular(con)
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
    pd.set_option("display.width", 200)
    for nombre, df in res.items():
        print(f"\n{nombre}")
        print(df.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
