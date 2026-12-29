"""¿Gastan más los ayuntamientos en publicidad, fiestas y pequeñas obras antes de las elecciones?

Hipótesis (docs/fuentes/financiacion_partidos.md, «gasto de campaña pagado con dinero
municipal»): en los meses previos a las elecciones locales, el gobierno municipal concentra
contratos que le dan visibilidad (publicidad institucional, eventos y fiestas, asfaltado y
pequeñas obras «inaugurables»). La LOREG (art. 50) prohíbe además las campañas institucionales
desde la convocatoria hasta el día de la votación.

**Medida robusta a la cobertura.** La publicación de los contratos menores en PLACSP creció
mucho entre 2019 y 2022, así que no se comparan importes entre años, sino la **cuota** del
gasto anual de cada categoría que cae en la ventana previa: para cada ayuntamiento y «año
electoral» A (de junio de A-1 a mayo de A),

- ``cuota_pre``: importe del 1-dic de A-1 al 27-may de A / importe del 1-jun de A-1 al
  31-may de A;
- ``cuota_campana``: lo mismo para la ventana de la convocatoria (del 4-abr al 27-may).

Se compara la cuota de 2023 (elecciones del 28-5-2023) con la media de los mismos meses en
años sin elecciones locales (2022, 2024, 2025 y 2026). El ciclo de 2019 no se puede usar:
PLACSP no cubre bien la segunda mitad de 2018. Solo PLACSP; el 2023 de la Generalitat no es
comparable (sus elecciones coincidieron, pero no es un gobierno municipal).

Tablas:
- ``ciclo_electoral_resumen``: por categoría, la cuota agregada en 2023 frente a los años
  de referencia y la prueba de Wilcoxon emparejada por ayuntamiento;
- ``ciclo_electoral_municipios``: por ayuntamiento y categoría, cuotas y exceso estimado;
- ``ciclo_electoral_margen``: el exceso según lo reñida que fue la elección de 2019 (margen
  del gobierno saliente).

Son indicios agregados, no prueba de nada: hay fiestas de primavera, subvenciones con plazo
y obras que se terminan antes del verano. Por eso se compara con los mismos meses de otros
años.

Uso:  uv run python -m analysis.ciclo_electoral
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from analysis import reparto
from warehouse.build import connect

ELECTORAL = 2023
# Una ventana anterior y tres posteriores a la elección estudiada, de junio a mayo.
REFERENCIA = (ELECTORAL - 1, ELECTORAL + 1, ELECTORAL + 2, ELECTORAL + 3)
MIN_IMPORTE_ANUAL = 20_000  # por ayuntamiento y categoría: por debajo, la cuota es ruido
MIN_ANIOS_REF = 2

# Categorías por CPV (prefijo) u objeto. Orden: la primera que coincide.
CATEGORIAS = {
    "publicidad_comunicacion": (
        ("7934", "7982", "7981", "7980", "2246", "2245", "9221", "7941"),
        r"publicidad|publicitari|campa[ñn]a (de )?(difusi|comunicaci|promoci|sensibiliz)"
        r"|difusi[oó]n|comunicaci[oó]n institucional|cartel|folleto|revista municipal"
        r"|buzoneo|imprenta|impresi[oó]n de|valla|mupi|merchandising|v[ií]deo promocional",
    ),
    "eventos_fiestas": (
        ("7995", "7952", "9231", "9232", "9233", "9234", "9236", "5552"),
        r"fiesta|festes|festival|concierto|concert|espect[aá]cul|orquesta|verbena"
        r"|fuegos artificiales|pirot[eè]cn|castillo de fuegos|animaci[oó]n|carnaval|falla"
        r"|moros|disco ?m[oò]vil|actuaci[oó]n musical|feria|fira|cabalgata",
    ),
    "obras_visibles": (
        ("45233", "45232", "45316", "45112711", "45236", "45212"),
        r"asfalt|pavimen|acera|vorera|alumbrado|enllumenat|reurbaniz|parque|jard[ií]n"
        r"|parc |plaza|pla[çc]a|rotonda|glorieta",
    ),
}


def _categoria_sql() -> str:
    casos = []
    for nombre, (cpvs, regex) in CATEGORIAS.items():
        cpv = " OR ".join(f"starts_with(coalesce(cpv_principal, ''), '{p}')" for p in cpvs)
        extra = " AND tipo_contrato = 'Obras'" if nombre == "obras_visibles" else ""
        casos.append(
            f"WHEN (({cpv}) OR regexp_matches(lower(coalesce(objeto, '')), '{regex}')){extra} "
            f"THEN '{nombre}'"
        )
    return "CASE " + " ".join(casos) + " ELSE 'resto' END"


# Financiación externa de las obras (para separar el calendario electoral de los plazos de los
# fondos): código de fondos UE de PLACSP o mención en el objeto.
RE_FONDOS_UE = (
    r"prtr|next ?generation|mrr|mecanismo de recuperaci|plan de recuperaci|feder|fondos? "
    r"europeos?|uni[oó]n europea|react|dus 5000|fondos? (de la )?ue\b"
)
RE_PLANES = (
    r"plan provincial|ppos|planes provinciales|obras y servicios|planifica|edificant"
    r"|fondo de cooperaci|fons de cooperaci|pla d.inversions|plan de inversiones"
    r"|diputaci|subvencionad|financiad|cofinanciad|ivace|conselleria"
)


def contratos(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Contratos de ayuntamientos (PLACSP) con categoría, financiación y fecha."""
    ue = (
        "coalesce((SELECT fondos_ue FROM financiacion_ue u WHERE u.contrato_id = c.id), FALSE)"
        if con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'financiacion_ue'"
        ).fetchone()[0]
        else "FALSE"
    )
    return con.execute(
        f"""SELECT codigo_ine, fecha_ref::DATE AS f,
                   coalesce(importe_adjudicacion_sin_iva, 0) AS importe,
                   {_categoria_sql()} AS categoria,
                   CASE WHEN {ue} OR regexp_matches(lower(coalesce(objeto, '')), '{RE_FONDOS_UE}')
                        THEN 'fondos_ue'
                        WHEN regexp_matches(lower(coalesce(objeto, '')), '{RE_PLANES}')
                        THEN 'planes_subvenciones'
                        ELSE 'sin_mencion' END AS financiacion
            FROM contratos c
            WHERE ambito = 'local' AND codigo_ine IS NOT NULL AND length(codigo_ine) = 5
              AND fecha_ref >= DATE '{min(REFERENCIA) - 1}-06-01'
              AND fecha_ref < DATE '{max(REFERENCIA)}-06-01'
              AND importe_adjudicacion_sin_iva > 0"""
    ).df()


def por_financiacion(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Obras visibles separadas por financiación: ¿persiste el adelanto sin fondos externos?"""
    o = df[df["categoria"] == "obras_visibles"]
    partes = []
    for fin, x in o.groupby("financiacion"):
        r, _ = comparar(cuotas(x.assign(categoria=f"obras_visibles_{fin}")))
        partes.append(r[r["categoria"] != "total"])
    # Peso de la financiación externa en la ventana previa de cada año.
    f = pd.to_datetime(o["f"])
    anio = np.where(f.dt.month >= 6, f.dt.year + 1, f.dt.year)
    pre = (f.dt.month == 12) | (f.dt.month <= 4) | ((f.dt.month == 5) & (f.dt.day <= 27))
    w = o[pre].assign(anio=anio[pre.to_numpy()])
    cuota = (
        (w.groupby(["anio", "financiacion"])["importe"].sum() / w.groupby("anio")["importe"].sum())
        .rename("cuota_importe_pre")
        .reset_index()
    )
    resumen = pd.concat(partes, ignore_index=True)
    return resumen, cuota


def cuotas(df: pd.DataFrame) -> pd.DataFrame:
    """Una fila por ayuntamiento, categoría y año electoral: importes anual, previo (dic-may)
    y de campaña (4-abr a 27-may)."""
    f = pd.to_datetime(df["f"])
    anio = np.where(f.dt.month >= 6, f.dt.year + 1, f.dt.year)
    d = df.assign(anio=anio)
    m, dia = f.dt.month, f.dt.day
    pre = (m == 12) | (m <= 4) | ((m == 5) & (dia <= 27))
    camp = ((m == 4) & (dia >= 4)) | ((m == 5) & (dia <= 27))
    d = d.assign(pre=np.where(pre, d["importe"], 0.0), campana=np.where(camp, d["importe"], 0.0))
    todas = d.assign(categoria="total")
    g = (
        pd.concat([d, todas])
        .groupby(["codigo_ine", "categoria", "anio"], as_index=False)[["importe", "pre", "campana"]]
        .sum()
    )
    g = g[g["anio"].isin((ELECTORAL, *REFERENCIA))]
    g["cuota_pre"] = g["pre"] / g["importe"]
    g["cuota_campana"] = g["campana"] / g["importe"]
    return g


def comparar(g: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    v = g[g["importe"] >= MIN_IMPORTE_ANUAL]
    e = v[v["anio"] == ELECTORAL].set_index(["codigo_ine", "categoria"])
    r = (
        v[v["anio"].isin(REFERENCIA)]
        .groupby(["codigo_ine", "categoria"])
        .agg(
            anios_ref=("anio", "nunique"),
            cuota_pre_ref=("cuota_pre", "mean"),
            cuota_campana_ref=("cuota_campana", "mean"),
            importe_ref=("importe", "mean"),
        )
    )
    m = e.join(r, how="inner")
    m = m[m["anios_ref"] >= MIN_ANIOS_REF].reset_index()
    m["dif_cuota_pre"] = m["cuota_pre"] - m["cuota_pre_ref"]
    m["dif_cuota_campana"] = m["cuota_campana"] - m["cuota_campana_ref"]
    # Importe de la ventana previa por encima de lo que daría la cuota habitual.
    m["exceso_pre"] = m["pre"] - m["cuota_pre_ref"] * m["importe"]
    filas = []
    for cat, x in m.groupby("categoria"):
        fila = {"categoria": cat, "ayuntamientos": len(x)}
        for k in ("pre", "campana"):
            dif = x[f"dif_cuota_{k}"].to_numpy()
            fila[f"cuota_{k}_{ELECTORAL}"] = x[k].sum() / x["importe"].sum()
            fila[f"cuota_{k}_ref_media"] = x[f"cuota_{k}_ref"].mean()
            fila[f"mediana_dif_{k}"] = float(np.median(dif))
            fila[f"pct_suben_{k}"] = float((dif > 0).mean())
            fila[f"p_wilcoxon_{k}"] = (
                float(wilcoxon(dif).pvalue) if np.any(dif != 0) and len(dif) >= 10 else None
            )
        fila["exceso_pre_total"] = float(x["exceso_pre"].sum())
        filas.append(fila)
    return pd.DataFrame(filas), m


def por_margen(con: duckdb.DuckDBPyConnection, m: pd.DataFrame) -> pd.DataFrame:
    """Diferencia de cuota según lo ajustado del gobierno 2019-2023 (margen de mayoría)."""
    gob = con.execute(
        """SELECT cod_ine AS codigo_ine, margen_mayoria, mayoria_absoluta
           FROM gobierno_municipal WHERE legislatura = 2019"""
    ).df()
    x = m.merge(gob, on="codigo_ine", how="left")
    x["tramo_margen"] = pd.cut(
        x["margen_mayoria"],
        [-np.inf, 0, 2, np.inf],
        labels=["sin mayoría", "mayoría de 1-2 concejales", "mayoría holgada"],
    ).astype(str)
    return (
        x.groupby(["categoria", "tramo_margen"], as_index=False)
        .agg(
            ayuntamientos=("codigo_ine", "count"),
            mediana_dif_pre=("dif_cuota_pre", "median"),
            pct_suben_pre=("dif_cuota_pre", lambda s: float((s > 0).mean())),
            mediana_dif_campana=("dif_cuota_campana", "median"),
        )
        .sort_values(["categoria", "tramo_margen"])
    )


def adjudicatarios(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Obras visibles de la ventana previa (dic.-may.): ¿van a adjudicatarios nuevos para el
    ayuntamiento (sin contratos con él en los 12 meses anteriores) o a los habituales?"""
    reparto.adjudicaciones(con)
    d = con.execute(
        f"""SELECT c.codigo_ine, c.id, c.fecha_ref::DATE AS f, a.importe,
                   {_categoria_sql()} AS categoria, a.nif
            FROM contratos c JOIN _reparto a ON a.contrato_id=c.id
            WHERE c.ambito = 'local' AND length(c.codigo_ine) = 5 AND a.nif IS NOT NULL
              AND c.fecha_ref >= DATE '{min(REFERENCIA) - 2}-12-01'
              AND c.importe_adjudicacion_sin_iva > 0"""
    ).df()
    d["f"] = pd.to_datetime(d["f"])
    m, dia = d["f"].dt.month, d["f"].dt.day
    d["anio"] = np.where(m >= 6, d["f"].dt.year + 1, d["f"].dt.year)
    pre = (m == 12) | (m <= 4) | ((m == 5) & (dia <= 27))
    sel = (d["categoria"] == "obras_visibles") & pre & d["anio"].isin((ELECTORAL, *REFERENCIA))
    # Fecha del contrato anterior del mismo adjudicatario con el mismo ayuntamiento.
    # Considerar la participación previa incluso cuando no se conozca el reparto.
    d = d.sort_values(["f", "id"])
    d["anterior"] = d.groupby(["codigo_ine", "nif"])["f"].shift()
    o = d[sel.loc[d.index] & d["anio"].ne(min(REFERENCIA)) & d["importe"].gt(0)].copy()
    o["nuevo"] = o["anterior"].isna() | (o["f"] - o["anterior"] > pd.Timedelta(days=365))
    return (
        o.groupby("anio")
        .apply(
            lambda x: pd.Series(
                {
                    "contratos": x["id"].nunique(),
                    "importe": x["importe"].sum(),
                    "ayuntamientos": x["codigo_ine"].nunique(),
                    "cuota_importe_nuevos": x.loc[x["nuevo"], "importe"].sum() / x["importe"].sum(),
                    "cuota_contratos_nuevos": x.groupby("id")["nuevo"].any().mean(),
                }
            ),
            include_groups=False,
        )
        .reset_index()
    )


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    df = contratos(con)
    g = cuotas(df.drop(columns="financiacion"))
    resumen, m = comparar(g)
    fin, fin_cuota = por_financiacion(df)
    nombres = con.execute(
        "SELECT codigo_ine, any_value(nombre) AS municipio FROM entidades "
        "WHERE codigo_ine IS NOT NULL GROUP BY 1"
    ).df()
    m = m.merge(nombres, on="codigo_ine", how="left")
    return {
        "ciclo_electoral_resumen": resumen,
        "ciclo_electoral_municipios": m,
        "ciclo_electoral_margen": por_margen(con, m),
        "ciclo_electoral_financiacion": fin,
        "ciclo_electoral_financiacion_cuota": fin_cuota,
        "ciclo_electoral_adjudicatarios": adjudicatarios(con),
    }


def main() -> None:
    with connect(read_only=True) as con:
        res = calcular(con)
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
    pd.set_option("display.width", 220)
    print(res["ciclo_electoral_resumen"].round(3).to_string(index=False))
    print(res["ciclo_electoral_margen"].round(3).to_string(index=False))
    print(res["ciclo_electoral_financiacion"].round(3).to_string(index=False))
    print(res["ciclo_electoral_financiacion_cuota"].round(3).to_string(index=False))
    print(res["ciclo_electoral_adjudicatarios"].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
