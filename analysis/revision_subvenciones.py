"""Revisión manual de los indicadores de riesgo de subvenciones (BDNS).

Indicadores revisados (``analysis/indicadores/subvenciones.py`` y ``empresas.py``):

- ``directa_no_nominativa``: concesión directa no marcada como nominativa;
- ``beneficiario_recurrente_directa``: ≥ 3 directas del mismo órgano al mismo beneficiario;
- ``publicacion_tardia``: comunicada a la BDNS más de 180 días después de concederse;
- ``beneficiario_tambien_contratista``: beneficiario de directa y adjudicatario de la misma
  administración;
- ``empresa_reciente_subvencion``: sociedad constituida (BORME) < 1 año antes;
- ``entidad_reciente_subvencion``: fundación o asociación inscrita < 1 año antes.

El módulo:

1. Calcula para todas las alertas los rasgos que explican el patrón (tipo de beneficiario
   por NIF y nombre, nominativa o prevista en ley por el texto de la convocatoria y de sus
   bases, tamaño de la convocatoria, cargas en bloque en la BDNS, contratos del beneficiario,
   antigüedad del NIF...).
2. Extrae por indicador una muestra estratificada y reproducible (las 8 de mayor importe con
   certeza + 37 por ámbito × importe × año, semilla fija).
3. Une la clasificación de cada caso (``clasificar`` + revisiones manuales en ``MANUAL``) y
   estima la proporción de cada clase en el total, ponderando por estrato, con IC de Wilson
   sobre el tamaño efectivo de Kish.
4. Evalúa las reglas de depuración propuestas (``REGLAS``) en la muestra y en el total.

Escribe ``data/raw/revisiones/subvenciones_muestra.csv``. Las personas físicas no se
identifican en ninguna salida (nombre y NIF en blanco). Resultados en
``docs/analisis/revision_subvenciones.md``.

Uso:  uv run python -m analysis.revision_subvenciones
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "warehouse.duckdb"
SALIDA = ROOT / "data" / "raw" / "revisiones" / "subvenciones_muestra.csv"

SEMILLA = 20261211
N_MAYORES = 8  # concesiones de mayor importe incluidas con certeza en cada indicador
N_MUESTRA = 45  # por indicador
ESTUDIO = "2023-07-01"

INDICADORES = (
    "directa_no_nominativa",
    "beneficiario_recurrente_directa",
    "publicacion_tardia",
    "beneficiario_tambien_contratista",
    "empresa_reciente_subvencion",
    "entidad_reciente_subvencion",
)
CLASES = ("señal_plausible", "legitimo_explicable", "artefacto_datos", "indeterminado")

# --------------------------------------------------------------------------- #
# Patrones de texto (sobre título, descripción y bases reguladoras, sin tildes)
# --------------------------------------------------------------------------- #
# Nominativa: la heurística de ``ingest/bdns.py`` solo busca "nominativ" en el tipo y la
# descripción en minúsculas, así que falla con "NÓMINATIVA", "nominal", y con las directas
# cuyas bases son la ley de presupuestos o las bases de ejecución del presupuesto local.
RE_NOMINATIVA = r"nominativ|nominal|nominad|subvencions? nominatives"
RE_PRESUPUESTO = (
    r"ley\s*\d+/\d{4}.{0,80}presupuest|llei\s*\d+/\d{4}.{0,80}pressupost"
    r"|presupuestos? (general|municipal|de la generalitat|del ayuntamiento|de la diputacion)"
    r"|pressupost(os)? (general|municipal|de la generalitat)"
    r"|bases? de (la )?ejecucion|bases? d.execucio|anexo de subvenciones|estado de gastos"
    r"|^presupuesto|aprobacion definitiva.{0,30}presupuesto|presupuesto \d{4}"
)
RE_LEY = (
    r"fondo de cooperacion municipal|fons de cooperacio|grupos? (politic|municipal)"
    r"|grups? (politic|municipal)|asignacion(es)? (a los )?grupos|asistencia juridica gratuita"
    r"|justicia gratuita|turno de oficio|torn d.ofici|73\.3|22\.?\s*2\.?\s*b\b"
    r"|fondo (autonomico|de financiacion) |fons (autonomic|de financament)"
)
# Pagos de un contrato (compensación a la concesionaria, liquidaciones, prórrogas)
# registrados en la BDNS como subvención.
RE_CONTRATO = (
    r"contrato (de|del) (servicio|gestion|concesion|transporte)|explotacion del (servicio|contrato)"
    r"|liquidacion.{0,60}contrato|prorroga.{0,40}contrato|subvencion de explotacion"
    r"|deficit de explotacion|compensacion.{0,40}(servicio publico|obligacion)"
)
# Justicia gratuita (Ley 1/1996): los consejos de colegios de abogados y procuradores.
RE_JUSTICIA_GRATUITA = r"colegios de (la )?(abogac|abogad|procurad)|col.legis d.(advoca|procura)"
RE_EXCEPCIONAL = r"22\.?\s*2\.?\s*c\b|excepcional|razones de interes publico"
RE_EMPRENDE = (
    r"empren|inicio de (la )?actividad|nueva creacion|autoemple|creacion de empresas"
    r"|jovenes agricultor|primera instalacion|incorporacion de jovenes|start.?up|autonom"
    r"|emprenedor|nou empresari|fomento del empleo|economia social|contratacion"
)
RE_EMERGENCIA_SOCIAL = (
    r"emergencia social|necesidades basicas|prestaciones? economicas? individual"
    r"|ayudas? de urgencia|beca|matricula|alumn|estudiant|dana|inundaci"
)
# Beneficiarios públicos: administraciones, sus organismos y universidades.
RE_PUBLICA_NOMBRE = (
    r"^(excmo\.? |excm\.? |il\.?lm\.? )?(ayuntamiento|ajuntament|diputacio|universi|consorci"
    r"|mancomun|generalitat|conselleria|entidad local|entitat local|patronat|organismo aut)"
    r"|universi(dad|tat)|institut valencia|instituto valenciano|agencia valenciana"
    r"|fundacio(n)? de la (comunitat|comunidad) valencia|palau de les arts|emtre"
    r"|entidad metropolitana|^consorcio|^mancomunidad|ministerio|csic|vaersa"
    r"|valenciana d.estrategies i recursos|empresa municipal|sociedad municipal"
    r"|promociones e iniciativas municipales|uned|^ceip|^ies |^cp |^colegio publico"
    r"|circuito del motor|circuit (del motor|de la comunitat)"
    r"|ciudad de las artes|ciutat de les arts"
    r"|ferrocarrils de la generalitat|mitjans de comunicacio|entidad publica|entitat publica"
    r"|gestion integral de servicios de emergencia"
)
# Corporaciones de derecho público y similares (NIF Q que no son administración).
RE_CORPORACION = (
    r"colegio oficial|colegio de (la )?(abogac|abogad|procurad|farmac|medic|arquitect|ingenier"
    r"|economist|psicolog|enfermer|graduad|gestor|notari|veterin|odonto|fisioter|trabajo social)"
    r"|col\.? ?of\b|col.legi oficial|camara (oficial|de comercio)|cambra (oficial|de comer)"
    r"|cruz roja|creu roja|cofradia|regantes|consejo valenciano de colegios"
    r"|consell valencia de col"
)
RE_GRUPO_POLITICO = r"^grup(o)?s? (municipal|politic|polit)|grupo pol|grup pol|grupo municipal"


def _contiene(s: pd.Series, patron: str) -> pd.Series:
    """``str.contains`` sin grupos de captura (evita el aviso de pandas)."""
    return s.str.contains(re.sub(r"\((?!\?)", "(?:", patron), regex=True)


def _sin_tildes(s: pd.Series) -> pd.Series:
    return (
        s.fillna("")
        .str.normalize("NFKD")
        .str.encode("ascii", "ignore")
        .str.decode("ascii")
        .str.lower()
    )


def conectar(path: Path = DB_PATH, intentos: int = 20) -> duckdb.DuckDBPyConnection:
    """Abre el almacén solo en lectura; reintenta si otro proceso lo tiene bloqueado."""
    for i in range(intentos):
        try:
            return duckdb.connect(str(path), read_only=True)
        except duckdb.IOException:
            if i == intentos - 1:
                raise
            time.sleep(15)
    raise RuntimeError("inalcanzable")


# --------------------------------------------------------------------------- #
# Carga de alertas con sus rasgos
# --------------------------------------------------------------------------- #
_SQL = f"""
WITH s AS (
    SELECT s.*,
           count(*) OVER (PARTITION BY num_convocatoria) AS n_conv,
           count(*) OVER (PARTITION BY coalesce(nivel3, nivel2), fecha_alta) AS lote_n,
           CASE WHEN fecha_concesion >= DATE '{ESTUDIO}' THEN 'estudio' ELSE 'linea_base' END
             AS periodo
    FROM subvenciones s),
lotes AS (
    SELECT coalesce(nivel3, nivel2) AS org, fecha_alta,
           count(DISTINCT date_trunc('month', fecha_concesion)) AS lote_meses
    FROM subvenciones GROUP BY ALL),
grupos AS (  -- grupos del indicador de recurrencia (nivel3, NIF, periodo)
    SELECT nivel3, beneficiario_nif, periodo, count(*) AS grp_n,
           count(DISTINCT num_convocatoria) AS grp_nconv, sum(importe) AS grp_importe,
           count(DISTINCT fecha_concesion) AS grp_fechas,
           count(DISTINCT year(fecha_concesion)) AS grp_anios
    FROM s WHERE concesion_directa AND beneficiario_nif IS NOT NULL AND NOT persona_fisica
      AND NOT coalesce(programa_masivo, false)
    GROUP BY ALL),
grupos_anio AS (
    SELECT nivel3, beneficiario_nif, periodo, max(n) AS grp_max_anio FROM (
        SELECT nivel3, beneficiario_nif, periodo, year(fecha_concesion), count(*) AS n
        FROM s WHERE concesion_directa AND beneficiario_nif IS NOT NULL AND NOT persona_fisica
          AND NOT coalesce(programa_masivo, false)
        GROUP BY ALL)
    GROUP BY ALL),
contr AS (
    SELECT a.adjudicatario_nif AS nif, c.administracion, count(DISTINCT c.id) AS ctr_n,
           sum(c.importe_adjudicacion_sin_iva) AS ctr_importe,
           count(DISTINCT c.id) FILTER (WHERE c.feed = 'menores') AS ctr_menores,
           min(c.fecha_ref) AS ctr_primero,
           arg_max(c.organo_nombre, c.importe_adjudicacion_sin_iva) AS ctr_organo,
           arg_max(c.objeto, c.importe_adjudicacion_sin_iva) AS ctr_objeto,
           arg_max(c.link, c.importe_adjudicacion_sin_iva) AS ctr_link
    FROM adjudicaciones a JOIN contratos c ON c.id = a.contrato_id
    WHERE a.adjudicatario_nif IS NOT NULL GROUP BY ALL),
borme AS (
    SELECT DISTINCT ON (s.id) s.id, x.hoja, x.denominacion AS borme_denominacion,
           x.provincia AS borme_provincia, x.fecha_constitucion
    FROM subvenciones s JOIN claves_nombres k ON k.nombre = s.beneficiario_nombre
    JOIN cruce_empresas x ON x.clave = k.clave
    WHERE NOT s.persona_fisica AND x.fecha_constitucion IS NOT NULL
      AND s.fecha_concesion BETWEEN x.fecha_constitucion AND x.fecha_constitucion + 365
    ORDER BY s.id, x.fecha_constitucion DESC),
social AS (
    SELECT DISTINCT ON (id) * FROM (
        SELECT s.id, 'nif' AS soc_via, x.tipo AS soc_tipo, x.nombre AS soc_nombre,
               x.fecha_inscripcion AS soc_fecha
        FROM subvenciones s JOIN cruce_sociales x ON x.nif = s.beneficiario_nif
        WHERE s.fecha_concesion BETWEEN x.fecha_inscripcion AND x.fecha_inscripcion + 365
        UNION ALL
        SELECT s.id, 'nombre', x.tipo, x.nombre, x.fecha_inscripcion
        FROM subvenciones s JOIN claves_nombres k ON k.nombre = s.beneficiario_nombre
        JOIN cruce_sociales x ON x.clave = k.clave
        WHERE NOT s.persona_fisica AND s.beneficiario_nif LIKE 'G%'
          AND s.fecha_concesion BETWEEN x.fecha_inscripcion AND x.fecha_inscripcion + 365)
    ORDER BY id, soc_via),
primera AS (  -- primera aparición del NIF como beneficiario o adjudicatario
    SELECT nif, min(f) AS nif_primera FROM (
        SELECT beneficiario_nif AS nif, fecha_concesion AS f FROM subvenciones
        WHERE beneficiario_nif IS NOT NULL AND NOT persona_fisica
        UNION ALL
        SELECT a.adjudicatario_nif, c.fecha_ref FROM adjudicaciones a
        JOIN contratos c ON c.id = a.contrato_id WHERE a.adjudicatario_nif IS NOT NULL)
    GROUP BY nif)
SELECT al.indicador, al.valor, s.id, s.cod_concesion, s.fecha_concesion, s.fecha_alta,
       s.fecha_alta - s.fecha_concesion AS retraso, s.periodo, s.ambito, s.nivel2, s.nivel3,
       s.administracion, s.beneficiario_nif, s.beneficiario_nombre, s.persona_fisica,
       s.importe, s.instrumento, s.num_convocatoria, s.convocatoria, s.tipo_convocatoria,
       s.concesion_directa, s.instrumental, s.nominativa, s.programa_masivo, s.dana,
       s.n_conv, s.lote_n, l.lote_meses,
       c.descripcion AS conv_descripcion, c.bases_reguladoras, c.fecha_recepcion AS conv_alta,
       array_to_string(c.tipos_beneficiario, '; ') AS tipos_beneficiario, s.url_bases,
       g.grp_n, g.grp_nconv, g.grp_importe, g.grp_fechas, g.grp_anios, ga.grp_max_anio,
       k.ctr_n, k.ctr_importe, k.ctr_menores, k.ctr_primero, k.ctr_organo, k.ctr_objeto,
       k.ctr_link,
       b.hoja, b.borme_denominacion, b.borme_provincia, b.fecha_constitucion,
       so.soc_via, so.soc_tipo, so.soc_nombre, so.soc_fecha,
       p.nif_primera
FROM alertas_subvenciones al
JOIN s ON s.id = al.subvencion_id
LEFT JOIN lotes l ON l.org = coalesce(s.nivel3, s.nivel2) AND l.fecha_alta = s.fecha_alta
LEFT JOIN convocatorias c ON c.num_convocatoria = s.num_convocatoria
LEFT JOIN grupos g ON g.nivel3 IS NOT DISTINCT FROM s.nivel3
     AND g.beneficiario_nif = s.beneficiario_nif AND g.periodo = s.periodo
     AND al.indicador = 'beneficiario_recurrente_directa'
LEFT JOIN grupos_anio ga ON ga.nivel3 IS NOT DISTINCT FROM s.nivel3
     AND ga.beneficiario_nif = s.beneficiario_nif AND ga.periodo = s.periodo
     AND al.indicador = 'beneficiario_recurrente_directa'
LEFT JOIN contr k ON k.nif = s.beneficiario_nif AND k.administracion = s.administracion
     AND al.indicador = 'beneficiario_tambien_contratista'
LEFT JOIN borme b ON b.id = s.id AND al.indicador = 'empresa_reciente_subvencion'
LEFT JOIN social so ON so.id = s.id AND al.indicador = 'entidad_reciente_subvencion'
LEFT JOIN primera p ON p.nif = s.beneficiario_nif
     AND al.indicador IN ('empresa_reciente_subvencion', 'entidad_reciente_subvencion')
ORDER BY al.indicador, s.id
"""

# Antigüedad aproximada del NIF de personas jurídicas. Desde 2019 la AEAT asigna los NIF en
# bloques de dos dígitos (posiciones 2-3) que no dependen de la provincia; el año de un
# bloque se calibra con las sociedades cuya constitución (BORME, 2019 en adelante) se conoce.
_SQL_BLOQUES = """
WITH m AS (
    SELECT DISTINCT nif, fc FROM (
        SELECT s.beneficiario_nif AS nif, x.fecha_constitucion AS fc
        FROM subvenciones s JOIN claves_nombres k ON k.nombre = s.beneficiario_nombre
        JOIN cruce_empresas x ON x.clave = k.clave WHERE NOT s.persona_fisica
        UNION ALL
        SELECT a.adjudicatario_nif, x.fecha_constitucion
        FROM adjudicaciones a JOIN claves_nombres k ON k.nombre = a.adjudicatario_nombre
        JOIN cruce_empresas x ON x.clave = k.clave)
    WHERE regexp_matches(nif, '^[AB][0-9]{8}$') AND fc IS NOT NULL)
SELECT substr(nif, 2, 4) AS prefijo, count(*) AS n, median(year(fc)) AS anio
FROM m GROUP BY 1 HAVING count(*) >= 3
"""


def cargar(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    df = con.sql(_SQL).df()
    bloques = con.sql(_SQL_BLOQUES).df()
    return rasgos(df, bloques)


def anio_nif(nif: pd.Series, bloques: pd.DataFrame) -> pd.Series:
    """Año aproximado de asignación del NIF (personas jurídicas). NaN si el prefijo de 4
    dígitos no está calibrado; ``-1`` si el bloque de 2 dígitos no se ha usado desde 2019
    (NIF anterior a 2019)."""
    pref = dict(zip(bloques["prefijo"], bloques["anio"], strict=True))
    recientes = {p[:2] for p in pref}
    out = []
    for x in nif.fillna(""):
        if not re.fullmatch(r"[A-W][0-9]{7}[0-9A-J]", x):
            out.append(np.nan)
        elif x[1:5] in pref:
            out.append(float(pref[x[1:5]]))
        elif x[1:3] not in recientes:
            out.append(-1.0)
        else:
            out.append(np.nan)
    return pd.Series(out, index=nif.index, dtype=float)


def rasgos(df: pd.DataFrame, bloques: pd.DataFrame | None = None) -> pd.DataFrame:
    """Columnas booleanas que usan la clasificación y las reglas."""
    df = df.copy()
    texto = _sin_tildes(
        df["tipo_convocatoria"].fillna("")
        + " | "
        + df["convocatoria"].fillna("")
        + " | "
        + df["conv_descripcion"].fillna("")
        + " | "
        + df["bases_reguladoras"].fillna("")
    )
    nombre = _sin_tildes(df["beneficiario_nombre"])
    nif = df["beneficiario_nif"].fillna("")
    letra = nif.str[:1]
    df["nif_letra"] = np.where(df["persona_fisica"], "PF", letra.where(letra != "", "?"))
    df["t_nominativa"] = _contiene(texto, RE_NOMINATIVA)
    df["t_presupuesto"] = _contiene(
        _sin_tildes(df["bases_reguladoras"]), RE_PRESUPUESTO
    ) | texto.str.contains(r"ley\s*\d+/\d{4}.{0,80}presupuest", regex=True)
    df["t_ley"] = (
        _contiene(texto, RE_LEY)
        | _contiene(nombre, RE_GRUPO_POLITICO)
        | _contiene(nombre, RE_JUSTICIA_GRATUITA)
    )
    df["t_contrato"] = _contiene(
        _sin_tildes(df["convocatoria"].fillna("") + " | " + df["conv_descripcion"].fillna("")),
        RE_CONTRATO,
    )
    df["t_excepcional"] = _contiene(texto, RE_EXCEPCIONAL)
    df["t_convenio"] = _contiene(texto, r"convenio|conveni\b")
    df["t_emprende"] = _contiene(texto, RE_EMPRENDE)
    df["t_social"] = _contiene(texto, RE_EMERGENCIA_SOCIAL)
    corporacion = _contiene(nombre, RE_CORPORACION)
    df["b_corporacion"] = ~df["persona_fisica"] & corporacion
    df["b_publica"] = ~df["persona_fisica"] & (
        letra.isin(["P", "S"])
        | ((letra == "Q") & ~corporacion)
        | _contiene(nombre, RE_PUBLICA_NOMBRE)
    )
    df["b_empresa"] = letra.isin(["A", "B"]) & ~df["b_publica"]
    df["financiero"] = df["instrumento"].fillna("").str.contains("PRÉSTAMO|GARANTÍA")
    df["concurrencia"] = ~df["concesion_directa"].fillna(False)
    if bloques is not None:
        df["nif_anio"] = anio_nif(nif.where(~df["persona_fisica"], ""), bloques)
    return df


# --------------------------------------------------------------------------- #
# Muestreo
# --------------------------------------------------------------------------- #
def _anio(f: pd.Series) -> np.ndarray:
    y = pd.to_datetime(f).dt.year
    # Mantener los estratos de la muestra original y abrir un bienio nuevo cada dos años.
    inicio = (y - (y - 2025) % 2).astype("Int64")
    bienio = inicio.astype(str) + "-" + (inicio + 1).astype(str).str[-2:]
    return np.select(
        [y.isna(), y <= 2023, y == 2024], ["sin fecha", "2022-23", "2024"], default=bienio
    )


def estratos(al: pd.DataFrame) -> pd.DataFrame:
    al = al.copy()
    med = al.groupby("indicador")["importe"].transform("median")
    al["e_importe"] = np.where(al["importe"].fillna(0) > med, "alto", "bajo")
    al["e_anio"] = _anio(al["fecha_concesion"])
    al["estrato"] = al["ambito"].fillna("otros") + "|" + al["e_importe"] + "|" + al["e_anio"]
    return al


def muestra(al: pd.DataFrame, n: int = N_MUESTRA, semilla: int = SEMILLA) -> pd.DataFrame:
    """Por indicador: las ``N_MAYORES`` de mayor importe con certeza (peso 1) y el resto
    repartido proporcionalmente entre estratos (mínimo 1 por estrato no vacío)."""
    rng = np.random.default_rng(semilla)
    al = estratos(al)
    partes = []
    for ind in INDICADORES:
        a = al[al["indicador"] == ind]
        if a.empty:
            continue
        top = a.nlargest(N_MAYORES, "importe")
        resto = a.drop(top.index)
        partes.append(top.assign(peso=1.0, certeza=True))
        k_total = n - len(top)
        tam = resto.groupby("estrato").size()
        cuota = np.maximum(1, np.floor(tam / tam.sum() * k_total)).astype(int)
        while cuota.sum() < k_total:
            frac = tam / tam.sum() * k_total - cuota
            cuota[frac.idxmax()] += 1
        while cuota.sum() > k_total:
            cuota[cuota.idxmax()] -= 1
        for est, g in resto.groupby("estrato"):
            k = int(min(cuota[est], len(g)))
            if k <= 0:
                continue
            idx = rng.choice(len(g), size=k, replace=False)
            partes.append(g.iloc[np.sort(idx)].assign(peso=len(g) / k, certeza=False))
    return pd.concat(partes, ignore_index=True)


# --------------------------------------------------------------------------- #
# Clasificación
# --------------------------------------------------------------------------- #
UMBRAL_SINGULAR = 15_000  # € a partir del cual una directa singular merece revisión
UMBRAL_LINEA = 20  # concesiones en la convocatoria: línea reglada, no concesión singular
UMBRAL_CONTRATOS = 5_000  # € de contratos por debajo de los cuales la relación es anecdótica
# Una concesión o contrato al mismo NIF más de 180 días antes de la constitución o inscripción
# indica que la entidad ya existía (hay meses de desfase normal entre NIF e inscripción).
DIAS_PREVIOS = 180


def _f(x) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v


def cruce_incoherente(r: dict, fecha_col: str) -> bool:
    """El NIF es anterior a la fecha de constitución o inscripción que da el cruce: la
    entidad ya existía (homónimo, delegación de una entidad de fuera, readaptación de
    estatutos o refundación con el mismo NIF)."""
    f = r.get(fecha_col)
    if f is None or pd.isna(f):
        return False
    f = pd.Timestamp(f)
    anio = _f(r.get("nif_anio"))
    if anio == -1 or (not math.isnan(anio) and anio < f.year - 1):
        return True
    primera = r.get("nif_primera")
    return (
        primera is not None
        and not pd.isna(primera)
        and pd.Timestamp(primera) < f - (pd.Timedelta(days=DIAS_PREVIOS))
    )


def _linea(r: dict) -> bool:
    return bool(r.get("financiero")) or _f(r.get("n_conv")) >= UMBRAL_LINEA


def clasificar(r: dict) -> tuple[str, str]:
    """(clase, causa) sugeridas por los rasgos. La revisión manual (``MANUAL``) las
    corrige caso a caso."""
    ind = r["indicador"]
    imp = _f(r.get("importe"))
    pf, pub = bool(r.get("persona_fisica")), bool(r.get("b_publica"))
    nomin = bool(r.get("t_nominativa")) or bool(r.get("t_presupuesto"))
    directa = bool(r.get("concesion_directa"))
    if r.get("t_contrato") and not pub and ind != "empresa_reciente_subvencion":
        return "artefacto_datos", "pago_de_contrato"
    if ind == "directa_no_nominativa":
        if pf:
            return "legitimo_explicable", "persona_fisica"
        if pub:
            return "legitimo_explicable", "entidad_publica"
        if nomin:
            return "artefacto_datos", "nominativa_no_detectada"
        if r.get("t_ley"):
            return "legitimo_explicable", "prevista_en_ley"
        if r.get("financiero"):
            return "legitimo_explicable", "instrumento_financiero"
        if _linea(r):
            return "legitimo_explicable", "linea_reglada"
        if imp >= UMBRAL_SINGULAR:
            return "señal_plausible", "directa_singular"
        return "indeterminado", "directa_singular_menor"
    if ind == "beneficiario_recurrente_directa":
        if pub:
            return "legitimo_explicable", "entidad_publica"
        if r.get("t_ley"):
            return "legitimo_explicable", "prevista_en_ley"
        if _linea(r):
            return "legitimo_explicable", "linea_reglada"
        if _f(r.get("grp_max_anio")) < 3:
            return "legitimo_explicable", "concesion_anual"
        return "señal_plausible", "varias_en_el_anio"
    if ind == "publicacion_tardia":
        alta = r.get("conv_alta")
        if (
            not directa
            and alta is not None
            and not pd.isna(alta)
            and pd.Timestamp(r["fecha_concesion"]) < pd.Timestamp(alta)
        ):
            return "artefacto_datos", "fecha_concesion_incoherente"
        if pf:
            return "legitimo_explicable", "persona_fisica"
        if pub:
            return "legitimo_explicable", "entidad_publica"
        if r.get("financiero"):
            return "legitimo_explicable", "instrumento_financiero"
        if not directa:
            return "legitimo_explicable", "concurrencia_publicada"
        if _f(r.get("lote_n")) >= 50 and _f(r.get("lote_meses")) >= 2:
            return "legitimo_explicable", "carga_en_bloque"
        if _linea(r):
            return "legitimo_explicable", "linea_reglada"
        if nomin or r.get("t_ley"):
            return "legitimo_explicable", "nominativa_tardia"
        if imp >= UMBRAL_SINGULAR:
            return "señal_plausible", "directa_tardia"
        return "indeterminado", "directa_tardia_menor"
    if ind == "beneficiario_tambien_contratista":
        if pub:
            return "legitimo_explicable", "entidad_publica"
        if _linea(r):
            return "legitimo_explicable", "linea_reglada"
        if _f(r.get("ctr_importe")) < UMBRAL_CONTRATOS:
            return "legitimo_explicable", "contratos_anecdoticos"
        if _f(r.get("ctr_importe")) >= UMBRAL_SINGULAR:
            return "señal_plausible", "subvencion_y_contratos"
        return "indeterminado", "subvencion_y_contratos_menores"
    if ind == "empresa_reciente_subvencion":
        if cruce_incoherente(r, "fecha_constitucion"):
            return "artefacto_datos", "cruce_incoherente"
        if r.get("financiero"):
            return "legitimo_explicable", "instrumento_financiero"
        if r.get("programa_masivo") or _f(r.get("n_conv")) >= 100:
            return "legitimo_explicable", "linea_reglada"
        if r.get("t_emprende"):
            return "legitimo_explicable", "ayuda_a_empresa_nueva"
        if re.search(r"\bAIE\b|INTERES ECONOMICO", str(r.get("beneficiario_nombre")).upper()):
            return "legitimo_explicable", "vehiculo_de_proyecto"
        if (directa and imp >= UMBRAL_SINGULAR) or imp >= 500_000:
            return "señal_plausible", "empresa_nueva_importe"
        return "legitimo_explicable", "concurrencia"
    if ind == "entidad_reciente_subvencion":
        if cruce_incoherente(r, "soc_fecha"):
            return "artefacto_datos", "registro_no_es_constitucion"
        if directa and imp >= UMBRAL_SINGULAR:
            return "señal_plausible", "entidad_nueva_directa"
        if not directa and imp < 50_000:
            return "legitimo_explicable", "asociacion_nueva_concurrencia"
        if directa:
            return "legitimo_explicable", "nominativa_menor"
        return "indeterminado", "entidad_nueva_concurrencia"
    raise ValueError(ind)


# Revisión manual: correcciones a ``clasificar`` tras leer cada caso (id -> clase, causa,
# nota). Los casos no listados conservan la clase sugerida.
_L, _S, _A, _I = "legitimo_explicable", "señal_plausible", "artefacto_datos", "indeterminado"
MANUAL: dict[int, tuple[str, str, str]] = {
    # --- directa_no_nominativa ---
    125787195: (
        _L,
        "linea_reglada",
        "Decreto 33/2025 de bases de concesión directa de ayudas urgentes (320 concesiones); "
        "las bases citan la ley de presupuestos, pero no es una nominativa.",
    ),
    92082678: (
        _I,
        "directa_singular",
        "Tres AMPA de centros municipales con la misma línea anual; bases = ordenanza "
        "general. Probable nominativa del presupuesto municipal, no verificable.",
    ),
    110191150: (
        _S,
        "directa_singular",
        "206.000 € a una AMPA por convenio para gastos corrientes, transporte escolar y "
        "libros: importe muy alto para una AMPA y objeto propio de contrato o convocatoria.",
    ),
    140811945: (
        _S,
        "directa_singular",
        "38.000 € a una fundación ambiental; bases = ordenanza general, sin mención de "
        "nominativa ni de interés público excepcional.",
    ),
    157606995: (
        _A,
        "nominativa_no_detectada",
        "Las bases dicen «subvención directa nominativa por convenio»: la marca solo mira "
        "tipo y descripción.",
    ),
    134129829: (
        _A,
        "nominativa_no_detectada",
        "Título con errata «NOMINAIVA»; bases = presupuesto general 2025.",
    ),
    107295353: (
        _L,
        "linea_reglada",
        "Reparto entre asociaciones de estudiantes con representación en el Claustro de la "
        "UV, por resolución pública.",
    ),
    129939351: (
        _L,
        "linea_reglada",
        "Reparto entre asociaciones de estudiantes con representación en el Claustro de la "
        "UV, por resolución pública.",
    ),
    # --- beneficiario_recurrente_directa ---
    138868244: (
        _A,
        "tipo_convocatoria_erroneo",
        "La convocatoria dice «concurrencia competitiva» pero la BDNS la tipifica como "
        "concesión directa canónica.",
    ),
    98006428: (
        _L,
        "nominativas_varias",
        "Varias nominativas del presupuesto provincial a la misma patronal, por objetos "
        "distintos (foros, actividades); aprobadas por el Pleno.",
    ),
    133410540: (
        _L,
        "pagos_fraccionados",
        "Campaña de bonos de consumo canalizada por la asociación de comercio: la misma "
        "nominativa se registra en varios pagos.",
    ),
    # --- publicacion_tardia ---
    158778814: (
        _L,
        "directa_por_decreto",
        "Subvención a Cruz Roja aprobada por decreto del Consell, publicado en el DOGV; el "
        "retraso (451 días) es del registro en la BDNS.",
    ),
    # --- beneficiario_tambien_contratista ---
    112060577: (
        _L,
        "organos_distintos",
        "Nominativa de la ley de presupuestos (IVACE) a un centro tecnológico; los "
        "contratos son con la Fundación UJI-Empresa, otro ente de la «GVA».",
    ),
    147892612: (
        _I,
        "organos_distintos",
        "Convenio de 7.245 € con el colegio profesional; contratos de formación con LABORA "
        "(15.520 €): relación débil.",
    ),
    68262961: (
        _S,
        "subvencion_y_contratos",
        "Convenio de 295.100 € para transporte y comedor de un CEE (objeto propio de "
        "contrato); Cruz Roja es además adjudicataria de 16 M€ de la Generalitat.",
    ),
    # --- empresa_reciente_subvencion ---
    157820358: (
        _L,
        "vehiculo_de_proyecto",
        "Productora creada para un rodaje (antes «Good Film Collective II SL»); "
        "convocatoria competitiva de producción audiovisual.",
    ),
    157820352: (
        _L,
        "vehiculo_de_proyecto",
        "Productora creada para un rodaje; convocatoria competitiva de producción audiovisual.",
    ),
    143274078: (
        _S,
        "empresa_nueva_importe",
        "11 M€ por decreto de concesión directa a una sociedad constituida 5 meses antes "
        "(vehículo de un grupo cárnico conocido): verificar el decreto y el proyecto.",
    ),
    # --- entidad_reciente_subvencion ---
    96433622: (
        _L,
        "entidad_creada_para_programa",
        "Comunidad energética: el programa del IVACE exige crear la entidad.",
    ),
    105686674: (
        _L,
        "entidad_creada_para_programa",
        "Comunidad energética: el programa del IVACE exige crear la entidad.",
    ),
}


# --------------------------------------------------------------------------- #
# Reglas de depuración (vectorizadas: devuelven True si la regla quita la alerta)
# --------------------------------------------------------------------------- #
def _anio_fecha(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s).dt.year


def _incoherente(df: pd.DataFrame, col: str) -> pd.Series:
    f = pd.to_datetime(df[col])
    anio = df["nif_anio"]
    prim = pd.to_datetime(df["nif_primera"])
    return f.notna() & (
        (anio == -1)
        | (anio.notna() & (anio < f.dt.year - 1))
        | (prim.notna() & (prim < f - pd.Timedelta(days=DIAS_PREVIOS)))
    )


Regla = tuple[str, str, str, Callable[[pd.DataFrame], pd.Series]]
REGLAS: list[Regla] = [
    # (código, indicador, descripción, función)
    ("D1", "directa_no_nominativa", "persona física", lambda d: d["persona_fisica"]),
    ("D2", "directa_no_nominativa", "beneficiario público", lambda d: d["b_publica"]),
    (
        "D3",
        "directa_no_nominativa",
        "nominativa o prevista en el presupuesto según el texto",
        lambda d: d["t_nominativa"] | d["t_presupuesto"],
    ),
    ("D4", "directa_no_nominativa", "prevista en ley", lambda d: d["t_ley"]),
    ("D5", "directa_no_nominativa", "préstamo o garantía", lambda d: d["financiero"]),
    (
        "D6",
        "directa_no_nominativa",
        f"línea reglada (≥ {UMBRAL_LINEA} concesiones en la convocatoria)",
        lambda d: d["n_conv"] >= UMBRAL_LINEA,
    ),
    (
        "D7",
        "directa_no_nominativa",
        "pago de un contrato registrado como subvención",
        lambda d: d["t_contrato"],
    ),
    ("R1", "beneficiario_recurrente_directa", "beneficiario público", lambda d: d["b_publica"]),
    ("R2", "beneficiario_recurrente_directa", "prevista en ley", lambda d: d["t_ley"]),
    (
        "R3",
        "beneficiario_recurrente_directa",
        "línea reglada o préstamo/garantía",
        lambda d: (d["n_conv"] >= UMBRAL_LINEA) | d["financiero"],
    ),
    (
        "R4",
        "beneficiario_recurrente_directa",
        "menos de 3 en el mismo año natural",
        lambda d: d["grp_max_anio"] < 3,
    ),
    (
        "R5",
        "beneficiario_recurrente_directa",
        "pago de un contrato registrado como subvención",
        lambda d: d["t_contrato"],
    ),
    (
        "T1",
        "publicacion_tardia",
        "fecha de concesión anterior al alta de la convocatoria (concurrencia)",
        lambda d: (
            ~d["concesion_directa"].fillna(False)
            & (pd.to_datetime(d["fecha_concesion"]) < pd.to_datetime(d["conv_alta"]))
        ),
    ),
    ("T2", "publicacion_tardia", "persona física", lambda d: d["persona_fisica"]),
    ("T3", "publicacion_tardia", "beneficiario público", lambda d: d["b_publica"]),
    ("T4", "publicacion_tardia", "préstamo o garantía", lambda d: d["financiero"]),
    (
        "T5",
        "publicacion_tardia",
        "concurrencia competitiva (resolución publicada en diario oficial)",
        lambda d: ~d["concesion_directa"].fillna(False),
    ),
    (
        "T6",
        "publicacion_tardia",
        "carga en bloque (≥ 50 altas el mismo día de concesiones de ≥ 2 meses)",
        lambda d: (d["lote_n"] >= 50) & (d["lote_meses"] >= 2),
    ),
    (
        "T7",
        "publicacion_tardia",
        "directa nominativa o prevista en el presupuesto o en ley",
        lambda d: (
            d["concesion_directa"].fillna(False)
            & (d["t_nominativa"] | d["t_presupuesto"] | d["t_ley"])
        ),
    ),
    (
        "T8",
        "publicacion_tardia",
        f"línea reglada (≥ {UMBRAL_LINEA} concesiones) o pago de un contrato",
        lambda d: (d["n_conv"] >= UMBRAL_LINEA) | d["t_contrato"],
    ),
    ("C1", "beneficiario_tambien_contratista", "beneficiario público", lambda d: d["b_publica"]),
    (
        "C2",
        "beneficiario_tambien_contratista",
        "línea reglada o préstamo/garantía",
        lambda d: (d["n_conv"] >= UMBRAL_LINEA) | d["financiero"],
    ),
    (
        "C3",
        "beneficiario_tambien_contratista",
        f"contratos por menos de {UMBRAL_CONTRATOS} €",
        lambda d: d["ctr_importe"].fillna(0) < UMBRAL_CONTRATOS,
    ),
    (
        "C4",
        "beneficiario_tambien_contratista",
        "pago de un contrato registrado como subvención",
        lambda d: d["t_contrato"],
    ),
    (
        "E1",
        "empresa_reciente_subvencion",
        "NIF anterior a la constitución (cruce incoherente)",
        lambda d: _incoherente(d, "fecha_constitucion"),
    ),
    (
        "E2",
        "empresa_reciente_subvencion",
        "programa masivo, línea reglada o préstamo/garantía",
        lambda d: d["programa_masivo"].fillna(False) | (d["n_conv"] >= 100) | d["financiero"],
    ),
    (
        "E3",
        "empresa_reciente_subvencion",
        "ayuda a la creación de empresas o al empleo",
        lambda d: d["t_emprende"],
    ),
    (
        "E4",
        "empresa_reciente_subvencion",
        "concurrencia competitiva por menos de 500.000 €",
        lambda d: ~d["concesion_directa"].fillna(False) & (d["importe"] < 500_000),
    ),
    (
        "S1",
        "entidad_reciente_subvencion",
        "NIF anterior a la inscripción (delegación, readaptación o refundación)",
        lambda d: _incoherente(d, "soc_fecha"),
    ),
    (
        "S2",
        "entidad_reciente_subvencion",
        "concurrencia competitiva por menos de 50.000 €",
        lambda d: ~d["concesion_directa"].fillna(False) & (d["importe"] < 50_000),
    ),
    (
        "S3",
        "entidad_reciente_subvencion",
        f"directa por menos de {UMBRAL_SINGULAR} €",
        lambda d: d["concesion_directa"].fillna(False) & (d["importe"] < UMBRAL_SINGULAR),
    ),
]


def aplicar_reglas(df: pd.DataFrame) -> pd.DataFrame:
    """Añade una columna booleana ``r_<código>`` por regla (False fuera de su indicador) y
    ``reglas`` con la lista de las que quitan la alerta."""
    df = df.copy()
    cols = []
    for cod, ind, _, fn in REGLAS:
        sel = df["indicador"] == ind
        col = f"r_{cod}"
        df[col] = False
        if sel.any():
            df.loc[sel, col] = fn(df.loc[sel]).fillna(False).astype(bool).to_numpy()
        cols.append(col)
    df["reglas"] = df[cols].apply(lambda f: [c[2:] for c in cols if f[c]], axis=1)
    return df


# --------------------------------------------------------------------------- #
# Estimación
# --------------------------------------------------------------------------- #
def wilson(p: float, n: float, z: float = 1.96) -> tuple[float, float]:
    """Intervalo de Wilson para una proporción con tamaño (efectivo) ``n``."""
    if n <= 0:
        return (0.0, 1.0)
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def proporciones(m: pd.DataFrame, totales: pd.Series, col: str = "clase") -> pd.DataFrame:
    """Proporción ponderada de cada valor de ``col`` por indicador, con IC de Wilson sobre
    el tamaño efectivo de Kish, y su extrapolación al total de alertas del indicador."""
    filas = []
    for ind, g in m.groupby("indicador", sort=False):
        w = g["peso"]
        n_eff = w.sum() ** 2 / (w**2).sum()
        total = int(totales[ind])
        for valor in sorted(g[col].unique()):
            sel = g[col] == valor
            p = float(w[sel].sum() / w.sum())
            lo, hi = wilson(p, n_eff)
            filas.append(
                {
                    "indicador": ind,
                    col: valor,
                    "n_muestra": int(sel.sum()),
                    "pct": p,
                    "ic_bajo": lo,
                    "ic_alto": hi,
                    "estimado": p * total,
                    "estimado_bajo": lo * total,
                    "estimado_alto": hi * total,
                    "n_eff": n_eff,
                }
            )
    return pd.DataFrame(filas)


def efecto_reglas(m: pd.DataFrame, todos: pd.DataFrame) -> pd.DataFrame:
    """Por regla: alertas que quita en la muestra (y cuántas señales plausibles pierde) y en
    el total; y, aplicadas en orden, las que quedan."""
    filas = []
    for ind in INDICADORES:
        mi, ti = m[m["indicador"] == ind], todos[todos["indicador"] == ind]
        quita_m = pd.Series(False, index=mi.index)
        quita_t = pd.Series(False, index=ti.index)
        for cod, i2, desc, _ in REGLAS:
            if i2 != ind:
                continue
            em, et = mi[f"r_{cod}"], ti[f"r_{cod}"]
            quita_m |= em
            quita_t |= et
            filas.append(
                {
                    "indicador": ind,
                    "regla": cod,
                    "descripcion": desc,
                    "muestra_quita": int(em.sum()),
                    "muestra_señal_perdida": int((em & (mi["clase"] == "señal_plausible")).sum()),
                    "total_quita": int(et.sum()),
                    "total_quedan_acum": int((~quita_t).sum()),
                    "importe_quedan_acum_meur": float(ti.loc[~quita_t, "importe"].sum() / 1e6),
                    "muestra_quedan_acum": int((~quita_m).sum()),
                }
            )
    return pd.DataFrame(filas)


# --------------------------------------------------------------------------- #
# Salida
# --------------------------------------------------------------------------- #
COLUMNAS_CSV = (
    "indicador",
    "id",
    "cod_concesion",
    "estrato",
    "certeza",
    "peso",
    "clase",
    "causa",
    "clase_sugerida",
    "causa_sugerida",
    "nota",
    "reglas",
    "valor",
    "fecha_concesion",
    "fecha_alta",
    "retraso",
    "ambito",
    "nivel2",
    "nivel3",
    "administracion",
    "nif_letra",
    "beneficiario_nif",
    "beneficiario_nombre",
    "importe",
    "instrumento",
    "num_convocatoria",
    "convocatoria",
    "tipo_convocatoria",
    "n_conv",
    "bases_reguladoras",
    "t_nominativa",
    "t_presupuesto",
    "t_ley",
    "t_contrato",
    "b_publica",
    "b_corporacion",
    "financiero",
    "lote_n",
    "lote_meses",
    "conv_alta",
    "grp_n",
    "grp_nconv",
    "grp_anios",
    "grp_max_anio",
    "ctr_n",
    "ctr_menores",
    "ctr_importe",
    "ctr_organo",
    "ctr_objeto",
    "ctr_link",
    "borme_denominacion",
    "borme_provincia",
    "fecha_constitucion",
    "soc_via",
    "soc_tipo",
    "soc_nombre",
    "soc_fecha",
    "nif_anio",
    "nif_primera",
)


def anonimizar(df: pd.DataFrame) -> pd.DataFrame:
    """Nunca se identifica a personas físicas: nombre y NIF en blanco."""
    df = df.copy()
    pf = df["persona_fisica"].fillna(False).astype(bool)
    df.loc[pf, ["beneficiario_nif", "beneficiario_nombre"]] = None
    return df


def clasificar_muestra(m: pd.DataFrame) -> pd.DataFrame:
    m = m.copy()
    sug = [clasificar(r) for r in m.to_dict("records")]
    m["clase_sugerida"] = [s[0] for s in sug]
    m["causa_sugerida"] = [s[1] for s in sug]
    man = m["id"].map(MANUAL)
    m["clase"] = [
        x[0] if isinstance(x, tuple) else c for x, c in zip(man, m["clase_sugerida"], strict=True)
    ]
    m["causa"] = [
        x[1] if isinstance(x, tuple) else c for x, c in zip(man, m["causa_sugerida"], strict=True)
    ]
    m["nota"] = [x[2] if isinstance(x, tuple) else "" for x in man]
    return m


def preparar(con: duckdb.DuckDBPyConnection | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    con = con or conectar()
    todos = aplicar_reglas(cargar(con))
    m = clasificar_muestra(muestra(todos))
    return m, todos


def _pct(x: float) -> str:
    return f"{100 * x:.1f}".replace(".", ",") + " %"


def main() -> None:
    m, todos = preparar()
    totales = todos.groupby("indicador").size()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out = anonimizar(m)
    out["reglas"] = out["reglas"].map(lambda x: ",".join(x))
    out[[c for c in COLUMNAS_CSV if c in out.columns]].to_csv(SALIDA, index=False)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    pd.set_option("display.max_rows", 500)
    print(f"Muestra: {len(m)} concesiones -> {SALIDA.relative_to(ROOT)}\n")
    prop = proporciones(m, totales)
    print("== Clases ==")
    print(
        prop.assign(
            pct=prop["pct"].map(_pct),
            ic=prop.apply(lambda r: f"{_pct(r.ic_bajo)}–{_pct(r.ic_alto)}", axis=1),
            estimado=prop.apply(
                lambda r: f"{r.estimado:,.0f} ({r.estimado_bajo:,.0f}–{r.estimado_alto:,.0f})",
                axis=1,
            ),
        )[["indicador", "clase", "n_muestra", "pct", "ic", "estimado", "n_eff"]].to_string()
    )
    print("\n== Causas ==")
    pc = proporciones(m, totales, "causa")
    print(pc.assign(pct=pc["pct"].map(_pct))[["indicador", "causa", "n_muestra", "pct"]])
    print("\n== Reglas ==")
    print(efecto_reglas(m, todos).to_string())
    acuerdo = (m["clase"] == m["clase_sugerida"]).mean()
    print(f"\nAcuerdo clase sugerida / revisada: {_pct(acuerdo)}")


if __name__ == "__main__":
    main()
