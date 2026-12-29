"""Exporta del almacén los ficheros ligeros que consume el portal (site/src/data/).

Uso:  uv run python -m analysis.export_site
"""

from __future__ import annotations

import json
from pathlib import Path

from analysis import reparto
from warehouse.build import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "src" / "data"
MIN_PARES = 5  # entidades mínimas en un grupo de pares para dar percentiles
MIN_CONTRATOS_ORGANO = 10  # por debajo, las tasas no son significativas


def _tablas(con) -> set[str]:
    return {
        t
        for (t,) in con.execute(
            """SELECT table_name FROM duckdb_tables()
               UNION SELECT view_name FROM duckdb_views() WHERE NOT internal"""
        ).fetchall()
    }


# Columnas de texto libre (objetos, títulos…) que pueden nombrar a personas físicas: se les
# quitan DNI/NIE y nombres precedidos de tratamiento («D. Nombre Apellido», «Doña …»).
TEXTO_LIBRE = {
    "objeto",
    "titulo",
    "descripcion",
    "convocatoria",
    "motivos",
    "asunto",
    "expediente",
    "adjudicatarios",
    "adjudicatario",
    "receptor",
    "proveedor",
    "beneficiario",
}
_RE_TRATAMIENTO = (
    r"(^|[^A-Za-zÁÉÍÓÚáéíóúÑñ])(D\.|D[ªñÑ]a\.?|Don|Doña|DON|DOÑA|Sr\.|Sra\.)"
    r"(\s+[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚáéíóúÑñ.-]*){1,4}"
)

_RE_TRATAMIENTO_MIN = r"(^|[^a-záéíóúñ])(don|doña|dña\.?)(\s+[a-záéíóúñ]{3,}){2,4}"


def _sin_personas(col: str) -> str:
    """Expresión SQL: texto sin DNI/NIE ni nombres de personas con tratamiento."""
    sin_correo = rf"regexp_replace({_sin_dni(col)}, '[\w.+-]+@[\w.-]+\.[\w.-]+', '[correo]', 'g')"
    con_mayus = f"regexp_replace({sin_correo}, '{_RE_TRATAMIENTO}', '\\1[persona]', 'g')"
    # también en minúsculas («don antonio linares ortiz»): dos a cuatro palabras tras el
    # tratamiento
    return f"regexp_replace({con_mayus}, '{_RE_TRATAMIENTO_MIN}', '\\1[persona]', 'gi')"


def _parquet(con, sql: str, nombre: str) -> None:
    dest = OUT / nombre
    tipos = con.execute(f"DESCRIBE SELECT * FROM ({sql})").fetchall()
    texto = [c for c, t, *_ in tipos if c in TEXTO_LIBRE and t == "VARCHAR"]
    if texto:
        reemplazos = ", ".join(f"{_sin_personas(c)} AS {c}" for c in texto)
        sql = f"SELECT * REPLACE ({reemplazos}) FROM ({sql})"
    con.execute(f"COPY ({sql}) TO '{dest}' (FORMAT parquet, COMPRESSION zstd)")
    print(f"  {nombre}: {dest.stat().st_size / 1e3:.0f} kB")


def _pj(col: str) -> str:
    """Formato de persona jurídica. Excluir DNI/NIE y códigos ficticios de relleno."""
    return (
        f"(regexp_matches(coalesce({col}, ''), '^[ABCDEFGHJNPQRSUVW][0-9]{{7}}[0-9A-J]$') "
        f"AND right({col}, 8) NOT IN ('00000000', '99999999'))"
    )


def _sin_dni(col: str) -> str:
    """Expresión SQL: el texto sin DNI/NIE (algunos objetos de contrato los incluyen)."""
    return (
        f"regexp_replace({col}, '(^|[^A-Za-z0-9])([0-9]{{8}}[A-Za-z]|[XYZxyz][0-9]{{7}}[A-Za-z])"
        f"([^A-Za-z0-9]|$)', '\\1[DNI]\\3', 'g')"
    )


# Pagos de contratos registrados en la BDNS como subvención (13 concesiones, 130 M€; ver
# docs/analisis/revision_subvenciones.md): no se suman como subvenciones.
_NO_PAGO = "NOT coalesce(pago_contrato, FALSE)"


def _json(obj, nombre: str) -> None:
    dest = OUT / nombre
    dest.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str))
    print(f"  {nombre}: {dest.stat().st_size / 1e3:.0f} kB")


def _uno(con, sql: str):
    return con.execute(sql).fetchone()


DANA_RE = r"'\bDANA\b|CODANA|INUNDACI|DEPRESION AISLADA'"
PERIODO = "CASE WHEN {c} < DATE '2023-07-01' THEN 'linea_base' ELSE 'estudio' END"


# --------------------------------------------------------------------- Presupuestos
# La Cuenta General sustituye a NEFIS ejercicio a ejercicio. Puede faltar un año
# intermedio o tardar en llegar la primera liquidación. Portada y gráfico usan la misma serie.
_GVA_CAPITULOS = """
    WITH sind AS (
        SELECT anio, codigo AS capitulo, fase, importe, 12 AS mes, 'sindicatura' AS fuente
        FROM presupuesto_gva
        WHERE entidad_codigo = 'G001' AND fuente = 'sindicatura_cuenta_general'
          AND tipo = 'gasto' AND clasificacion = 'economica' AND nivel = 1
          AND fase IN ('inicial', 'definitivo', 'reconocido', 'pagado')
          AND anio BETWEEN 2019 AND year(current_date) - 1),
    nefis AS (
        SELECT anio, left(codigo, 1) AS capitulo, fase, sum(importe) AS importe,
               max(mes) AS mes, 'nefis' AS fuente
        FROM presupuesto_gva
        WHERE entidad_codigo = 'G001' AND fuente = 'gva_nefis_gastos'
          AND tipo = 'gasto' AND clasificacion = 'economica'
          AND fase IN ('inicial', 'definitivo', 'reconocido', 'pagado')
          AND anio BETWEEN 2019 AND year(current_date)
          AND anio NOT IN (SELECT anio FROM sind)
        GROUP BY ALL)
    SELECT * FROM sind UNION ALL SELECT * FROM nefis"""


def _exporta_presupuestos(con, t: set[str]) -> None:
    if "presupuesto_gva" in t:
        _parquet(con, _GVA_CAPITULOS + " ORDER BY anio, capitulo, fase", "gva_capitulos.parquet")
    if "presupuestos_eell" not in t:
        return
    _parquet(
        con,
        """SELECT e.codigo_ine, e.nombre, e.provincia, m.entidad_codigo,
                  arg_max(m.poblacion, m.anio) AS poblacion, arg_max(m.tramo, m.anio) AS tramo,
                  bool_or(m.afectado_dana) AS afectado_dana
           FROM entidades e JOIN metricas_presupuesto m USING (codigo_ine)
           WHERE m.tipo_entidad = 'ayuntamiento'
           GROUP BY ALL ORDER BY e.nombre""",
        "eell_entidades.parquet",
    )
    # Capítulo × fase × año por ayuntamiento (presupuesto inicial, créditos definitivos y
    # obligaciones reconocidas). Hacienda publica la liquidación con un año de retraso.
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _eell_cap AS
           SELECT p.codigo_ine, p.anio, p.codigo AS capitulo,
                  sum(importe) FILTER (WHERE fase = 'inicial') AS inicial,
                  sum(importe) FILTER (WHERE fase = 'definitivo') AS definitivo,
                  sum(importe) FILTER (WHERE fase = 'reconocido') AS reconocido
           FROM presupuestos_eell p
           WHERE p.tipo = 'gasto' AND p.clasificacion = 'economica' AND p.nivel = 1
             AND p.codigo_ine IS NOT NULL AND p.entidad_codigo LIKE '%AA000'
             AND p.anio >= 2019
           GROUP BY ALL"""
    )
    _parquet(
        con,
        """SELECT c.*, m.poblacion, m.tramo
           FROM _eell_cap c LEFT JOIN metricas_presupuesto m
             ON m.codigo_ine = c.codigo_ine AND m.anio = c.anio AND m.tipo_entidad = 'ayuntamiento'
           ORDER BY c.codigo_ine, c.anio, c.capitulo""",
        "eell_capitulos.parquet",
    )
    # Referencia de pares: mediana y cuartiles del gasto por habitante en el mismo tramo y año.
    _parquet(
        con,
        """WITH pc AS (
               SELECT m.tramo, c.anio, c.capitulo, c.codigo_ine,
                      c.inicial / m.poblacion AS inicial_pc,
                      c.reconocido / m.poblacion AS reconocido_pc
               FROM _eell_cap c JOIN metricas_presupuesto m
                 ON m.codigo_ine = c.codigo_ine AND m.anio = c.anio
                 AND m.tipo_entidad = 'ayuntamiento'
               WHERE m.poblacion > 0
               UNION ALL
               SELECT m.tramo, c.anio, 'total', c.codigo_ine,
                      sum(c.inicial) / any_value(m.poblacion),
                      sum(c.reconocido) / any_value(m.poblacion)
               FROM _eell_cap c JOIN metricas_presupuesto m
                 ON m.codigo_ine = c.codigo_ine AND m.anio = c.anio
                 AND m.tipo_entidad = 'ayuntamiento'
               WHERE m.poblacion > 0
               GROUP BY m.tramo, c.anio, c.codigo_ine)
           SELECT tramo, anio, capitulo, count(*) AS n,
                  median(inicial_pc) AS inicial_med,
                  quantile_cont(reconocido_pc, 0.25) AS reconocido_p25,
                  median(reconocido_pc) AS reconocido_med,
                  quantile_cont(reconocido_pc, 0.75) AS reconocido_p75
           FROM pc GROUP BY ALL ORDER BY ALL""",
        "eell_pares.parquet",
    )
    if "control_interno_eell" in t:
        _parquet(
            con,
            """SELECT ejercicio, codigo_ine, entidad_nombre, provincia, rinde, en_plazo,
               aco, ofp, ai,
                      en_muestra, n_aco, importe_aco, n_ofp, importe_ofp,
                      informe, fuente_url, pagina
               FROM control_interno_eell WHERE tipo_entidad = 'ayuntamiento'
               ORDER BY codigo_ine, ejercicio""",
            "control_interno.parquet",
        )


# ------------------------------------------------------------------------ Contratos
_PROC = """CASE
    WHEN {p} IN ('Contrato menor', 'Abierto', 'Abierto simplificado', 'Derivado de acuerdo marco',
                 'Negociado sin publicidad', 'Restringido') THEN {p}
    WHEN {p} IS NULL OR {p} = 'Sin informar' THEN 'Sin informar'
    ELSE 'Otros' END"""


def _exporta_reparto_regcon(con) -> None:
    """Contratos de varias filas con el criterio de atribución y su evidencia.

    El total del expediente aparece una sola vez. Las cantidades por línea
    solo se publican si coinciden con la adjudicación y el definitivo del lote.
    """
    _parquet(
        con,
        """SELECT r.registro_id AS registro, r.anio AS inscripcion, r.fuente,
                  year(c.fecha_ref) AS anio, c.fecha_ref::VARCHAR AS fecha, r.organo,
                  r.filas_registro AS filas, r.numero_de_lotes AS lotes,
                  r.n_adjudicatarios AS nifs, r.sin_nif, r.fechas_adjudicacion AS fechas,
                  r.imp_adjud_sin_iva AS total, r.suma_lotes, r.reparto
           FROM regcon r JOIN contratos_regcon c ON c.id=r.registro_id
           WHERE r.filas_registro>1 AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date
           ORDER BY c.fecha_ref DESC, r.registro_id""",
        "regcon_repartos.parquet",
    )
    _parquet(
        con,
        f"""WITH importes AS (
                SELECT registro_id, adjudicatario_nif,
                       string_agg(importe_atribuible::DECIMAL(20,2)::VARCHAR, '|'
                                  ORDER BY importe_atribuible) AS desglose
                FROM regcon_desglose WHERE reparto IN ('Por lotes','Por adjudicatario')
                GROUP BY 1,2
            )
            SELECT r.registro_id AS registro, r.adjudicatario_nif AS nif,
                   r.adjudicatario_nombre AS proveedor, r.filas,
                   r.importe_atribuible AS importe, i.desglose
            FROM regcon_por_proveedor r JOIN contratos_regcon c ON c.id=r.registro_id
            LEFT JOIN importes i USING(registro_id,adjudicatario_nif)
            WHERE r.filas_registro>1 AND {_pj("r.adjudicatario_nif")}
                  AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date
            ORDER BY registro, nif""",
        "regcon_participantes.parquet",
    )


def _exporta_contratos(con, t: set[str]) -> None:
    if "regcon_lotes" in t:
        _exporta_reparto_regcon(con)
    partes = []
    if "contratos_regcon" in t:
        partes.append(
            f"""SELECT 'gva' AS fuente, year(fecha_ref) AS anio, ambito,
                       {_PROC.format(p="procedimiento")} AS procedimiento,
                       count(*) AS n, sum(importe_adjudicacion_sin_iva) AS importe,
                       count(*) FILTER (WHERE dana) AS n_dana,
                       sum(importe_adjudicacion_sin_iva) FILTER (WHERE dana) AS importe_dana
                FROM contratos_regcon
                WHERE fecha_ref BETWEEN DATE '2019-01-01' AND current_date GROUP BY ALL"""
        )
    if "contratos" in t:
        partes.append(
            f"""SELECT 'placsp', year(fecha_ref), ambito, {_PROC.format(p="procedimiento")},
                       count(*), sum(importe_adjudicacion_sin_iva), NULL, NULL
                FROM contratos
                WHERE fecha_ref BETWEEN DATE '2019-01-01' AND current_date GROUP BY ALL"""
        )
    if not partes:
        return
    _parquet(con, " UNION ALL ".join(partes) + " ORDER BY ALL", "contratos_anual.parquet")

    # Mismo criterio de atribución que en el buscador y la ficha de cada persona jurídica.
    adj = []
    if "adjudicaciones_regcon" in t:
        adj.append(
            """SELECT 'gva' AS fuente, c.id, c.organo_nombre, c.fecha_ref, c.ambito,
                      a.importe_atribuible AS importe,
                      a.adjudicatario_nif AS nif, a.adjudicatario_nombre AS nombre
               FROM contratos_regcon c JOIN adjudicaciones_regcon a ON a.contrato_id = c.id
               WHERE c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date"""
        )
    if "adjudicaciones" in t:
        reparto.adjudicaciones(con)
        adj.append(
            """SELECT 'placsp' AS fuente, c.id, c.organo_nombre, c.fecha_ref, c.ambito,
                      a.importe, a.nif, a.nombre
               FROM contratos c JOIN _reparto a ON a.contrato_id = c.id
               WHERE c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date"""
        )
    # Recalcular los primeros 300 en cada corte. Filtrar solo los líderes globales
    # ocultaría proveedores destacados en un año o una administración concretos.
    con.execute("CREATE OR REPLACE TEMP TABLE _adj AS " + " UNION ALL ".join(adj))
    _parquet(
        con,
        f"""WITH x AS (
                SELECT fuente, nif, nombre, id, organo_nombre, fecha_ref, importe AS imp,
                       year(fecha_ref) AS anio, ambito
                FROM _adj WHERE {_pj("nif")}),
            g AS (
                SELECT fuente, anio, ambito, nif, mode(nombre) AS nombre,
                       count(DISTINCT id) AS contratos,
                       sum(imp) AS importe, count(*) FILTER(WHERE imp IS NULL) AS sin_importe,
                       sum(imp) FILTER (WHERE fecha_ref < DATE '2023-07-01') AS importe_base,
                       sum(imp) FILTER (WHERE fecha_ref >= DATE '2023-07-01') AS importe_estudio,
                       count(DISTINCT organo_nombre) AS organos
                FROM x GROUP BY fuente, nif, CUBE(anio, ambito))
            SELECT * FROM g
            QUALIFY row_number() OVER (PARTITION BY fuente, anio, ambito
                                       ORDER BY importe DESC NULLS LAST, nif) <= 300
            ORDER BY fuente, anio, ambito, importe DESC NULLS LAST, nif""",
        "contratos_adjudicatarios.parquet",
    )
    # Contratos de 1 M€ o más (sin IVA). Los adjudicatarios personas físicas no se nombran.
    grandes = []
    if "contratos_regcon" in t:
        grandes.append(
            """SELECT 'gva' AS fuente, c.id, c.fecha_ref AS fecha, c.ambito,
                      c.organo_superior AS organo,
                      left(c.objeto, 220) AS objeto, c.tipo_contrato,
                      c.procedimiento, c.n_ofertas_max AS ofertas,
                      c.importe_adjudicacion_sin_iva AS importe, c.dana, c.url_placsp AS link
               FROM contratos_regcon c
               WHERE c.importe_adjudicacion_sin_iva >= 1e6
               AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date"""
        )
    if "contratos" in t:
        grandes.append(
            """SELECT 'placsp', c.id, c.fecha_ref, c.ambito, c.organo_nombre,
               left(c.objeto, 220), c.tipo_contrato,
                      c.procedimiento, c.n_ofertas_max, c.importe_adjudicacion_sin_iva, NULL, c.link
               FROM contratos c
               WHERE c.importe_adjudicacion_sin_iva >= 1e6
               AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date"""
        )
    _parquet(
        con,
        f"""WITH g AS ({" UNION ALL ".join(grandes)})
            SELECT g.* EXCLUDE (id), year(g.fecha) AS anio,
                   (SELECT string_agg(DISTINCT CASE WHEN {_pj("a.nif")} THEN a.nombre
                                                    ELSE '(persona física)' END, '; ')
                    FROM _adj a WHERE a.id = g.id AND a.fuente = g.fuente) AS adjudicatarios
            FROM g ORDER BY importe DESC""",
        "contratos_grandes.parquet",
    )
    if "ted" in t:
        # Anuncios TED de compradores de la CV. En eForms (nov. 2023-) se filtra por NUTS ES52;
        # el esquema antiguo no trae NUTS del comprador y se cuenta entero (incluye compradores
        # de fuera con ejecución en la CV).
        _parquet(
            con,
            """SELECT left(fecha_publicacion, 4)::INT AS anio, esquema,
                      CASE WHEN tipo_anuncio LIKE 'cn-%' THEN 'Licitación'
                           WHEN tipo_anuncio = 'can-modif' THEN 'Modificación'
                           WHEN tipo_anuncio LIKE 'can-%' THEN 'Adjudicación'
                           WHEN tipo_anuncio = 'veat' THEN 'Transparencia ex ante'
                           ELSE 'Otros' END AS tipo,
                      count(*) AS n,
                      count(*) FILTER (WHERE ofertas_min IS NOT NULL) AS n_con_ofertas,
                      count(*) FILTER (WHERE lotes_un_licitador > 0) AS n_algun_lote_unico,
                      count(*) FILTER (WHERE ofertas_max = 1) AS n_oferta_unica,
                      sum(importe_limpio) AS importe,
                      count(*) FILTER (WHERE importe_adjudicado IS NOT NULL
                                         AND importe_limpio IS NULL) AS n_importe_descartado
               FROM ted
               WHERE esquema = 'antiguo' OR comprador_nuts LIKE 'ES52%'
               GROUP BY ALL ORDER BY ALL""",
            "ted_anual.parquet",
        )


# --------------------------------------------------------------------- Subvenciones
def _exporta_subvenciones(con, t: set[str]) -> None:
    if "subvenciones" in t:
        _parquet(
            con,
            f"""SELECT year(fecha_concesion) AS anio, ambito, concesion_directa, programa_masivo,
                       dana, persona_fisica, count(*) AS n, sum(importe) AS importe
                FROM subvenciones WHERE fecha_concesion IS NOT NULL AND {_NO_PAGO}
                GROUP BY ALL ORDER BY ALL""",
            "subv_bdns_anual.parquet",
        )
        _parquet(
            con,
            f"""SELECT ambito, nivel2, nivel3, count(*) AS n, sum(importe) AS importe,
                      sum(importe) FILTER (WHERE concesion_directa) AS importe_directa,
                      count(DISTINCT num_convocatoria) AS convocatorias,
                      count(*) FILTER (WHERE persona_fisica) AS n_personas_fisicas
               FROM subvenciones WHERE {_NO_PAGO} GROUP BY ambito, nivel2, nivel3
               QUALIFY row_number() OVER (ORDER BY sum(importe) DESC) <= 300""",
            "subv_concedentes.parquet",
        )
        _parquet(
            con,
            f"""SELECT beneficiario_nif AS nif, mode(beneficiario_nombre) AS nombre, count(*) AS n,
                       sum(importe) AS importe,
                       sum(importe) FILTER (WHERE concesion_directa) AS importe_directa,
                       count(DISTINCT nivel3) AS concedentes, mode(nivel3) AS concedente_principal,
                       min(year(fecha_concesion)) AS desde, max(year(fecha_concesion)) AS hasta
                FROM subvenciones
                WHERE NOT persona_fisica AND {_pj("beneficiario_nif")} AND {_NO_PAGO}
                GROUP BY beneficiario_nif
                QUALIFY row_number() OVER (ORDER BY sum(importe) DESC) <= 500""",
            "subv_beneficiarios.parquet",
        )
        _parquet(
            con,
            """SELECT num_convocatoria, left(any_value(convocatoria), 220) AS convocatoria,
                      mode(nivel3) AS concedente, any_value(ambito) AS ambito,
                      min(year(fecha_concesion)) AS anio, count(*) AS n, sum(importe) AS importe,
                      avg(persona_fisica::INT) AS cuota_personas_fisicas, bool_or(dana) AS dana,
                      bool_or(concesion_directa) AS directa
               FROM subvenciones WHERE programa_masivo GROUP BY num_convocatoria
               ORDER BY importe DESC""",
            "subv_programas.parquet",
        )
        if "omision_bdns" in t:
            # Ayuntamientos sin ninguna concesión en la BDNS en años completos (por entidad, no
            # por concesión: no hay datos personales).
            _parquet(
                con,
                """SELECT codigo_ine, municipio, provincia, poblacion, anios_completos,
                          anios_sin_concesiones, array_to_string(anios, ', ') AS anios,
                          contratos, importe_contratos, transferencias_cap4_7,
                          concesiones_otros_anios, convocatorias_anios_sin_concesiones,
                          convocatorias_total
                   FROM omision_bdns
                   -- solo ayuntamientos que usan la BDNS (concesiones otros años o
                   -- convocatorias registradas): así la ausencia no es un hueco de la descarga.
                   -- Comprobado contra la API de la BDNS el 11-12-2026 (Santa Pola, Petrer,
                   -- Alboraia, Xirivella… registran convocatorias pero ninguna concesión).
                   WHERE concesiones_otros_anios > 0 OR convocatorias_total > 0
                   ORDER BY anios_sin_concesiones DESC, poblacion DESC""",
                "omision_bdns.parquet",
            )
    if "subvenciones_gva" in t:
        dana = f"regexp_matches(upper(strip_accents(coalesce(convocatoria, ''))), {DANA_RE})"
        _parquet(
            con,
            f"""SELECT ejercicio::INT AS anio, concesion_directa, persona_fisica, {dana} AS dana,
                       count(*) AS n, sum(importe) AS importe, sum(pagado) AS pagado,
                       sum(reintegros) AS reintegros
                FROM subvenciones_gva GROUP BY ALL ORDER BY ALL""",
            "subv_gva_anual.parquet",
        )
        _parquet(
            con,
            """SELECT ejercicio::INT AS anio, concedente, count(*) AS n, sum(importe) AS importe,
                      sum(pagado) AS pagado, sum(reintegros) AS reintegros
               FROM subvenciones_gva GROUP BY ALL ORDER BY ALL""",
            "subv_gva_concedentes.parquet",
        )
        _parquet(
            con,
            f"""SELECT cod_convocatoria, left(any_value(convocatoria), 220) AS convocatoria,
                       mode(concedente) AS concedente, min(ejercicio)::INT AS anio, count(*) AS n,
                       sum(importe) AS importe, sum(pagado) AS pagado,
                       avg(persona_fisica::INT) AS cuota_personas_fisicas
                FROM subvenciones_gva WHERE {dana}
                GROUP BY cod_convocatoria ORDER BY importe DESC""",
            "subv_dana.parquet",
        )


# ----------------------------------------------------------- Contexto político / lobbies
def _exporta_contexto(con, t: set[str]) -> None:
    if "gobierno_municipal" in t:
        _parquet(
            con,
            """SELECT g.cod_ine, g.municipio, g.provincia, g.comarca, e.poblacion,
                      max(partido_gobernante) FILTER (WHERE legislatura = 2019) AS partido_2019,
                      max(familia_gobernante) FILTER (WHERE legislatura = 2019) AS familia_2019,
                      max(partido_gobernante) FILTER (WHERE legislatura = 2023) AS partido_2023,
                      max(familia_gobernante) FILTER (WHERE legislatura = 2023) AS familia_2023,
                      bool_or(mayoria_absoluta) FILTER (WHERE legislatura = 2023)
                      AS mayoria_absoluta_2023,
                      bool_or(gobierna_mas_votada) FILTER (WHERE legislatura = 2023)
                      AS gobierna_mas_votada_2023
               FROM gobierno_municipal g LEFT JOIN entidades e ON e.codigo_ine = g.cod_ine
               WHERE legislatura IN (2019, 2023) GROUP BY ALL ORDER BY g.municipio""",
            "gobierno_municipal.parquet",
        )
    gob = ROOT / "config" / "gobiernos.yaml"
    if gob.exists():
        import yaml

        datos = yaml.safe_load(gob.read_text())
        campos = ("presidente", "partido", "familia", "desde", "hasta", "gobierno", "fuente")
        limpio = lambda lst: [{k: d.get(k) for k in campos} for d in lst]  # noqa: E731
        _json(
            {
                "generalitat": limpio(datos.get("generalitat", [])),
                "diputaciones": {k: limpio(v) for k, v in datos.get("diputaciones", {}).items()},
            },
            "gobiernos.json",
        )
    if "regia_reuniones" in t:
        _parquet(
            con,
            f"""SELECT year(r.fecha) AS anio, count(DISTINCT r.id_reunion) AS reuniones,
                       count(DISTINCT g.nif) FILTER (WHERE {_pj("g.nif")}) AS grupos
                FROM regia_reuniones r LEFT JOIN regia_grupos g USING (id_reunion)
                WHERE r.fecha BETWEEN DATE '2019-01-01' AND current_date
                GROUP BY 1 ORDER BY 1""",
            "regia_anual.parquet",
        )
        _parquet(
            con,
            """SELECT c.cargo, count(DISTINCT c.id_reunion) AS reuniones
               FROM regia_cargos c JOIN regia_reuniones r USING (id_reunion)
               WHERE r.fecha BETWEEN DATE '2019-01-01' AND current_date
               GROUP BY 1 ORDER BY 2 DESC LIMIT 30""",
            "regia_cargos.parquet",
        )


# ------------------------------------------------------------------------ Normativa
def _boe_url(id_norma: str, fuente: str | None, bloque: str | None) -> str:
    if fuente == "consolidada":
        return f"https://www.boe.es/buscar/act.php?id={id_norma}" + (f"#{bloque}" if bloque else "")
    return f"https://www.boe.es/diario_boe/txt.php?id={id_norma}"


def _exporta_normativa(con, t: set[str]) -> None:
    import yaml

    cfg = yaml.safe_load((ROOT / "config" / "normas.yaml").read_text())
    n_art = {}
    if "articulos" in t:
        n_art = dict(con.execute("SELECT id_norma, count(*) FROM articulos GROUP BY 1").fetchall())
    normas = []
    for d in cfg.get("normas", []):
        url = _boe_url(d["id"], "consolidada" if d.get("consolidada") else "diario", None)
        normas.append(
            {
                "id": d["id"],
                "titulo": d["titulo"],
                "ambito": d.get("ambito"),
                "diario": "BOE",
                "materia": d.get("materia", []),
                "consolidada": d.get("consolidada"),
                "url": url,
                "articulos": n_art.get(d["id"], 0),
            }
        )
    for d in cfg.get("dogv", []):
        normas.append(
            {
                "id": d["id"],
                "titulo": d["titulo"],
                "ambito": "autonomico",
                "diario": "DOGV",
                "materia": d.get("materia", []),
                "consolidada": d.get("consolidada"),
                "fecha": d.get("fecha"),
                "estado": d.get("estado"),
                "cambio": d.get("cambio"),
                "url": d.get("eli") or d.get("url"),
                "articulos": n_art.get(d["id"], 0),
            }
        )
    _json(normas, "normas.json")
    if "articulos" in t:
        _json(indice_articulos(con), "articulos.json")


def indice_articulos(con) -> list[dict]:
    """La publicación y la verificación independiente deben aplicar el mismo recorte."""
    filas = con.execute(
        """SELECT id_norma, articulo, rubrica, ruta, fuente, bloque_id,
                  -- quita la primera línea (repite la rúbrica) y compacta espacios
                  regexp_replace(
                      CASE WHEN position(chr(10) IN texto) > 0
                           THEN substr(texto, position(chr(10) IN texto) + 1) ELSE texto END,
                      '\\s+', ' ', 'g') AS texto
           FROM articulos ORDER BY id_norma, rowid"""
    ).fetchall()
    # Compacto: el enlace se reconstruye en el cliente con la URL de la norma (normas.json)
    # y, en el BOE consolidado, el ancla del bloque.
    arts = []
    for id_norma, articulo, rubrica, ruta, fuente, bloque, texto in filas:
        rubrica = rubrica or ""
        if articulo and rubrica.startswith(articulo):
            rubrica = rubrica[len(articulo) :].lstrip(". ")
        texto = (texto or "").strip()
        fila = {
            "n": id_norma,
            "a": articulo,
            "r": rubrica,
            "s": (ruta or "")[:90],
            "t": texto[:300] + ("…" if len(texto) > 300 else ""),
        }
        if fuente == "consolidada" and bloque and id_norma.startswith("BOE"):
            fila["b"] = bloque
        arts.append(fila)
    return arts


# ------------------------------------------------------------------------- Portada
def _exporta_resumen(con, t: set[str]) -> None:
    r: dict = {"actualizado": _uno(con, "SELECT current_date::VARCHAR")[0]}
    if "borme_inscripciones" in t:
        r["borme"] = dict(
            zip(
                ("n", "desde", "hasta"),
                _uno(
                    con,
                    """SELECT count(*), min(fecha_borme)::VARCHAR,
                         max(fecha_borme)::VARCHAR FROM borme_inscripciones""",
                ),
                strict=True,
            )
        )
    if "contratos_regcon" in t:
        r["regcon"] = dict(
            zip(
                ("n", "importe", "desde", "hasta"),
                _uno(
                    con,
                    """SELECT count(*), sum(importe_adjudicacion_sin_iva), min(fecha_ref)::VARCHAR,
                                max(fecha_ref)::VARCHAR FROM contratos_regcon
                         WHERE fecha_ref BETWEEN DATE '2019-01-01' AND current_date""",
                ),
                strict=False,
            )
        )
    if "regcon_lotes" in t:
        r["regcon"]["reparto_lotes"] = _uno(
            con,
            """SELECT count(*) FROM regcon r JOIN contratos_regcon c ON r.registro_id=c.id
               WHERE r.filas_registro>1
                 AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date""",
        )[0]
    if "contratos" in t:
        r["placsp"] = dict(
            zip(
                ("n", "importe", "desde", "hasta"),
                _uno(
                    con,
                    """SELECT count(*), sum(importe_adjudicacion_sin_iva), min(fecha_ref)::VARCHAR,
                                max(fecha_ref)::VARCHAR FROM contratos
                         WHERE fecha_ref BETWEEN DATE '2019-01-01' AND current_date""",
                ),
                strict=False,
            )
        )
    if "ted" in t:
        r["ted"] = dict(
            zip(
                ("n", "desde", "hasta"),
                _uno(
                    con, "SELECT count(*), min(fecha_publicacion), max(fecha_publicacion) FROM ted"
                ),
                strict=False,
            )
        )
    if "subvenciones" in t:
        r["bdns"] = dict(
            zip(
                ("n", "importe", "desde", "hasta"),
                _uno(
                    con,
                    """SELECT count(*), sum(importe), min(fecha_concesion)::VARCHAR,
                                max(fecha_concesion)::VARCHAR FROM subvenciones""",
                ),
                strict=False,
            )
        )
    if "subvenciones_gva" in t:
        r["gva_oberta"] = dict(
            zip(
                ("n", "importe", "pagado", "desde", "hasta"),
                _uno(
                    con,
                    """SELECT count(*), sum(importe), sum(pagado), min(fecha_concesion)::VARCHAR,
                                max(fecha_concesion)::VARCHAR FROM subvenciones_gva""",
                ),
                strict=False,
            )
        )
    if "presupuesto_gva" in t:
        presupuesto = _uno(
            con,
            f"""SELECT anio, sum(importe), max(mes) FROM ({_GVA_CAPITULOS})
                WHERE fase = 'inicial' GROUP BY anio ORDER BY anio DESC LIMIT 1""",
        )
        if presupuesto:
            r["presupuesto_gva"] = dict(zip(("anio", "inicial", "mes"), presupuesto, strict=True))
    if "presupuestos_eell" in t:
        r["eell"] = dict(
            zip(
                ("entidades", "desde", "hasta", "ultima_liquidacion"),
                _uno(
                    con,
                    """SELECT count(DISTINCT entidad_codigo), min(anio), max(anio),
                                max(anio) FILTER (WHERE fase = 'reconocido')
                                FROM presupuestos_eell""",
                ),
                strict=False,
            )
        )
    if "ediciones_conprel" in t and "eell" in r:
        cur = con.execute("SELECT * FROM ediciones_conprel ORDER BY anio DESC, tipo")
        columnas = [d[0] for d in cur.description]
        r["eell"]["ediciones"] = [dict(zip(columnas, fila, strict=True)) for fila in cur.fetchall()]
    if "control_interno_eell" in t:
        r["control_interno"] = dict(
            zip(
                ("desde", "hasta"),
                _uno(con, "SELECT min(ejercicio), max(ejercicio) FROM control_interno_eell"),
                strict=False,
            )
        )
    if "validacion_contratos_resumen" in t:
        # Los almacenes anteriores solo incluían el recuento y las métricas.
        cur = con.execute("SELECT * FROM validacion_contratos_resumen")
        if fila := cur.fetchone():
            datos = dict(zip((c[0] for c in cur.description), fila, strict=True))
            r["validacion_contratos"] = {
                "n": datos["contratos_sindicatura_emparejados"],
                "desde": datos.get("desde"),
                "hasta": datos.get("hasta"),
            }
    if {"riesgo_contratos", "alertas_contratos"} <= t:
        r["contratos_con_alertas"] = _uno(
            con,
            """SELECT count(DISTINCT r.contrato_id) FROM riesgo_contratos r
                    JOIN alertas_contratos USING(contrato_id)""",
        )[0]
    if "regia_reuniones" in t:
        r["regia"] = dict(
            zip(
                ("n", "desde", "hasta"),
                _uno(
                    con,
                    """SELECT count(*), min(fecha)::VARCHAR, max(fecha)::VARCHAR
                       FROM regia_reuniones
                    WHERE fecha BETWEEN DATE '2019-01-01' AND current_date""",
                ),
                strict=False,
            )
        )
    if "municipios_dana" in t:
        r["municipios_dana"] = _uno(con, "SELECT count(*) FROM municipios_dana")[0]
    if "articulos" in t:
        r["articulos"] = dict(
            zip(
                ("n", "normas"),
                _uno(con, "SELECT count(*), count(DISTINCT id_norma) FROM articulos"),
                strict=False,
            )
        )
    _json(r, "resumen.json")


def _exporta_dana(con, t: set[str]) -> None:
    """Beneficiarios de ayudas DANA con marcas y contratistas DANA (solo personas jurídicas)."""
    if "dana_beneficiarios" in t:
        _parquet(
            con,
            f"""SELECT nif, nombre, tipo_beneficiario, programas, concesiones, importe, pagado,
                       max_veces_mediana, array_to_string(comarcas, ', ') AS comarcas,
                       fecha_constitucion, constituida_tras_dana, fuera_zona, importe_atipico,
                       multiprograma, contratista_dana, importe_contratos_dana
                FROM dana_beneficiarios
                WHERE {_pj("nif")} AND (constituida_tras_dana OR fuera_zona OR importe_atipico
                                        OR multiprograma OR contratista_dana)
                ORDER BY importe DESC""",
            "dana_beneficiarios.parquet",
        )
    if "gva_pago_superior_diagnostico" in t:
        _parquet(
            con,
            """SELECT cod_bdns, convocatoria, concedente, concesiones, con_exceso, importe,
                      pagado, exceso, patron, ratio_mas_frecuente, dotacion_decreto,
                      importe_unitario_decreto, supera_dotacion, diagnostico
               FROM gva_pago_superior_diagnostico ORDER BY exceso DESC""",
            "pago_superior.parquet",
        )
    if "dana_contratistas" in t:
        _parquet(
            con,
            f"""SELECT * FROM dana_contratistas WHERE {_pj("nif")} ORDER BY importe DESC""",
            "dana_contratistas.parquet",
        )
        _parquet(
            con,
            """SELECT count(*) AS contratos, count(*) FILTER (WHERE emergencia) AS emergencias,
                      sum(importe) AS importe, sum(importe) FILTER (WHERE emergencia)
                        AS importe_emergencia,
                      count(*) FILTER (WHERE fecha_incoherente) AS fechas_incoherentes
               FROM (SELECT DISTINCT id, emergencia, total_registro AS importe,
                                     fecha_incoherente FROM dana_contratos)""",
            "dana_contratos_resumen.parquet",
        )


def consulta_convenios(con_partes: bool) -> str:
    """Un importe por convenio. No imputar un cero a los firmantes sin cifra."""
    desglose = (
        """
        SELECT id, count(*) AS partes, count(importe) AS informadas,
            CASE WHEN count(*) FILTER (tipo = 'gv' AND importe IS NULL) = 0
                THEN round(sum(importe) FILTER (tipo = 'gv'), 2) END AS parte_gva,
            CASE WHEN count(*) FILTER (tipo = 'externa' AND importe IS NULL) = 0
                THEN round(sum(importe) FILTER (tipo = 'externa'), 2) END AS parte_externa
        FROM convenios_gva_partes
        GROUP BY id
    """
        if con_partes
        else """
        SELECT NULL::VARCHAR AS id, NULL::BIGINT AS partes, NULL::BIGINT AS informadas,
               NULL::DOUBLE AS parte_gva, NULL::DOUBLE AS parte_externa
        WHERE FALSE
    """
    )
    return f"""
        WITH firmantes AS ({desglose})
        SELECT c.id, c.numero_registro, c.fecha_firma, c.fin_vigencia, c.tipo,
               c.conselleria, {_sin_personas("c.entidad_externa")} AS entidad_externa,
               c.titulo, c.objeto, c.importe, c.materias,
               f.partes, f.informadas, f.parte_gva, f.parte_externa
        FROM convenios_gva c LEFT JOIN firmantes f ON c.id = f.id
        WHERE c.fecha_firma >= DATE '2019-01-01' AND c.importe > 0
        ORDER BY c.importe DESC, c.id
    """


def _exporta_gvaoberta_manual(con, t: set[str]) -> None:
    """Agenda de altos cargos ↔ empresas y registro de convenios (GVA Oberta)."""
    if "agenda_empresas" in t and "agenda_contratos" in t:
        _parquet(
            con,
            """WITH r AS (
                   SELECT nif, any_value(empresa) AS empresa,
                          count(DISTINCT acto_id) AS reuniones,
                          count(DISTINCT titular) AS cargos,
                          string_agg(DISTINCT conselleria, ' · ') AS consellerias,
                          min(fecha) AS primera_reunion, max(fecha) AS ultima_reunion
                   FROM agenda_empresas GROUP BY nif),
               g AS (
                   SELECT DISTINCT nif, tipo, coalesce(id, objeto || fecha::VARCHAR) AS clave,
                          importe, no_competitivo
                   FROM agenda_contratos),
               k AS (
                   SELECT nif, count(*) FILTER (WHERE tipo = 'contrato') AS contratos,
                          sum(importe) FILTER (WHERE tipo = 'contrato') AS importe_contratos,
                          count(*) FILTER (WHERE tipo = 'contrato' AND no_competitivo)
                            AS contratos_no_competitivos,
                          sum(importe) FILTER (WHERE tipo = 'contrato' AND no_competitivo)
                            AS importe_no_competitivo,
                          count(*) FILTER (WHERE tipo = 'subvencion') AS ayudas,
                          sum(importe) FILTER (WHERE tipo = 'subvencion') AS importe_ayudas
                   FROM g GROUP BY nif)
               SELECT r.*, coalesce(k.contratos, 0) AS contratos, k.importe_contratos,
                      coalesce(k.contratos_no_competitivos, 0) AS contratos_no_competitivos,
                      k.importe_no_competitivo, coalesce(k.ayudas, 0) AS ayudas,
                      k.importe_ayudas
               FROM r LEFT JOIN k USING (nif)
               ORDER BY coalesce(k.importe_contratos, 0) + coalesce(k.importe_ayudas, 0) DESC""",
            "agenda_empresas.parquet",
        )
        _parquet(
            con,
            """SELECT * FROM (
                 SELECT empresa, tipo, organo, unidad, objeto, procedimiento, tipo_tramitacion,
                        fecha, importe, fecha_acto, titular, cargo, titulo, dias, contexto,
                        row_number() OVER (PARTITION BY nif, coalesce(id, objeto || fecha)
                                           ORDER BY fecha_acto DESC, cargo, titulo) AS rk
                 FROM agenda_contratos
                 -- sin ayudas (convocatorias regladas) ni líneas de pedido de catálogo
                 WHERE no_competitivo AND tipo = 'contrato' AND importe >= 3000)
               WHERE rk = 1 ORDER BY importe DESC NULLS LAST""",
            "agenda_no_competitivos.parquet",
        )
    if "encargos_medios_propios" in t:
        _parquet(
            con,
            """SELECT codigo, anio, fecha_resolucion, organo_encargante, medio_propio, objeto,
                      coalesce(importe_sin_iva, importe, importe_total) AS importe, importe_nota,
                      plazo, tipo, es_emergencia, dogv_ref
               FROM encargos_medios_propios ORDER BY anio, codigo""",
            "encargos.parquet",
        )
    if "retribuciones_puestos" in t:
        # Retribución por puesto (sin nombres de personas).
        _parquet(
            con,
            """SELECT anio, tipo, organismo, puesto, grupo_nivel, retribucion_anual,
                      retribucion_tipo
               FROM retribuciones_puestos ORDER BY tipo, anio, retribucion_anual DESC""",
            "retribuciones_puestos.parquet",
        )
    if "convenios_gva" in t:
        _parquet(
            con,
            """SELECT year(fecha_firma) AS anio, conselleria, count(*) AS convenios,
                      sum(importe) AS importe
               FROM convenios_gva WHERE fecha_firma IS NOT NULL GROUP BY ALL ORDER BY ALL""",
            "convenios_anual.parquet",
        )
        _parquet(
            con,
            consulta_convenios("convenios_gva_partes" in t),
            "convenios.parquet",
        )


def _exporta_entidades(con, t: set[str]) -> None:
    """Datos para las fichas por entidad (ayuntamientos y diputaciones), por código de
    administración (INE del municipio o DIP03/DIP12/DIP46)."""
    if "contratos" not in t:
        return
    if "_reparto" not in _tablas(con):
        reparto.adjudicaciones(con)
    _parquet(
        con,
        """SELECT c.administracion, year(c.fecha_ref) AS anio, c.feed, count(*) AS n,
                  sum(coalesce(c.importe_adjudicacion_sin_iva, 0)) AS importe,
                  count(*) FILTER (WHERE len(r.indicadores)>0) AS n_con_alertas,
                  count(*) FILTER (WHERE c.n_ofertas_max = 1) AS n_oferta_unica,
                  count(*) FILTER (WHERE c.n_ofertas_max IS NOT NULL) AS n_con_ofertas
           FROM contratos c LEFT JOIN riesgo_contratos r ON r.contrato_id = c.id
           WHERE c.administracion IS NOT NULL
             AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date
             AND (c.administracion LIKE 'DIP%' OR regexp_matches(c.administracion, '^[0-9]{5}$'))
           GROUP BY ALL ORDER BY ALL""",
        "entidad_contratos_anual.parquet",
    )
    _parquet(
        con,
        """SELECT c.administracion, a.indicador, count(DISTINCT c.id) AS n
           FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
           WHERE c.administracion IS NOT NULL
             AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date
             AND (c.administracion LIKE 'DIP%' OR regexp_matches(c.administracion, '^[0-9]{5}$'))
           GROUP BY ALL""",
        "entidad_alertas.parquet",
    )
    _parquet(
        con,
        f"""SELECT * FROM (
              SELECT c.administracion, mode(a.nombre) AS adjudicatario,
                     a.nif, count(*) AS contratos,
                     count(*) FILTER(WHERE a.importe IS NULL) AS sin_importe,
                     sum(a.importe) AS importe,
                     row_number() OVER (PARTITION BY c.administracion
                                        ORDER BY sum(a.importe) DESC NULLS LAST, a.nif) AS rk
              FROM contratos c JOIN _reparto a ON a.contrato_id = c.id
              WHERE {_pj("a.nif")}
                AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date
                AND (c.administracion LIKE 'DIP%'
                     OR regexp_matches(c.administracion, '^[0-9]{{5}}$'))
              GROUP BY c.administracion, a.nif)
            WHERE rk <= 15""",
        "entidad_adjudicatarios.parquet",
    )
    _parquet(
        con,
        f"""SELECT * FROM (
              SELECT c.administracion, c.fecha_ref AS fecha, c.objeto, c.procedimiento,
                     c.importe_adjudicacion_sin_iva AS importe, r.puntuacion,
                     array_to_string(r.indicadores, ', ') AS indicadores, c.link,
                     (SELECT string_agg(DISTINCT a.adjudicatario_nombre, '; ')
                        FROM adjudicaciones a WHERE a.contrato_id = c.id
                          AND {_pj("a.adjudicatario_nif")}) AS adjudicatarios,
                     row_number() OVER (PARTITION BY c.administracion
                                        ORDER BY r.puntuacion DESC,
                                                 c.importe_adjudicacion_sin_iva DESC NULLS LAST)
                       AS rk
              FROM contratos c JOIN riesgo_contratos r ON r.contrato_id = c.id
              WHERE len(r.indicadores) > 0
                AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date
                AND (c.administracion LIKE 'DIP%'
                     OR regexp_matches(c.administracion, '^[0-9]{{5}}$')))
            WHERE rk <= 30""",
        "entidad_contratos_alerta.parquet",
    )
    if "subvenciones_gva" in t and "entidades" in t:
        _parquet(
            con,
            """SELECT e.codigo_ine AS administracion, s.ejercicio AS anio, count(*) AS n,
                      sum(s.importe) AS importe, sum(s.pagado) AS pagado
               FROM subvenciones_gva s JOIN entidades e ON e.nif = s.beneficiario_nif
               GROUP BY ALL ORDER BY ALL""",
            "entidad_subv_gva.parquet",
        )
    if "fraccionamiento_vinculadas" in t:
        _parquet(
            con,
            """SELECT c.administracion, f.organo_nombre, f.tipo_contrato,
                      string_agg(DISTINCT f.empresa, ' · ') AS empresas, count(*) AS contratos,
                      max(f.acumulado_grupo) AS max_acumulado_12m, min(f.fecha) AS desde,
                      max(f.fecha) AS hasta
               FROM fraccionamiento_vinculadas f
               JOIN contratos c ON c.id = f.contrato_id
               WHERE f.fuente = 'placsp' AND c.administracion IS NOT NULL
               GROUP BY c.administracion, f.organo_nombre, f.tipo_contrato, f.grupo_id""",
            "entidad_fracc_vinculadas.parquet",
        )


def _exporta_anomalias(con, t: set[str]) -> None:
    if "benford_organos" in t:
        _parquet(con, "SELECT * FROM benford_organos ORDER BY mad DESC", "benford.parquet")
    if "anomalias_contratos" in t:
        _parquet(
            con,
            """SELECT tipo_contrato, organo_nombre, objeto, procedimiento, importe,
                      presupuesto_sin_iva, rebaja, ofertas, plazo_dias, modificaciones,
                      fecha_ref AS fecha, link, puntuacion, motivos
               FROM anomalias_contratos ORDER BY puntuacion DESC""",
            "anomalias_contratos.parquet",
        )


def _exporta_calidad(con, t: set[str]) -> None:
    """Errores de datos que los indicadores descartan (``calidad_datos``): contratos, no
    personas; el objeto pasa por el enmascarado de ``_parquet``."""
    if "calidad_datos" not in t:
        return
    _parquet(
        con,
        """SELECT q.tipo, q.detalle, q.valor, c.fecha_ref AS fecha, c.feed,
                  c.organo_nombre AS organo, left(c.objeto, 220) AS objeto,
                  c.importe_adjudicacion_sin_iva AS importe, c.link
           FROM calidad_datos q JOIN contratos c ON c.id = q.contrato_id
           ORDER BY q.tipo, c.fecha_ref DESC""",
        "calidad_datos.parquet",
    )


def _exporta_redes(con, t: set[str]) -> None:
    """Empresas vinculadas (administradores comunes): solo empresas, nunca las personas."""
    if "fraccionamiento_vinculadas" in t:
        _parquet(
            con,
            """SELECT f.fuente, f.organo_nombre, f.tipo_contrato, f.grupo_id,
                      -- todas las empresas del grupo que contratan con el órgano, no solo
                      -- las de los contratos marcados
                      coalesce(any_value(r.empresas), string_agg(DISTINCT f.empresa, ' · '))
                        AS empresas,
                      count(*) AS contratos, sum(f.importe) AS importe,
                      max(f.acumulado_grupo) AS max_acumulado_12m,
                      any_value(f.umbral) AS umbral, min(f.fecha) AS desde, max(f.fecha) AS hasta
               FROM fraccionamiento_vinculadas f
               LEFT JOIN redes_organos r USING (fuente, organo_id, grupo_id)
               GROUP BY f.fuente, f.organo_id, f.organo_nombre, f.tipo_contrato, f.grupo_id
               ORDER BY max_acumulado_12m DESC""",
            "fraccionamiento_vinculadas.parquet",
        )
    if "redes_organos" in t:
        _parquet(
            con,
            """SELECT fuente, organo_nombre, grupo_id, empresas_del_grupo, empresas, contratos,
                      importe, desde, hasta
               FROM redes_organos ORDER BY importe DESC""",
            "redes_organos.parquet",
        )
    if "lotes_vinculadas" in t:
        _parquet(
            con,
            """SELECT fuente, organo_nombre, objeto, fecha, procedimiento, empresas,
                      empresas_del_grupo, lotes_del_grupo, n_lotes, ofertas_max,
                      solo_ofertas_del_grupo, importe, link
               FROM lotes_vinculadas ORDER BY solo_ofertas_del_grupo DESC, importe DESC""",
            "lotes_vinculadas.parquet",
        )
    if "subvenciones_vinculadas" in t:
        _parquet(
            con,
            """SELECT convocatoria, concedente, empresas, empresas_del_grupo, concesiones,
                      importe, total_convocatoria, beneficiarios_convocatoria, cuota,
                      concesion_directa, financiero, desde, hasta
               FROM subvenciones_vinculadas ORDER BY importe DESC""",
            "subvenciones_vinculadas.parquet",
        )


def _exporta_publicidad(con, t: set[str]) -> None:
    """Mostrar los costes de las acciones y del reparto por medio en series separadas."""
    if "pi_medios" in t:
        _parquet(
            con,
            """SELECT anio, sector, organismo, tipo, medio, cabecera, grupo, importe,
                      CASE WHEN url LIKE '%/documents/%' THEN url END AS url, pagina
               FROM pi_medios ORDER BY anio, importe DESC""",
            "pi_medios.parquet",
        )
        _parquet(con, "SELECT * FROM pi_grupos_anual", "pi_grupos_anual.parquet")
        _parquet(con, "SELECT * FROM pi_tipos_anual", "pi_tipos_anual.parquet")
        if "pi_audiencia" in t:
            _parquet(con, "SELECT * FROM pi_audiencia", "pi_audiencia.parquet")
        if "publicidad_institucional_campanas" in t:
            _parquet(
                con,
                """SELECT anio, sector, organismo, campana AS titulo, tipo, importe, url, pagina
                   FROM publicidad_institucional_campanas WHERE url LIKE '%/documents/%'
                   ORDER BY anio DESC, sector, pagina, importe DESC""",
                "pi_acciones.parquet",
            )


def _exporta_medios(con, t: set[str]) -> None:
    """Financiación de medios: publicidad institucional, patrocinios y ayudas. Sin nombres de
    personas físicas (autónomos que venden publicidad o reciben ayudas)."""
    if "medios_contratos" not in t:
        return
    dni = "regexp_matches(coalesce({c}, ''), '^[0-9XYZKLMxyzklm][0-9]{{7}}[A-Za-z]$')"
    rec = "CASE WHEN " + dni.format(c="nif") + " THEN '[persona física]' ELSE receptor END"
    _parquet(
        con,
        """SELECT 'contratos' AS via, ambito, anio, tipo_receptor, count(*) AS n,
                  sum(importe) AS importe
           FROM medios_contratos WHERE anio IS NOT NULL GROUP BY ALL
           UNION ALL
           SELECT 'ayudas', ambito, anio,
                  CASE WHEN convocatoria_medios THEN 'ayuda_medios' ELSE 'ayuda_otra' END,
                  count(*), sum(importe)
           FROM medios_ayudas GROUP BY ALL""",
        "medios_resumen.parquet",
    )
    _parquet(
        con,
        f"""SELECT fuente, fecha, anio, ambito, organo, objeto, {rec} AS receptor,
                   tipo_receptor, importe, feed, procedimiento, alertas, link
            FROM medios_contratos
            WHERE tipo_receptor IN ('agencia', 'medio', 'exterior', 'patrocinio')
            ORDER BY fecha DESC""",
        "medios_contratos.parquet",
    )
    _parquet(
        con,
        f"""SELECT ambito, any_value({rec}) AS receptor, any_value(tipo_receptor) AS tipo_receptor,
                   sum(contratos) AS contratos, sum(ayudas) AS ayudas, sum(total) AS total,
                   min(anio) AS desde, max(anio) AS hasta
            FROM (SELECT r.*, NULL AS nif FROM medios_receptores_anual r)
            WHERE tipo_receptor IN ('agencia', 'medio', 'exterior')
               OR ayudas > 0
            GROUP BY ambito, clave
            HAVING NOT bool_or(regexp_matches(clave, '^[0-9XYZKLM][0-9]{{7}}[A-Z]$'))
            ORDER BY total DESC""",
        "medios_receptores.parquet",
    )
    _parquet(
        con,
        """SELECT receptor, tipo_receptor, base_anual, estudio_anual, cuota_base,
                  cuota_estudio, dif_cuota, cambio, contratos_base, contratos_estudio
           FROM medios_cambio_gobierno
           WHERE NOT regexp_matches(clave, '^[0-9XYZKLM][0-9]{7}[A-Z]$')
             AND (base_anual > 0 OR estudio_anual > 0)""",
        "medios_cambio_gobierno.parquet",
    )
    _parquet(
        con,
        """SELECT anio, num_convocatoria, convocatoria, concedente,
                  CASE WHEN persona_fisica THEN '[persona física]' ELSE receptor END
                    AS receptor,
                  beneficiario_publico, importe, cuota, beneficiarios_convocatoria
           FROM medios_ayudas_convocatorias""",
        "medios_ayudas_convocatorias.parquet",
    )
    _parquet(con, "SELECT * FROM medios_mensual", "medios_mensual.parquet")
    _parquet(
        con,
        f"""SELECT eleccion, fecha, ambito, organo, objeto, {rec} AS receptor, tipo_receptor,
                   importe, link
            FROM medios_periodo_electoral
            WHERE tipo_receptor IN ('agencia', 'medio', 'exterior')
            ORDER BY importe DESC""",
        "medios_periodo_electoral.parquet",
    )
    _parquet(con, "SELECT * FROM medios_concentracion", "medios_concentracion.parquet")
    _exporta_publicidad(con, t)
    if "medios_dinero_audiencia" in t:
        _parquet(
            con,
            """SELECT tipo_medio, periodo, empresa, grupo, medios, audiencia, anios_audiencia,
                      euros_anual, euros_por_mil, cuota_dinero, cuota_audiencia, ratio,
                      medios_comparados
               FROM medios_dinero_audiencia WHERE via = 'gva'""",
            "medios_dinero_audiencia.parquet",
        )


def _exporta_cruces(con, t: set[str]) -> None:
    """Cruces PLACSP × TED, REGCON × PLACSP y estudio de cambio de gobierno."""
    if "placsp_sara_ted" in t:
        _parquet(con, "SELECT * FROM placsp_sara_ted_resumen", "sara_ted_resumen.parquet")
        verif = "verificacion_sara_ted" in t
        _parquet(
            con,
            f"""SELECT p.id, p.organo_nombre, p.administracion, p.expediente, p.objeto,
                       p.tipo_contrato, p.procedimiento, p.estado, p.valor_estimado,
                       p.fecha_publicacion, p.link,
                       {"v.estado" if verif else "NULL"} AS verificacion,
                       {"v.publicacion" if verif else "NULL"} AS ted_encontrado
                FROM placsp_sara_ted p
                {"LEFT JOIN verificacion_sara_ted v USING (id)" if verif else ""}
                WHERE p.sin_ted ORDER BY p.valor_estimado DESC""",
            "sara_sin_ted.parquet",
        )
    if "regcon_placsp" in t:
        _parquet(con, "SELECT * FROM regcon_placsp_resumen", "regcon_placsp_resumen.parquet")
        # El adjudicatario solo se publica si es persona jurídica.
        verif_r = "verificacion_regcon_placsp" in t
        _parquet(
            con,
            f"""SELECT registro_id, anio, expediente, organo, unidad, objeto, tipo,
                       procedimiento, tipo_tramitacion, imp_adjud_sin_iva AS importe,
                       CASE WHEN {_pj("adjudicatario_nif")} THEN adjudicatario_nombre END
                         AS adjudicatario,
                       CASE WHEN {_pj("adjudicatario_nif")} THEN adjudicatario_nif END
                         AS adjudicatario_nif,
                       en_placsp, mismo_adjudicatario, dana,
                       {"v.estado" if verif_r else "NULL"} AS verificacion,
                       {"v.metodo" if verif_r else "NULL"} AS verificacion_metodo
                FROM regcon_placsp r
                {"LEFT JOIN verificacion_regcon_placsp v USING (registro_id)" if verif_r else ""}
                WHERE NOT en_placsp OR mismo_adjudicatario = FALSE
                ORDER BY imp_adjud_sin_iva DESC NULLS LAST""",
            "regcon_sin_placsp.parquet",
        )
    for tabla in (
        "modelo_contratos_auc",
        "modelo_contratos_etiquetas",
        "validacion_contratos_muestra",
        "validacion_contratos_categorias",
        "validacion_contratos_indicadores",
        "validacion_prediccion",
        "validacion_univariante",
        "efecto_cambio_gobierno",
        "efecto_cambio_gobierno_eventos",
        "control_interno_por_grupo",
        "seguimiento_cambio_gobierno",
    ):
        if tabla in t:
            _parquet(con, f"SELECT * FROM {tabla}", f"{tabla}.parquet")


def _cobertura_contratos(con) -> list[dict]:
    """Denominadores del panel, también los expedientes sin alertas."""
    cur = con.execute("""
        SELECT periodo, ambito, year(fecha_ref) AS anio, count(*) AS n,
               min(fecha_ref)::VARCHAR AS desde,max(fecha_ref)::VARCHAR AS hasta
        FROM riesgo_contratos GROUP BY ALL ORDER BY ALL
    """)
    campos = [d[0] for d in cur.description]
    return [dict(zip(campos, fila, strict=True)) for fila in cur.fetchall()]


def _exporta_indicadores(con, t: set[str]) -> None:
    # Reglas opcionales de las revisiones que cumple la alerta (texto fijo, sin datos
    # personales): no la excluyen, la matizan.
    matiz = (
        """(SELECT string_agg(DISTINCT m.matiz, ' · ' ORDER BY m.matiz)
            FROM matices_contratos m WHERE m.contrato_id = r.contrato_id)"""
        if "matices_contratos" in t
        else "NULL::VARCHAR"
    )
    _parquet(
        con,
        """SELECT a.indicador, r.periodo, r.ambito, year(r.fecha_ref) AS anio,
                  count(DISTINCT r.contrato_id) AS n
           FROM alertas_contratos a JOIN riesgo_contratos r USING (contrato_id)
           GROUP BY ALL""",
        "alertas_resumen.parquet",
    )
    _parquet(
        con,
        f"""SELECT organo_id, organo_nombre, ambito, provincia, periodo, anio, n_contratos,
                   n_menores, importe, n_competitivos, n_oferta_unica,
                   tasa_oferta_unica, cuota_menores, n_adjudicatarios, hhi,
                   cuota_mayor, cobertura_importe, n_con_alertas,
                   n_con_alertas / n_contratos AS tasa_alertas
            FROM alertas_organos_filtros WHERE n_contratos >= {MIN_CONTRATOS_ORGANO}""",
        "organos.parquet",
    )
    _parquet(
        con,
        f"""SELECT r.contrato_id, r.feed, r.organo_nombre, r.ambito, r.provincia,
                  {_sin_dni("r.objeto")} AS objeto, r.tipo_contrato, r.procedimiento,
                  r.importe_adjudicacion_sin_iva AS importe, r.fecha_ref AS fecha,
                  year(r.fecha_ref) AS anio, r.periodo, r.puntuacion,
                  array_to_string(r.indicadores, ', ') AS indicadores, r.link,
                  (SELECT string_agg(DISTINCT adjudicatario_nombre, '; ')
                     FROM adjudicaciones a WHERE a.contrato_id = r.contrato_id
                       AND {_pj("a.adjudicatario_nif")}) AS adjudicatarios,
                  {matiz} AS matiz
           -- también las que solo tienen alertas informativas (peso 0)
           FROM riesgo_contratos r WHERE len(r.indicadores) > 0
           ORDER BY r.puntuacion DESC, r.importe_adjudicacion_sin_iva DESC NULLS LAST""",
        "contratos_alertas.parquet",
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with connect(read_only=True) as con:
        t = _tablas(con)
        meta = {
            "actualizado": con.execute("SELECT current_date::VARCHAR").fetchone()[0],
            "fuentes": {},
        }
        if "contratos" in t:
            meta["fuentes"]["contratos"] = con.execute(
                """SELECT count(*), min(fecha_ref)::VARCHAR, max(fecha_ref)::VARCHAR
                   FROM riesgo_contratos"""
            ).fetchone()
            meta["cobertura_contratos"] = _cobertura_contratos(con)
        if "subvenciones" in t:
            meta["fuentes"]["subvenciones"] = con.execute(
                """SELECT count(*), min(fecha_concesion)::VARCHAR, max(fecha_concesion)::VARCHAR
                   FROM subvenciones"""
            ).fetchone()
        (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))

        _parquet(con, "SELECT * FROM indicadores_def ORDER BY peso DESC", "indicadores.parquet")

        if "alertas_contratos" in t:
            _exporta_indicadores(con, t)
        if "cambios_organos_gva" in t:
            _parquet(con, "SELECT * FROM cambios_organos_gva", "cambios_organos_gva.parquet")
            _parquet(
                con,
                f"SELECT * FROM proveedores_emergentes_gva WHERE {_pj('nif')}",
                "proveedores_emergentes_gva.parquet",
            )
            _parquet(con, "SELECT * FROM serie_mensual_gva", "serie_mensual_gva.parquet")
        if "cambios_organos" in t:
            _parquet(con, "SELECT * FROM cambios_organos", "cambios_organos.parquet")
            _parquet(
                con,
                f"SELECT * FROM proveedores_emergentes WHERE {_pj('nif')}",
                "proveedores_emergentes.parquet",
            )
            _parquet(con, "SELECT * FROM serie_mensual", "serie_mensual.parquet")
        if "alertas_concedentes" in t:
            _parquet(con, "SELECT * FROM alertas_concedentes", "concedentes.parquet")
        if "entidades_supramunicipales" in t and "riesgo_contratos" in t:
            # Mancomunidades, consorcios, áreas metropolitanas y entidades locales menores.
            _parquet(
                con,
                f"""WITH b AS (
                    SELECT e.nombre, e.tipo, e.provincia, e.en_inventario,
                           count(*) AS contratos,
                           count(*) FILTER (WHERE r.periodo = 'estudio') AS contratos_estudio,
                           sum(r.importe_adjudicacion_sin_iva) AS importe,
                           sum(r.importe_adjudicacion_sin_iva)
                             FILTER (WHERE r.periodo = 'estudio') AS importe_estudio,
                           count(*) FILTER (WHERE r.feed = 'menores') / count(*) AS cuota_menores,
                           count(*) FILTER (WHERE len(r.indicadores)>0) / count(*) AS tasa_alertas,
                           avg(r.puntuacion) AS puntuacion_media,
                           count(*) FILTER (WHERE r.puntuacion >= 1) / count(*) AS tasa_alta
                    FROM entidades_supramunicipales e
                    JOIN contratos c ON c.administracion = e.administracion
                    JOIN riesgo_contratos r ON r.contrato_id = c.id
                    GROUP BY ALL HAVING count(*) >= {MIN_CONTRATOS_ORGANO}),
                -- Pares: mismo tipo de entidad (los tipos con menos de {MIN_PARES} entidades se
                -- juntan) y mismo tramo de volumen, porque la proporción de menores y de
                -- alertas depende mucho del número de contratos.
                g AS (
                    SELECT *, CASE WHEN count(*) OVER (PARTITION BY tipo) >= {MIN_PARES}
                                   THEN tipo ELSE 'otras' END AS grupo_tipo,
                           CASE WHEN contratos < 50 THEN 'menos de 50'
                                WHEN contratos < 200 THEN '50 a 199'
                                ELSE '200 o más' END AS tramo_contratos
                    FROM b),
                p AS (
                    SELECT *, count(*) OVER w AS n_pares,
                           median(tasa_alertas) OVER w AS tasa_alertas_pares,
                           median(cuota_menores) OVER w AS cuota_menores_pares,
                           median(puntuacion_media) OVER w AS puntuacion_media_pares,
                           percent_rank() OVER (w ORDER BY tasa_alertas) AS pct_tasa_alertas,
                           percent_rank() OVER (w ORDER BY puntuacion_media) AS pct_puntuacion,
                           percent_rank() OVER (w ORDER BY tasa_alta) AS pct_tasa_alta
                    FROM g
                    WINDOW w AS (PARTITION BY grupo_tipo, tramo_contratos))
                SELECT * EXCLUDE (pct_tasa_alertas, pct_puntuacion, pct_tasa_alta),
                       CASE WHEN n_pares >= {MIN_PARES} THEN pct_tasa_alertas END
                         AS pct_tasa_alertas,
                       CASE WHEN n_pares >= {MIN_PARES} THEN pct_puntuacion END AS pct_puntuacion,
                       CASE WHEN n_pares >= {MIN_PARES} THEN pct_tasa_alta END AS pct_tasa_alta
                FROM p ORDER BY importe DESC NULLS LAST""",
                "otras_entidades_locales.parquet",
            )
        # Financiación de los partidos (analysis.partidos) y ciclo electoral del gasto
        # municipal (analysis.ciclo_electoral). Solo partidos, grupos, empresas y
        # administraciones.
        for tabla in (
            "partidos_proveedores_contratistas",
            "partidos_grupos_nif_partido",
            "partidos_subvencion_electoral",
            "partidos_funcionamiento",
            "partidos_dotaciones",
            "partidos_dotaciones_detalle",
            "partidos_deuda",
            "partidos_grupos_parlamentarios",
            "partidos_transferencias_grupos",
            "partidos_bancos_acreedores",
            "partidos_proveedores_cambio_gobierno",
            "partidos_instrumentales_comunicacion",
            "ciclo_electoral_resumen",
            "ciclo_electoral_margen",
            "ciclo_electoral_financiacion",
        ):
            if tabla in t:
                _parquet(con, f"SELECT * FROM {tabla}", f"{tabla}.parquet")
        if "ciclo_electoral_municipios" in t:
            _parquet(
                con,
                """SELECT codigo_ine, municipio, categoria, importe, pre, cuota_pre,
                          cuota_pre_ref, dif_cuota_pre, exceso_pre
                   FROM ciclo_electoral_municipios WHERE categoria = 'obras_visibles'
                   ORDER BY exceso_pre DESC""",
                "ciclo_electoral_obras.parquet",
            )
        if "riesgo_subvenciones" in t:
            # Concesiones con alertas a personas jurídicas (nunca personas físicas), con los
            # matices de las revisiones.
            matiz_s = (
                """(SELECT string_agg(DISTINCT m.matiz, ' · ' ORDER BY m.matiz)
                    FROM matices_subvenciones m WHERE m.subvencion_id = r.subvencion_id)"""
                if "matices_subvenciones" in t
                else "NULL::VARCHAR"
            )
            _parquet(
                con,
                f"""SELECT r.fecha_concesion AS fecha, r.ambito,
                           coalesce(r.nivel3, r.nivel2) AS concedente, r.nivel2,
                           r.beneficiario_nombre AS beneficiario, r.beneficiario_nif AS nif,
                           r.convocatoria, s.num_convocatoria, r.importe, r.periodo,
                           r.puntuacion, array_to_string(r.indicadores, ', ') AS indicadores,
                           {matiz_s} AS matiz
                    FROM riesgo_subvenciones r JOIN subvenciones s ON s.id = r.subvencion_id
                    WHERE len(r.indicadores) > 0 AND NOT s.persona_fisica
                      AND {_pj("r.beneficiario_nif")}
                    ORDER BY r.puntuacion DESC, r.importe DESC NULLS LAST""",
                "subvenciones_alertas.parquet",
            )
        if "lobby_resumen" in t:
            # Solo grupos con NIF de persona jurídica: nunca datos de personas físicas.
            _parquet(
                con,
                f"""SELECT * FROM lobby_resumen
                   WHERE contratos_posteriores + ayudas_posteriores > 0 AND {_pj("nif")}""",
                "lobby_resumen.parquet",
            )
            for tabla in ("lobby_contratos", "lobby_subvenciones"):
                if tabla in t:
                    _parquet(con, f"SELECT * FROM {tabla} WHERE {_pj('nif')}", f"{tabla}.parquet")
        if "alertas_presupuesto" in t:
            _parquet(
                con,
                """SELECT a.*, m.entidad_nombre, m.provincia, m.poblacion, m.tramo, m.periodo
                   FROM alertas_presupuesto a JOIN metricas_presupuesto m
                   USING (entidad_codigo, anio)""",
                "presupuesto_alertas.parquet",
            )

        _exporta_presupuestos(con, t)
        _exporta_contratos(con, t)
        _exporta_subvenciones(con, t)
        _exporta_contexto(con, t)
        _exporta_normativa(con, t)
        _exporta_resumen(con, t)
        _exporta_cruces(con, t)
        _exporta_dana(con, t)
        _exporta_redes(con, t)
        _exporta_medios(con, t)
        _exporta_anomalias(con, t)
        _exporta_calidad(con, t)
        _exporta_entidades(con, t)
        _exporta_gvaoberta_manual(con, t)


if __name__ == "__main__":
    main()
