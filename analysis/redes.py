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
- ``lotes_vinculadas``: licitaciones (PLACSP por contrato, REGCON por órgano y expediente)
  en las que **dos o más empresas del mismo grupo** ganan lotes o puestos distintos.
  ``solo_ofertas_del_grupo`` marca las que no recibieron en ningún lote más ofertas que
  empresas del grupo adjudicatarias: la competencia pudo ser solo aparente.
- ``subvenciones_vinculadas``: convocatorias en las que dos o más empresas vinculadas
  (grafo propio de beneficiarios) reciben ayudas, con la cuota del grupo sobre el total.
  Puede servir para superar el límite por beneficiario de las bases o del *minimis*, que
  suele contar el grupo como una sola empresa.
- ``conflictos_segundo_grado`` (**no se publica**): empresas vinculadas, por **otra
  persona**, a una sociedad en la que figura un alto cargo o diputado
  (``coincidencias_borme``), que reciben contratos o ayudas de la Generalitat durante el
  cargo o en los dos años siguientes.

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

from analysis import reparto
from analysis.indicadores import contratos as ic
from analysis.indicadores import empresas
from analysis.indicadores import reglas as R
from warehouse.build import connect

MAX_EMPRESAS_PERSONA = 8
V1_DIAS = 60  # gemelas PLACSP-REGCON: días de diferencia entre sus fechas
MAX_TAMANO_GRUPO = 30  # grupos mayores: cadenas de vínculos poco significativas
ANIOS_TRAS_CESE = 2  # como ``conflictos.ANIOS_PUERTA_GIRATORIA``
# Además de ``conflictos.PUBLICO``: empresas mixtas y públicas, donde el cargo es consejero en
# representación de la administración (EMIMET, Aigües d'Elx, Geonet, Fira Alacant).
PUBLICO_EXTRA = "|MIXTA|EMPRESA PUBLICA|GEONET|FIRA ALACANT|SOCIETAT VALENCIANA"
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
    reparto.adjudicaciones(con)
    partes = [
        # Sin identificador de órgano en PLACSP se usa su nombre: con NULL se juntarían
        # contratos de órganos distintos.
        """SELECT 'placsp' AS fuente, c.id AS contrato_id,
                  coalesce(c.organo_id, c.organo_nombre) AS organo_id,
                  c.organo_nombre, c.feed, c.tipo_contrato,
                  a.importe, c.fecha_ref AS fecha, a.nombre,
                  c.objeto, c.tramitacion_code
           FROM contratos c JOIN _reparto a ON a.contrato_id = c.id
           WHERE c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date"""
    ]
    if _tabla(con, "regcon"):
        partes.append(
            """SELECT 'regcon', r.id, coalesce(r.organo_id, r.organo_nombre), r.organo_nombre,
                      r.feed, r.tipo_contrato,
                      r.importe_adjudicacion_sin_iva, r.fecha_ref, a.adjudicatario_nombre,
                      r.objeto, r.tramitacion_code
               FROM contratos_regcon r JOIN adjudicaciones_regcon a ON a.contrato_id = r.id
               WHERE r.fecha_ref BETWEEN DATE '2019-01-01' AND current_date"""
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
    lotes_vinculadas(con)
    if _tabla(con, "subvenciones"):
        subvenciones_vinculadas(con)
    if _tabla(con, "coincidencias_borme"):
        conflictos_segundo_grado(con)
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


def _nif_hoja(con: duckdb.DuckDBPyConnection, nombre: str, sql: str) -> None:
    """Tabla temporal ``nombre`` (nif, hoja): cada NIF con la hoja registral de su
    denominación más frecuente. ``sql`` devuelve (nif, nombre)."""
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE {nombre} AS
            WITH n AS (SELECT nif, nombre, count(*) AS k FROM ({sql})
                       WHERE nif IS NOT NULL AND nombre IS NOT NULL GROUP BY 1, 2),
            n1 AS (SELECT nif, first(nombre ORDER BY k DESC, nombre) AS nombre
                   FROM n GROUP BY 1)
            SELECT n1.nif, x.hoja FROM n1
            JOIN cruce_empresas x ON x.clave = clave_empresa(n1.nombre)"""
    )


def lotes_vinculadas(con: duckdb.DuckDBPyConnection) -> None:
    """Licitaciones con lotes o puestos ganados por dos o más empresas del mismo grupo."""
    empresas.registrar_udf(con)
    _nif_hoja(
        con,
        "_nh",
        "SELECT adjudicatario_nif AS nif, adjudicatario_nombre AS nombre FROM adjudicaciones",
    )
    g = f"""(SELECT grupo_id, hoja, empresa FROM redes_grupos
             WHERE tamano_grupo <= {MAX_TAMANO_GRUPO})"""
    partes = [
        f"""SELECT 'placsp' AS fuente, r.contrato_id AS licitacion, r.lote::VARCHAR AS lote,
                   r.importe_sin_iva AS importe, g.grupo_id, g.hoja, g.empresa
            FROM resultados r JOIN _nh ON _nh.nif = r.adjudicatario_nif
            JOIN {g} g USING (hoja)"""
    ]
    if _tabla(con, "regcon"):
        con.execute(
            """CREATE OR REPLACE TEMP TABLE _rk AS
               SELECT nombre, clave_empresa(nombre) AS clave
               FROM (SELECT DISTINCT adjudicatario_nombre AS nombre FROM regcon
                     WHERE adjudicatario_nombre IS NOT NULL)"""
        )
        partes.append(
            # imp_adjud_sin_iva es el total del contrato, repetido en cada lote
            f"""SELECT 'regcon', r.organo || ' | ' || r.expediente, r.concepto,
                       coalesce(r.importe_lote_sin_iva, r.imp_adjud_sin_iva), g.grupo_id,
                       g.hoja, g.empresa
                FROM regcon r JOIN _rk k ON k.nombre = r.adjudicatario_nombre
                JOIN cruce_empresas x ON x.clave = k.clave
                JOIN {g} g ON g.hoja = x.hoja
                WHERE r.expediente IS NOT NULL AND r.adjudicatario_nombre IS NOT NULL"""
        )
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _lv AS
            SELECT fuente, licitacion, grupo_id,
                   count(DISTINCT hoja) AS empresas_del_grupo,
                   count(DISTINCT lote) AS lotes_del_grupo,
                   string_agg(DISTINCT empresa, ' · ') AS empresas, sum(importe) AS importe
            FROM ({" UNION ALL ".join(partes)})
            GROUP BY ALL HAVING count(DISTINCT hoja) >= 2"""
    )
    sel = [
        """SELECT v.*, c.organo_nombre, c.objeto, c.fecha_ref AS fecha, c.tipo_contrato,
                  c.procedimiento, c.n_lotes, c.n_ofertas_max AS ofertas_max, c.link
           FROM _lv v JOIN contratos c ON c.id = v.licitacion WHERE v.fuente = 'placsp'"""
    ]
    if _tabla(con, "regcon"):
        sel.append(
            """SELECT v.*, any_value(r.organo), any_value(r.objeto),
                      min(r.fecha_adjudicacion)::DATE, any_value(r.clase_de_contrato),
                      any_value(r.procedimiento), max(r.numero_de_lotes),
                      max(r.num_licitadores), any_value(r.url_licitacion)
               FROM _lv v JOIN regcon r ON r.organo || ' | ' || r.expediente = v.licitacion
               WHERE v.fuente = 'regcon' GROUP BY ALL"""
        )
    con.execute(
        f"""CREATE OR REPLACE TABLE lotes_vinculadas AS
            -- los menores de PLACSP declaran casi siempre una oferta: no cuentan
            SELECT *, coalesce(ofertas_max <= empresas_del_grupo
                               AND NOT procedimiento ILIKE '%menor%', FALSE)
                        AS solo_ofertas_del_grupo
            FROM ({" UNION ALL ".join(sel)}) ORDER BY importe DESC"""
    )


def subvenciones_vinculadas(con: duckdb.DuckDBPyConnection) -> None:
    """Convocatorias con ayudas a dos o más empresas vinculadas entre sí."""
    empresas.registrar_udf(con)
    _nif_hoja(
        con,
        "_bh",
        """SELECT beneficiario_nif AS nif, beneficiario_nombre AS nombre FROM subvenciones
           WHERE NOT coalesce(persona_fisica, FALSE)""",
    )
    hojas = {h for (h,) in con.execute("SELECT DISTINCT hoja FROM _bh").fetchall()}
    gs = grupos(vinculos(con, hojas))
    con.register("_gs", gs)
    con.execute(
        f"""CREATE OR REPLACE TABLE subvenciones_vinculadas AS
        WITH tot AS (SELECT num_convocatoria, sum(importe) AS total_convocatoria,
                            count(DISTINCT beneficiario_nif) AS beneficiarios_convocatoria
                     FROM subvenciones GROUP BY 1),
        s AS (SELECT s.num_convocatoria, s.convocatoria, s.nivel3, s.concesion_directa,
                     s.financiero, s.dana, s.importe, s.fecha_concesion, g.grupo_id, g.hoja,
                     coalesce(e.denominacion, s.beneficiario_nombre) AS empresa
              FROM subvenciones s JOIN _bh ON _bh.nif = s.beneficiario_nif
              JOIN _gs g USING (hoja) LEFT JOIN empresas e USING (hoja)
              WHERE g.tamano_grupo <= {MAX_TAMANO_GRUPO})
        SELECT s.num_convocatoria, any_value(s.convocatoria) AS convocatoria,
               any_value(s.nivel3) AS concedente, s.grupo_id,
               count(DISTINCT s.hoja) AS empresas_del_grupo,
               string_agg(DISTINCT s.empresa, ' · ') AS empresas, count(*) AS concesiones,
               sum(s.importe) AS importe, min(s.fecha_concesion) AS desde,
               max(s.fecha_concesion) AS hasta,
               bool_or(s.concesion_directa) AS concesion_directa,
               bool_or(s.financiero) AS financiero, bool_or(s.dana) AS dana,
               any_value(t.total_convocatoria) AS total_convocatoria,
               any_value(t.beneficiarios_convocatoria) AS beneficiarios_convocatoria,
               sum(s.importe) / nullif(any_value(t.total_convocatoria), 0) AS cuota
        FROM s JOIN tot t USING (num_convocatoria)
        GROUP BY s.num_convocatoria, s.grupo_id
        HAVING count(DISTINCT s.hoja) >= 2 AND sum(s.importe) > 0
        ORDER BY importe DESC"""
    )
    con.unregister("_gs")


def conflictos_segundo_grado(con: duckdb.DuckDBPyConnection) -> None:
    """Empresas vinculadas por otra persona a una sociedad de un cargo público que reciben
    contratos (REGCON) o ayudas (Generalitat) durante el cargo o tras el cese. Interno: lleva
    nombres de personas y no se exporta."""
    from analysis.conflictos import PUBLICO, _clave_persona

    publico = PUBLICO + PUBLICO_EXTRA
    empresas.registrar_udf(con)
    gasto = []
    if _tabla(con, "regcon"):
        gasto.append(
            """SELECT 'contrato' AS tipo, adjudicatario_nombre AS nombre,
                      fecha_adjudicacion::DATE AS fecha, imp_adjud_sin_iva AS importe,
                      organo, objeto
               FROM regcon WHERE adjudicatario_nombre IS NOT NULL"""
        )
    if _tabla(con, "subvenciones_gva"):
        gasto.append(
            """SELECT 'subvencion', beneficiario_nombre, fecha_concesion, importe,
                      conselleria, convocatoria
               FROM subvenciones_gva
               WHERE NOT coalesce(persona_fisica, FALSE) AND beneficiario_nombre IS NOT NULL"""
        )
    if not gasto:
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE conflictos_segundo_grado AS
        WITH c AS (
            SELECT DISTINCT persona, cargo_publico, ambito, desde, hasta, hoja,
                   empresa AS empresa_cargo, {_clave_persona("persona")} AS clave_cargo
            FROM coincidencias_borme
            WHERE NOT nombre_repetido AND NOT consejo_publico
              AND NOT regexp_matches(coalesce(empresa, ''), '{publico}')),
        p AS (
            SELECT DISTINCT hoja, nombre AS enlace, {_clave_persona("nombre")} AS clave
            FROM borme_cargos
            WHERE tipo = 'nombramientos' AND regexp_matches(cargo, '{CARGOS_CONTROL}')
              AND nombre IS NOT NULL),
        f AS (SELECT clave FROM p GROUP BY 1
              HAVING count(DISTINCT hoja) BETWEEN 2 AND {MAX_EMPRESAS_PERSONA}),
        v AS (
            -- B comparte con la empresa del cargo una persona que no es el propio cargo
            SELECT c.*, a.enlace, b.hoja AS hoja_vinculada
            FROM c JOIN p a ON a.hoja = c.hoja JOIN f ON f.clave = a.clave
            JOIN p b ON b.clave = a.clave AND b.hoja <> c.hoja
            WHERE a.clave <> c.clave_cargo
              AND NOT EXISTS (SELECT 1 FROM coincidencias_borme d
                              WHERE d.hoja = b.hoja AND d.persona = c.persona)),
        g0 AS ({" UNION ALL ".join(gasto)}),
        k AS (SELECT nombre, clave_empresa(nombre) AS clave_e
              FROM (SELECT DISTINCT nombre FROM g0)),
        g AS (SELECT g0.*, k.clave_e FROM g0 JOIN k USING (nombre))
        SELECT v.persona, v.cargo_publico, v.ambito, v.desde, v.hasta, v.empresa_cargo,
               string_agg(DISTINCT v.enlace, ' · ') AS personas_enlace,
               e.denominacion AS empresa_vinculada, g.tipo, g.fecha, g.importe, g.organo,
               g.objeto,
               CASE WHEN g.fecha BETWEEN v.desde AND v.hasta THEN 'durante'
                    ELSE 'tras_cese' END AS momento
        FROM v JOIN cruce_empresas x ON x.hoja = v.hoja_vinculada
        JOIN g ON g.clave_e = x.clave
        LEFT JOIN empresas e ON e.hoja = v.hoja_vinculada
        WHERE g.fecha BETWEEN v.desde AND v.hasta + INTERVAL {ANIOS_TRAS_CESE} YEAR
          AND NOT regexp_matches(coalesce(e.denominacion, ''), '{publico}')
        GROUP BY ALL"""
    )


def main() -> None:
    with connect() as con:
        build(con)
        for t in (
            "redes_grupos",
            "redes_organos",
            "fraccionamiento_vinculadas",
            "lotes_vinculadas",
            "subvenciones_vinculadas",
            "conflictos_segundo_grado",
        ):
            if _tabla(con, t):
                print(t, con.execute(f"SELECT count(*) FROM {t}").fetchall()[0][0])


if __name__ == "__main__":
    main()
