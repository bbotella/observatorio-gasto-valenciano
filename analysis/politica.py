"""¿Cambian los indicadores de control de los ayuntamientos tras el cambio de gobierno de 2023?

Diseño de diferencias en diferencias sobre un panel ayuntamiento × ejercicio (2019–2024):

    y_it = α_i + γ_t × tramo_i + Σ_g β_g · post_t · grupo_ig + δ · post_t · dana_i + ε_it

- ``y``: el ayuntamiento comunica a la Sindicatura acuerdos contrarios a reparos (ACO) u
  omisiones de fiscalización previa (OFP) en el ejercicio (modelo lineal de probabilidad).
- ``grupo``: transición de 2023 según el partido gobernante al inicio de la legislatura
  (ICV): ``a_pp`` (cambia y pasa a gobernar el PP), ``desde_pp`` (el PP pierde la
  alcaldía), ``otro_cambio`` y la referencia ``sin_cambio``.
- ``post``: ejercicios 2023–2024 (especificación ``post_2023``) o solo 2024, descartando el
  ejercicio mixto de 2023 (``sin_2023``).
- Efectos fijos de ayuntamiento y de año por tramo de población; control de municipios
  afectados por la DANA a partir de 2024. Errores agrupados por ayuntamiento.

Además, ``estudio_eventos``: coeficientes año × grupo respecto a 2022 para comprobar que
no había tendencias previas distintas.

Advertencias: el partido es el del inicio de la legislatura (no recoge mociones de
censura); la Sindicatura solo publica si hubo o no reparos, no cuántos; un ayuntamiento
que deja de rendir desaparece de la muestra de ese año. Asociación no es causalidad.

Uso:  uv run python -m analysis.politica
"""

from __future__ import annotations

import duckdb
import pandas as pd
import statsmodels.api as sm

from warehouse.build import connect

GRUPOS = ("a_pp", "desde_pp", "otro_cambio")
RESULTADOS = ("aco", "ofp")


def panel(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """
        WITH g AS (
            SELECT g23.cod_ine AS codigo_ine,
                   CASE WHEN NOT coalesce(g23.cambio_partido, FALSE) THEN 'sin_cambio'
                        WHEN g23.familia_gobernante = 'PP' THEN 'a_pp'
                        WHEN g19.familia_gobernante = 'PP' THEN 'desde_pp'
                        ELSE 'otro_cambio' END AS grupo
            FROM gobierno_municipal g23
            JOIN gobierno_municipal g19 ON g19.cod_ine = g23.cod_ine
                                       AND g19.legislatura = 2019
            WHERE g23.legislatura = 2023),
        tramo AS (
            SELECT codigo_ine, any_value(tramo) AS tramo
            FROM metricas_presupuesto WHERE anio = 2022 AND codigo_ine IS NOT NULL
            GROUP BY 1)
        SELECT c.codigo_ine, c.ejercicio, c.aco::INT AS aco, c.ofp::INT AS ofp,
               g.grupo, coalesce(t.tramo, 'desconocido') AS tramo,
               (d.codigo_ine IS NOT NULL)::INT AS dana
        FROM control_interno_eell c
        JOIN g USING (codigo_ine)
        LEFT JOIN tramo t USING (codigo_ine)
        LEFT JOIN municipios_dana d USING (codigo_ine)
        WHERE c.tipo_entidad = 'ayuntamiento' AND c.rinde
          AND c.ejercicio BETWEEN 2019 AND 2024
        """
    ).df()


def _ajustar(d: pd.DataFrame, y: str, terminos: list[str]):
    """MCO con efectos fijos de ayuntamiento (transformación within) y de año × tramo,
    errores agrupados por ayuntamiento."""
    # Año × tramo, omitiendo el primer año de cada tramo: el nivel de cada tramo ya lo
    # absorbe el efecto fijo de ayuntamiento (si no, las columnas son colineales).
    primero = d["ejercicio"] == d["ejercicio"].min()
    fe = pd.get_dummies(
        (d["ejercicio"].astype(str) + "|" + d["tramo"]).where(~primero), dtype=float
    )
    x = pd.concat([d[terminos].astype(float), fe], axis=1)
    datos = pd.concat([d[[y]].astype(float), x], axis=1)
    datos = datos - datos.groupby(d["codigo_ine"].values).transform("mean")
    datos = datos.loc[:, (datos.abs().sum() > 1e-9) | (datos.columns == y)]
    xs = datos.drop(columns=[y])
    m = sm.OLS(datos[y], xs).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(d["codigo_ine"])[0]}
    )
    return m


def _did(df: pd.DataFrame, y: str, post_desde: int) -> pd.DataFrame:
    d = df.reset_index(drop=True).copy()
    d["post"] = (d["ejercicio"] >= post_desde).astype(int)
    d["dana_post"] = d["dana"] * (d["ejercicio"] >= 2024).astype(int)
    terminos = []
    for g in GRUPOS:
        d[f"post_{g}"] = d["post"] * (d["grupo"] == g).astype(int)
        terminos.append(f"post_{g}")
    terminos.append("dana_post")
    m = _ajustar(d, y, terminos)
    return pd.DataFrame(
        [
            {
                "resultado": y,
                "termino": t,
                "coef": m.params[t],
                "ee": m.bse[t],
                "p_valor": m.pvalues[t],
                "n_obs": int(m.nobs),
                "n_ayuntamientos": d["codigo_ine"].nunique(),
            }
            for t in terminos
        ]
    )


def _eventos(df: pd.DataFrame, y: str) -> pd.DataFrame:
    d = df.reset_index(drop=True).copy()
    terminos = []
    for g in GRUPOS:
        for a in sorted(d["ejercicio"].unique()):
            if a == 2022:
                continue
            col = f"e_{g}_{a}"
            d[col] = ((d["grupo"] == g) & (d["ejercicio"] == a)).astype(int)
            terminos.append(col)
    m = _ajustar(d, y, terminos)
    return pd.DataFrame(
        [
            {
                "resultado": y,
                "grupo": t.split("_", 1)[1].rsplit("_", 1)[0],
                "ejercicio": int(t.rsplit("_", 1)[1]),
                "coef": m.params[t],
                "ee": m.bse[t],
                "p_valor": m.pvalues[t],
            }
            for t in terminos
        ]
    )


def calcular(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    df = panel(con)
    res = []
    for y in RESULTADOS:
        a = _did(df, y, 2023)
        a.insert(0, "especificacion", "post_2023")
        b = _did(df[df["ejercicio"] != 2023], y, 2024)
        b.insert(0, "especificacion", "sin_2023")
        res += [a, b]
    eventos = pd.concat([_eventos(df, y) for y in RESULTADOS], ignore_index=True)
    descriptivo = (
        df.assign(
            periodo=lambda x: x["ejercicio"].map(lambda a: "2019-2022" if a < 2023 else "2023-2024")
        )
        .groupby(["grupo", "periodo"])
        .agg(n_ayuntamientos=("codigo_ine", "nunique"), aco=("aco", "mean"), ofp=("ofp", "mean"))
        .reset_index()
    )
    return pd.concat(res, ignore_index=True), eventos, descriptivo


def main() -> None:
    with connect(read_only=True) as con:
        did, eventos, descriptivo = calcular(con)
    with connect() as con:
        for nombre, df in (
            ("efecto_cambio_gobierno", did),
            ("efecto_cambio_gobierno_eventos", eventos),
            ("control_interno_por_grupo", descriptivo),
        ):
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
    pd.set_option("display.width", 160)
    print(descriptivo.round(3).to_string(index=False))
    print(did.round(4).to_string(index=False))
    print(eventos.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
