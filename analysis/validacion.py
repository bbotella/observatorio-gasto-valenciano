"""Validación de los indicadores de contratación contra las incidencias de la Sindicatura.

¿Los ayuntamientos con más alertas en sus contratos (PLACSP) son los que su Intervención
señala ante la Sindicatura? Las etiquetas salen de los informes de control interno
(``control_interno_eell``) de cada ayuntamiento y ejercicio:

- ``ofp``: gastos con omisión de la fiscalización previa (a menudo, gasto sin expediente de
  contratación: la etiqueta más cercana a la contratación irregular);
- ``aco``: acuerdos contrarios a reparos de la Intervención.

Panel ayuntamiento × ejercicio desde 2021 hasta el último informe disponible (antes de 2021
la cobertura de PLACSP es baja). Para cada indicador, la proporción de contratos
del ayuntamiento con esa alerta (sobre menores o licitaciones, según el indicador).

Tres pruebas:

1. ``validacion_univariante``: AUC de cada indicador por separado (0,5 = no distingue) y
   medias en ayuntamientos con y sin incidencia.
2. ``validacion_modelo``: regresión logística con todos los indicadores más controles de
   tamaño (log de población y nº de contratos) y año. Odds ratio por desviación típica.
3. ``validacion_prediccion``: entrenando con 2021–2022 y evaluando desde 2023, AUC del
   modelo con indicadores frente al modelo que solo conoce el tamaño. Si los indicadores
   aportan señal, el primero supera al segundo fuera de muestra.

Uso:  uv run python -m analysis.validacion
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from warehouse.build import connect

ETIQUETAS = ("ofp", "aco")
# indicador -> universo de contratos sobre el que se calcula la proporción
INDICADORES = {
    "fraccionamiento": "menores",
    "menor_cerca_umbral": "menores",
    "menor_supera_umbral": "menores",
    "oferta_unica": "licitaciones",
    "negociado_sin_publicidad": "licitaciones",
    "plazo_corto": "licitaciones",
    "emergencia": "todos",
    "empresa_reciente": "todos",
    "modificacion_excesiva": "licitaciones",
}
CONTROLES = ("log_poblacion", "log_contratos")
MIN_CONTRATOS = 10
ENTRENAMIENTO = (2021, 2022)


def panel(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    tasas = ",\n".join(
        f"""count(DISTINCT a.contrato_id) FILTER (WHERE a.indicador = '{i}')
              / nullif(count(DISTINCT c.id) FILTER (WHERE {
            "c.feed = 'menores'"
            if u == "menores"
            else "c.feed = 'licitaciones'"
            if u == "licitaciones"
            else "TRUE"
        }), 0) AS {i}"""
        for i, u in INDICADORES.items()
    )
    return con.execute(
        f"""
        WITH c AS (
            SELECT id, feed, codigo_ine, year(fecha_ref) AS ejercicio
            FROM contratos
            WHERE administracion = codigo_ine
              AND year(fecha_ref) BETWEEN {min(ENTRENAMIENTO)} AND year(current_date)
              AND procedimiento IS DISTINCT FROM 'Derivado de acuerdo marco'),
        x AS (
            SELECT c.codigo_ine, c.ejercicio, count(DISTINCT c.id) AS contratos,
                   {tasas}
            FROM c LEFT JOIN alertas_contratos a ON a.contrato_id = c.id
            GROUP BY 1, 2)
        SELECT x.*, e.poblacion, s.ofp::INT AS ofp, s.aco::INT AS aco,
               s.importe_ofp, s.importe_aco
        FROM x
        JOIN control_interno_eell s
          ON s.codigo_ine = x.codigo_ine AND s.ejercicio = x.ejercicio
         AND s.tipo_entidad = 'ayuntamiento' AND s.rinde
        JOIN entidades e ON e.codigo_ine = x.codigo_ine
        WHERE x.contratos >= {MIN_CONTRATOS} AND e.poblacion > 0
        """
    ).df()


def _preparar(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["log_poblacion"] = np.log(d["poblacion"])
    d["log_contratos"] = np.log(d["contratos"])
    for i in INDICADORES:
        d[i] = d[i].fillna(0.0)
    return d


def univariante(d: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for y in ETIQUETAS:
        for i in INDICADORES:
            if d[i].nunique() < 2:
                continue
            filas.append(
                {
                    "etiqueta": y,
                    "indicador": i,
                    "auc": roc_auc_score(d[y], d[i]),
                    "media_con": d.loc[d[y] == 1, i].mean(),
                    "media_sin": d.loc[d[y] == 0, i].mean(),
                    "n_con": int((d[y] == 1).sum()),
                    "n_sin": int((d[y] == 0).sum()),
                }
            )
    return pd.DataFrame(filas)


def _x(d: pd.DataFrame, columnas: list[str]) -> pd.DataFrame:
    anios = pd.get_dummies(d["ejercicio"].astype(str), prefix="a", drop_first=True, dtype=float)
    return pd.concat([d[columnas].astype(float), anios], axis=1)


def modelo(d: pd.DataFrame) -> pd.DataFrame:
    import statsmodels.api as sm

    cols = list(INDICADORES) + list(CONTROLES)
    filas = []
    for y in ETIQUETAS:
        z = d.copy()
        z[cols] = (z[cols] - z[cols].mean()) / z[cols].std().replace(0, 1)
        x = sm.add_constant(_x(z, cols))
        m = sm.Logit(z[y], x).fit(
            disp=False, cov_type="cluster", cov_kwds={"groups": pd.factorize(z["codigo_ine"])[0]}
        )
        for c in cols:
            filas.append(
                {
                    "etiqueta": y,
                    "variable": c,
                    "odds_ratio_por_de": float(np.exp(m.params[c])),
                    "ic_inf": float(np.exp(m.params[c] - 1.96 * m.bse[c])),
                    "ic_sup": float(np.exp(m.params[c] + 1.96 * m.bse[c])),
                    "p_valor": float(m.pvalues[c]),
                    "n_obs": int(m.nobs),
                }
            )
    return pd.DataFrame(filas)


def prediccion(d: pd.DataFrame) -> pd.DataFrame:
    """AUC fuera de muestra (entrena en 2021–22, evalúa desde 2023). Los efectos de año
    no se usan: el año de prueba no existe en el entrenamiento."""
    ent = d[d["ejercicio"].isin(ENTRENAMIENTO)]
    pru = d[d["ejercicio"] > max(ENTRENAMIENTO)]
    filas = []
    for y in ETIQUETAS:
        for nombre, cols in (
            ("solo_tamano", list(CONTROLES)),
            ("tamano_e_indicadores", list(CONTROLES) + list(INDICADORES)),
            ("solo_indicadores", list(INDICADORES)),
        ):
            esc = StandardScaler().fit(ent[cols])
            m = LogisticRegression(max_iter=1000).fit(esc.transform(ent[cols]), ent[y])
            p = m.predict_proba(esc.transform(pru[cols]))[:, 1]
            filas.append(
                {
                    "etiqueta": y,
                    "modelo": nombre,
                    "auc_prueba": roc_auc_score(pru[y], p),
                    "n_entrenamiento": len(ent),
                    "n_prueba": len(pru),
                    "tasa_prueba": float(pru[y].mean()),
                }
            )
    # Persistencia: ¿basta con saber si el ayuntamiento ya tuvo incidencia el año anterior?
    prev = d.sort_values("ejercicio").groupby("codigo_ine")
    for y in ETIQUETAS:
        z = d.assign(previo=prev[y].shift(1), anterior=prev["ejercicio"].shift(1))
        z = z[(z["ejercicio"] > max(ENTRENAMIENTO)) & (z["ejercicio"] == z["anterior"] + 1)]
        z = z.dropna(subset=["previo"])
        filas.append(
            {
                "etiqueta": y,
                "modelo": "incidencia_año_anterior",
                "auc_prueba": roc_auc_score(z[y], z["previo"]) if z[y].nunique() > 1 else np.nan,
                "n_entrenamiento": 0,
                "n_prueba": len(z),
                "tasa_prueba": float(z[y].mean()),
            }
        )
    return pd.DataFrame(filas).assign(hasta=int(pru["ejercicio"].max()))


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    d = _preparar(panel(con))
    return {
        "validacion_univariante": univariante(d),
        "validacion_modelo": modelo(d),
        "validacion_prediccion": prediccion(d),
    }


def main() -> None:
    with connect(read_only=True) as con:
        res = calcular(con)
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
    pd.set_option("display.width", 160)
    for nombre, df in res.items():
        print(f"\n{nombre}")
        print(df.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
