"""Ayudas de la Generalitat por la DANA del 29 de octubre de 2024.

Identificación de los programas: se descargan del DOGV los decretos publicados desde el
29-10-2024 cuyo título se refiere a la DANA ("temporal de viento y lluvias", "DANA",
"inundación"…), y se marcan como DANA las concesiones de GVA Oberta cuya convocatoria cita
uno de esos decretos o menciona la DANA en el texto. Así se recogen programas grandes cuyo
nombre no dice "DANA" (p. ej. Decreto 163/2024, ayudas a personas físicas, 203 M€).

Tablas:

- ``dana_decretos``: decretos de la DANA (número, título, fecha, URL del DOGV).
- ``dana_programas``: por convocatoria (código BDNS): decreto, concedente, concesiones,
  importe concedido y pagado, días desde la DANA hasta la primera y la mediana de
  concesión, % a personas jurídicas.
- ``dana_comarcas``: importe por comarca del beneficiario y si la comarca tiene algún
  municipio afectado (``municipios_dana``).
- ``dana_beneficiarios``: personas jurídicas beneficiarias (nunca personas físicas), con
  marcas para revisar:

  * ``constituida_tras_dana``: sociedad constituida (BORME) después del 29-10-2024;
  * ``fuera_zona``: comarca sin municipios afectados;
  * ``importe_atipico``: alguna concesión supera 5 veces la mediana de su programa;
  * ``multiprograma``: recibe ayudas de 4 o más programas DANA;
  * ``contratista_dana``: también es adjudicataria de contratos DANA de la Generalitat.

Contexto legal: el Decreto Ley 11/2024 (art. 7) exime a los beneficiarios de estar al
corriente con Hacienda y la Seguridad Social, y los decretos de bases sustituyen la
justificación por la acreditación de la afectación con controles de campo sobre una
muestra del 5 %. Las marcas orientan esos controles; no implican fraude.

Uso:  uv run python -m analysis.dana
"""

from __future__ import annotations

import json
import re

import duckdb

from ingest.http import RAW_DIR
from warehouse.build import connect

FECHA_DANA = "2024-10-29"
PATRON_TITULO = re.compile(
    r"\bDANA\b|viento y lluvias|29 de octubre de 2024|inundaci|riada", re.IGNORECASE
)
PATRON_NUMERO = re.compile(r"DECRETO\s+(\d+)/(\d{4})", re.IGNORECASE)
CACHE = RAW_DIR / "legal" / "dogv_decretos_dana.json"
FACTOR_ATIPICO = 5
MIN_PROGRAMAS = 4


def decretos_dana(refrescar: bool = False) -> list[dict]:
    """Decretos del Consell publicados desde la DANA cuyo título se refiere a ella."""
    if CACHE.exists() and not refrescar:
        return json.loads(CACHE.read_text())
    import datetime as dt

    from legal import dogv

    res = dogv.buscar(FECHA_DANA, dt.date.today(), tipos=("decreto",))
    out = []
    for x in res:
        m = PATRON_NUMERO.search(x["titulo"])
        if (
            m
            and PATRON_TITULO.search(x["titulo"])
            and not x["titulo"].upper().startswith("CORRECCIÓN")
        ):
            out.append(
                {
                    "decreto": f"{int(m.group(1))}/{m.group(2)}",
                    "titulo": x["titulo"],
                    "fecha_publicacion": x["fecha_publicacion"],
                    "url": x["url"],
                }
            )
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


# Nombres de comarca de GVA Oberta que difieren de los del ICV.
EQUIVALENCIAS_COMARCA = {
    "los serranos": "la serrania",
    "el valle de ayora": "el valle de cofrentes-ayora",
    "l'alt palancia": "el alto palancia",
}


def _norm_comarca(col: str) -> str:
    base = f"replace(lower(strip_accents(trim({col}))), chr(8217), chr(39))"

    def lit(x: str) -> str:
        return "'" + x.replace("'", "''") + "'"

    casos = " ".join(f"WHEN {lit(k)} THEN {lit(v)}" for k, v in EQUIVALENCIAS_COMARCA.items())
    return f"(CASE {base} {casos} ELSE {base} END)"


def build(con: duckdb.DuckDBPyConnection, decretos: list[dict]) -> None:
    con.execute(
        "CREATE OR REPLACE TABLE dana_decretos (decreto VARCHAR, titulo VARCHAR, "
        "fecha_publicacion VARCHAR, url VARCHAR)"
    )
    if decretos:
        con.executemany(
            "INSERT INTO dana_decretos VALUES (?, ?, ?, ?)",
            [(d["decreto"], d["titulo"], d["fecha_publicacion"], d["url"]) for d in decretos],
        )
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _dana AS
        WITH g AS (
            SELECT *,
                   regexp_extract(upper(convocatoria), 'DECRETO\\s+(\\d+)/(20\\d\\d)', 1)
                     || '/' ||
                   regexp_extract(upper(convocatoria), 'DECRETO\\s+(\\d+)/(20\\d\\d)', 2)
                     AS decreto
            FROM subvenciones_gva WHERE fecha_concesion >= DATE '{FECHA_DANA}')
        SELECT g.*, d.decreto IS NOT NULL AS por_decreto
        FROM g LEFT JOIN dana_decretos d USING (decreto)
        WHERE d.decreto IS NOT NULL
           OR regexp_matches(upper(coalesce(g.convocatoria, '') || ' ' ||
                                   coalesce(g.linea, '')),
                             '\\bDANA\\b|INUNDACI|RIADA|AFECTAD[OA]S POR EL TEMPORAL')"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE dana_programas AS
        WITH p AS (
            SELECT cod_bdns, any_value(decreto) FILTER (WHERE por_decreto) AS decreto,
                   any_value(convocatoria) AS convocatoria, any_value(concedente) AS concedente,
                   count(*) AS concesiones,
                   count(*) FILTER (WHERE NOT persona_fisica) AS concesiones_pj,
                   sum(importe) AS importe, sum(pagado) AS pagado,
                   sum(reintegros) AS reintegros,
                   min(fecha_concesion) - DATE '{FECHA_DANA}' AS dias_primera,
                   median(fecha_concesion - DATE '{FECHA_DANA}') AS dias_mediana,
                   median(importe) AS importe_mediano
            FROM _dana GROUP BY cod_bdns)
        SELECT p.*, d.titulo AS titulo_decreto, d.url AS url_decreto,
               p.pagado / nullif(p.importe, 0) AS tasa_pago
        FROM p LEFT JOIN dana_decretos d USING (decreto)
        ORDER BY importe DESC"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE dana_comarcas AS
        WITH afectadas AS (
            SELECT DISTINCT {_norm_comarca("g.comarca")} AS c
            FROM municipios_dana m
            JOIN gobierno_municipal g ON g.cod_ine = m.codigo_ine AND g.legislatura = 2023)
        SELECT d.comarca, {_norm_comarca("d.comarca")} IN (SELECT c FROM afectadas)
                 AS comarca_afectada,
               count(*) AS concesiones, sum(d.importe) AS importe, sum(d.pagado) AS pagado
        FROM _dana d GROUP BY ALL ORDER BY importe DESC"""
    )
    tiene_borme = bool(
        con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'cruce_empresas'"
        ).fetchone()[0]
    )
    if tiene_borme:
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        con.execute(
            """CREATE OR REPLACE TEMP TABLE _dana_claves AS
               SELECT nombre, clave_empresa(nombre) AS clave FROM (
                   SELECT DISTINCT beneficiario_nombre AS nombre FROM _dana
                   WHERE NOT persona_fisica AND beneficiario_nombre IS NOT NULL)"""
        )
        borme = f"""LEFT JOIN _dana_claves k ON k.nombre = b.nombre
                    LEFT JOIN cruce_empresas x ON x.clave = k.clave
                    AND x.fecha_constitucion > DATE '{FECHA_DANA}'"""
        constituida = "x.fecha_constitucion"
    else:
        borme, constituida = "", "NULL::DATE"
    con.execute(
        f"""CREATE OR REPLACE TABLE dana_beneficiarios AS
        WITH c AS (
            SELECT d.*, p.importe_mediano,
                   d.importe > {FACTOR_ATIPICO} * p.importe_mediano AS atipico
            FROM _dana d JOIN dana_programas p USING (cod_bdns)
            WHERE NOT d.persona_fisica),
        b AS (
            SELECT beneficiario_nif AS nif, any_value(beneficiario_nombre) AS nombre,
                   any_value(tipo_beneficiario) AS tipo_beneficiario,
                   count(DISTINCT cod_bdns) AS programas, count(*) AS concesiones,
                   sum(importe) AS importe, sum(pagado) AS pagado,
                   max(importe / nullif(importe_mediano, 0)) AS max_veces_mediana,
                   bool_or(atipico) AS importe_atipico,
                   list(DISTINCT comarca) AS comarcas
            FROM c GROUP BY beneficiario_nif),
        afectadas AS (SELECT {_norm_comarca("comarca")} AS c FROM dana_comarcas
                      WHERE comarca_afectada),
        contratistas AS (
            SELECT a.adjudicatario_nif AS nif, count(*) AS contratos_dana,
                   sum(a.importe_atribuible) AS importe_contratos_dana
            FROM adjudicaciones_regcon a JOIN contratos_regcon r ON r.id = a.contrato_id
            WHERE r.dana GROUP BY 1)
        SELECT b.*, {constituida} AS fecha_constitucion,
               {constituida} IS NOT NULL AS constituida_tras_dana,
               NOT list_has_any(list_transform(b.comarcas, lambda x: {_norm_comarca("x")}),
                   (SELECT list(c) FROM afectadas))
                 AND NOT list_has_any(b.comarcas, ['SENSE SENYES', 'Comarca desconocida'])
                 AS fuera_zona,
               b.programas >= {MIN_PROGRAMAS} AS multiprograma,
               ct.nif IS NOT NULL AS contratista_dana, ct.contratos_dana,
               ct.importe_contratos_dana
        FROM b {borme}
        LEFT JOIN contratistas ct ON ct.nif = b.nif
        ORDER BY b.importe DESC"""
    )


def build_contratos(con: duckdb.DuckDBPyConnection) -> None:
    """``dana_contratos``: contratos de la Generalitat marcados como DANA en el REGCON, con
    marcas para revisar (no implican irregularidad; la emergencia es legal, LCSP art. 120):

    - ``emergencia``: tramitación de emergencia (sin licitación ni publicidad previa);
    - ``sin_relacion_previa``: el adjudicatario no tenía ningún contrato con la Generalitat
      (REGCON) entre 2019 y la DANA (las UTE, marcadas con ``ute``, lo son por definición);
    - ``empresa_reciente``: sociedad constituida (BORME) menos de un año antes del contrato;
    - ``reunion_previa``: el adjudicatario, inscrito en REGIA, se reunió con altos cargos de
      la Generalitat en los 365 días anteriores;
    - ``fecha_incoherente``: fecha de adjudicación anterior a la DANA (error de origen).

    ``dana_contratistas`` agrega por adjudicatario (solo personas jurídicas)."""
    pj = (
        "regexp_matches(coalesce(a.adjudicatario_nif, ''), '^[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]$')"
    )
    tiene = {
        t
        for (t,) in con.execute(
            "SELECT table_name FROM duckdb_tables() UNION ALL SELECT view_name FROM duckdb_views()"
        ).fetchall()
    }
    if "cruce_empresas" in tiene:
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        con.execute(
            """CREATE OR REPLACE TEMP TABLE _dana_claves_c AS
               SELECT nombre, clave_empresa(nombre) AS clave FROM (
                   SELECT DISTINCT a.adjudicatario_nombre AS nombre
                   FROM adjudicaciones_regcon a JOIN contratos_regcon r ON r.id = a.contrato_id
                   WHERE r.dana AND a.adjudicatario_nombre IS NOT NULL)"""
        )
        borme = """LEFT JOIN _dana_claves_c k ON k.nombre = c.adjudicatario_nombre
                   LEFT JOIN cruce_empresas x ON x.clave = k.clave"""
        constitucion = "x.fecha_constitucion"
    else:
        borme, constitucion = "", "NULL::DATE"
    lobby = (
        "EXISTS (SELECT 1 FROM lobby_contratos l WHERE l.contrato_id = c.id "
        "AND l.nif = c.adjudicatario_nif)"
        if "lobby_contratos" in tiene
        else "FALSE"
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE dana_contratos AS
        WITH c AS (
            SELECT r.id, r.organo_superior, r.organo_nombre, r.objeto, r.tipo_contrato,
                   r.procedimiento, r.tramitacion_code = '3' AS emergencia,
                   r.importe_adjudicacion_sin_iva AS total_registro,
                   a.importe_atribuible AS importe, r.fecha_ref AS fecha,
                   a.adjudicatario_nif, a.adjudicatario_nombre, {pj} AS persona_juridica,
                   -- Las UTE se constituyen para un contrato: siempre son "nuevas".
                   coalesce(a.adjudicatario_nif LIKE 'U%', FALSE)
                     OR regexp_matches(coalesce(a.adjudicatario_nombre, ''),
                                       '(?i)\bUTE\b|UNI[OÓ]N TEMPORAL') AS ute
            FROM contratos_regcon r
            LEFT JOIN adjudicaciones_regcon a ON a.contrato_id = r.id
            WHERE r.dana),
        previos AS (
            SELECT DISTINCT a.adjudicatario_nif AS nif
            FROM adjudicaciones_regcon a JOIN contratos_regcon r ON r.id = a.contrato_id
            WHERE NOT r.dana AND r.fecha_ref < DATE '{FECHA_DANA}')
        SELECT c.*,
               c.adjudicatario_nif IS NOT NULL
                 AND c.adjudicatario_nif NOT IN (SELECT nif FROM previos) AS sin_relacion_previa,
               {constitucion} AS fecha_constitucion,
               coalesce({constitucion} BETWEEN c.fecha - 365 AND c.fecha, FALSE)
                 AS empresa_reciente,
               {lobby} AS reunion_previa,
               c.fecha < DATE '{FECHA_DANA}' AS fecha_incoherente
        FROM c {borme}"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE dana_contratistas AS
           SELECT adjudicatario_nif AS nif, any_value(adjudicatario_nombre) AS nombre,
                  count(DISTINCT id) AS contratos,
                  count(DISTINCT id) FILTER (WHERE emergencia) AS emergencias,
                  sum(importe) AS importe,
                  sum(importe) / (SELECT sum(importe_adjudicacion_sin_iva)
                                  FROM contratos_regcon WHERE dana) AS cuota,
                  count(DISTINCT organo_superior) AS organos,
                  bool_or(ute) AS ute,
                  bool_or(sin_relacion_previa) AS sin_relacion_previa,
                  bool_or(empresa_reciente) AS empresa_reciente,
                  any_value(fecha_constitucion) AS fecha_constitucion,
                  bool_or(reunion_previa) AS reunion_previa,
                  min(fecha) AS primer_contrato
           FROM dana_contratos WHERE persona_juridica
           GROUP BY 1 ORDER BY importe DESC NULLS LAST"""
    )


def build_pago_superior(con: duckdb.DuckDBPyConnection) -> None:
    """``gva_pago_superior``: convocatorias de GVA Oberta (todas, no solo DANA) en las que
    el importe pagado supera el concedido en más de 100 concesiones. Puede deberse a
    ampliaciones posteriores no reflejadas en el importe, a pagos plurianuales o a errores;
    hay que verificarlo con la resolución de concesión."""
    con.execute(
        """CREATE OR REPLACE TABLE gva_pago_superior AS
           SELECT cod_bdns, any_value(convocatoria) AS convocatoria,
                  any_value(concedente) AS concedente, count(*) AS concesiones,
                  count(*) FILTER (WHERE pagado > importe * 1.01) AS con_exceso,
                  sum(importe) AS importe, sum(pagado) AS pagado,
                  sum(pagado - importe) FILTER (WHERE pagado > importe * 1.01) AS exceso
           FROM subvenciones_gva GROUP BY cod_bdns
           HAVING count(*) FILTER (WHERE pagado > importe * 1.01) > 100
           ORDER BY exceso DESC"""
    )


def main() -> None:
    decretos = decretos_dana()
    with connect() as con:
        build(con, decretos)
        build_contratos(con)
        build_pago_superior(con)
        print(f"decretos DANA: {len(decretos)}")
        print(
            con.sql(
                """SELECT count(*) programas, sum(concesiones) concesiones,
                          round(sum(importe)/1e6) meur, round(sum(pagado)/1e6) pagado_meur
                   FROM dana_programas"""
            )
        )
        print(
            con.sql(
                """SELECT count(*) beneficiarios_pj,
                          count(*) FILTER (WHERE constituida_tras_dana) constituida_tras,
                          count(*) FILTER (WHERE fuera_zona) fuera_zona,
                          count(*) FILTER (WHERE importe_atipico) atipico,
                          count(*) FILTER (WHERE multiprograma) multiprograma,
                          count(*) FILTER (WHERE contratista_dana) contratista
                   FROM dana_beneficiarios"""
            )
        )


if __name__ == "__main__":
    main()
