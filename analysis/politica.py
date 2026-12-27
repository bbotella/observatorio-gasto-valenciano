"""¿Cambian los indicadores de control de los ayuntamientos tras el cambio de gobierno de 2023?

Diseño de diferencias en diferencias sobre un panel ayuntamiento × ejercicio (desde 2019):

    y_it = α_i + γ_t × tramo_i + Σ_g β_g · post_t · grupo_ig + δ · post_t · dana_i + ε_it

- ``y``: el ayuntamiento comunica a la Sindicatura acuerdos contrarios a reparos (ACO) u
  omisiones de fiscalización previa (OFP) en el ejercicio (modelo lineal de probabilidad).
- ``grupo``: transición de 2023 según el partido gobernante al inicio de la legislatura
  (ICV): ``a_pp`` (cambia y pasa a gobernar el PP), ``desde_pp`` (el PP pierde la
  alcaldía), ``otro_cambio`` y la referencia ``sin_cambio``.
- ``post``: desde 2023 (especificación ``post_2023``) o desde 2024, descartando el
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
# Indicadores de contratación por ayuntamiento y año (PLACSP). Panel desde 2021: antes de
# 2021 la cobertura de PLACSP, sobre todo de menores, es mucho menor.
RESULTADOS_CONTRATOS = ("oferta_unica", "negociado", "peso_menores", "fraccionamiento")
MIN_LICITACIONES = 3
MIN_MENORES = 5


_SQL_GRUPOS = """
    SELECT g23.cod_ine AS codigo_ine,
           CASE WHEN NOT coalesce(g23.cambio_partido, FALSE) THEN 'sin_cambio'
                WHEN g23.familia_gobernante = 'PP' THEN 'a_pp'
                WHEN g19.familia_gobernante = 'PP' THEN 'desde_pp'
                ELSE 'otro_cambio' END AS grupo
    FROM gobierno_municipal g23
    JOIN gobierno_municipal g19 ON g19.cod_ine = g23.cod_ine AND g19.legislatura = 2019
    WHERE g23.legislatura = 2023"""


def panel(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        f"""
        WITH g AS ({_SQL_GRUPOS}),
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
          AND c.ejercicio BETWEEN 2019 AND year(current_date)
        """
    ).df()


def panel_contratos(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Ayuntamiento × año con tasas de contratación (NaN si hay pocos contratos):

    - ``oferta_unica``: licitaciones (no menores) con una sola oferta;
    - ``negociado``: licitaciones por negociado sin publicidad;
    - ``peso_menores``: importe adjudicado en menores sobre el total;
    - ``fraccionamiento``: menores con alerta de posible fraccionamiento (art. 99).
    """
    return con.execute(
        f"""
        WITH g AS ({_SQL_GRUPOS}),
        tramo AS (
            SELECT codigo_ine, any_value(tramo) AS tramo
            FROM metricas_presupuesto WHERE anio = 2022 AND codigo_ine IS NOT NULL
            GROUP BY 1),
        fr AS (SELECT DISTINCT contrato_id FROM alertas_contratos
               WHERE indicador = 'fraccionamiento'),
        c AS (
            SELECT c.codigo_ine, year(c.fecha_ref) AS ejercicio,
                   c.feed = 'menores' AS menor,
                   c.n_ofertas_max, c.procedimiento,
                   coalesce(c.importe_adjudicacion_sin_iva, 0) AS importe,
                   fr.contrato_id IS NOT NULL AS fracc
            FROM contratos c LEFT JOIN fr ON fr.contrato_id = c.id
            WHERE c.administracion = c.codigo_ine
              AND year(c.fecha_ref) BETWEEN 2021 AND year(current_date)
              AND c.procedimiento IS DISTINCT FROM 'Derivado de acuerdo marco'
              -- basados en acuerdos marco o SDA: una sola empresa posible
              AND coalesce(c.sistema_contratacion_code, '') NOT IN ('3', '4')),
        a AS (
            SELECT codigo_ine, ejercicio,
                   count(*) FILTER (WHERE NOT menor) AS licitaciones,
                   count(*) FILTER (WHERE menor) AS menores,
                   avg((n_ofertas_max = 1)::INT) FILTER (WHERE NOT menor
                       AND n_ofertas_max IS NOT NULL) AS oferta_unica,
                   avg((procedimiento = 'Negociado sin publicidad')::INT)
                       FILTER (WHERE NOT menor) AS negociado,
                   sum(importe) FILTER (WHERE menor) / nullif(sum(importe), 0) AS peso_menores,
                   avg(fracc::INT) FILTER (WHERE menor) AS fraccionamiento
            FROM c GROUP BY 1, 2)
        SELECT a.codigo_ine, a.ejercicio, a.licitaciones, a.menores,
               CASE WHEN a.licitaciones >= {MIN_LICITACIONES} THEN a.oferta_unica END
                 AS oferta_unica,
               CASE WHEN a.licitaciones >= {MIN_LICITACIONES} THEN a.negociado END
                 AS negociado,
               CASE WHEN a.licitaciones + a.menores >= {MIN_LICITACIONES + MIN_MENORES}
                    THEN a.peso_menores END AS peso_menores,
               CASE WHEN a.menores >= {MIN_MENORES} THEN a.fraccionamiento END
                 AS fraccionamiento,
               g.grupo, coalesce(t.tramo, 'desconocido') AS tramo,
               (d.codigo_ine IS NOT NULL)::INT AS dana
        FROM a JOIN g USING (codigo_ine)
        LEFT JOIN tramo t USING (codigo_ine)
        LEFT JOIN municipios_dana d USING (codigo_ine)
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
    d = df.dropna(subset=[y]).reset_index(drop=True).copy()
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
    d = df.dropna(subset=[y])
    # En enero puede haber datos de un grupo antes que del grupo de referencia.
    # Sin este último, su efecto no se distingue del efecto común del año.
    con_referencia = d.loc[d["grupo"] == "sin_cambio", "ejercicio"]
    d = d[d["ejercicio"].isin(con_referencia)].reset_index(drop=True).copy()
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
            # _ajustar elimina los términos sin observaciones en un grupo y año.
            if t in m.params
        ]
    )


def _estimar(df: pd.DataFrame, resultados: tuple[str, ...], fuente: str):
    res = []
    for y in resultados:
        a = _did(df, y, 2023)
        a.insert(0, "especificacion", "post_2023")
        b = _did(df[df["ejercicio"] != 2023], y, 2024)
        b.insert(0, "especificacion", "sin_2023")
        res += [a, b]
    did = pd.concat(res, ignore_index=True)
    eventos = pd.concat([_eventos(df, y) for y in resultados], ignore_index=True)
    did.insert(0, "fuente", fuente)
    eventos.insert(0, "fuente", fuente)
    return did, eventos


def calcular(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    df = panel(con)
    did, eventos = _estimar(df, RESULTADOS, "sindicatura")
    dc = panel_contratos(con)
    did_c, eventos_c = _estimar(dc, RESULTADOS_CONTRATOS, "placsp")
    descriptivo = (
        df.assign(periodo=lambda x: x["ejercicio"].map(lambda a: "pre" if a < 2023 else "post"))
        .groupby(["grupo", "periodo"])
        .agg(n_ayuntamientos=("codigo_ine", "nunique"), aco=("aco", "mean"), ofp=("ofp", "mean"))
        .reset_index()
    )
    desc_c = (
        dc[dc["ejercicio"] != 2023]
        .assign(periodo=lambda x: x["ejercicio"].map(lambda a: "pre" if a < 2023 else "post"))
        .groupby(["grupo", "periodo"])
        .agg(
            n_ayuntamientos=("codigo_ine", "nunique"),
            **{y: (y, "mean") for y in RESULTADOS_CONTRATOS},
        )
        .reset_index()
    )
    descriptivo = descriptivo.merge(
        desc_c, on=["grupo", "periodo"], how="outer", suffixes=("", "_contratos")
    )
    return (
        pd.concat([did, did_c], ignore_index=True),
        pd.concat([eventos, eventos_c], ignore_index=True),
        descriptivo,
    )


def seguimiento(eventos: pd.DataFrame, alfa: float = 0.05) -> pd.DataFrame:
    """Vigilancia automática del estudio de eventos: para cada resultado y grupo, años
    posteriores a 2023 con efecto significativo y si hay al menos dos seguidos con el mismo
    signo (``persistente``). Un año suelto significativo es esperable por azar."""
    filas = []
    post = eventos[eventos["ejercicio"] >= 2023]
    for (fuente, res, grupo), g in post.groupby(["fuente", "resultado", "grupo"]):
        g = g.sort_values("ejercicio")
        sig = g[g["p_valor"] < alfa]
        persistente = False
        anios = g["ejercicio"].tolist()
        for a, b in zip(anios, anios[1:], strict=False):
            ga, gb = g[g["ejercicio"] == a].iloc[0], g[g["ejercicio"] == b].iloc[0]
            if (
                b == a + 1
                and ga["p_valor"] < alfa
                and gb["p_valor"] < alfa
                and (ga["coef"] > 0) == (gb["coef"] > 0)
            ):
                persistente = True
        filas.append(
            {
                "fuente": fuente,
                "resultado": res,
                "grupo": grupo,
                "anios_significativos": ", ".join(str(int(a)) for a in sig["ejercicio"]),
                "coef_ultimo": float(g["coef"].iloc[-1]),
                "p_ultimo": float(g["p_valor"].iloc[-1]),
                "persistente": persistente,
            }
        )
    return pd.DataFrame(filas)


def main() -> None:
    with connect(read_only=True) as con:
        did, eventos, descriptivo = calcular(con)
    with connect() as con:
        for nombre, df in (
            ("efecto_cambio_gobierno", did),
            ("efecto_cambio_gobierno_eventos", eventos),
            ("control_interno_por_grupo", descriptivo),
            ("seguimiento_cambio_gobierno", seguimiento(eventos)),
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
