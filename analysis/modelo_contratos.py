"""¿Predicen mejor unos pesos ajustados qué contratos tienen incidencias de la Sindicatura?

La puntuación del observatorio suma pesos fijados con la precisión de cada indicador en
revisiones manuales (``docs/analisis/reevaluacion_contratos.md``). Este módulo la compara
con modelos ajustados a las etiquetas de la Sindicatura de Comptes, con coincidencias
útiles del mismo órgano y sin reutilizar un contrato:

- ``puntuacion``: la puntuación publicada (sin ajuste);
- ``logit_l2``: regresión logística con L2 sobre las alertas (0/1);
- ``logit_no_negativo``: lo mismo con coeficientes ≥ 0 (una alerta no puede restar).

**Protocolo** (docs/analisis/revision_pesos_fable.md). La Sindicatura elige los contratos de
cada informe con su propio criterio y la tasa de incidencia va del 0 % al 100 % según el
informe:

- Validación cruzada agrupada por informe (5 particiones × 20 repeticiones). El AUC se
  calcula **dentro de cada partición de prueba**: juntar predicciones de particiones con
  interceptos distintos sesga el AUC a la baja (así salía 0,47 frente a 0,54).
- Los IC remuestrean **informes**, no contratos.

Además del AUC frente a «alguna incidencia», se da el de la **incidencia objetivo**: las
categorías que los indicadores pretenden detectar (fraccionamiento, procedimiento
inadecuado, emergencia injustificada, concurrencia), fijadas antes de ver el resultado.

Tablas: ``modelo_contratos_auc`` (validación cruzada), ``modelo_contratos_etiquetas`` (AUC de
la puntuación con IC por informe) y ``modelo_contratos_coef`` (coeficientes con todos los
datos, solo orientativos).

Uso:  uv run python -m analysis.modelo_contratos
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from analysis import validacion_contratos as vc
from warehouse.build import connect

PARTICIONES = 5
REPETICIONES = 20
BOOTSTRAP = 2000
SEMILLA = 2026  # Semilla aleatoria fija para comparar muestras y mantener reproducibilidad.
C_L2 = 0.5  # regularización: muestra pequeña, coeficientes encogidos
MIN_ALERTAS = 5  # indicadores presentes en menos contratos: fuera del modelo
# Categorías de incidencia que los indicadores pretenden detectar (fijadas a priori).
OBJETIVO = {"fraccionamiento", "procedimiento_inadecuado", "emergencia_injustificada",
            "concurrencia"}  # fmt: skip


def datos(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(contratos fiscalizados emparejados, alertas 0/1)."""
    d = vc.emparejar(con).reset_index(drop=True)
    d["informe"] = d["informe"].fillna("sin_informe")
    alertas = d["alertas"].apply(vc._conjunto)
    inds = sorted(set().union(*alertas))
    x = pd.DataFrame({i: alertas.map(lambda s, i=i: int(i in s)) for i in inds}, index=d.index)
    return d, x.loc[:, x.sum() >= MIN_ALERTAS].astype(float)


def _pares(y: np.ndarray, z: np.ndarray) -> tuple[float, float]:
    """(parejas bien ordenadas, parejas) entre positivos y negativos."""
    p, n = z[y == 1], z[y == 0]
    if not len(p) or not len(n):
        return 0.0, 0.0
    dif = p[:, None] - n[None, :]
    return float((dif > 0).sum() + 0.5 * (dif == 0).sum()), float(dif.size)


def _no_negativo(x: np.ndarray, y: np.ndarray, lam: float = 1.0):
    """Logística con L2 y coeficientes ≥ 0; devuelve la función de puntuación."""
    k = x.shape[1]

    def nll(t):
        z = t[0] + x @ t[1:]
        return np.sum(np.logaddexp(0, z) - y * z) + lam * np.sum(t[1:] ** 2)

    r = minimize(nll, np.r_[0.0, np.full(k, 0.1)], method="L-BFGS-B",
                 bounds=[(None, None)] + [(0, None)] * k)  # fmt: skip
    return lambda xt: r.x[0] + xt @ r.x[1:]


def validacion_cruzada(d: pd.DataFrame, x: pd.DataFrame) -> pd.DataFrame:
    """AUC medio dentro de cada partición de prueba (ponderado por parejas) por repetición."""
    y = d["incidencia"].to_numpy().astype(int)
    g = d["informe"].to_numpy()
    xn, base = x.to_numpy(), d["puntuacion"].to_numpy(float)
    unicos = np.unique(g)
    rng = np.random.default_rng(SEMILLA)
    modelos = ("puntuacion", "logit_l2", "logit_no_negativo")
    res: dict[str, list[float]] = {m: [] for m in modelos}
    for _ in range(REPETICIONES):
        mapa = dict(zip(unicos, rng.permutation(len(unicos)), strict=True))
        gg = np.array([mapa[v] for v in g])
        acc = {m: [0.0, 0.0] for m in modelos}
        for tr, te in GroupKFold(n_splits=PARTICIONES).split(xn, y, gg):
            preds = {"puntuacion": base[te]}
            if len(np.unique(y[tr])) == 2:
                m = LogisticRegression(alpha=1 / C_L2, max_iter=2000).fit(xn[tr], y[tr])
                preds["logit_l2"] = m.decision_function(xn[te])
                preds["logit_no_negativo"] = _no_negativo(xn[tr], y[tr])(xn[te])
            for nombre, z in preds.items():
                a, b = _pares(y[te], z)
                acc[nombre][0] += a
                acc[nombre][1] += b
        for nombre in modelos:
            res[nombre].append(acc[nombre][0] / acc[nombre][1] if acc[nombre][1] else np.nan)
    ref = np.array(res["puntuacion"])
    filas = []
    for nombre, v in res.items():
        v = np.array(v)
        filas.append(
            {
                "modelo": nombre,
                "auc_fuera_de_muestra": float(np.nanmean(v)),
                "dif_vs_puntuacion": float(np.nanmean(v - ref)),
                # percentiles entre repeticiones (variabilidad de la partición, no un IC)
                "dif_p2_5": float(np.nanpercentile(v - ref, 2.5)),
                "dif_p97_5": float(np.nanpercentile(v - ref, 97.5)),
                "n_contratos": len(y),
                "n_con_incidencia": int(y.sum()),
                "n_informes": len(unicos),
                "n_variables": 1 if nombre == "puntuacion" else x.shape[1],
            }
        )
    return pd.DataFrame(filas)


def auc_ic_informes(y: np.ndarray, s: np.ndarray, g: np.ndarray) -> tuple[float, float, float]:
    """AUC y su IC 95 % por bootstrap de informes."""
    rng = np.random.default_rng(SEMILLA)
    unicos = np.unique(g)
    idx = {k: np.where(g == k)[0] for k in unicos}
    aucs = []
    for _ in range(BOOTSTRAP):
        ii = np.concatenate([idx[k] for k in rng.choice(unicos, len(unicos))])
        if len(np.unique(y[ii])) == 2:
            aucs.append(roc_auc_score(y[ii], s[ii]))
    return (float(roc_auc_score(y, s)), float(np.percentile(aucs, 2.5)),
            float(np.percentile(aucs, 97.5)))  # fmt: skip


def por_etiqueta(d: pd.DataFrame) -> pd.DataFrame:
    g = d["informe"].to_numpy()
    s = d["puntuacion"].to_numpy(float)
    cats = d["categorias"].apply(vc._conjunto)
    etiquetas = {
        "alguna_incidencia": d["incidencia"].to_numpy().astype(int),
        "incidencia_objetivo": cats.map(lambda c: int(bool(c & OBJETIVO))).to_numpy(),
    }
    filas = []
    for nombre, y in etiquetas.items():
        auc, lo, hi = auc_ic_informes(y, s, g)
        filas.append({"etiqueta": nombre, "positivos": int(y.sum()), "n": len(y),
                      "auc": auc, "ic95_inf": lo, "ic95_sup": hi})  # fmt: skip
    return pd.DataFrame(filas)


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    d, x = datos(con)
    y = d["incidencia"].to_numpy().astype(int)
    m = LogisticRegression(alpha=1 / C_L2, max_iter=2000).fit(x, y)
    coef = pd.DataFrame(
        {
            "indicador": x.columns,
            "coeficiente": m.coef_[0],
            "n_contratos_con_alerta": x.sum().astype(int).to_numpy(),
        }
    ).sort_values("coeficiente", ascending=False)
    return {
        "modelo_contratos_auc": validacion_cruzada(d, x),
        "modelo_contratos_etiquetas": por_etiqueta(d),
        "modelo_contratos_coef": coef,
    }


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
