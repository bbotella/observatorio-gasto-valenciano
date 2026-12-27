"""Re-evaluación de la precisión de los indicadores de subvenciones tras la depuración.

La revisión original (``analysis/revision_subvenciones.py``, ``docs/analisis/
revision_subvenciones.md``) clasificó a mano 45 alertas por indicador **antes** de depurar.
Tras integrar sus reglas en ``analysis/indicadores/subvenciones.py`` y ``empresas.py``, este
módulo mide la precisión de las alertas **actuales** con el mismo criterio:

1. Carga las alertas actuales de ``alertas_subvenciones`` con los rasgos de la revisión
   original (``revision_subvenciones.cargar``) y, para los dos indicadores de contratista,
   los contratos del beneficiario con el mismo organismo y con otros organismos (con las
   mismas CTE que el indicador).
2. Extrae por indicador una muestra estratificada reproducible de 30 alertas (semilla
   20261212): las 5 de mayor importe con certeza y el resto repartido entre los estratos
   ámbito × importe (sobre o bajo la mediana) × periodo (antes o después del 1-7-2023).
   Los indicadores con menos de 30 alertas se revisan enteros.
3. Clasifica con ``clasificar`` de la revisión original (mismas clases, causas y umbrales),
   adaptado a la definición actual del contratista (contratos del mismo organismo), y
   corrige caso a caso tras leerlo (``MANUAL``).
4. Estima la precisión (proporción ponderada de ``señal_plausible``) con IC de Wilson sobre
   el tamaño efectivo de Kish, la compara con la de la revisión original y propone pesos.
5. Coteja las incidencias de subvenciones de los informes de la Sindicatura disponibles
   localmente (``SINDICATURA``) con las concesiones de la BDNS y sus alertas.

Escribe ``data/raw/revisiones/reevaluacion_subvenciones.csv``. Las personas físicas no se
identifican en ninguna salida. Resultados en ``docs/analisis/reevaluacion_subvenciones.md``.

Uso:  uv run python -m analysis.reevaluacion_subvenciones
"""

from __future__ import annotations

import math
from collections.abc import Callable

import duckdb
import numpy as np
import pandas as pd

from analysis import reparto
from analysis import revision_subvenciones as rev
from analysis.indicadores.subvenciones import _CONTRATISTAS, _REGCON

ROOT = rev.ROOT
SALIDA = ROOT / "data" / "raw" / "revisiones" / "reevaluacion_subvenciones.csv"

SEMILLA = 20261212
N_MUESTRA = 30
N_MAYORES = 5
ESTUDIO = "2023-07-01"

INDICADORES = (
    "directa_no_nominativa",
    "beneficiario_recurrente_directa",
    "publicacion_tardia",
    "beneficiario_tambien_contratista",
    "beneficiario_contratista_otro_organismo",
    "empresa_reciente_subvencion",
    "entidad_reciente_subvencion",
)

# Precisión de la revisión original (antes de depurar): proporción ponderada de señal
# plausible e IC 95 % (docs/analisis/revision_subvenciones.md, tabla «Señales plausibles»).
# ``beneficiario_contratista_otro_organismo`` es posterior a la revisión.
PRECISION_ANTES: dict[str, tuple[float, float, float] | None] = {
    "directa_no_nominativa": (0.060, 0.016, 0.201),
    "beneficiario_recurrente_directa": (0.0, 0.0, 0.11),
    "publicacion_tardia": (0.0, 0.0, 0.11),
    "beneficiario_tambien_contratista": (0.238, 0.129, 0.396),
    "beneficiario_contratista_otro_organismo": None,
    "empresa_reciente_subvencion": (0.001, 0.0, 0.114),
    "entidad_reciente_subvencion": (0.082, 0.028, 0.216),
}
ALERTAS_ANTES = {
    "directa_no_nominativa": 67_191,
    "beneficiario_recurrente_directa": 26_552,
    "publicacion_tardia": 43_898,
    "beneficiario_tambien_contratista": 6_651,
    "beneficiario_contratista_otro_organismo": None,
    "empresa_reciente_subvencion": 2_710,
    "entidad_reciente_subvencion": 329,
}

_L, _S, _A, _I = "legitimo_explicable", "señal_plausible", "artefacto_datos", "indeterminado"


# --------------------------------------------------------------------------- #
# Patrones de las reglas adicionales (sobre texto sin tildes, en minúsculas)
# --------------------------------------------------------------------------- #
# Abreviaturas y erratas de «nominativa» que ``RE_NOMINATIVA`` no recoge («SUB. NOM.»,
# «subv. nomin.», «conces. subv. nomina.», «nomiativa»).
RE_NOMINATIVA_ABREV = r"\bnom\.|\bnomin\.|\bnomina\.|nomiativ|subv?\.? ?nom\b"
# Pagos a la concesionaria del transporte o de otro servicio que ``RE_CONTRATO`` no recoge.
RE_CONTRATO_EXT = (
    r"deficit (del|de la|de) (transporte|servicio)|compensacion (de la )?tarifa"
    r"|tarifa del servicio de transporte"
)
# La entidad es intermediaria de una ayuda individual (copago farmacéutico de colectivos
# vulnerables, becas de comedor pagadas al proveedor, ayudas de emergencia social).
RE_INTERMEDIARIO = (
    r"colectivos de personas|becas? de comedor|emergencia social|necesidades basicas"
    r"|ayudas? de urgencia"
)
# Contratos genéricos de otro organismo: basados en un acuerdo marco, concesiones (el
# contratista paga canon) o suministros de vehículos de serie.
_SQL_GENERICO = (
    "regexp_matches(coalesce(o.objeto, ''), '(?i)acuerdo marco|concesi[oó]n|veh[ií]culos?')"
)


# --------------------------------------------------------------------------- #
# Carga
# --------------------------------------------------------------------------- #
_SQL_CONTRATOS = f"""
WITH {_CONTRATISTAS.format(regcon=_REGCON)},
al AS (
    SELECT DISTINCT subvencion_id AS id FROM alertas_subvenciones
    WHERE indicador IN ('beneficiario_tambien_contratista',
                        'beneficiario_contratista_otro_organismo')),
claves_conc AS (SELECT id, list(clave) AS claves FROM concedentes WHERE id IN (SELECT id FROM al)
                GROUP BY id),
ctr AS (
    SELECT s.id, k.fuente, k.contrato_id, k.importe, k.organo_nombre,
           list_has_any(list(k.clave), any_value(g.claves)) AS mismo
    FROM subvenciones s JOIN al USING (id) JOIN claves_conc g ON g.id = s.id
    JOIN contratos_clave k ON k.nif = s.beneficiario_nif AND k.administracion = s.administracion
    GROUP BY s.id, k.fuente, k.contrato_id, k.importe, k.organo_nombre),
obj AS (
    SELECT 'placsp' AS fuente, id AS contrato_id, objeto, feed, link FROM contratos
    UNION ALL
    SELECT 'regcon', id, objeto, NULL, NULL FROM contratos_regcon)
SELECT c.id,
       greatest(coalesce(sum(c.importe) FILTER (WHERE c.mismo AND c.fuente = 'placsp'), 0),
                coalesce(sum(c.importe) FILTER (WHERE c.mismo AND c.fuente = 'regcon'), 0))
         AS org_importe,
       count(*) FILTER (WHERE c.mismo) AS org_n,
       count(*) FILTER (WHERE c.mismo AND o.feed = 'menores') AS org_menores,
       arg_max(c.organo_nombre, c.importe) FILTER (WHERE c.mismo) AS org_organo,
       arg_max(o.objeto, c.importe) FILTER (WHERE c.mismo) AS org_objeto,
       arg_max(o.link, c.importe) FILTER (WHERE c.mismo) AS org_link,
       greatest(coalesce(sum(c.importe) FILTER (WHERE NOT c.mismo AND c.fuente = 'placsp'), 0),
                coalesce(sum(c.importe) FILTER (WHERE NOT c.mismo AND c.fuente = 'regcon'), 0))
         AS otro_importe,
       arg_max(c.organo_nombre, c.importe) FILTER (WHERE NOT c.mismo) AS otro_organo,
       arg_max(o.objeto, c.importe) FILTER (WHERE NOT c.mismo) AS otro_objeto,
       -- Sin contratos genéricos (acuerdos marco, concesiones, vehículos)
       greatest(coalesce(sum(c.importe) FILTER (WHERE NOT c.mismo AND c.fuente = 'placsp'
                                                 AND NOT {_SQL_GENERICO}), 0),
                coalesce(sum(c.importe) FILTER (WHERE NOT c.mismo AND c.fuente = 'regcon'
                                                 AND NOT {_SQL_GENERICO}), 0))
         AS otro_importe_especifico
FROM ctr c LEFT JOIN obj o ON o.fuente = c.fuente AND o.contrato_id = c.contrato_id
GROUP BY c.id
"""

_SQL_EXTRA = """
WITH grupos AS (  -- grupos del indicador de recurrencia (órgano, NIF, año natural)
    SELECT coalesce(nivel3, nivel2) AS organo, beneficiario_nif, year(fecha_concesion) AS anio,
           bool_and(coalesce(nominativa, FALSE)) AS grp_todas_nominativas,
           count(DISTINCT num_convocatoria) AS grp_nconv_anio
    FROM subvenciones WHERE concesion_directa AND beneficiario_nif IS NOT NULL
    GROUP BY ALL),
poderes AS (SELECT DISTINCT organo_nif AS nif FROM contratos WHERE organo_nif IS NOT NULL)
SELECT s.id, s.n_beneficiarios_conv, s.nominativa AS nominativa_alm,
       coalesce(s.nivel3, s.nivel2) AS organo,
       s.beneficiario_nif IN (SELECT nif FROM poderes) AS poder_adjudicador,
       g.grp_todas_nominativas, g.grp_nconv_anio
FROM subvenciones s
LEFT JOIN grupos g ON g.organo = coalesce(s.nivel3, s.nivel2)
     AND g.beneficiario_nif = s.beneficiario_nif AND g.anio = year(s.fecha_concesion)
WHERE s.id IN (SELECT subvencion_id FROM alertas_subvenciones)
"""


def cargar(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Alertas actuales con los rasgos de la revisión original y los contratos por
    organismo. ``ctr_importe`` pasa a ser el importe de contratos del mismo organismo (la
    definición actual del contratista) y ``grp_max_anio`` el número de concesiones del grupo
    en el año natural (la definición actual de la recurrencia, que guarda ``valor``)."""
    df = rev.cargar(con)
    df = df[df["indicador"].isin(INDICADORES)]
    extra = con.sql(_SQL_EXTRA).df()
    reparto.adjudicaciones(con)
    ctr = con.sql(_SQL_CONTRATOS).df()
    df = df.merge(extra, on="id", how="left").merge(ctr, on="id", how="left")
    es_ctr = df["indicador"].isin(
        ["beneficiario_tambien_contratista", "beneficiario_contratista_otro_organismo"]
    )
    for a, b in [
        ("ctr_importe", "org_importe"),
        ("ctr_n", "org_n"),
        ("ctr_menores", "org_menores"),
        ("ctr_organo", "org_organo"),
        ("ctr_objeto", "org_objeto"),
        ("ctr_link", "org_link"),
    ]:
        df[a] = df[a].astype(object)
        df.loc[es_ctr, a] = df.loc[es_ctr, b]
    rec = df["indicador"] == "beneficiario_recurrente_directa"
    df.loc[rec, "grp_max_anio"] = df.loc[rec, "valor"]
    texto = rev._sin_tildes(
        df["convocatoria"].fillna("")
        + " | "
        + df["conv_descripcion"].fillna("")
        + " | "
        + df["bases_reguladoras"].fillna("")
    )
    df["t_nominativa_abrev"] = rev._contiene(texto, RE_NOMINATIVA_ABREV)
    df["t_contrato_ext"] = rev._contiene(texto, RE_CONTRATO_EXT)
    df["t_intermediario"] = rev._contiene(texto, RE_INTERMEDIARIO)
    df["canonica"] = df["tipo_convocatoria"].fillna("").str.contains("canónica")
    return df.reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Muestreo
# --------------------------------------------------------------------------- #
def estratos(al: pd.DataFrame) -> pd.DataFrame:
    al = al.copy()
    med = al.groupby("indicador")["importe"].transform("median")
    al["e_importe"] = np.where(al["importe"].fillna(0) > med, "alto", "bajo")
    al["e_periodo"] = np.where(
        pd.to_datetime(al["fecha_concesion"]) >= pd.Timestamp(ESTUDIO), "despues", "antes"
    )
    al["estrato"] = al["ambito"].fillna("otros") + "|" + al["e_importe"] + "|" + al["e_periodo"]
    return al


def muestra(al: pd.DataFrame, n: int = N_MUESTRA, semilla: int = SEMILLA) -> pd.DataFrame:
    """Por indicador: las ``N_MAYORES`` de mayor importe con certeza (peso 1) y el resto
    repartido proporcionalmente entre estratos (mínimo 1 por estrato no vacío). Si el
    indicador tiene ``n`` alertas o menos, entran todas (peso 1)."""
    rng = np.random.default_rng(semilla)
    al = estratos(al)
    partes = []
    for ind in INDICADORES:
        a = al[al["indicador"] == ind].sort_values("id")
        if a.empty:
            continue
        if len(a) <= n:
            partes.append(a.assign(peso=1.0, certeza=True))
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
def clasificar(r: dict) -> tuple[str, str]:
    """Criterio de la revisión original (``rev.clasificar``). El nuevo subindicador
    ``beneficiario_contratista_otro_organismo`` se clasifica como el contratista: público o
    línea → legítimo; con contratos de otros organismos ≥ 15.000 € → señal plausible."""
    if r["indicador"] == "beneficiario_contratista_otro_organismo":
        if r.get("b_publica"):
            return _L, "entidad_publica"
        if rev._linea(r):
            return _L, "linea_reglada"
        if rev._f(r.get("otro_importe")) >= rev.UMBRAL_SINGULAR:
            return _S, "subvencion_y_contratos_otro_organismo"
        return _I, "subvencion_y_contratos_menores"
    return rev.clasificar(r)


# Revisión manual: correcciones a ``clasificar`` tras leer cada caso ((indicador, id) ->
# clase, causa, nota). Los casos no listados conservan la clase sugerida; ``NOTAS`` documenta
# los casos leídos que confirman la clase sugerida.
_D, _R, _T = "directa_no_nominativa", "beneficiario_recurrente_directa", "publicacion_tardia"
_C, _O = "beneficiario_tambien_contratista", "beneficiario_contratista_otro_organismo"
_E, _N = "empresa_reciente_subvencion", "entidad_reciente_subvencion"
_COPAGO = (
    "Decreto anual de subvenciones directas «a diferentes colectivos de personas» para "
    "compensar gastos farmacéuticos: el colegio es intermediario de una ayuda individual."
)
_NOMS_VARIAS = (
    "Varias nominativas del presupuesto municipal en el año a la misma entidad (o una "
    "nominativa pagada en partes): criterio de la revisión original."
)
MANUAL: dict[tuple[str, int], tuple[str, str, str]] = {
    # --- directa_no_nominativa ---
    (_D, 118799033): (_L, "intermediario_ayuda_individual", _COPAGO),
    (_D, 100029027): (_L, "intermediario_ayuda_individual", _COPAGO),
    (_D, 80839790): (_L, "intermediario_ayuda_individual", _COPAGO),
    (_D, 68241104): (
        _L,
        "entidad_publica",
        "FVMP: federación de municipios y provincias, poder adjudicador en PLACSP.",
    ),
    (_D, 113917406): (
        _L,
        "entidad_publica",
        "Fira València es poder adjudicador en PLACSP (sector público).",
    ),
    (_D, 149465386): (
        _A,
        "nominativa_no_detectada",
        "Las bases dicen «Convenio conces. subv. nomina.»: abreviatura que la marca no lee.",
    ),
    (_D, 77028716): (
        _A,
        "tipo_convocatoria_erroneo",
        "Convocatoria con bases para clubes con deportistas menores: es una convocatoria "
        "pública registrada como directa canónica.",
    ),
    # --- beneficiario_recurrente_directa ---
    (_R, 70326358): (_L, "nominativas_varias", _NOMS_VARIAS + " Campañas de comercio."),
    (_R, 73698348): (_L, "nominativas_varias", _NOMS_VARIAS + " Campañas de comercio."),
    (_R, 86510498): (
        _A,
        "pago_de_contrato",
        "Liquidación del déficit del transporte urbano a la concesionaria: pago de un contrato.",
    ),
    (_R, 95176392): (
        _A,
        "pago_de_contrato",
        "Liquidación del déficit del transporte urbano a la concesionaria: pago de un contrato.",
    ),
    (_R, 89568105): (
        _L,
        "entidad_publica",
        "FVMP (poder adjudicador); bases = ley de presupuestos de 2023.",
    ),
    (_R, 86353097): (_L, "nominativas_varias", _NOMS_VARIAS),
    (_R, 93745785): (_L, "nominativas_varias", _NOMS_VARIAS + " Base 28 de ejecución."),
    (_R, 121504528): (_L, "nominativas_varias", _NOMS_VARIAS),
    (_R, 134876054): (_L, "nominativas_varias", _NOMS_VARIAS),
    (_R, 73042585): (_L, "pagos_fraccionados", "«Subvención nominativa 2022 AMPA 3a parte»."),
    (_R, 89715284): (_L, "nominativas_varias", _NOMS_VARIAS),
    (_R, 93934209): (
        _L,
        "intermediario_ayuda_individual",
        "Ayudas de emergencia social pagadas a través de la parroquia (424 €).",
    ),
    (_R, 94548374): (_L, "nominativas_varias", _NOMS_VARIAS + " Base 30.10."),
    (_R, 97499262): (_L, "nominativas_varias", _NOMS_VARIAS),
    (_R, 82942074): (
        _L,
        "pagos_fraccionados",
        "Nominativa anual de 60.000 € de la UJI a su fundación, pagada por trimestres.",
    ),
    # --- publicacion_tardia ---
    (_T, 158778814): (
        _L,
        "directa_por_decreto",
        "Decreto del Consell publicado en el DOGV; el retraso es del registro en la BDNS "
        "(mismo caso y criterio que la revisión original).",
    ),
    (_T, 89490071): (
        _L,
        "prevista_en_ordenanza",
        "Gratificaciones del art. 22 de la ordenanza de los centros ocupacionales municipales.",
    ),
    (_T, 92082679): (
        _L,
        "prevista_en_ordenanza",
        "Misma línea que la anterior (AMPA de centros ocupacionales municipales).",
    ),
    (_T, 149062994): (
        _A,
        "nominativa_no_detectada",
        "«convenio conces. sub. nomin.»: abreviatura que la marca no lee.",
    ),
    (_T, 129194861): (_A, "nominativa_no_detectada", "«SUB. NOM.»: abreviatura."),
    (_T, 86789345): (
        _L,
        "intermediario_ayuda_individual",
        "Becas de comedor pagadas a la empresa de comedor.",
    ),
    (_T, 86811825): (
        _L,
        "convocatoria_publica",
        "Plan Reactiva: convocatoria pública para pymes registrada como directa canónica.",
    ),
    (_T, 90474613): (
        _L,
        "convocatoria_publica",
        "Programa municipal de ayudas por la crisis energética con bases públicas.",
    ),
    (_T, 109710063): (
        _L,
        "convocatoria_publica",
        "Convocatoria y bases públicas de ayudas a pymes por la crisis.",
    ),
    (_T, 122460049): (
        _L,
        "entidad_publica",
        "Fundación de la Universidad de Alicante (sector público universitario).",
    ),
    # --- beneficiario_contratista_otro_organismo ---
    **{
        (_O, i): (
            _L,
            "contrato_generico",
            "Los contratos con otros organismos son vehículos de un acuerdo marco de la "
            "SGISE; sin relación con la ayuda industrial.",
        )
        for i in (69566960, 87456170, 91518353, 109603074, 143273452)
    },
    (_O, 69570179): (
        _L,
        "objetos_sin_relacion",
        "Convenio de ayuda humanitaria; el contrato de otro organismo es la teleasistencia "
        "del SAAD, licitada.",
    ),
    (_O, 76867180): (
        _L,
        "objetos_sin_relacion",
        "Decreto de acciones formativas (6 entidades); el contrato es la teleasistencia.",
    ),
    (_O, 95116125): (
        _L,
        "contrato_generico",
        "El «contrato» es la obra y concesión del suministro de combustible del aeropuerto "
        "de Castellón: el contratista paga, no cobra.",
    ),
    # --- empresa_reciente_subvencion ---
    (_E, 97519280): (
        _S,
        "empresa_nueva_importe",
        "AIE constituida el 28-12-2022 que recibe convenios directos del Ayuntamiento para "
        "el SOM Festival (señal 6 de la revisión original).",
    ),
    **{
        (_E, i): (
            _L,
            "vehiculo_de_proyecto",
            "Productora creada para un rodaje; convocatoria competitiva de producción "
            "audiovisual (mismo caso y criterio que la revisión original).",
        )
        for i in (157820358, 157820352)
    },
    # --- entidad_reciente_subvencion ---
    (_N, 67174162): (
        _L,
        "entidad_publica",
        "ValgrAI: la Sindicatura (contratación de la GV, 2022) la trata como entidad del "
        "sector público y su subvención como nominativa del presupuesto de 2022. La revisión "
        "original la contaba como señal.",
    ),
    (_N, 74841979): (
        _I,
        "posible_entidad_publica",
        "Fundación creada en 2021 con convenio singular de la Conselleria; probable "
        "fundación del sector público, sin confirmar.",
    ),
    **{
        (_N, i): (
            _L,
            "refundacion_entidad_existente",
            "Refundación de los Premios Rei Jaume I: el NIF anterior (G96…) recibía ya "
            "subvenciones en 2022; líneas presupuestarias S0671 y S0664.",
        )
        for i in (96250418, 107324857, 107324681)
    },
}
NOTAS: dict[tuple[str, int], str] = {
    (_D, 99999373): "Decreto singular de 90 M€ (gigafactoría): lo que el indicador aísla.",
    (_D, 112063275): "Decreto singular de 45,1 M€; además, proveedor de FGV (127 M€).",
    (_D, 109878364): "Cooperativa que organiza un evento deportivo por convenio directo.",
    (_R, 109603074): "Tres directas a Ford en 2024 de la misma secretaría autonómica.",
    (_R, 73110226): "Tres convenios en el año con el obispado para restaurar templos.",
    (_C, 158778814): "17,5 M€ por decreto y 11,9 M€ de contratos de teleasistencia del área.",
    (_C, 117955341): "Nominativa de socorros y emergencias y contrato de salvamento en playas.",
    (_C, 123530611): "El «contrato» paga arbitrajes y fichas federativas del propio club.",
    (_C, 94548972): "Nominativa a institutos tecnológicos; el IVACE les contrata la "
    "preevaluación de solicitudes de sus ayudas.",
    (_O, 76867214): "Patronal con directa de formación y 1,66 M€ de un servicio DANA.",
    (_O, 112063275): "Decreto de Presidencia y suministro de tranvías a FGV.",
    (_N, 130300926): "Asociación con NIF de 2024 que recibe 122.500 € por convenio.",
}


def clasificar_muestra(m: pd.DataFrame) -> pd.DataFrame:
    m = m.copy()
    sug = [clasificar(r) for r in m.to_dict("records")]
    m["clase_sugerida"] = [s[0] for s in sug]
    m["causa_sugerida"] = [s[1] for s in sug]
    claves = list(zip(m["indicador"], m["id"], strict=True))
    man = [MANUAL.get(k) for k in claves]
    m["clase"] = [x[0] if x else c for x, c in zip(man, m["clase_sugerida"], strict=True)]
    m["causa"] = [x[1] if x else c for x, c in zip(man, m["causa_sugerida"], strict=True)]
    m["nota"] = [x[2] if x else NOTAS.get(k, "") for x, k in zip(man, claves, strict=True)]
    return m


# --------------------------------------------------------------------------- #
# Reglas adicionales propuestas (no aplicadas): True si la regla quita la alerta
# --------------------------------------------------------------------------- #
_TODOS = INDICADORES
REGLAS: list[tuple[str, tuple[str, ...], str, Callable[[pd.DataFrame], pd.Series]]] = [
    (
        "N1",
        (_D, _T),
        "nominativa abreviada o con errata («SUB. NOM.», «subv. nomin.», «nomiativa»)",
        lambda d: d["t_nominativa_abrev"],
    ),
    (
        "N2",
        _TODOS,
        "beneficiario que es órgano de contratación en PLACSP (sector público)",
        lambda d: d["poder_adjudicador"].fillna(False).astype(bool),
    ),
    (
        "N3",
        _TODOS,
        "pago del déficit o la tarifa de un servicio concedido",
        lambda d: d["t_contrato_ext"],
    ),
    (
        "N4",
        (_R,),
        "todas las concesiones del grupo en el año son nominativas",
        lambda d: d["grp_todas_nominativas"].fillna(False).astype(bool),
    ),
    (
        "N4b",
        (_R,),
        "menos de 3 convocatorias distintas en el año (pagos de una misma concesión)",
        lambda d: d["grp_nconv_anio"] < 3,
    ),
    (
        "N5",
        (_D, _T),
        "directa canónica con 10 o más beneficiarios (convocatoria pública con bases)",
        lambda d: d["canonica"] & (d["n_beneficiarios_conv"].fillna(0) >= 10),
    ),
    (
        "N6",
        (_D, _R, _T),
        "intermediario de una ayuda individual (copago, becas de comedor, emergencia social)",
        lambda d: d["t_intermediario"],
    ),
    (
        "N7",
        (_O,),
        "sin 500.000 € en contratos de otros organismos fuera de acuerdos marco, concesiones "
        "y vehículos",
        lambda d: d["otro_importe_especifico"].fillna(0) < 500_000,
    ),
]


def efecto_reglas(m: pd.DataFrame, todos: pd.DataFrame) -> pd.DataFrame:
    """Por regla e indicador: alertas que quita en el total y en la muestra, y señales
    plausibles de la muestra que perdería."""
    filas = []
    for cod, inds, desc, fn in REGLAS:
        for ind in inds:
            ti, mi = todos[todos["indicador"] == ind], m[m["indicador"] == ind]
            if ti.empty:
                continue
            qt = fn(ti).fillna(False).astype(bool)
            qm = fn(mi).fillna(False).astype(bool)
            filas.append(
                {
                    "regla": cod,
                    "indicador": ind,
                    "descripcion": desc,
                    "total_quita": int(qt.sum()),
                    "importe_quita_meur": float(ti.loc[qt, "importe"].sum() / 1e6),
                    "muestra_quita": int(qm.sum()),
                    "muestra_señal_perdida": int((qm & (mi["clase"] == _S)).sum()),
                    "muestra_no_señal_quitada": int((qm & (mi["clase"] != _S)).sum()),
                }
            )
    return pd.DataFrame(filas)


# --------------------------------------------------------------------------- #
# Precisión y pesos
# --------------------------------------------------------------------------- #
def precision(m: pd.DataFrame, totales: pd.Series) -> pd.DataFrame:
    """Proporción ponderada de señal plausible por indicador, IC de Wilson sobre el n
    efectivo de Kish; también la proporción de cada clase."""
    filas = []
    for ind in INDICADORES:
        g = m[m["indicador"] == ind]
        if g.empty:
            continue
        w = g["peso"]
        n_eff = float(w.sum() ** 2 / (w**2).sum())
        fila = {"indicador": ind, "alertas": int(totales.get(ind, 0)), "n": len(g)}
        fila["n_eff"] = n_eff
        for clase in rev.CLASES:
            fila[clase] = float(w[g["clase"] == clase].sum() / w.sum())
        p = fila["señal_plausible"]
        fila["ic_bajo"], fila["ic_alto"] = rev.wilson(p, n_eff)
        fila["n_señal"] = int((g["clase"] == _S).sum())
        filas.append(fila)
    return pd.DataFrame(filas)


def precision_tras_reglas(m: pd.DataFrame, todos: pd.DataFrame) -> pd.DataFrame:
    """Precisión que tendría cada indicador si se aplicaran las reglas adicionales (sin la
    variante N4b): proporción ponderada de señal entre las alertas de la muestra que no
    quita ninguna regla, y alertas que quedarían en el total."""

    def quitadas(d: pd.DataFrame, ind: str) -> pd.Series:
        q = pd.Series(False, index=d.index)
        for cod, inds, _, fn in REGLAS:
            if ind in inds and cod != "N4b":
                q |= fn(d).fillna(False).astype(bool)
        return q

    filas = []
    for ind in INDICADORES:
        g, t = m[m["indicador"] == ind], todos[todos["indicador"] == ind]
        g = g[~quitadas(g, ind)]
        w = g["peso"]
        n_eff = float(w.sum() ** 2 / (w**2).sum())
        p = float(w[g["clase"] == _S].sum() / w.sum())
        lo, hi = rev.wilson(p, n_eff)
        filas.append(
            {
                "indicador": ind,
                "alertas_quedan": int((~quitadas(t, ind)).sum()),
                "n": len(g),
                "n_eff": n_eff,
                "señal_plausible": p,
                "ic_bajo": lo,
                "ic_alto": hi,
            }
        )
    return pd.DataFrame(filas)


def solapes(todos: pd.DataFrame) -> pd.DataFrame:
    """Proporción de las alertas de cada indicador que también tienen otra alerta de
    subvenciones (las puntuaciones se suman: un indicador muy solapado añade poco)."""
    por_id = todos.groupby("id")["indicador"].agg(set)
    filas = []
    for ind in INDICADORES:
        ids = todos.loc[todos["indicador"] == ind, "id"].unique()
        conj = por_id.loc[ids]
        fila = {"indicador": ind, "alertas": len(ids)}
        for otro in INDICADORES:
            if otro != ind:
                fila[otro] = float(conj.map(lambda x, o=otro: o in x).mean())
        filas.append(fila)
    return pd.DataFrame(filas)


PESO_MIN, PESO_MAX = 0.1, 1.0
# Precisión a la que corresponde el peso 1 (tres de cuatro alertas son indicios) y precisión
# a la que corresponde el peso 0 (una de cada veinte: ruido).
P_REF, P_SUELO = 0.75, 0.05


def peso_propuesto(p: float, n_eff: float) -> float:
    """Peso ∝ log-odds de la precisión suavizada, reescalado para que ``P_SUELO`` dé 0 y
    ``P_REF`` dé 1, acotado a [``PESO_MIN``, ``PESO_MAX``] (ninguna alerta que sobrevive a la
    depuración vale 0) y redondeado a una décima.

    La precisión se suaviza con un prior Beta(1,1) sobre el n efectivo (``(k+1)/(n+2)``)
    para que una muestra pequeña con 0 o n señales no dé ±∞."""
    k = p * n_eff
    ps = (k + 1) / (n_eff + 2)
    lo = math.log(P_SUELO / (1 - P_SUELO))
    hi = math.log(P_REF / (1 - P_REF))
    x = (math.log(ps / (1 - ps)) - lo) / (hi - lo)
    return round(min(PESO_MAX, max(PESO_MIN, x)), 1)


# --------------------------------------------------------------------------- #
# Validación con la Sindicatura
# --------------------------------------------------------------------------- #
# Incidencias de subvenciones concretas (concesiones o líneas identificables) en los
# informes disponibles en data/raw/sindicatura. Cada entrada: (clave, informe, hallazgo,
# condición SQL sobre ``subvenciones s`` que localiza las concesiones en la BDNS).
_ORG = "strip_accents(upper(coalesce(s.nivel3, s.nivel2)))"
SINDICATURA: list[tuple[str, str, str, str]] = [
    (
        "labora_s0456",
        "LABORA 2024 (subvencions i contractes DANA), conclusión 1",
        "Línea S0456 (centros especiales de empleo, Decreto 54/2024): la concesión directa "
        "no procede porque la línea se repite cada año; debió convocarse en concurrencia "
        "(también lo dice la IGG). Mismo programa: Decretos 44/2022 y 227/2022.",
        "s.concesion_directa AND s.convocatoria ILIKE '%DECRETO%' AND ("
        "s.convocatoria ILIKE '%54/2024%' OR s.convocatoria ILIKE '%44/2022%' "
        "OR s.convocatoria ILIKE '%227/2022%')",
    ),
    (
        "labora_alanna",
        "LABORA 2023, apdo. 3.2 (línea S9014)",
        "Convenio de concesión directa con la Asociación Alanna (inserción de mujeres, MRR): "
        "sin criterios de selección de la entidad ni de las destinatarias.",
        f"s.beneficiario_nombre ILIKE '%ALANNA%' AND s.concesion_directa AND {_ORG} "
        "LIKE '%PLANIFICACION Y SERVICIOS%'",
    ),
    (
        "alanna_otras_directas",
        "(Mismo beneficiario, otros concedentes)",
        "Otras concesiones directas a la Asociación Alanna.",
        "s.beneficiario_nombre ILIKE '%ALANNA%' AND s.concesion_directa",
    ),
    (
        "igualdad_consolacion",
        "Contratación de la Administración de la GV 2022, apdo. de convenios",
        "Nominativa a la congregación Hermanas de Ntra. Sra. de la Consolación para una "
        "residencia: objeto que en otros casos la Conselleria presta por contrato.",
        "s.beneficiario_nombre ILIKE '%CONGREGACI%CONSOLACI%N%' AND s.concesion_directa",
    ),
    (
        "ivace_institutos",
        "Control formal de entidades de la GV 2023 y 2024 (IVACE)",
        "Línea nominativa a los institutos tecnológicos sin publicidad de los criterios de "
        "reparto: recomienda concurrencia competitiva.",
        "s.concesion_directa AND s.convocatoria ILIKE '%NOMINATIVAS A LOS CENTROS TECNOL%'",
    ),
    (
        "valgrai",
        "Contratación de la Administración de la GV 2022, apdo. de convenios",
        "ValgrAI es entidad del sector público; su convenio regula una nominativa de 2022.",
        "s.beneficiario_nif = 'G16913162'",
    ),
    (
        "denia_cruz_roja",
        "Ayuntamiento de Dénia 2021-2022 (control financiero)",
        "Nominativa a Cruz Roja sin detalle de otros ingresos ni del coste total.",
        f"{_ORG} LIKE '%DENIA%' AND s.beneficiario_nombre ILIKE '%CRUZ ROJA%'",
    ),
]

# Ayuntamientos con incidencias generales de subvenciones en su informe de «diversos
# aspectos» (sin concesiones identificables): etiqueta -> (patrón sobre el concedente sin
# tildes, hallazgo).
AYUNTAMIENTOS_SINDICATURA: dict[str, tuple[str, str]] = {
    "Sant Antoni de Benagéber": (
        "%BENAGEBER%",
        "2024: no se siguen los trámites de la LGS; sin plan estratégico ni ordenanza.",
    ),
    "Xirivella": (
        "%XIRIVELLA%",
        "2022-2023: las nominativas de 2022 no se comunicaron a la BDNS.",
    ),
    "Alzira": ("%ALZIRA%", "2021-2022: no comunica a la BDNS; sin informes de la directa."),
    "Castelló de la Plana": (
        "%CASTELL%N DE LA PLANA%",
        "2024-2025: incumplimientos de la LGS y de la ordenanza (publicidad, plazos).",
    ),
    "Sagunt": ("%SAGUNT%", "2021-2022: el 57 % de los reparos son de subvenciones."),
    "Dénia": ("%DENIA%", "2021-2022: justificación incompleta de las nominativas."),
}


def validar_sindicatura(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Por hallazgo: concesiones de la BDNS que lo corresponden y cuántas tienen alerta."""
    filas = []
    for clave, informe, hallazgo, cond in SINDICATURA:
        r = con.sql(
            f"""WITH c AS (SELECT s.* FROM subvenciones s WHERE {cond})
                SELECT count(*) AS concesiones, sum(importe) AS importe,
                       count(*) FILTER (WHERE id IN (SELECT subvencion_id
                                                     FROM alertas_subvenciones))
                         AS con_alerta,
                       count(*) FILTER (WHERE coalesce(nominativa, FALSE)) AS nominativas,
                       max(n_beneficiarios_conv) AS max_benef_conv,
                       (SELECT list(DISTINCT indicador ORDER BY indicador)
                        FROM alertas_subvenciones WHERE subvencion_id IN (SELECT id FROM c))
                         AS indicadores
                FROM c"""
        ).df()
        filas.append({"clave": clave, "informe": informe, "hallazgo": hallazgo, **r.iloc[0]})
    return pd.DataFrame(filas)


def tasa_ayuntamientos(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Concesiones, directas a entidades privadas y proporción con alerta de
    ``directa_no_nominativa`` en los ayuntamientos con incidencias de subvenciones, frente
    al resto de ayuntamientos."""
    casos = " ".join(
        f"WHEN {_ORG} LIKE '{pat}' THEN '{k}'" for k, (pat, _) in AYUNTAMIENTOS_SINDICATURA.items()
    )
    return con.sql(
        f"""WITH b AS (
              SELECT CASE {casos} ELSE 'resto de ayuntamientos' END AS grupo, s.*
              FROM subvenciones s
              WHERE s.ambito = 'local' AND {_ORG} LIKE 'AYUNTAMIENTO%'),
            al AS (SELECT subvencion_id FROM alertas_subvenciones
                   WHERE indicador = 'directa_no_nominativa')
            SELECT grupo, count(*) AS concesiones,
                   count(*) FILTER (WHERE concesion_directa AND NOT persona_fisica
                                    AND NOT coalesce(beneficiario_publico, FALSE))
                     AS directas_privadas,
                   count(*) FILTER (WHERE concesion_directa AND coalesce(nominativa, FALSE))
                     AS nominativas,
                   count(*) FILTER (WHERE id IN (SELECT subvencion_id FROM al))
                     AS directa_no_nominativa
            FROM b GROUP BY grupo ORDER BY grupo"""
    ).df()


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
    "valor",
    "fecha_concesion",
    "fecha_alta",
    "retraso",
    "ambito",
    "organo",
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
    "n_beneficiarios_conv",
    "bases_reguladoras",
    "t_nominativa",
    "t_presupuesto",
    "t_ley",
    "t_contrato",
    "t_convenio",
    "t_excepcional",
    "b_publica",
    "b_corporacion",
    "financiero",
    "lote_n",
    "lote_meses",
    "conv_alta",
    "ctr_n",
    "ctr_menores",
    "ctr_importe",
    "ctr_organo",
    "ctr_objeto",
    "ctr_link",
    "otro_importe",
    "otro_organo",
    "otro_objeto",
    "otro_importe_especifico",
    "poder_adjudicador",
    "grp_todas_nominativas",
    "grp_nconv_anio",
    "t_nominativa_abrev",
    "t_contrato_ext",
    "t_intermediario",
    "borme_denominacion",
    "fecha_constitucion",
    "soc_via",
    "soc_tipo",
    "soc_nombre",
    "soc_fecha",
    "nif_anio",
    "nif_primera",
)


def preparar(con: duckdb.DuckDBPyConnection | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    con = con or rev.conectar()
    todos = cargar(con)
    return clasificar_muestra(muestra(todos)), todos


def _pct(x: float) -> str:
    return f"{100 * x:.1f}".replace(".", ",") + " %"


# Indicadores anidados en ``directa_no_nominativa`` (≥ 90 % de sus alertas también la tienen):
# como las puntuaciones se suman, su peso es el incremento sobre el de la directa.
ANIDADOS = {
    "publicacion_tardia": "directa_no_nominativa",
    "beneficiario_contratista_otro_organismo": "directa_no_nominativa",
}


def _pesos(prec: pd.DataFrame) -> dict[str, float]:
    base = {r.indicador: peso_propuesto(r.señal_plausible, r.n_eff) for r in prec.itertuples()}
    return {
        i: round(max(PESO_MIN, w - base[ANIDADOS[i]]), 1) if i in ANIDADOS else w
        for i, w in base.items()
    }


def tabla_pesos(
    prec: pd.DataFrame, prec_reglas: pd.DataFrame, con: duckdb.DuckDBPyConnection
) -> pd.DataFrame:
    """Peso actual, peso según la precisión medida (``peso_formula``), peso propuesto con el
    ajuste de los indicadores anidados y peso si se aplicaran las reglas adicionales."""
    actual = dict(
        con.sql(
            "SELECT indicador, peso FROM indicadores_def WHERE indicador IN "
            f"({', '.join(repr(i) for i in INDICADORES)})"
        ).fetchall()
    )
    out = prec[["indicador", "alertas", "n", "n_eff", "señal_plausible", "ic_bajo", "ic_alto"]]
    out = out.copy()
    out["peso_actual"] = out["indicador"].map(actual)
    out["peso_formula"] = [
        peso_propuesto(p, n) for p, n in zip(out["señal_plausible"], out["n_eff"], strict=True)
    ]
    out["peso_propuesto"] = out["indicador"].map(_pesos(prec))
    out["peso_con_reglas"] = out["indicador"].map(_pesos(prec_reglas))
    out["precision_antes"] = out["indicador"].map(
        lambda i: PRECISION_ANTES[i][0] if PRECISION_ANTES[i] else math.nan
    )
    out["alertas_antes"] = out["indicador"].map(ALERTAS_ANTES)
    out["señales_antes"] = out["precision_antes"] * out["alertas_antes"]
    out["señales_despues"] = out["señal_plausible"] * out["alertas"]
    return out


def main() -> None:
    con = rev.conectar()
    m, todos = preparar(con)
    totales = todos.groupby("indicador").size()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out = rev.anonimizar(m)
    out[[c for c in COLUMNAS_CSV if c in out.columns]].to_csv(SALIDA, index=False)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)
    pd.set_option("display.max_rows", 500)
    pd.set_option("display.max_colwidth", 120)
    print(f"Muestra: {len(m)} concesiones -> {SALIDA.relative_to(ROOT)}\n")
    prec = precision(m, totales)
    print("== Clases (proporción ponderada) ==")
    print(prec.to_string())
    print("\n== Causas ==")
    pc = rev.proporciones(m, totales, "causa")
    print(pc.assign(pct=pc["pct"].map(_pct))[["indicador", "causa", "n_muestra", "pct"]])
    print("\n== Pesos ==")
    prec_reglas = precision_tras_reglas(m, todos)
    print(tabla_pesos(prec, prec_reglas, con).to_string())
    print("\n== Reglas adicionales propuestas (no aplicadas) ==")
    print(efecto_reglas(m, todos).drop(columns=["descripcion"]).to_string())
    print("\n== Precisión si se aplicaran las reglas adicionales ==")
    print(prec_reglas.to_string())
    print("\n== Solapes entre indicadores ==")
    print(solapes(todos).round(2).to_string())
    print("\n== Sindicatura: incidencias de subvenciones ==")
    print(validar_sindicatura(con).drop(columns=["hallazgo"]).to_string())
    print(tasa_ayuntamientos(con).to_string())
    acuerdo = (m["clase"] == m["clase_sugerida"]).mean()
    print(f"\nAcuerdo clase sugerida / revisada: {_pct(acuerdo)}")


if __name__ == "__main__":
    main()
