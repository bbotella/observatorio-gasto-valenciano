"""Redes de empresas vinculadas y contratación.

Dos empresas están **vinculadas** si comparten un administrador, consejero, apoderado o
socio fundador inscrito en el BORME (registros de la CV, desde 2019), sea persona física o
jurídica. Con esos vínculos se forman grupos (componentes conexas del grafo) entre las
empresas que son adjudicatarias en PLACSP o en el REGCON.

Tablas:

- ``redes_grupos``: grupo de empresas vinculadas (``grupo_id``), con sus empresas.
- ``redes_organos``: órganos de contratación que adjudican a **dos o más empresas del mismo
  grupo**: nº de empresas, contratos e importe. Puede ser normal (filiales de un grupo que
  se especializan) o indicar competencia aparente entre empresas que en realidad son una.
- ``fraccionamiento_vinculadas``: contratos menores del mismo órgano y tipo adjudicados en
  12 meses a empresas del mismo grupo que **juntas** superan el umbral del contrato menor
  (LCSP art. 118) aunque ninguna por separado lo haga. Es la forma de fraccionamiento que
  el indicador por adjudicatario no ve.

Solo cuentan cargos de control (administradores, consejeros, presidentes, socios
fundadores): los apoderados encadenan empresas sin relación. Se descartan las personas que
figuran en más de ``MAX_EMPRESAS_PERSONA`` sociedades (administradores profesionales) y los
grupos de más de ``MAX_TAMANO_GRUPO`` empresas, que son cadenas poco significativas. Los
nombres de las personas que unen las empresas **no se exportan**: el portal solo muestra
empresas.

Uso:  uv run python -m analysis.redes
"""

from __future__ import annotations

import duckdb
import networkx as nx
import pandas as pd

from analysis.indicadores import contratos as ic
from analysis.indicadores import empresas
from analysis.indicadores import reglas as R
from warehouse.build import connect

MAX_EMPRESAS_PERSONA = 8
V1_DIAS = 60  # gemelas PLACSP-REGCON: días de diferencia entre sus fechas
MAX_TAMANO_GRUPO = 30  # grupos mayores: cadenas de vínculos poco significativas
MENOR_OBRAS = 40_000
MENOR_OTROS = 15_000
# Solo cargos de control: administradores, consejeros, presidentes y socios fundadores. Los
# apoderados (abogados, gestores, representantes de bancos) encadenan empresas sin relación.
CARGOS_CONTROL = "^(Adm|Cons|Con\\.|Presidente|Vicepresid|S\\.Fundador|Socio)"


def _tabla(con: duckdb.DuckDBPyConnection, nombre: str) -> bool:
    return bool(
        con.execute(
            """SELECT count(*) FROM (SELECT table_name FROM duckdb_tables()
                                     UNION ALL SELECT view_name FROM duckdb_views())
               WHERE table_name = ?""",
            [nombre],
        ).fetchall()[0][0]
    )


def adjudicatarios(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Contratos (PLACSP y REGCON) con la hoja registral del adjudicatario."""
    empresas.registrar_udf(con)
    partes = [
        # Sin identificador de órgano en PLACSP se usa su nombre: con NULL se juntarían
        # contratos de órganos distintos.
        """SELECT 'placsp' AS fuente, c.id AS contrato_id,
                  coalesce(c.organo_id, c.organo_nombre) AS organo_id,
                  c.organo_nombre, c.feed, c.tipo_contrato,
                  coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva) AS importe,
                  c.fecha_ref AS fecha, a.adjudicatario_nombre AS nombre,
                  c.objeto, c.tramitacion_code
           FROM contratos c JOIN adjudicaciones a ON a.contrato_id = c.id"""
    ]
    if _tabla(con, "regcon"):
        partes.append(
            """SELECT 'regcon', r.id, coalesce(r.organo_id, r.organo_nombre), r.organo_nombre,
                      r.feed, r.tipo_contrato,
                      r.importe_adjudicacion_sin_iva, r.fecha_ref, a.adjudicatario_nombre,
                      r.objeto, r.tramitacion_code
               FROM contratos_regcon r JOIN adjudicaciones_regcon a ON a.contrato_id = r.id"""
        )
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _adj AS
            SELECT * FROM ({" UNION ALL ".join(partes)}) WHERE nombre IS NOT NULL"""
    )
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _adj_claves AS
           SELECT nombre, clave_empresa(nombre) AS clave
           FROM (SELECT DISTINCT nombre FROM _adj)"""
    )
    return con.execute(
        """SELECT a.*, x.hoja, x.denominacion
           FROM _adj a JOIN _adj_claves k USING (nombre)
           JOIN cruce_empresas x ON x.clave = k.clave"""
    ).df()


def vinculos(con: duckdb.DuckDBPyConnection, hojas: set[str]) -> pd.DataFrame:
    """Aristas empresa–empresa (hojas) que comparten persona con cargo de control."""
    con.register("_hojas", pd.DataFrame({"hoja": sorted(hojas)}))
    df = con.execute(
        f"""
        WITH p AS (
            SELECT DISTINCT hoja,
                   regexp_replace(upper(strip_accents(nombre)), '[^A-Z0-9 ]', '', 'g') AS persona
            FROM borme_cargos
            WHERE tipo = 'nombramientos' AND regexp_matches(cargo, '{CARGOS_CONTROL}')
              AND nombre IS NOT NULL),
        f AS (SELECT persona FROM p GROUP BY 1
              HAVING count(DISTINCT hoja) BETWEEN 2 AND {MAX_EMPRESAS_PERSONA}),
        q AS (SELECT p.* FROM p JOIN f USING (persona) JOIN _hojas USING (hoja))
        SELECT a.hoja AS hoja_a, b.hoja AS hoja_b, count(DISTINCT a.persona) AS personas
        FROM q a JOIN q b ON a.persona = b.persona AND a.hoja < b.hoja
        GROUP BY 1, 2
        """
    ).df()
    con.unregister("_hojas")
    return df


def grupos(aristas: pd.DataFrame) -> pd.DataFrame:
    g = nx.Graph()
    g.add_edges_from(zip(aristas["hoja_a"], aristas["hoja_b"], strict=True))
    filas = []
    for i, comp in enumerate(sorted(nx.connected_components(g), key=len, reverse=True), 1):
        for hoja in comp:
            filas.append({"grupo_id": i, "hoja": hoja, "tamano_grupo": len(comp)})
    return pd.DataFrame(filas, columns=["grupo_id", "hoja", "tamano_grupo"])


def build(con: duckdb.DuckDBPyConnection) -> None:
    if not (_tabla(con, "borme_cargos") and _tabla(con, "cruce_empresas")):
        print("  (sin BORME)")
        return
    adj = adjudicatarios(con)
    ar = vinculos(con, set(adj["hoja"]))
    gr = grupos(ar)
    con.register("_gr", gr)
    con.register("_adjh", adj)
    con.execute(
        """CREATE OR REPLACE TABLE redes_grupos AS
           SELECT g.grupo_id, g.tamano_grupo, g.hoja,
                  any_value(a.denominacion) AS empresa,
                  count(DISTINCT a.contrato_id) AS contratos, sum(a.importe) AS importe
           FROM _gr g JOIN _adjh a USING (hoja)
           GROUP BY ALL"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE redes_organos AS
           SELECT a.fuente, a.organo_id, any_value(a.organo_nombre) AS organo_nombre,
                  g.grupo_id, count(DISTINCT a.hoja) AS empresas_del_grupo,
                  string_agg(DISTINCT a.denominacion, ' · ') AS empresas,
                  count(DISTINCT a.contrato_id) AS contratos, sum(a.importe) AS importe,
                  min(a.fecha) AS desde, max(a.fecha) AS hasta
           FROM _adjh a JOIN _gr g USING (hoja)
           WHERE g.tamano_grupo <= {MAX_TAMANO_GRUPO}
           GROUP BY a.fuente, a.organo_id, g.grupo_id
           HAVING count(DISTINCT a.hoja) >= 2
           ORDER BY importe DESC"""
    )
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _vm AS
            SELECT a.fuente, a.contrato_id, a.organo_id, a.organo_nombre, a.tipo_contrato,
                   a.fecha, a.importe, a.hoja, a.denominacion, g.grupo_id, a.objeto,
                   -- umbral legal: TRLCSP antes del 9-3-2018 y DA 54.ª para los agentes de
                   -- ciencia y del SNS (docs/analisis/revision_menores.md, V2)
                   CASE WHEN a.tipo_contrato = 'Obras'
                             THEN CASE WHEN a.fecha < DATE '{ic.FECHA_LCSP}' THEN 50000
                                       ELSE {MENOR_OBRAS} END
                        WHEN a.fecha < DATE '{ic.FECHA_LCSP}' THEN 18000
                        WHEN a.fecha >= DATE '{ic.FECHA_DA54}'
                             AND regexp_matches(coalesce(a.organo_nombre, ''),
                                                {R.sql(R.RE_AGENTE_CIENCIA)})
                             AND NOT regexp_matches(coalesce(a.objeto, ''),
                                                    {R.sql(R.RE_SERV_GENERALES)})
                             THEN {ic.UMBRAL_DA54}
                        ELSE {MENOR_OTROS} END AS umbral
            FROM _adjh a JOIN _gr g USING (hoja)
            WHERE a.feed = 'menores' AND a.importe > 0 AND a.fecha IS NOT NULL
              AND a.tipo_contrato IN ('Obras', 'Servicios', 'Suministros')
              AND g.tamano_grupo <= {MAX_TAMANO_GRUPO}
              -- V3: sin emergencias
              AND NOT coalesce(a.tramitacion_code = '3', FALSE)
              AND NOT (regexp_matches(coalesce(a.objeto, ''), {R.sql(R.RE_EMERGENCIA_MENOR)})
                       AND NOT regexp_matches(coalesce(a.objeto, ''),
                                              {R.sql(R.RE_NO_EMERGENCIA)}))"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE fraccionamiento_vinculadas AS
        WITH m AS (SELECT * EXCLUDE (objeto) FROM _vm),
        w AS (
            SELECT *,
                   sum(importe) OVER v AS acumulado_grupo,
                   len(list_distinct(list(hoja) OVER v)) AS empresas
            FROM m
            -- solo menores de verdad: por debajo del umbral cada uno
            WHERE importe < umbral
            WINDOW v AS (PARTITION BY fuente, organo_id, grupo_id, tipo_contrato
                         ORDER BY fecha RANGE BETWEEN INTERVAL 365 DAYS PRECEDING
                                                  AND CURRENT ROW)),
        -- acumulado de cada empresa por separado en la misma ventana
        e AS (
            SELECT *, sum(importe) OVER (PARTITION BY fuente, organo_id, hoja, tipo_contrato
                                         ORDER BY fecha RANGE BETWEEN INTERVAL 365 DAYS
                                         PRECEDING AND CURRENT ROW) AS acumulado_empresa
            FROM w),
        f AS (
            SELECT fuente, contrato_id, organo_id, organo_nombre, tipo_contrato, fecha, importe,
                   denominacion AS empresa, grupo_id, empresas AS empresas_en_ventana,
                   acumulado_grupo, acumulado_empresa, umbral
            FROM e
            WHERE empresas >= 2 AND acumulado_grupo >= umbral AND acumulado_empresa < umbral)
        -- V1: la alerta de REGCON que repite una de PLACSP (mismo grupo, tipo e importe
        -- redondeado) es el mismo contrato en las dos fuentes. Las fechas pueden diferir: la
        -- de REGCON y la de PLACSP de la misma obra se separan hasta un mes (V1b,
        -- docs/analisis/reevaluacion_contratos.md)
        SELECT * FROM f
        WHERE NOT (fuente = 'regcon' AND EXISTS (
            SELECT 1 FROM f p WHERE p.fuente = 'placsp' AND p.grupo_id = f.grupo_id
              AND p.tipo_contrato = f.tipo_contrato
              AND abs(date_diff('day', p.fecha, f.fecha)) <= {V1_DIAS}
              AND round(p.importe) = round(f.importe)))"""
    )
    for t in ("_gr", "_adjh"):
        con.unregister(t)
    marcar_concentrado(con)
    # Las alertas de PLACSP entran en la puntuación de los contratos (peso 0,55).
    if _tabla(con, "alertas_contratos") and _tabla(con, "indicadores_def"):
        ic.actualizar_vinculadas(con)


def concentrado_vinculadas(alertas: pd.DataFrame, menores: pd.DataFrame) -> set[tuple[str, str]]:
    """(fuente, contrato_id) de las alertas cuyo grupo concentra los contratos en su ventana
    de 12 meses (V4 de docs/analisis/revision_menores.md, el mismo criterio que F7): dos o
    más contratos que alcanzan el umbral en 30 días, dos o más de al menos el 80 % del
    umbral, o dos o más de objeto parecido que lo alcanzan. Las demás son patrones débiles
    (objetos distintos o compras recurrentes)."""
    out: set[tuple[str, str]] = set()
    claves = ["fuente", "organo_id", "grupo_id", "tipo_contrato"]
    menores = menores[menores["importe"] < menores["umbral"]].copy()
    menores["fecha"] = pd.to_datetime(menores["fecha"])
    menores["_tok"] = menores["objeto"].map(ic._tokens)
    grupos_m = dict(tuple(menores.groupby(claves)))
    for _, a in alertas.iterrows():
        v = grupos_m.get(tuple(a[k] for k in claves))
        if v is None:
            continue
        f, um = pd.Timestamp(a["fecha"]), a["umbral"]
        v = v[(v["fecha"] <= f) & (v["fecha"] >= f - pd.Timedelta(days=365))]
        v = v.drop_duplicates("contrato_id")
        v30 = v[v["fecha"] >= f - pd.Timedelta(days=30)]
        propio = v.loc[v["contrato_id"] == a["contrato_id"], "_tok"]
        t0 = propio.iloc[0] if len(propio) else frozenset()
        sim = v[[ic._jaccard(t0, t) >= ic.SIM_OBJETO for t in v["_tok"]]]
        if (
            (len(v30) >= 2 and v30["importe"].sum() >= um)
            or (v["importe"] >= 0.8 * um).sum() >= 2
            or (len(sim) >= 2 and sim["importe"].sum() >= um)
        ):
            out.add((a["fuente"], a["contrato_id"]))
    return out


def marcar_concentrado(con: duckdb.DuckDBPyConnection) -> None:
    """Columna ``concentrado`` de ``fraccionamiento_vinculadas`` (V4): sin ella, la alerta
    lleva un matiz en el portal (ver ``contratos.build_matices``)."""
    al = con.sql("SELECT * FROM fraccionamiento_vinculadas").df()
    menores = con.sql(
        "SELECT fuente, contrato_id, organo_id, grupo_id, tipo_contrato, fecha, importe, "
        "umbral, objeto FROM _vm"
    ).df()
    conc = concentrado_vinculadas(al, menores)
    al["concentrado"] = [
        (f, c) in conc for f, c in zip(al["fuente"], al["contrato_id"], strict=True)
    ]
    con.register("_fv", al)
    con.execute("CREATE OR REPLACE TABLE fraccionamiento_vinculadas AS SELECT * FROM _fv")
    con.unregister("_fv")


def main() -> None:
    with connect() as con:
        build(con)
        for t in ("redes_grupos", "redes_organos", "fraccionamiento_vinculadas"):
            if _tabla(con, t):
                print(t, con.execute(f"SELECT count(*) FROM {t}").fetchall()[0][0])


if __name__ == "__main__":
    main()
