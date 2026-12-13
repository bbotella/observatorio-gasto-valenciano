"""Financiación de los partidos en la Comunitat Valenciana: cruces e indicadores.

Fuentes (``warehouse.build_partidos``; docs/fuentes/financiacion_partidos.md):
Sindicatura de Comptes (``sind_*``), Tribunal de Cuentas (``tcu_*``), webs de los partidos
(``partidos_*``) y financiación pública (``fpp_*``), con la BDNS (``subvenciones``) y los
contratos (``adjudicaciones``, ``adjudicaciones_regcon``).

Tablas (solo partidos, grupos, empresas y administraciones; nunca personas físicas):

- ``partidos_proveedores_contratistas``: proveedores y bancos de campañas que nombran la
  Sindicatura o el Tribunal de Cuentas (solo los que no informaron, art. 133 LOREG) y que son
  adjudicatarios de contratos públicos en la CV. Coincidencia por nombre normalizado.
- ``partidos_grupos_nif_partido``: concesiones de ayuntamientos y diputaciones (dotaciones a
  grupos) pagadas al NIF del partido y no al del grupo (Tribunal de Cuentas, informe 1.554).
- ``partidos_subvencion_electoral``: elecciones a Les Corts. Subvención que corresponde por
  escaños y votos (Sindicatura), lo subvencionable tras la fiscalización y lo concedido en la
  BDNS (anticipo + liquidación). Marca los anticipos sin derecho o por encima de lo debido.
- ``partidos_funcionamiento``: subvención anual de funcionamiento de la Generalitat (BDNS)
  frente a la fórmula ajustada por escaños y votos.
- ``partidos_dotaciones``: dotaciones a grupos municipales, provinciales y de Les Corts por
  concejal o diputado.
- ``partidos_deuda``: deuda con entidades de crédito por partido y ejercicio (cuentas de los
  partidos).
- ``partidos_grupos_parlamentarios``: control de las subvenciones a los grupos de Les Corts
  (Sindicatura).

Uso:  uv run python -m analysis.partidos
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from warehouse.build import connect

_NORM = r"""CREATE OR REPLACE TEMP MACRO _nn(s) AS trim(regexp_replace(regexp_replace(
    lower(strip_accents(coalesce(s, ''))),
    '[,.()-]|\b(s\s?l\s?u?|s\s?a\s?u?|sociedad limitada|sociedad anonima|slu|sau|sl|sa|sccl'
    '|limited|inc|nyrt|e)\b', ' ', 'g'), '\s+', ' ', 'g'))"""


def _existe(con, t: str) -> bool:
    return bool(
        con.execute("SELECT count(*) FROM duckdb_tables() WHERE table_name = ?", [t]).fetchone()[0]
    )


def proveedores_contratistas(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    con.execute(_NORM)
    adj = ["SELECT DISTINCT _nn(adjudicatario_nombre) AS k, adjudicatario_nif AS nif, "
           "contrato_id, 'placsp' AS fuente_contrato FROM adjudicaciones"]  # fmt: skip
    if _existe(con, "adjudicaciones_regcon"):
        adj.append(
            "SELECT DISTINCT _nn(adjudicatario_nombre), adjudicatario_nif, contrato_id, "
            "'regcon' FROM adjudicaciones_regcon"
        )
    regcon = _existe(con, "contratos_regcon")
    imp_regcon = (
        "(SELECT importe_adjudicacion_sin_iva FROM contratos_regcon r WHERE r.id = a.contrato_id)"
        if regcon
        else "NULL"
    )
    return con.execute(
        f"""WITH prov AS (
              SELECT 'Sindicatura de Comptes' AS fuente, 'Corts ' || eleccion AS proceso,
                     formacion, tipo, nombre, _nn(nombre) AS k
              FROM sind_electoral_entidades
              UNION ALL
              SELECT 'Tribunal de Cuentas', proceso, formacion, tipo, nombre, _nn(nombre)
              FROM tcu_electorales_entidades_133),
            adj AS ({" UNION ALL ".join(adj)}),
            m AS (
              SELECT p.*, a.nif, a.contrato_id, a.fuente_contrato,
                     coalesce(c.importe_adjudicacion_sin_iva, {imp_regcon}) AS importe,
                     year(c.fecha_ref) AS anio, c.ambito
              FROM prov p JOIN adj a ON a.k = p.k AND length(p.k) >= 5
              LEFT JOIN contratos c ON c.id = a.contrato_id)
            SELECT fuente, proceso, formacion, tipo, nombre,
                   string_agg(DISTINCT nif, ', ') AS nifs_adjudicatario,
                   count(DISTINCT contrato_id) AS contratos,
                   sum(importe) AS importe,
                   min(anio) AS desde, max(anio) AS hasta,
                   string_agg(DISTINCT ambito, ', ') AS ambitos
            FROM m GROUP BY ALL ORDER BY contratos DESC"""
    ).df()


def grupos_nif_partido(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """SELECT s.administracion, coalesce(s.nivel3, s.nivel2) AS concedente,
                  r.siglas AS partido, s.beneficiario_nif AS nif_partido,
                  any_value(s.beneficiario_nombre) AS beneficiario,
                  count(*) AS concesiones, sum(s.importe) AS importe,
                  min(year(s.fecha_concesion)) AS desde, max(year(s.fecha_concesion)) AS hasta
           FROM subvenciones s
           JOIN partidos_registro_partidos r ON r.nif = s.beneficiario_nif
           WHERE s.administracion IS DISTINCT FROM 'GVA'
           GROUP BY ALL ORDER BY importe DESC"""
    ).df()


def subvencion_electoral(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    sind = con.execute(
        """SELECT eleccion, formacion, votos, escanos, subvencion_maxima_eur AS por_resultado,
                  importe_subvencionable_eur AS subvencionable, anticipo_eur AS anticipo_sind,
                  gastos_declarados_eur AS gastos_declarados, propuesta_reduccion
           FROM sind_electoral_formaciones WHERE eleccion >= 2015"""
    ).df()
    bdns = con.execute(
        r"""SELECT year(fecha_concesion) AS anio, beneficiario_nombre, convocatoria, importe
            FROM subvenciones
            WHERE coalesce(nivel3, nivel2) ILIKE 'SUBSECRETAR%JUSTICIA%'
              AND convocatoria ILIKE '%ELECTORAL%'"""
    ).df()
    clave = {
        "PARTIDO POPULAR": "PP",
        "PARTIDO SOCIALISTA": "PSOE",
        "COMPROM": "COMPROMIS",
        "VOX": "VOX",
        "CIUDADANOS": "CS",
        "UNIDES PODEM": "UP-EUPV",
    }

    def formacion(n: str) -> str | None:
        n = n.upper()
        return next((v for k, v in clave.items() if k in n), None)

    bdns["formacion"] = bdns["beneficiario_nombre"].map(formacion)
    bdns["liquidacion"] = bdns["convocatoria"].str.upper().str.contains("LIQUIDACI")
    g = (
        bdns.assign(eleccion=2023)
        .groupby(["eleccion", "formacion"])
        .apply(
            lambda x: pd.Series(
                {
                    "anticipo_bdns": x.loc[~x["liquidacion"], "importe"].sum(),
                    "liquidacion_bdns": x.loc[x["liquidacion"], "importe"].sum(),
                }
            ),
            include_groups=False,
        )
        .reset_index()
    )
    d = sind.merge(g, on=["eleccion", "formacion"], how="left")
    d["concedido_bdns"] = d[["anticipo_bdns", "liquidacion_bdns"]].sum(axis=1, min_count=1)
    d["diferencia_bdns"] = d["concedido_bdns"] - d["subvencionable"]
    d["anticipo"] = d["anticipo_bdns"].fillna(d["anticipo_sind"])
    # Solo con la subvención final conocida: en coaliciones (Podem 2019 en UP-EUPV) el anticipo
    # se cobra con un nombre y la subvención final figura con otro.
    d["anticipo_a_devolver"] = (d["anticipo"] - d["subvencionable"]).clip(lower=0)
    d["alerta"] = np.where(
        d["anticipo_a_devolver"] > 0,
        "anticipo por encima del derecho final: debe reintegrarse (comprobar el reintegro)",
        None,
    )
    return d


def funcionamiento(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    d = con.execute(
        r"""SELECT year(fecha_concesion) AS anio, beneficiario_nombre AS partido,
                   sum(importe) AS importe
            FROM subvenciones
            WHERE coalesce(nivel3, nivel2) ILIKE 'SUBSECRETAR%JUSTICIA%'
              AND convocatoria ILIKE '%FUNCIONAMIENTO%'
            GROUP BY ALL"""
    ).df()
    res = con.execute(
        """SELECT formacion, votos, escanos FROM sind_electoral_formaciones
           WHERE eleccion = 2023 AND escanos > 0"""
    ).df()
    nombre = {"PP": "PARTIDO POPULAR", "PSOE": "PARTIDO SOCIALISTA", "COMPROMIS": "COMPROM",
              "VOX": "VOX"}  # fmt: skip
    res["clave"] = res["formacion"].map(nombre)
    d["clave"] = d["partido"].map(
        lambda p: next((v for v in nombre.values() if v in p.upper()), None)
    )
    # Fórmula (euros por escaño y por voto) ajustada con los años completos de la legislatura.
    x = d[d["anio"].between(2024, 2026)].merge(res, on="clave")
    a = x[["escanos", "votos"]].to_numpy(float)
    coef, *_ = np.linalg.lstsq(a, x["importe"].to_numpy(float), rcond=None)
    d = d.merge(res[["clave", "escanos", "votos"]], on="clave", how="left")
    leg = d["anio"] >= 2024
    d.loc[leg, "importe_formula"] = coef[0] * d.loc[leg, "escanos"] + coef[1] * d.loc[leg, "votos"]
    d["diferencia_formula"] = d["importe"] - d["importe_formula"]
    d["eur_escano"], d["eur_voto"] = coef[0], coef[1]
    return d.drop(columns="clave").sort_values(["anio", "importe"], ascending=[True, False])


def dotaciones(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    loc = con.execute(
        """SELECT administracion, nombre_administracion, ejercicio,
                  string_agg(DISTINCT grupo, ' / ') AS grupo, partido,
                  max(concejales) AS concejales,
                  sum(importe) FILTER (WHERE concepto IN ('asignado', 'abonado')) AS importe,
                  sum(importe) FILTER (WHERE concepto IN ('reintegro', 'reintegrado'))
                    AS reintegrado
           FROM fpp_dotaciones_grupos_locales
           WHERE concepto IN ('asignado', 'abonado', 'reintegro', 'reintegrado')
           GROUP BY administracion, nombre_administracion, ejercicio, partido"""
    ).df()
    corts = con.execute(
        """SELECT 'CORTS' AS administracion, 'Les Corts' AS nombre_administracion, ejercicio,
                  grupo, partido, max(diputados) AS concejales,
                  sum(importe_periodo) FILTER (WHERE concepto = 'total') AS importe,
                  NULL::DOUBLE AS reintegrado
           FROM fpp_grupos_parlamentarios GROUP BY ALL"""
    ).df()
    d = pd.concat([loc, corts], ignore_index=True)
    d["importe_por_cargo"] = d["importe"] / d["concejales"].where(d["concejales"] > 0)
    return d


def deuda(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """SELECT partido, entidad, ambito, ejercicio, importe AS deuda_entidades_credito
           FROM partidos_cuentas_anuales
           WHERE tipo = 'partida' AND concepto = 'deuda_entidades_credito'
           ORDER BY partido, entidad, ejercicio"""
    ).df()


def grupos_parlamentarios(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """SELECT ejercicio, grupo, subvencion_total, subvencion_justificada,
                  subvencion_no_justificada, reintegros, total_a_reintegrar,
                  aportacion_partido_cuentas, fecha_entrega_cuentas, n_incidencias
           FROM sind_grupos_parlamentarios_resumen ORDER BY ejercicio, grupo"""
    ).df()


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    return {
        "partidos_proveedores_contratistas": proveedores_contratistas(con),
        "partidos_grupos_nif_partido": grupos_nif_partido(con),
        "partidos_subvencion_electoral": subvencion_electoral(con),
        "partidos_funcionamiento": funcionamiento(con),
        "partidos_dotaciones": dotaciones(con),
        "partidos_deuda": deuda(con),
        "partidos_grupos_parlamentarios": grupos_parlamentarios(con),
    }


def main() -> None:
    with connect(read_only=True) as con:
        if not _existe(con, "sind_electoral_formaciones"):
            print("(sin semillas de partidos)")
            return
        res = calcular(con)
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
    pd.set_option("display.width", 220)
    for nombre, df in res.items():
        print(f"\n{nombre}: {len(df)} filas")
        print(df.head(12).round(2).to_string(index=False)[:2500])


if __name__ == "__main__":
    main()
