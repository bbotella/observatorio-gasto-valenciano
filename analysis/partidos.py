"""Financiación de los partidos en la Comunitat Valenciana: cruces e indicadores.

Fuentes (``warehouse.build_partidos``; docs/fuentes/financiacion_partidos.md):
Sindicatura de Comptes (``sind_*``), Tribunal de Cuentas (``tcu_*``), webs de los partidos
(``partidos_*``) y financiación pública (``fpp_*``), con la BDNS (``subvenciones``) y los
contratos (``adjudicaciones``, ``adjudicaciones_regcon``).

Tablas (solo partidos, grupos, empresas y administraciones; nunca personas físicas):

- ``partidos_proveedores_contratistas``: proveedores y bancos de campañas que nombran la
  Sindicatura o el Tribunal de Cuentas (solo los que no informaron, art. 133 LOREG) y posibles
  coincidencias por nombre con adjudicatarios, por registro, ejercicio y NIF.
- ``partidos_grupos_nif_partido``: concesiones de ayuntamientos y diputaciones (dotaciones a
  grupos) pagadas al NIF del partido y no al del grupo (Tribunal de Cuentas, informe 1.554).
- ``partidos_subvencion_electoral``: elecciones a Les Corts. Subvención que corresponde por
  escaños y votos (Sindicatura), lo subvencionable tras la fiscalización y lo concedido en la
  BDNS (anticipo + liquidación). Marca los anticipos sin derecho o por encima de lo debido.
- ``partidos_funcionamiento``: subvención anual de funcionamiento de la Generalitat (BDNS)
  frente a la fórmula ajustada por escaños y votos.
- ``partidos_dotaciones``: dotaciones a grupos municipales, provinciales y de Les Corts por
  concejal o diputado. ``partidos_dotaciones_detalle`` conserva cada periodo y su documento.
- ``partidos_deuda``: deuda con entidades de crédito por partido y ejercicio (cuentas de los
  partidos).
- ``partidos_grupos_parlamentarios``: control de las subvenciones a los grupos de Les Corts
  (Sindicatura).

Uso:  uv run python -m analysis.partidos
"""

from __future__ import annotations

from datetime import date, timedelta

import duckdb
import numpy as np
import pandas as pd

from analysis import reparto
from analysis.export_site import _pj, _tablas
from ingest import electoral, entidades_credito
from pipeline.periodos import PRIMER_ANIO
from warehouse.build import connect

# Quitar primero la puntuación para que «S.A.» y «SA» tengan la misma terminación.
# Solo al final de la denominación. No borrar letras o siglas interiores.
_NORM = r"""CREATE OR REPLACE TEMP MACRO _nn(s) AS regexp_replace(
    trim(regexp_replace(lower(strip_accents(coalesce(s, ''))), '[,.()\s-]+', ' ', 'g')),
    ' (s ?[al]( ?u)?|sociedad (anonima|limitada)( unipersonal)?|sccl|limited|inc|nyrt)$', '')"""


def _existe(con, t: str) -> bool:
    return bool(
        con.execute("SELECT count(*) FROM duckdb_tables() WHERE table_name = ?", [t]).fetchone()[0]
    )


def proveedores_contratistas(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Candidatos por nombre, sin mezclar expedientes de dos registros ni distintos NIF.

    «posibles» se calcula antes del corte anual y sobre los dos registros. El
    año o el origen elegidos en la web no pueden resolver una homonimia.
    """
    con.execute(_NORM)
    reparto.adjudicaciones(con)
    adj = [
        """SELECT 'PLACSP' AS registro, a.contrato_id, a.nombre, a.nif, a.importe,
                  c.fecha_ref, c.ambito
           FROM _reparto a JOIN contratos c ON c.id = a.contrato_id"""
    ]
    if {"adjudicaciones_regcon", "contratos_regcon"} <= _tablas(con):
        adj.append(
            """SELECT 'REGCON', a.contrato_id, a.adjudicatario_nombre, a.adjudicatario_nif,
                      a.importe_atribuible, c.fecha_ref, c.ambito
               FROM adjudicaciones_regcon a JOIN contratos_regcon c ON c.id = a.contrato_id"""
        )
    return con.execute(
        f"""WITH prov AS (
              SELECT 'Sindicatura de Comptes' AS fuente, 'Corts ' || eleccion AS proceso,
                     formacion, tipo, nombre, _nn(nombre) AS k
              FROM sind_electoral_entidades
              UNION
              SELECT 'Tribunal de Cuentas', proceso, formacion, tipo, nombre, _nn(nombre)
              FROM tcu_electorales_entidades_133
            ), adj AS ({" UNION ALL ".join(adj)}),
            candidatos AS (
              SELECT _nn(nombre) AS k, nif, registro, year(fecha_ref) AS anio,
                     contrato_id, importe, ambito
              FROM adj WHERE {_pj("nif")}
                  AND fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date
            ), m AS (
              SELECT p.*, a.nif, a.registro, a.anio, a.contrato_id, a.importe, a.ambito,
                     count(DISTINCT a.nif) OVER (PARTITION BY p.k) AS posibles
              FROM prov p JOIN candidatos a ON a.k = p.k AND length(p.k) >= 5
            )
            SELECT fuente, proceso, formacion, tipo, nombre, nif AS nifs_adjudicatario,
                   posibles, registro, anio, count(*) AS contratos,
                   count(*) - count(importe) AS sin_importe, sum(importe) AS importe,
                   string_agg(DISTINCT ambito, ', ' ORDER BY ambito) AS ambitos
            FROM m GROUP BY ALL
            ORDER BY registro, anio DESC, contratos DESC, nombre, nif, proceso, formacion, tipo"""
    ).df()


# Comprobación documental (13-12-2026): decretos y acuerdos adjuntos a las convocatorias de
# la BDNS e informe de la Sindicatura sobre los grupos políticos municipales (2022).
COMPROBACION_NIF_PARTIDO = {
    ("03047", "PSOE"): "Confirmado: los decretos de reconocimiento de la obligación (2022-2023) "
    "tienen como tercero el NIF del partido. Desde 2024, el grupo cobra con NIF propio.",
    ("12082", "PSOE"): "Confirmado para el 1.er trimestre de 2023: el decreto 2023-0891 tiene "
    "como tercero el NIF del partido; los demás grupos, NIF propio.",
    ("03015", "PSOE"): "Sin decreto de pago accesible. La Sindicatura constata que el "
    "ayuntamiento no exigía NIF ni cuenta propios; desde la reforma de las bases de 2024, "
    "el grupo cobra con NIF propio.",
    ("03015", "EUPV"): "Sin decreto de pago accesible. La Sindicatura constata que el "
    "ayuntamiento no exigía NIF ni cuenta propios; desde noviembre de 2023, el grupo cobra "
    "con NIF propio.",
    ("03079", "PP"): "Sin decreto de pago accesible. La Sindicatura constata que el "
    "ayuntamiento no exigía NIF ni cuenta propios.",
    ("03079", "PSOE"): "Sin decreto de pago accesible; el beneficiario registrado es la "
    "agrupación local del partido. La Sindicatura constata que no se exigía NIF propio.",
    ("03105", "PSOE"): "No verificable: el decreto solo cita «Grupo PSOE».",
    ("03105", "PP"): "Probable error de registro: la BDNS duplica la dotación del PP (una con "
    "el NIF del partido y otra con el del grupo); el decreto la concede una sola vez.",
    ("03048", "PSOE"): "No verificable: los acuerdos de la Junta de Gobierno citan «Grup "
    "PSOE» sin NIF.",
}


def grupos_nif_partido(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    d = _grupos_nif_partido(con)
    d["comprobacion"] = [
        COMPROBACION_NIF_PARTIDO.get((a, p))
        for a, p in zip(d["administracion"], d["partido"], strict=True)
    ]
    return d


def _grupos_nif_partido(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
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
    d = d.merge(_reintegros_electorales(con), on=["eleccion", "formacion"], how="left")
    pendiente = d["anticipo_a_devolver"] - d["reintegrado"].fillna(0)
    d["alerta"] = np.select(
        [
            (d["anticipo_a_devolver"] > 0) & (pendiente > 1),
            d["anticipo_a_devolver"] > 0,
        ],
        [
            "anticipo por encima del derecho final: no consta el reintegro",
            "anticipo por encima del derecho final: reintegrado",
        ],
        None,
    )
    return d


def _reintegros_electorales(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Reintegros y devoluciones de la subvención electoral según GVA Oberta (dadesobertes),
    que la BDNS no publica."""
    vacio = pd.DataFrame(columns=["eleccion", "formacion", "reintegrado"])
    hay = con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'subvenciones_gva'"
    ).fetchone()[0]
    if not hay:
        return vacio
    r = con.execute(
        r"""SELECT beneficiario_nombre, sum(coalesce(reintegros, 0) + coalesce(devoluciones, 0))
                   AS reintegrado
            FROM subvenciones_gva
            WHERE convocatoria ILIKE '%GASTOS ELECTORALES%' AND ejercicio IN (2023, 2024)
            GROUP BY ALL"""
    ).df()
    if r.empty:
        return vacio
    clave = {"CIUDADANOS": "CS", "UNIDES PODEM": "UP-EUPV", "PARTIDO POPULAR": "PP",
             "PARTIDO SOCIALISTA": "PSOE", "COMPROM": "COMPROMIS", "VOX": "VOX"}  # fmt: skip
    r["formacion"] = (
        r["beneficiario_nombre"]
        .str.upper()
        .map(lambda n: next((v for k, v in clave.items() if k in n), None))
    )
    r = r.dropna(subset=["formacion"]).groupby("formacion", as_index=False)["reintegrado"].sum()
    r["eleccion"] = 2023
    return r[["eleccion", "formacion", "reintegrado"]]


def funcionamiento(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    eleccion = 2023  # Cohorte con distribución de escaños verificada.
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
           WHERE eleccion = ? AND escanos > 0""",
        [eleccion],
    ).df()
    nombre = {"PP": "PARTIDO POPULAR", "PSOE": "PARTIDO SOCIALISTA", "COMPROMIS": "COMPROM",
              "VOX": "VOX"}  # fmt: skip
    res["clave"] = res["formacion"].map(nombre)
    d["clave"] = d["partido"].map(
        lambda p: next((v for v in nombre.values() if v in p.upper()), None)
    )
    # El ajuste histórico solo describe los tres ejercicios completos de esta cohorte.
    # El gráfico de importes reales incluye todos los años, también los de otros mandatos.
    res = res.dropna(subset=["clave"])[["clave", "escanos", "votos"]]
    d = d.merge(res, on="clave", how="left", validate="many_to_one")
    leg = d["anio"].between(eleccion + 1, eleccion + 3)
    d.loc[~leg, ["escanos", "votos"]] = np.nan
    x = d[leg].dropna(subset=["escanos", "votos"])
    a = x[["escanos", "votos"]].to_numpy(float)
    coef, *_ = np.linalg.lstsq(a, x["importe"].to_numpy(float), rcond=None)
    d["importe_formula"] = coef[0] * d["escanos"] + coef[1] * d["votos"]
    d["diferencia_formula"] = d["importe"] - d["importe_formula"]
    d["eur_escano"], d["eur_voto"] = coef[0], coef[1]
    return d.drop(columns="clave").sort_values(["anio", "importe"], ascending=[True, False])


def dotaciones(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    loc = con.execute(
        """SELECT administracion, nombre_administracion, ejercicio,
                  string_agg(DISTINCT grupo, ' / ') AS grupo, partido,
                  CASE WHEN count(DISTINCT concejales) = 1 AND
                        countif(concejales IS NULL AND concepto IN ('asignado', 'abonado')) = 0
                       THEN max(concejales) END AS concejales,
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


def dotaciones_detalle(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Respetar los periodos del documento, también cuando cambia la corporación.

    Los reintegros se muestran en el informe que los recoge. Si ya no existe el
    grupo se conserva la fila sin adjudicarle una dotación del mandato anterior.
    """
    return con.execute(
        """WITH lineas AS (
               SELECT administracion, nombre_administracion, ejercicio, periodo, partido,
                      concejales AS representantes, concepto, importe, url
               FROM fpp_dotaciones_grupos_locales
               WHERE concepto IN ('asignado', 'abonado', 'asignado_fijo', 'asignado_variable',
                                  'justificado', 'reintegro', 'reintegrado', 'solicitado')
               UNION ALL
               SELECT 'CORTS', 'Les Corts', ejercicio, periodo, partido,
                      diputados, concepto, importe_periodo, url
               FROM fpp_grupos_parlamentarios
           ), reparto AS (
               SELECT administracion, nombre_administracion, ejercicio, periodo, partido, url,
                      max(representantes) AS representantes,
                      sum(importe) FILTER (concepto IN ('total','asignado','abonado')) AS importe,
                      sum(importe) FILTER (concepto IN ('fija','asignado_fijo')) AS fija,
                      sum(importe) FILTER (concepto IN ('variable_diputados','asignado_variable'))
                          AS variable,
                      sum(importe) FILTER (concepto = 'variable_personal') AS personal,
                      sum(importe) FILTER (concepto = 'solicitado') AS solicitado,
                      sum(importe) FILTER (concepto = 'justificado') AS justificado,
                      sum(importe) FILTER (concepto IN ('reintegro','reintegrado')) AS reintegrado
               FROM lineas GROUP BY ALL
           )
           SELECT *, CASE WHEN representantes > 0 THEN importe / representantes END AS por_cargo
           FROM reparto
           ORDER BY administracion, ejercicio DESC, periodo, importe DESC NULLS LAST, partido"""
    ).df()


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


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def transferencias_grupos(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Aportación de cada grupo parlamentario de Les Corts a su partido (Sindicatura) sobre la
    subvención del año. «No consta» o «no se informa» también es un dato."""
    d = con.execute(
        """SELECT r.ejercicio, r.grupo, r.subvencion_total,
                  r.aportacion_partido_cuentas::VARCHAR AS aportacion_texto
           FROM sind_grupos_parlamentarios_resumen r WHERE r.ejercicio >= 2022"""
    ).df()
    asig = con.execute(
        """SELECT ejercicio, upper(partido) AS p, sum(importe_periodo) AS asignado
           FROM fpp_grupos_parlamentarios WHERE concepto = 'total' GROUP BY ALL"""
    ).df()
    clave = {"COMPROMIS": "COMPROMÍS", "CS": "CS", "PP": "PP", "PSOE": "PSOE", "VOX": "VOX",
             "UNIDES_PODEM": "PODEMOS"}  # fmt: skip
    d["p"] = d["grupo"].map(clave)
    d = d.merge(asig, left_on=["ejercicio", "p"], right_on=["ejercicio", "p"], how="left")
    d["subvencion"] = d["subvencion_total"].fillna(d["asignado"])
    d["aportacion_partido"] = d["aportacion_texto"].map(lambda v: _num(str(v).strip('"')))
    d["estado"] = np.where(
        d["aportacion_partido"].notna(), "informada", "no consta en las cuentas del grupo"
    )
    d["cuota_al_partido"] = d["aportacion_partido"] / d["subvencion"]
    return d[["ejercicio", "grupo", "subvencion", "aportacion_partido", "cuota_al_partido",
              "estado"]].sort_values(["ejercicio", "grupo"])  # fmt: skip


BANCOS = {
    "Santander": r"santander",
    "BBVA": r"bbva|bilbao vizcaya|\bbbv\b",
    "CaixaBank": r"caixabank|la caixa",
    "Sabadell": r"sabadell",
    "Unicaja": r"unicaja",
    "Cajamar": r"cajamar",
    "Caixa Popular": r"caixa popular",
    "Caixa Ontinyent": r"ontinyent",
    "Caixalavall": r"caixalavall|rural la vall",
    "Abanca": r"abanca",
    "Ibercaja": r"ibercaja",
    "Kutxabank": r"kutxa",
    "Caja Rural de Granada": r"rural (de )?granada",
    "Eurocaja Rural": r"eurocaja",
    "Banco Popular": r"banco popular",
}


def _banco(nombre: str | None) -> str | None:
    import re

    n = (nombre or "").lower()
    if re.search(r"segur|fundaci|vigilan|real estate|equipment", n):
        return None
    return next((b for b, rx in BANCOS.items() if re.search(rx, n)), None)


def _municipales(anio):
    # Calendario ordinario. Las convocatorias parciales no cambian todo el ciclo.
    mayo = date(int(anio), 5, 1)
    return mayo + timedelta(days=(6 - mayo.weekday()) % 7 + 21)


def _partido_gobierno(con) -> pd.DataFrame:
    """Familia política que gobierna cada administración en cada periodo."""
    import yaml

    from warehouse.build import ROOT

    def fin(x):
        # Si solo se conoce el mes de cese, no atribuir ese mes al mandato saliente.
        hasta = x.get("hasta")
        if not hasta:
            return None
        return hasta + "-01" if len(str(hasta)) == 7 else str(hasta)

    g = yaml.safe_load((ROOT / "config" / "gobiernos.yaml").read_text())
    filas = []
    for x in g.get("generalitat", []):
        filas.append(("GVA", str(x["desde"]), fin(x), x["familia"]))
    for clave, lista in (g.get("diputaciones") or {}).items():
        adm = {"alicante": "DIP03", "castellon": "DIP12", "valencia": "DIP46"}.get(
            str(clave).lower(), str(clave)
        )
        for x in lista:
            filas.append((adm, str(x["desde"]), fin(x),
                          x["familia"]))  # fmt: skip
    m = con.execute(
        """SELECT cod_ine, legislatura, familia_gobernante FROM gobierno_municipal
           WHERE legislatura >= 2015 AND familia_gobernante IS NOT NULL"""
    ).fetchall()
    for ine, leg, fam in m:
        inicio = _municipales(leg) + timedelta(days=20)
        cierre = _municipales(leg + 4) + timedelta(days=20)
        filas.append((ine, inicio.isoformat(), cierre.isoformat(), fam))
    return pd.DataFrame(filas, columns=["administracion", "desde", "hasta", "familia"])


FAMILIA_PARTIDO = {"PP": "PP", "PSOE": "PSOE/PSPV", "COMPROMIS": "Compromís", "CS": "Cs",
                   "EUPV": "EUPV/Podem", "VOX": "Vox"}  # fmt: skip


def bancos_acreedores(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Bancos acreedores de un partido (cuentas de los partidos y contabilidades electorales)
    y sus contratos en la CV con administraciones gobernadas por ese partido o por otros."""
    deudas = con.execute(
        """SELECT partido, entidad_financiera AS nombre, max(ejercicio) AS ultimo_ejercicio,
                  max(importe) AS deuda_max
           FROM partidos_cuentas_anuales WHERE entidad_financiera IS NOT NULL
           GROUP BY ALL
           UNION ALL
           SELECT formacion, nombre, eleccion, NULL FROM sind_electoral_entidades
           WHERE tipo = 'entidad_financiera' AND eleccion >= 2011
           UNION ALL
           SELECT CASE WHEN formacion ILIKE '%popular%' THEN 'PP'
                       WHEN formacion ILIKE '%socialista%' THEN 'PSOE'
                       WHEN formacion ILIKE 'vox' THEN 'VOX' ELSE formacion END,
                  nombre, NULL, importe FROM tcu_electorales_entidades_133
           WHERE tipo = 'entidad_financiera'"""
    ).df()
    deudas["banco"] = deudas["nombre"].map(_banco)
    deudas["familia"] = deudas["partido"].str.upper().map(FAMILIA_PARTIDO)
    deudas = deudas.dropna(subset=["banco", "familia"])
    # Solo deudas efectivas (> 0) o bancos nombrados en contabilidades electorales.
    deudas = deudas[deudas["deuda_max"].isna() | (deudas["deuda_max"] > 0)]
    acreedor = deudas.groupby(["banco", "familia"], as_index=False).agg(
        deuda_max=("deuda_max", "max"), ultimo_ejercicio=("ultimo_ejercicio", "max")
    )
    # Los informes de deudas citan nombres. En los contratos exigimos el NIF del
    # registro bancario y el importe atribuible a cada adjudicatario de PLACSP.
    registros, _ = entidades_credito.registro()
    por_nif = {f["nif"]: f["banco"] for f in registros}
    if set(por_nif.values()) != set(BANCOS):
        raise ValueError("Revisar equivalencias de bancos acreedores")
    reparto.adjudicaciones(con)
    gob = _partido_gobierno(con)
    con.register("_mandatos_bancos", gob)
    try:
        # Una fecha sin gobierno identificable no pertenece a la columna «otros».
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE _gobierno_bancos AS
            SELECT c.id, min(g.familia) AS familia
            FROM contratos c JOIN _mandatos_bancos g USING (administracion)
            WHERE c.fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date
              AND c.fecha_ref >= g.desde::DATE
              AND (g.hasta IS NULL OR c.fecha_ref < g.hasta::DATE)
            GROUP BY c.id HAVING count(DISTINCT g.familia) = 1
        """)
    finally:
        con.unregister("_mandatos_bancos")
    ctr = con.execute(
        f"""SELECT a.nif, c.id, g.familia, a.importe
           FROM _reparto a JOIN contratos c ON c.id=a.contrato_id
           LEFT JOIN _gobierno_bancos g ON g.id=c.id
           WHERE c.fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date
             AND a.nif IN (SELECT unnest(?))
           ORDER BY a.nif, c.id""",
        [list(por_nif)],
    ).df()
    ctr["banco"] = ctr["nif"].map(por_nif)
    por_banco = {v: k for k, v in por_nif.items()}
    filas = []
    for r in acreedor.itertuples():
        todos = ctr[ctr["banco"] == r.banco]
        x = todos.dropna(subset=["importe", "familia"])
        mismo = x["familia"] == r.familia
        filas.append(
            {
                "banco": r.banco,
                "nif": por_banco[r.banco],
                "partido_acreedor": r.familia,
                "deuda_max": r.deuda_max,
                "contratos_gobierno_partido": int(mismo.sum()),
                "importe_gobierno_partido": round(float(x.loc[mismo, "importe"].sum()), 2),
                "contratos_otros": int((~mismo).sum()),
                "importe_otros": round(float(x.loc[~mismo, "importe"].sum()), 2),
                "sin_reparto": int(todos["importe"].isna().sum()),
                "sin_gobierno": int((todos["importe"].notna() & todos["familia"].isna()).sum()),
            }
        )
    d = pd.DataFrame(filas)
    tot = d["importe_gobierno_partido"] + d["importe_otros"]
    d["cuota_gobierno_partido"] = d["importe_gobierno_partido"] / tot.where(tot > 0)
    # La referencia usa el mismo universo atribuible y con gobierno identificado.
    ref = con.execute("""
        WITH t AS (
            SELECT familia, sum(importe::DECIMAL(20, 2)) AS total FROM _reparto a
            JOIN _gobierno_bancos g ON a.contrato_id=g.id
            WHERE importe > 0 GROUP BY familia
        )
        SELECT familia, total / nullif(sum(total) OVER (), 0) AS cuota_referencia FROM t
    """).df()
    return d.merge(ref, left_on="partido_acreedor", right_on="familia", how="left").drop(
        columns="familia"
    ).sort_values(
        ["importe_gobierno_partido", "banco", "partido_acreedor"], ascending=[False, True, True]
    )


def proveedores_cambio_gobierno(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Proveedores que ganan mucha cuota en un órgano tras julio de 2023 (análisis de
    comparación) y que además se reunieron con cargos de la Generalitat (REGIA)."""
    return con.execute(
        """SELECT e.nombre AS proveedor, e.nif, e.organo_nombre, e.ambito,
                  e.cuota_base, e.cuota_estudio, e.importe_base, e.importe_estudio,
                  l.n_reuniones, l.primera_reunion, l.contratos_posteriores,
                  l.importe_contratos AS importe_tras_reunion, l.no_competitivos,
                  l.sin_relacion_previa
           FROM proveedores_emergentes e
           JOIN lobby_resumen l ON l.nif = e.nif
           WHERE NOT regexp_matches(e.nif, '^[0-9XYZKLM]')
           ORDER BY e.importe_estudio DESC"""
    ).df()


_CPV_COMUNICACION = ("7934", "7941", "7942", "7931", "7982", "7981", "7995", "7952", "9221",
                     "7932")  # fmt: skip
_RE_COMUNICACION = (
    r"publicidad|publicitari|comunicaci[oó]n (institucional|corporativa|y prensa|digital)"
    r"|gabinete de prensa|redes sociales|community manager|imagen corporativa|encuesta"
    r"|estudio de opini|consultor[ií]a de comunicaci|plan de medios|campa[ñn]a publicitaria"
)


def _preelectoral(fechas):
    """Desde diciembre hasta la víspera del cuarto domingo de mayo (art. 42.3 LOREG)."""
    resultado = pd.Series(False, index=fechas.index)
    referencia = min(electoral.LEGISLATURAS_CON_RESULTADOS)
    for anio in (fechas.dt.year + (fechas.dt.month == 12)).dropna().unique():
        if (anio - referencia) % 4:
            continue
        eleccion = pd.Timestamp(_municipales(anio))
        inicio = pd.Timestamp(year=int(anio) - 1, month=12, day=1)
        resultado |= fechas.between(inicio, eleccion, inclusive="left")
    return resultado


def instrumentales_comunicacion(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Entes del sector público instrumental (autonómico: NIF propio que no es de la
    administración general ni de una universidad; local: dependientes del inventario BDGEL)
    que contratan comunicación, publicidad, consultoría o eventos: concentración en un
    proveedor, menores encadenados y peso de los meses previos a las elecciones."""
    cpv = " OR ".join(f"starts_with(coalesce(c.cpv_principal, ''), '{p}')"
                      for p in _CPV_COMUNICACION)  # fmt: skip
    reparto.adjudicaciones(con)
    d = con.execute(
        f"""SELECT c.organo_nombre AS ente, c.organo_nif AS nif_ente, c.ambito, c.feed,
                   c.fecha_ref::DATE AS f, a.importe, a.nif,
                   min(a.nombre) OVER (PARTITION BY a.nif) AS proveedor
            FROM contratos c JOIN _reparto a ON a.contrato_id = c.id
            WHERE c.fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date AND a.importe > 0
              AND {_pj("a.nif")}
              AND (({cpv}) OR regexp_matches(lower(coalesce(c.objeto, '')),
                                             '{_RE_COMUNICACION}'))
              AND (
                (c.ambito = 'autonomica' AND left(c.organo_nif, 1) IN ('A', 'B', 'G', 'Q', 'V')
                 AND NOT regexp_matches(lower(c.organo_nombre), 'universi|rectorado'))
                OR c.organo_nif IN (SELECT nif FROM entes_locales_dependientes))"""
    ).df()
    d["f"] = pd.to_datetime(d["f"])
    d["pre"] = _preelectoral(d["f"])
    filas = []
    for (nif_ente, nif), g in d.groupby(["nif_ente", "nif"]):
        tot = g["importe"].sum()
        menores = g[g["feed"] == "menores"].sort_values("f")
        enc = 0
        if len(menores) >= 3:
            f = menores["f"].to_numpy()
            enc = int(max(((f >= x) & (f < x + np.timedelta64(365, "D"))).sum() for x in f))
        filas.append(
            {
                "ente": g["ente"].min(),
                "nif_ente": nif_ente,
                "ambito": g["ambito"].min(),
                "proveedor": g["proveedor"].iloc[0],
                "nif": nif,
                "contratos": len(g),
                "menores": len(menores),
                "importe": tot,
                "max_menores_12m": enc,
                "cuota_preelectoral": g.loc[g["pre"], "importe"].sum() / tot if tot else None,
            }
        )
    x = pd.DataFrame(filas, columns=[
        "ente", "nif_ente", "ambito", "proveedor", "nif", "contratos", "menores",
        "importe", "max_menores_12m", "cuota_preelectoral",
    ])
    total_ente = x.groupby("nif_ente")["importe"].transform("sum")
    x["cuota_en_ente"] = x["importe"] / total_ente
    x["menores_encadenados"] = x["max_menores_12m"] >= 3
    sel = x["menores_encadenados"] | (
        (x["cuota_en_ente"] >= 0.5) & (x["importe"] >= 50_000) & (x["contratos"] >= 3)
    )
    return x[sel].sort_values(["importe", "nif_ente", "nif"], ascending=[False, True, True])


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    return {
        "partidos_proveedores_contratistas": proveedores_contratistas(con),
        "partidos_grupos_nif_partido": grupos_nif_partido(con),
        "partidos_subvencion_electoral": subvencion_electoral(con),
        "partidos_funcionamiento": funcionamiento(con),
        "partidos_dotaciones": dotaciones(con),
        "partidos_dotaciones_detalle": dotaciones_detalle(con),
        "partidos_deuda": deuda(con),
        "partidos_grupos_parlamentarios": grupos_parlamentarios(con),
        "partidos_transferencias_grupos": transferencias_grupos(con),
        "partidos_bancos_acreedores": bancos_acreedores(con),
        "partidos_proveedores_cambio_gobierno": proveedores_cambio_gobierno(con),
        "partidos_instrumentales_comunicacion": instrumentales_comunicacion(con),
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
