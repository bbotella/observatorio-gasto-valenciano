"""Revisión manual de los indicadores de contratos menores.

Indicadores revisados (``analysis/indicadores/contratos.py`` y ``analysis/redes.py``):

- ``fraccionamiento``: menores del mismo órgano, adjudicatario (NIF) y tipo que en 12 meses
  suman el umbral del contrato menor.
- ``menor_cerca_umbral``: menor con importe en el 10 % inmediatamente inferior al umbral.
- ``menor_supera_umbral``: menor con importe igual o superior al umbral.
- ``fraccionamiento_vinculadas`` (tabla): menores a empresas de un mismo grupo (cargos
  compartidos en el BORME) que juntas superan el umbral.

Para cada indicador el módulo:

1. Extrae una muestra estratificada y reproducible (tipo de órgano × periodo × importe, más
   los casos de mayor importe con certeza).
2. Reúne la evidencia de cada caso: la entrada completa de PLACSP (todas las versiones en
   ``data/raw/placsp/cv/menores``), los contratos que forman la ventana de 12 meses y la
   similitud de sus objetos.
3. Une la clasificación manual (``ETIQUETAS``: clase, causa, nota) y estima la proporción de
   cada clase en el total, ponderando por estrato, con IC de Wilson.
4. Mide el efecto de las reglas propuestas (``reglas_*``) en la muestra y en el total.

Escribe ``data/raw/revisiones/menores_muestra.csv``. Resultados en
``docs/analisis/revision_menores.md``.

Uso:  uv run python -m analysis.revision_menores
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from analysis.revision_sobre_presupuesto import cargar_entradas, conectar, wilson

ROOT = Path(__file__).resolve().parents[1]
RAW_MENORES = ROOT / "data" / "raw" / "placsp" / "cv" / "menores"
SALIDA = ROOT / "data" / "raw" / "revisiones" / "menores_muestra.csv"

SEMILLA = 20261211
INDICADORES = (
    "fraccionamiento",
    "menor_cerca_umbral",
    "menor_supera_umbral",
    "fraccionamiento_vinculadas",
)
N_MUESTRA = {
    "fraccionamiento": 50,
    "menor_cerca_umbral": 45,
    "menor_supera_umbral": 45,
    "fraccionamiento_vinculadas": 40,
}
N_MAYORES = {
    "fraccionamiento": 5,
    "menor_cerca_umbral": 3,
    "menor_supera_umbral": 8,
    "fraccionamiento_vinculadas": 4,
}
CLASES = ("señal_plausible", "legitimo_explicable", "artefacto_datos", "indeterminado")

# Umbrales del contrato menor (sin IVA). LCSP art. 118 desde el 9-3-2018; antes, TRLCSP
# art. 138.3 (50.000 obras, 18.000 resto). DA 54.ª LCSP: 50.000 para suministros y servicios
# de los agentes públicos de ciencia (universidades, OPI, fundaciones de investigación
# biomédica y centros del SNS) que no sean servicios generales o de infraestructura.
FECHA_LCSP = date(2018, 3, 9)
# RDL 3/2020 (BOE 5-2-2020, en vigor el 6-2-2020) suprimió del art. 118.3 la comprobación de
# que «el contratista no ha suscrito más contratos menores que individual o conjuntamente
# superen» el umbral. Desde entonces lo prohibido es alterar el objeto (art. 99.2 y 118.2).
FECHA_RDL_3_2020 = date(2020, 2, 6)
UMBRAL_OBRAS, UMBRAL_OTROS = 40_000.0, 15_000.0
UMBRAL_OBRAS_TRLCSP, UMBRAL_OTROS_TRLCSP = 50_000.0, 18_000.0
UMBRAL_DA54 = 50_000.0
# DA 54.ª: añadida por la Ley 6/2018 (en vigor el 5-7-2018); la redacción vigente, que cita
# expresamente las fundaciones de investigación biomédica y los centros del SNS, es del
# RDL 3/2019 (en vigor el 9-2-2019). Se aplica desde esta fecha.
FECHA_DA54 = date(2019, 2, 9)
INICIO_ESTUDIO = date(2023, 7, 1)

# Agentes públicos del Sistema Español de Ciencia (DA 54.ª): universidades públicas, OPI,
# fundaciones de investigación biomédica, centros e instituciones del SNS.
RE_CIENCIA = re.compile(
    r"universi|investigaci|investigació|fisabio|incliva|\bIVIA\b|biom[eé]dic|"
    r"Departamento de Salud|Departament de Salut|Hospital|Centro de Transfusi|"
    r"Consorci[oa]? Hospital|CSIC|Instituto de Salud|Escuela Valenciana de Estudios de la Salud|"
    r"Instituto de Biomedicina|Instituto Valenciano de Oncolog|Instituto de Neurociencias",
    re.IGNORECASE,
)
# Servicios generales o de infraestructura (excluidos de la DA 54.ª).
RE_SERV_GENERALES = re.compile(
    r"limpieza|neteja|vigilancia|seguridad|mantenimiento|manteniment|reparaci|"
    r"obras?\b|reforma|instalaci[oó]n el[eé]ctric|climatizaci|jardiner|mudanza|"
    r"desinsectaci|desratizaci|recogida de residuos|redacci[oó]n (?:del? )?proyecto|"
    r"direcci[oó]n (?:de (?:la )?)?(?:obra|ejecuci)|coordinaci[oó]n de seguridad|"
    r"levantamiento|informe pericial|viabilidad estructural",
    re.IGNORECASE,
)
RE_EMERGENCIA = re.compile(r"emergen|\bDANA\b|riada|inundaci", re.IGNORECASE)
# «Emergencia» que no es la tramitación del art. 120 (planes de autoprotección, alumbrado de
# emergencia, servicios de emergencias sanitarias...).
RE_NO_EMERGENCIA = re.compile(
    r"plan(?:es)? de (?:autoprotecci|emergen)|documentos de emergen|simulacro|"
    r"(?:salidas?|puertas?|alumbrado|luz|luces|iluminaci[oó]n|duchas?|lavaojos|bot[oó]n|"
    r"pulsador|tel[eé]fono|kit|se[nñ]al\w*|veh[ií]culos?|equipos?|material) de emergen|"
    r"emergencias sanitarias|llamadas de emergen|\b112\b",
    re.IGNORECASE,
)
# Suministros y servicios de precio regulado, de tracto sucesivo o con proveedor obligado:
# energía, combustible, agua, telecomunicaciones, servicio postal, prensa y publicaciones
# oficiales.
RE_PERIODICO = re.compile(
    r"energ[ií]a el[eè]ctrica|electricidad|electricitat|subministrament el[eè]ctric|"
    r"suministro el[eé]ctrico|combustible|carburante|gas[oó]leo|gasoil|gasolina|"
    r"gas natural|propano|butano|agua potable|telefon|telecomunicaci|correos|franqueo|"
    r"postal|peaje|vales? de comida|tarjetas? (?:de )?combustible",
    re.IGNORECASE,
)
# Objeto que empieza por «obra(s)»: contrato de obras registrado con otro tipo.
RE_OBRA_INICIO = re.compile(
    r"^\W*(?:contrato menor (?:de )?|contracte menor (?:d')?|cm\W+)?(?:obras?|obres?)\b",
    re.IGNORECASE,
)
# Patrón estricto (también válido en DuckDB/RE2) de los agentes públicos de ciencia de la
# DA 54.ª, para las reglas. El de ``RE_CIENCIA`` (estratos) es más amplio: incluye por error
# las direcciones territoriales de «Educación, Investigación, Cultura y Deporte».
RE_AGENTE_CIENCIA_SQL = (
    r"(?i)universi|fundaci[oó]n[^|]*investigaci|investigaciones agrarias|fisabio|incliva|"
    r"\bIVIA\b|biom[eé]dic|departamento de salud|departament de salut|hospital|"
    r"centro de transfusi|CSIC|instituto de investigaci|institut d.investigaci"
)
RE_AGENTE_CIENCIA = re.compile(RE_AGENTE_CIENCIA_SQL[4:], re.IGNORECASE)
RE_SERV_GENERALES_SQL = "(?i)" + RE_SERV_GENERALES.pattern
RE_EMERGENCIA_SQL = "(?i)" + RE_EMERGENCIA.pattern
RE_NO_EMERGENCIA_SQL = "(?i)" + RE_NO_EMERGENCIA.pattern

STOP = set(
    """de del la las el los y e o u a al en con para por sin sobre per i amb dels les els
    d l un una uno unos unas contrato contracte menor menores contratacion contractacio
    servicio servicios servei serveis suministro suministros subministrament subministraments
    obra obras adquisicion adquisicio compra material materiales diverso diversos diversas
    varios varias otros cm expediente exp num n no ayuntamiento ajuntament municipal""".split()
)


# =============================================================================
# Utilidades
# =============================================================================
def sin_acentos(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    ).lower()


def tokens(objeto: Any) -> frozenset[str]:
    """Palabras significativas del objeto (sin acentos, cifras ni palabras vacías)."""
    if not isinstance(objeto, str):
        return frozenset()
    t = re.findall(r"[a-z]{3,}", sin_acentos(objeto))
    return frozenset(w for w in t if w not in STOP)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def umbral_legal(tipo: str | None, fecha: Any, ciencia: bool = False, objeto: Any = "") -> float:
    """Umbral del contrato menor aplicable (sin IVA) por tipo, fecha y órgano."""
    obras = tipo == "Obras"
    f = pd.Timestamp(fecha).date() if fecha is not None and not pd.isna(fecha) else None
    if f is not None and f < FECHA_LCSP:
        return UMBRAL_OBRAS_TRLCSP if obras else UMBRAL_OTROS_TRLCSP
    if (
        ciencia
        and not obras
        and f is not None
        and f >= FECHA_DA54
        and not (RE_SERV_GENERALES.search(str(objeto or "")))
    ):
        return UMBRAL_DA54
    return UMBRAL_OBRAS if obras else UMBRAL_OTROS


def tipo_organo(nombre: Any, ambito: Any, administracion: Any, jer: Any) -> str:
    """``ciencia_sanidad`` (DA 54.ª: universidades, fundaciones de investigación, centros
    del SNS), ``ayuntamiento`` (y sus organismos y mancomunidades), ``generalitat`` (y su
    sector público) u ``otros`` (diputaciones, Estado, empresas...)."""
    n = nombre if isinstance(nombre, str) else ""
    jer = list(jer) if isinstance(jer, (list, tuple, np.ndarray)) else []
    adm = administracion if isinstance(administracion, str) else ""
    if RE_CIENCIA.search(n):
        return "ciencia_sanidad"
    if re.search(r"Diputaci", n) or adm.startswith("DIP"):
        return "otros"
    if re.search(r"Ayuntamiento|Ajuntament|Alcald|Municipal|Concejal|Mancomun", n) or (
        ambito == "local"
    ):
        return "ayuntamiento"
    local = any("ENTIDADES LOCALES" in x for x in jer)
    if ambito == "autonomica" and not local:
        return "generalitat"
    return "otros"


def periodo(f: Any) -> str:
    return "estudio" if pd.Timestamp(f).date() >= INICIO_ESTUDIO else "linea_base"


# =============================================================================
# Carga
# =============================================================================
_COLS_C = """c.id, c.link, c.organo_id, c.organo_nombre, c.organo_nif, c.organo_jerarquia,
    c.ambito, c.administracion, c.objeto, c.tipo_contrato, c.procedimiento,
    c.tramitacion_code, c.presupuesto_sin_iva, c.presupuesto_con_iva, c.valor_estimado,
    c.importe_adjudicacion_sin_iva, c.importe_adjudicacion_con_iva, c.n_resultados,
    c.cpv_principal, c.expediente, c.fecha_ref, c.fecha_adjudicacion, c.updated"""


def cargar_alertas(con: duckdb.DuckDBPyConnection, indicador: str) -> pd.DataFrame:
    """Alertas del indicador, una fila por contrato (``fraccionamiento`` tiene una por
    contrato y adjudicatario: se conserva el mayor acumulado)."""
    if indicador == "fraccionamiento_vinculadas":
        return cargar_vinculadas(con)
    df = con.sql(
        f"""SELECT a.valor, a.umbral, count(*) OVER (PARTITION BY a.contrato_id) AS n_filas,
                   {_COLS_C}
            FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
            WHERE a.indicador = '{indicador}'
            QUALIFY row_number() OVER (PARTITION BY a.contrato_id ORDER BY a.valor DESC) = 1
            ORDER BY c.id"""
    ).df()
    df["importe"] = df["importe_adjudicacion_sin_iva"].fillna(df["presupuesto_sin_iva"])
    df["fuente"] = "placsp"
    return df


def cargar_vinculadas(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    df = con.sql(
        """SELECT v.fuente, v.contrato_id AS id, v.grupo_id, v.empresa, v.empresas_en_ventana,
                   v.acumulado_grupo AS valor, v.acumulado_empresa, v.umbral, v.importe,
                   v.organo_id AS organo_id_v, v.fecha,
                   coalesce(c.organo_nombre, r.organo_nombre) AS organo_nombre,
                   coalesce(c.objeto, r.objeto) AS objeto,
                   coalesce(c.tipo_contrato, r.tipo_contrato) AS tipo_contrato,
                   coalesce(c.tramitacion_code, r.tramitacion_code) AS tramitacion_code,
                   coalesce(c.fecha_ref, r.fecha_ref) AS fecha_ref,
                   c.link, c.ambito, c.administracion, c.organo_jerarquia, c.organo_nif,
                   c.presupuesto_sin_iva, c.presupuesto_con_iva,
                   coalesce(c.importe_adjudicacion_sin_iva, r.importe_adjudicacion_sin_iva)
                     AS importe_adjudicacion_sin_iva,
                   coalesce(c.importe_adjudicacion_con_iva, r.importe_adjudicacion_con_iva)
                     AS importe_adjudicacion_con_iva,
                   c.n_resultados, c.cpv_principal, c.expediente, c.organo_id, c.updated,
                   1 AS n_filas
            FROM fraccionamiento_vinculadas v
            LEFT JOIN contratos c ON v.fuente = 'placsp' AND c.id = v.contrato_id
            LEFT JOIN contratos_regcon r ON v.fuente = 'regcon' AND r.id = v.contrato_id
            QUALIFY row_number() OVER (PARTITION BY v.fuente, v.contrato_id
                                       ORDER BY v.acumulado_grupo DESC) = 1
            ORDER BY v.fuente, v.contrato_id"""
    ).df()
    df.loc[df["fuente"] == "regcon", "ambito"] = "autonomica"
    return df


# =============================================================================
# Estratos y muestra
# =============================================================================
def estratos(al: pd.DataFrame, indicador: str) -> pd.DataFrame:
    al = al.copy()
    al["tipo_organo"] = [
        tipo_organo(n, a, d, j)
        for n, a, d, j in zip(
            al["organo_nombre"],
            al["ambito"],
            al["administracion"],
            al["organo_jerarquia"],
            strict=True,
        )
    ]
    al["periodo"] = al["fecha_ref"].map(periodo)
    if indicador == "menor_supera_umbral":
        r = al["importe"] / al["umbral"]
        al["tramo"] = np.select([r < 1.21, r < 2], ["<1,21", "1,21–2"], "≥2")
        al["estrato"] = al["tipo_organo"] + " | " + al["tramo"]
    elif indicador == "menor_cerca_umbral":
        al["tramo"] = np.where(al["tipo_contrato"] == "Obras", "obras", "serv/sum")
        al["estrato"] = al["tipo_organo"] + " | " + al["tramo"] + " | " + al["periodo"]
    else:
        med = al["valor"].median()
        al["tramo"] = np.where(al["valor"] >= med, "acum≥mediana", "acum<mediana")
        al["estrato"] = al["tipo_organo"] + " | " + al["periodo"] + " | " + al["tramo"]
    rk = al["valor" if indicador != "menor_cerca_umbral" else "importe"].rank(
        ascending=False, method="first"
    )
    al["top"] = rk <= N_MAYORES[indicador]
    al.loc[al["top"], "estrato"] = "mayores"
    return al


def muestra(al: pd.DataFrame, indicador: str, semilla: int = SEMILLA) -> pd.DataFrame:
    """Muestra estratificada: los de mayor importe con certeza y el resto repartido de forma
    proporcional entre estratos (al menos 1 por estrato, 2 si tiene 20 o más). ``peso`` =
    tamaño del estrato / casos muestreados del estrato."""
    al = estratos(al, indicador)
    n = N_MUESTRA[indicador]
    rng = np.random.default_rng(semilla + INDICADORES.index(indicador))
    resto = al[~al["top"]]
    tam = resto.groupby("estrato").size().sort_index()
    cupo = n - int(al["top"].sum())
    asig = {e: min(k, 2 if k >= 20 else 1) for e, k in tam.items()}
    libre = cupo - sum(asig.values())
    if libre > 0:
        ideal = tam / tam.sum() * cupo
        extra = (ideal - pd.Series(asig)).clip(lower=0)
        base = np.floor(extra / extra.sum() * libre).astype(int)
        for e, k in base.items():
            asig[e] += int(k)
        sobra = libre - int(base.sum())
        for e in (extra / extra.sum() * libre - base).sort_values(ascending=False).index[:sobra]:
            asig[e] += 1
    partes = [al[al["top"]].assign(peso=1.0)]
    for e, k in asig.items():
        g = resto[resto["estrato"] == e]
        k = min(k, len(g))
        idx = rng.choice(len(g), size=k, replace=False)
        partes.append(g.iloc[np.sort(idx)].assign(peso=len(g) / k))
    m = pd.concat(partes, ignore_index=True)
    m["indicador"] = indicador
    return m


# =============================================================================
# Ventanas de 12 meses (fraccionamiento)
# =============================================================================
def ventanas(con: duckdb.DuckDBPyConnection, ids: Iterable[str]) -> pd.DataFrame:
    """Contratos de la ventana de 12 meses de cada alerta de ``fraccionamiento``, tal como
    los agrupa el indicador (``organo_id`` NULL se trata como un mismo órgano)."""
    con.register("_ids", pd.DataFrame({"id": sorted(set(ids))}))
    df = con.sql(
        """WITH m AS (
              SELECT c.id, c.organo_id, c.organo_nombre, a.adjudicatario_nif AS nif,
                     a.adjudicatario_nombre AS empresa, c.tipo_contrato, c.fecha_ref,
                     coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva) AS importe,
                     c.objeto, c.expediente, c.tramitacion_code, c.cpv_principal
              FROM contratos c JOIN adjudicaciones a ON a.contrato_id = c.id
              WHERE c.feed = 'menores' AND a.adjudicatario_nif IS NOT NULL
                AND c.tipo_contrato IN ('Obras', 'Servicios', 'Suministros')),
           x AS (SELECT DISTINCT m.* FROM m JOIN _ids USING (id))
           SELECT x.id AS alerta_id, x.nif AS alerta_nif, m.*
           FROM x JOIN m ON m.organo_id IS NOT DISTINCT FROM x.organo_id
                AND m.nif = x.nif AND m.tipo_contrato = x.tipo_contrato
                AND m.fecha_ref BETWEEN x.fecha_ref - INTERVAL 365 DAYS AND x.fecha_ref
           ORDER BY alerta_id, m.fecha_ref"""
    ).df()
    con.unregister("_ids")
    return df


def rasgos_ventana(v: pd.DataFrame, alerta: pd.Series) -> dict[str, Any]:
    """Rasgos de la ventana de una alerta de fraccionamiento."""
    if len(v) and v["alerta_nif"].nunique() > 1:  # varios adjudicatarios: el de más acumulado
        nif = v.groupby("alerta_nif")["importe"].sum().idxmax()
        v = v[v["alerta_nif"] == nif]
    t0 = tokens(alerta["objeto"])
    otros = v[v["id"] != alerta["id"]]
    sims = [jaccard(t0, tokens(o)) for o in otros["objeto"]]
    um = alerta["umbral"]
    similares = otros[[s >= 0.5 for s in sims]] if len(otros) else otros
    imp_alerta = alerta["importe"] if pd.notna(alerta["importe"]) else 0.0
    dup = v.duplicated(["organo_nombre", "objeto", "importe", "fecha_ref"], keep=False)
    return {
        "n_ventana": len(v),
        "organos_ventana": v["organo_nombre"].nunique(),
        "acumulado": float(v["importe"].sum()),
        "max_ventana": float(v["importe"].max()) if len(v) else None,
        "n_grandes": int((v["importe"] >= um).sum()),
        "sim_max": max(sims) if sims else 0.0,
        "sim_media": float(np.mean(sims)) if sims else 0.0,
        "acum_similar": float(similares["importe"].sum()) + imp_alerta,
        "n_similares": len(similares),
        "n_dup_exactos": int(dup.sum()),
        "emergencias_ventana": int(
            (v["tramitacion_code"].eq("3") | es_emergencia_objeto(v["objeto"])).sum()
        ),
        "periodicos_ventana": int(v["objeto"].fillna("").str.contains(RE_PERIODICO).sum()),
    }


# =============================================================================
# Rasgos de la entrada PLACSP
# =============================================================================
def rasgos_entrada(versiones: list[dict[str, Any]] | None) -> dict[str, Any]:
    if not versiones:
        return {"n_versiones": 0}
    e = versiones[-1]
    res = e.get("resultados") or []
    imps_hist = sorted(
        {
            round(v["importe_adjudicacion_sin_iva"], 2)
            for v in versiones
            if v.get("importe_adjudicacion_sin_iva")
        }
    )
    ps, pc = e.get("presupuesto_sin_iva"), e.get("presupuesto_con_iva")
    rs = [r for r in res if r.get("importe_sin_iva")]
    return {
        "n_versiones": len(versiones),
        "importes_historicos": imps_hist,
        "iva_presupuesto": round(pc / ps, 3) if ps and pc else None,
        "iva_adjudicacion": round(rs[0]["importe_con_iva"] / rs[0]["importe_sin_iva"], 3)
        if rs and rs[0].get("importe_con_iva")
        else None,
        "n_resultados_raw": len(res),
        "valor_estimado_raw": e.get("valor_estimado"),
        "duracion": f"{e.get('duracion') or ''} {e.get('duracion_unidad') or ''}".strip(),
        "plataforma_agregadora": (e.get("organo") or {}).get("plataforma_agregadora"),
        "id_plataforma": (e.get("organo") or {}).get("id_plataforma"),
        "subtipo_code": e.get("subtipo_code"),
    }


# =============================================================================
# Preparación de la muestra
# =============================================================================
def clave(contrato_id: str) -> str:
    return str(contrato_id).rstrip("/").rsplit("/", 1)[-1]


def preparar_muestras(con: duckdb.DuckDBPyConnection | None = None) -> dict[str, Any]:
    """Alertas de cada indicador, muestras con rasgos y ventanas de fraccionamiento."""
    con = con or conectar()
    alertas = {i: cargar_alertas(con, i) for i in INDICADORES}
    muestras = {i: muestra(alertas[i], i) for i in INDICADORES}
    ids_placsp = set()
    for m in muestras.values():
        ids_placsp |= set(m.loc[m["fuente"] == "placsp", "id"])
    vers = cargar_entradas(ids_placsp, RAW_MENORES)
    fr = muestras["fraccionamiento"]
    vent = ventanas(con, fr["id"])
    filas = []
    for _, a in fr.iterrows():
        filas.append({"id": a["id"], **rasgos_ventana(vent[vent["alerta_id"] == a["id"]], a)})
    muestras["fraccionamiento"] = fr.merge(pd.DataFrame(filas), on="id", how="left")
    for i, m in muestras.items():
        ra = pd.DataFrame([{"id": x, **rasgos_entrada(vers.get(x))} for x in m["id"]])
        muestras[i] = m.merge(ra, on="id", how="left")
    return {"alertas": alertas, "muestras": muestras, "ventanas": vent, "versiones": vers}


# =============================================================================
# Ventanas de fraccionamiento_vinculadas
# =============================================================================
CARGOS_CONTROL = "^(Adm|Cons|Con\\.|Presidente|Vicepresid|S\\.Fundador|Socio)"


def ventanas_vinculadas(con: duckdb.DuckDBPyConnection, m: pd.DataFrame) -> pd.DataFrame:
    """Contratos menores del mismo grupo, órgano y tipo en los 12 meses anteriores a cada
    alerta de ``fraccionamiento_vinculadas`` (misma fuente), con la hoja registral."""
    al = m[["fuente", "id", "organo_id_v", "grupo_id", "tipo_contrato", "fecha"]].rename(
        columns={"id": "alerta_id"}
    )
    con.register("_al", al)
    df = con.sql(
        """WITH h AS (SELECT DISTINCT r.grupo_id, x.clave, r.hoja, r.empresa
                      FROM redes_grupos r JOIN cruce_empresas x USING (hoja)
                      WHERE r.grupo_id IN (SELECT grupo_id FROM _al)),
           c AS (
             SELECT 'placsp' AS fuente, c.id, coalesce(c.organo_id, c.organo_nombre) AS org,
                    c.tipo_contrato, c.fecha_ref AS fecha, c.objeto, a.adjudicatario_nombre,
                    coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva) AS importe,
                    c.expediente
             FROM contratos c JOIN adjudicaciones a ON a.contrato_id = c.id
             WHERE c.feed = 'menores'
             UNION ALL
             SELECT 'regcon', r.id, coalesce(r.organo_id, r.organo_nombre), r.tipo_contrato,
                    r.fecha_ref, r.objeto, a.adjudicatario_nombre,
                    r.importe_adjudicacion_sin_iva, NULL
             FROM contratos_regcon r JOIN adjudicaciones_regcon a ON a.contrato_id = r.id
             WHERE r.feed = 'menores')
           SELECT DISTINCT _al.alerta_id, c.*, h.hoja, h.empresa
           FROM _al JOIN h USING (grupo_id)
           JOIN claves_nombres k ON k.clave = h.clave
           JOIN c ON c.adjudicatario_nombre = k.nombre AND c.fuente = _al.fuente
                 AND c.org = _al.organo_id_v AND c.tipo_contrato = _al.tipo_contrato
                 AND c.fecha BETWEEN _al.fecha - INTERVAL 365 DAYS AND _al.fecha
           ORDER BY alerta_id, fecha"""
    ).df()
    con.unregister("_al")
    return df


def vinculos_hojas(con: duckdb.DuckDBPyConnection, hojas: Iterable[str]) -> pd.DataFrame:
    """Personas con cargo de control compartidas entre pares de hojas (solo recuentos y
    cargos: los nombres no salen del almacén)."""
    con.register("_h", pd.DataFrame({"hoja": sorted(set(hojas))}))
    df = con.sql(
        f"""WITH p AS (
              SELECT DISTINCT hoja, cargo,
                     regexp_replace(upper(strip_accents(nombre)), '[^A-Z0-9 ]', '', 'g') AS persona
              FROM borme_cargos
              WHERE tipo = 'nombramientos' AND regexp_matches(cargo, '{CARGOS_CONTROL}')
                AND nombre IS NOT NULL),
            n AS (SELECT persona, count(DISTINCT hoja) AS n_empresas FROM p GROUP BY 1),
            q AS (SELECT p.*, n.n_empresas FROM p JOIN n USING (persona) JOIN _h USING (hoja))
            SELECT a.hoja AS hoja_a, b.hoja AS hoja_b, count(DISTINCT a.persona) AS personas,
                   max(a.n_empresas) AS max_empresas_persona,
                   bool_or(NOT regexp_matches(a.persona, ' ')) AS persona_juridica,
                   string_agg(DISTINCT a.cargo || '/' || b.cargo, '; ') AS cargos
            FROM q a JOIN q b ON a.persona = b.persona AND a.hoja < b.hoja
            GROUP BY 1, 2"""
    ).df()
    con.unregister("_h")
    return df


# =============================================================================
# Contratos «hermanos» (cerca y supera el umbral)
# =============================================================================
SIM_OBJETO = 0.5  # Jaccard de palabras significativas a partir del cual dos objetos son «el mismo»


def menores_de_organos(con: duckdb.DuckDBPyConnection, organos: Iterable[str]) -> pd.DataFrame:
    """Menores (obras, servicios, suministros) de los órganos indicados (clave = id de
    plataforma o, si falta, nombre), con su adjudicatario."""
    con.register("_o", pd.DataFrame({"org": sorted(set(organos))}))
    df = con.sql(
        """SELECT c.id, coalesce(c.organo_id, c.organo_nombre) AS org, c.tipo_contrato,
                  c.fecha_ref, c.objeto, c.expediente,
                  coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva) AS importe,
                  (SELECT min(a.adjudicatario_nif) FROM adjudicaciones a
                   WHERE a.contrato_id = c.id) AS nif
           FROM contratos c JOIN _o ON _o.org = coalesce(c.organo_id, c.organo_nombre)
           WHERE c.feed = 'menores' AND c.tipo_contrato IN ('Obras', 'Servicios', 'Suministros')"""
    ).df()
    con.unregister("_o")
    df["tok"] = df["objeto"].map(tokens)
    return df


def rasgos_hermanos(c: pd.Series, otros: pd.DataFrame) -> dict[str, Any]:
    """Otros menores del mismo órgano en ±12 meses: con objeto similar (cualquier
    adjudicatario) y del mismo adjudicatario (cualquier objeto)."""
    f = pd.Timestamp(c["fecha_ref"])
    o = otros[
        (otros["id"] != c["id"])
        & (otros["fecha_ref"] >= f - pd.Timedelta(days=365))
        & (otros["fecha_ref"] <= f + pd.Timedelta(days=365))
    ]
    t0 = tokens(c["objeto"])
    sim = o["tok"].map(lambda t: jaccard(t0, t))
    s = o[sim >= SIM_OBJETO]
    nif = c.get("nif")
    mismo = o[o["nif"] == nif] if isinstance(nif, str) else o.iloc[0:0]
    imp = c["importe"] if pd.notna(c["importe"]) else 0.0
    return {
        "n_similares": len(s),
        "acum_similar": float(s["importe"].sum()) + imp,
        "similares_mismo_nif": int((s["nif"] == nif).sum()) if isinstance(nif, str) else 0,
        "n_mismo_nif": len(mismo),
        "acum_mismo_nif": float(mismo["importe"].sum()) + imp,
        "ejemplo_similar": s.sort_values("fecha_ref")["objeto"].iloc[0][:80] if len(s) else None,
    }


# =============================================================================
# Clasificación manual de las muestras
# =============================================================================
# Clave: número final del id de PLACSP (o id del REGCON precedido de «regcon:»). Valor:
# (clase, causa, nota). Revisadas la entrada completa de PLACSP, la ventana de 12 meses y
# los demás menores del órgano.
_ORG_NULO = (
    "artefacto_datos",
    "organo_nulo",
    "La ventana junta contratos de órganos distintos: antes de mediados de 2021 PLACSP no "
    "trae el id de plataforma del órgano y el indicador agrupa todos los NULL juntos",
)
_MAGNITUD = (
    "artefacto_datos",
    "magnitud",
    "La ventana la dispara un importe con un error de magnitud (×1.000) en la fuente",
)
_RECURRENTE_SAN = (
    "señal_plausible",
    "compra_recurrente",
    "Pedidos sucesivos de material sanitario o farmacia al mismo proveedor (gasto recurrente "
    "sin contrato) que superan incluso los 50.000 de la DA 54.ª",
)
_DA54_SAN = (
    "legitimo_explicable",
    "da54_ciencia",
    "Pedidos sucesivos de material sanitario o farmacia de un centro del SNS: con la DA 54.ª "
    "(desde el 9-2-2019) el umbral es 50.000 y el acumulado no lo alcanza",
)
_DA54 = (
    "legitimo_explicable",
    "da54_ciencia",
    "Agente público de ciencia (DA 54.ª LCSP): umbral de 50.000 en suministros y servicios "
    "no generales; compras para unidades o proyectos distintos",
)
_EMERG = (
    "legitimo_explicable",
    "emergencia",
    "Obra de emergencia (DANA o COVID) registrada en el feed de menores: art. 120 LCSP",
)
_DA54_S = (
    "legitimo_explicable",
    "da54_ciencia",
    "Agente público de ciencia (DA 54.ª): el umbral es 50.000 para suministros y servicios "
    "de investigación o asistenciales",
)
_IGUAL = (
    "señal_plausible",
    "igual_umbral",
    "Importe exactamente igual al umbral (15.000,00): no es «inferior» como exige el art. "
    "118; infracción formal de gravedad mínima, normalmente un tope de gasto redondo",
)
_AISLADO = (
    "legitimo_explicable",
    "aislado",
    "Importe cercano al umbral pero sin otros menores del órgano con objeto similar ni del "
    "mismo adjudicatario que juntos lo superen: no hay indicio de fraccionamiento",
)
_ACOMP = (
    "señal_plausible",
    "acompañado",
    "Otros menores del mismo órgano al mismo adjudicatario (±12 meses) que juntos superan "
    "el umbral",
)
_MEDIOS = (
    "legitimo_explicable",
    "medios_distintos",
    "Publicidad en cabeceras distintas de un mismo grupo editorial: plan de medios",
)
_GRUPO_OBRAS = (
    "señal_plausible",
    "grupo_obras_umbral",
    "Empresas con administradores comunes reciben obras de 25.000–40.000 € del mismo órgano "
    "en pocos meses, casi todas al borde del umbral",
)
ETIQUETAS: dict[str, dict[str, tuple[str, str, str]]] = {
    "fraccionamiento": {
        "12612060": _MAGNITUD,
        "13956150": _MAGNITUD,
        "8338606": (*_ORG_NULO[:2], _ORG_NULO[2] + "; además un importe ×1.000 duplicado"),
        "8357050": (*_ORG_NULO[:2], _ORG_NULO[2] + "; además un importe ×1.000 duplicado"),
        "8357358": (
            "artefacto_datos",
            "magnitud",
            "Catarroja: el mantenimiento de IVAL figura dos veces, una con el importe ×1.000 "
            "(28.607.330,58) y otra corregida (28.607,33, por sí sola por encima del umbral)",
        ),
        "14369982": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "26 pedidos de artículos serigrafiados (banderas, mochilas, bolsas) a la misma "
            "imprenta: necesidad recurrente que podría licitarse por precios unitarios",
        ),
        "15737259": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Alquiler de sonido, escenario y sillas para actos festivos a lo largo del año: "
            "necesidad recurrente y previsible (29.560 €)",
        ),
        "15960730": (
            "señal_plausible",
            "mismo_proyecto",
            "Dirección de obra (8.250) y dirección de ejecución + coordinación de seguridad "
            "(11.850) del mismo edificio al mismo técnico con 8 días de diferencia",
        ),
        "20515052": (
            "indeterminado",
            "objetos_distintos",
            "Compra de iluminación (14.871) y alquiler de material técnico para fiestas "
            "(12.346), con nueve meses de diferencia",
        ),
        "20763400": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Siete cursos de alfabetización informática al mismo formador en un año",
        ),
        "13744893": (
            "legitimo_explicable",
            "objetos_distintos",
            "La ventana incluye un «menor» de 411.982 (depósito de agua); sin él quedan dos "
            "obras distintas (humedades de un inmueble y un colector) a la empresa del agua",
        ),
        "14075374": (
            "legitimo_explicable",
            "objetos_distintos",
            "Obras pequeñas distintas (nichos, aula, sifón, caseta, patio) en emplazamientos "
            "distintos al mismo constructor local",
        ),
        "17757571": (
            "señal_plausible",
            "mismo_proyecto",
            "Mantenimiento de caminos rurales partido por parajes: 24.893 y 28.280 en días "
            "consecutivos (53.174 > 40.000), más pistas forestales",
        ),
        "10964983": (
            "legitimo_explicable",
            "objetos_distintos",
            "Actividades socioculturales distintas (cabalgata, talleres, visitas) a una misma "
            "empresa de ocio",
        ),
        "12506962": (
            "legitimo_explicable",
            "objetos_distintos",
            "Suministros heterogéneos (carteles, EPI, material deportivo, ropa) de cuantía "
            "pequeña para servicios distintos",
        ),
        "8515096": _ORG_NULO,
        "9142900": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Equipamiento informático: ordenadores en febrero y mayo y servidores (14.908,70) "
            "en diciembre al mismo proveedor (26.367)",
        ),
        "10294899": (
            "legitimo_explicable",
            "objetos_distintos",
            "Dos obras distintas (glorietas de Urbanova y acceso a la playa de San Juan) con "
            "seis meses de diferencia",
        ),
        "7513130": (
            *_ORG_NULO[:2],
            _ORG_NULO[2] + ": uniformidad policial de diez ayuntamientos; a Mislata solo le "
            "corresponden 4.060",
        ),
        "7615131": (*_ORG_NULO[:2], _ORG_NULO[2] + " (Alicante, Agricultura y El Campello)"),
        "18029292": _DA54,
        "20773467": (
            "indeterminado",
            "objetos_distintos",
            "Informe de viabilidad estructural (9.800) y proyecto de un CAU (8.500) al mismo "
            "arquitecto; servicios de infraestructura, fuera de la DA 54.ª",
        ),
        "16249819": (
            *_DA54[:2],
            "Reparaciones y mantenimiento de un espectrómetro por el servicio técnico del "
            "fabricante; universidad (DA 54.ª)",
        ),
        "16428262": (
            "legitimo_explicable",
            "objetos_distintos",
            "400 reservas de viajes y alojamientos para personas y actos distintos "
            "(agencia de viajes); universidad",
        ),
        "19116898": _DA54_SAN,
        "20289827": (
            "legitimo_explicable",
            "objetos_distintos",
            "Reactivos y equipos de laboratorio para grupos y proyectos distintos (DA 54.ª)",
        ),
        "11282466": (
            "legitimo_explicable",
            "objetos_distintos",
            "Dos lámparas de quirófano (14.980) y repuestos pequeños sin relación",
        ),
        "19116921": _DA54_SAN,
        "19388639": (
            "legitimo_explicable",
            "da54_ciencia",
            "Equipamiento de urgencias en dos meses (electrocardiógrafos, camillas, "
            "respiradores COVID): 27.234, por debajo de los 50.000 de la DA 54.ª",
        ),
        "11281989": _RECURRENTE_SAN,
        "11976428": (
            "legitimo_explicable",
            "da54_ciencia",
            "Equipos distintos (29.754 sin duplicados, bajo los 50.000 de la DA 54.ª). La cama "
            "de partos y los ecógrafos están además publicados dos veces (expediente con y "
            "sin sufijo)",
        ),
        "12176029": _DA54_SAN,
        "3161835": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Junio de 2018, antes de la DA 54.ª: reactivos al mismo proveedor (37.840 en el "
            "año) cuando el art. 118.3 aún exigía comprobar el acumulado por contratista",
        ),
        "7519341": (
            *_DA54[:2],
            "Material informático de una fundación de investigación (DA 54.ª); la ventana "
            "mezcla además siete órganos por el id NULL",
        ),
        "19440942": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Asientos de conducción (14.957) y repuestos del mismo fabricante a lo largo del "
            "año; posible exclusividad, pero sin procedimiento",
        ),
        "20295286": (
            "legitimo_explicable",
            "objetos_distintos",
            "Alquiler de sonido e iluminación (febrero) y de material robótico escénico "
            "(julio) para producciones distintas",
        ),
        "15924718": (
            "señal_plausible",
            "mismo_proyecto",
            "Asesoría fiscal de las inspecciones de IVA partida por ejercicios: 14.500 y "
            "14.000 con dos semanas de diferencia (43.000 en el año)",
        ),
        "18264081": (
            "señal_plausible",
            "mismo_proyecto",
            "Limpieza en altura de fachada (14.940) e interior (14.775) adjudicadas el mismo "
            "día a la misma empresa",
        ),
        "7452870": (
            *_ORG_NULO[:2],
            _ORG_NULO[2] + "; la electricidad de la Conselleria (14.999) es además un "
            "suministro periódico al borde del umbral",
        ),
        "8103643": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Soporte anual de licencias del mismo software de auditoría (13.440 y 5.040)",
        ),
        "3222278": _ORG_NULO,
        "7461010": (*_ORG_NULO[:2], _ORG_NULO[2] + " (19 órganos que contratan prensa)"),
        "17446115": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Reparaciones de ascensores tras las inspecciones periódicas (14.136 la mayor): "
            "mantenimiento recurrente sin contrato",
        ),
        "18296448": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "31 reparaciones de electrodomésticos industriales del Hogar Provincial en un "
            "año: mantenimiento recurrente sin contrato",
        ),
        "14221217": (
            "señal_plausible",
            "serie_al_umbral",
            "Siete obras de firme y contención en un año (267.197), todas entre 37.044 y "
            "39.601 € (93–99 % del umbral)",
        ),
        "14373587": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "24 reparaciones pequeñas de edificios provinciales al mismo autónomo "
            "(mantenimiento recurrente)",
        ),
        "4275717": (
            "legitimo_explicable",
            "objetos_distintos",
            "Funciones de teatro en municipios distintos dentro de una campaña provincial "
            "(cada municipio elige; exclusividad artística)",
        ),
        "8906559": (
            "legitimo_explicable",
            "objetos_distintos",
            "Tres trabajos de pintura en emplazamientos distintos del puerto",
        ),
        "10951694": (
            "indeterminado",
            "sector_especial",
            "Cinco obras de adecuación en el aeropuerto (una de 39.993,80). Aena contrata "
            "con reglas de sectores especiales (instrucciones internas): umbral a confirmar",
        ),
        "4290062": (*_ORG_NULO[:2], _ORG_NULO[2] + " (Conselleria de Educación y Diputación)"),
    },
    "menor_supera_umbral": {
        "11889993": (
            "artefacto_datos",
            "magnitud",
            "28,9 M€ en un menor de pavimento y mobiliario urbano: error de magnitud",
        ),
        "14010930": (
            "artefacto_datos",
            "magnitud",
            "12,1 M€ en un riego inteligente de parque: error de magnitud",
        ),
        "16276956": _EMERG,
        "16277003": _EMERG,
        "16277072": _EMERG,
        "16868407": _EMERG,
        "7010139": (
            "artefacto_datos",
            "magnitud",
            "28.607.330,58 por 28.607,33: el órgano republicó el contrato con otro id "
            "(expediente con «/2021») y el erróneo sigue publicado",
        ),
        "7711094": (
            "artefacto_datos",
            "magnitud",
            "11 M€ en bolsas para Participación Ciudadana: error de magnitud",
        ),
        "11655223": (
            "artefacto_datos",
            "tipo_erroneo",
            "El objeto es una obra (conexión por fibra óptica) registrada como servicio: con "
            "el umbral de obras (40.000) no lo supera",
        ),
        "15938791": (
            "señal_plausible",
            "supera",
            "Servicio de gestión del tráfico (Smartcities) de 25.105 sin IVA por contrato menor",
        ),
        "20308120": (
            "indeterminado",
            "tipo_dudoso",
            "Suministro e instalación de carpintería exterior (24.589): si fuera obra no "
            "superaría el umbral",
        ),
        "12856071": _IGUAL,
        "14710950": (
            "señal_plausible",
            "supera",
            "Presupuesto de 19.999,59 con IVA: el órgano aplicó el umbral con IVA; la "
            "adjudicación sin IVA (16.433) lo supera",
        ),
        "14955409": (
            *_IGUAL[:2],
            _IGUAL[2] + ". Además el mismo programa se contrata cada año",
        ),
        "16888421": (
            *_IGUAL[:2],
            _IGUAL[2] + ". Suministro eléctrico de un bombeo (periódico)",
        ),
        "20402187": (
            "artefacto_datos",
            "iva",
            "Presupuesto 12.710,70 sin IVA (15.379,95 con IVA); la adjudicación «sin IVA» "
            "(15.300) es el importe con IVA",
        ),
        "7533372": _IGUAL,
        "11722224": (
            "señal_plausible",
            "supera",
            "Redacción de proyecto, dirección de obra y coordinación de seguridad por 36.292 "
            "sin IVA en un menor de servicios",
        ),
        "17478613": (
            "señal_plausible",
            "supera",
            "Reparación de la climatización de una escuela infantil por 30.036 sin IVA (servicio)",
        ),
        "21057591": (
            "señal_plausible",
            "suministro_periodico",
            "Suministro de energía de 31.555 sin IVA sin procedimiento (art. 101.10: el valor "
            "de un suministro periódico es el anual)",
        ),
        "13354981": _DA54_S,
        "15427609": _DA54_S,
        "17408558": _DA54_S,
        "19692503": _DA54_S,
        "9234600": _DA54_S,
        "15435982": _DA54_S,
        "18225507": _DA54_S,
        "9181600": _DA54_S,
        "12827142": _DA54_S,
        "14831571": _DA54_S,
        "18462975": _DA54_S,
        "19194261": (
            "indeterminado",
            "da54_dudoso",
            "Universidad, 42.000: alquiler de servidores en la nube puede ser «servicio "
            "general o de infraestructura», excluido de la DA 54.ª",
        ),
        "19867726": _DA54_S,
        "19953320": (
            "legitimo_explicable",
            "da54_ciencia",
            "Consorcio Espacial Valenciano (I+D espacial): previsiblemente agente de ciencia "
            "(DA 54.ª). Confianza baja",
        ),
        "6147615": (
            "señal_plausible",
            "supera",
            "Acceso anual a una base de datos sectorial por 24.000 (quizá exclusiva, pero "
            "debería ir por negociado)",
        ),
        "13848059": (
            "señal_plausible",
            "supera",
            "Videomapping de una noche por 16.625 sin IVA",
        ),
        "3019671": (
            "legitimo_explicable",
            "pre_lcsp",
            "Noviembre de 2017: rige el TRLCSP, umbral de 18.000",
        ),
        "14442559": (
            "legitimo_explicable",
            "da54_ciencia",
            "Consorcio Espacial Valenciano (I+D espacial), 37.045: DA 54.ª. Confianza baja",
        ),
        "7087919": _EMERG,
        "12012054": (
            "señal_plausible",
            "supera",
            "Fundación municipal (no es agente de ciencia): servicio de 20.000 por menor",
        ),
        "14096752": (
            "señal_plausible",
            "supera",
            "Fundación municipal: desarrollo de un panel web de 25.900 por menor",
        ),
        "3026192": (
            "legitimo_explicable",
            "pre_lcsp",
            "Febrero de 2018: rige el TRLCSP, umbral de 18.000",
        ),
        "8025124": _IGUAL,
        "12025255": (
            "señal_plausible",
            "supera",
            "Fundación municipal: secretaría técnica de 34.000 por menor",
        ),
        "17454090": (
            "señal_plausible",
            "supera",
            "Fundación municipal: stand en una feria por 65.800 (presupuesto 80.000 con IVA)",
        ),
    },
    "menor_cerca_umbral": {
        "12016847": (*_ACOMP[:2], "39.999,99; el mismo contratista suma 145.736 en 12 meses"),
        "12100171": (*_ACOMP[:2], "39.999,99; el mismo contratista suma 757.440 (19 obras)"),
        "12157983": _AISLADO,
        "14482890": _AISLADO,
        "16310541": (*_ACOMP[:2], "Otra obra al mismo contratista: 47.996 en total"),
        "11158014": _AISLADO,
        "6938388": (*_ACOMP[:2], "Mejora de firmes; el mismo contratista suma 60.621"),
        "15728625": _AISLADO,
        "16170377": (
            *_ACOMP[:2],
            "Dirección de obra y coordinación de seguridad; el mismo técnico suma 29.544",
        ),
        "17577210": (
            "señal_plausible",
            "fraccion_temporal",
            "Limpieza de edificios municipales «durante 3 meses» por 14.456: servicio "
            "continuo partido por trimestres",
        ),
        "19388207": (*_ACOMP[:2], "El mismo adjudicatario suma 28.500"),
        "19517614": (*_ACOMP[:2], "El mismo adjudicatario suma 25.066"),
        "19576039": (*_ACOMP[:2], "El mismo proveedor suma 17.071"),
        "20858936": (
            "señal_plausible",
            "fraccion_temporal",
            "Decoración y organización del mercado de Reyes contratadas por separado "
            "(19.001 con objeto similar)",
        ),
        "10437344": (
            "señal_plausible",
            "fraccion_temporal",
            "Ludoteca «ejercicio 2022» por 14.950: servicio anual que se repite cada año; el "
            "mismo adjudicatario suma 38.470",
        ),
        "12551488": (*_ACOMP[:2], "El mismo proveedor de mobiliario suma 83.505"),
        "6933106": (*_ACOMP[:2], "El mismo proveedor de material eléctrico suma 26.123"),
        "8459364": (*_ACOMP[:2], "El mismo proveedor suma 16.832"),
        "8913123": (
            "señal_plausible",
            "fraccion_temporal",
            "Informadores COVID por un periodo de 40 días; el mismo adjudicatario suma 21.948",
        ),
        "18439274": (*_ACOMP[:2], "Obra de 37.805; el mismo contratista suma 158.012"),
        "20110320": (*_ACOMP[:2], "Obra de 39.513; el mismo contratista suma 105.754"),
        "11955131": (*_ACOMP[:2], "Obras de reforma en el mismo hospital: 58.253"),
        "9384780": (*_ACOMP[:2], "Obra de 39.250; el mismo contratista suma 422.444 (16 obras)"),
        "17278410": (
            *_AISLADO[:2],
            "Planes de autoprotección (servicio general: no le aplica la DA 54.ª); sin "
            "otros contratos relacionados",
        ),
        "18809892": (
            "legitimo_explicable",
            "da54_ciencia",
            "Centro del SNS: con la DA 54.ª el umbral de este suministro es 50.000",
        ),
        "9167314": (
            *_ACOMP[:2],
            "14.995; el mismo proveedor suma 59.475, por encima incluso de los 50.000 de la "
            "DA 54.ª",
        ),
        "9180534": (
            "legitimo_explicable",
            "da54_ciencia",
            "Universidad (DA 54.ª, umbral 50.000); el mismo proveedor suma 24.500",
        ),
        "14112200": _AISLADO,
        "20615760": _AISLADO,
        "12011907": (*_ACOMP[:2], "El mismo contratista suma 76.000"),
        "13123606": _AISLADO,
        "15782128": _AISLADO,
        "16412472": (*_ACOMP[:2], "El mismo proveedor suma 45.332"),
        "17883118": (*_ACOMP[:2], "El mismo proveedor suma 16.751"),
        "11085887": _AISLADO,
        "13676919": _AISLADO,
        "6733578": _AISLADO,
        "16652567": (*_ACOMP[:2], "El mismo contratista suma 70.492"),
        "17432828": (*_ACOMP[:2], "39.990,62; el mismo contratista suma 54.984"),
        "12114518": (*_ACOMP[:2], "El mismo contratista suma 93.230"),
        "9492764": (*_ACOMP[:2], "El mismo contratista suma 77.936"),
        "17432896": _AISLADO,
        "21049310": (*_ACOMP[:2], "El mismo proveedor de restauración suma 57.279"),
        "12916021": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Publicidad en el mismo diario cada año (17 contratos de objeto similar, 119.471)",
        ),
        "7775635": _AISLADO,
    },
    "fraccionamiento_vinculadas": {
        "11963758": _GRUPO_OBRAS,
        "17955035": _GRUPO_OBRAS,
        "19866282": _GRUPO_OBRAS,
        "21072252": _GRUPO_OBRAS,
        "17825599": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Dos actuaciones de orquesta para fiestas (11.800 y 14.900) a promotoras con el "
            "mismo administrador, con 11 días de diferencia",
        ),
        "18445449": _MEDIOS,
        "20883366": (
            "legitimo_explicable",
            "objetos_distintos",
            "Impresión de lonas y técnicos de sonido para actos distintos; importes pequeños",
        ),
        "14422073": _MEDIOS,
        "15664093": (
            "legitimo_explicable",
            "objetos_distintos",
            "Dos obras distintas (pistas de petanca y biblioteca) con 11 meses de diferencia",
        ),
        "11394859": _MEDIOS,
        "12741243": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Material eléctrico comprado alternando dos distribuidoras del mismo grupo",
        ),
        "12880143": (
            "legitimo_explicable",
            "objetos_distintos",
            "Técnicos de sonido y lonas para actos distintos; importes pequeños",
        ),
        "10074761": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Seis «campañas de comunicación» en cuatro meses (42.295) a un grupo de medios y "
            "a una empresa de mantenimiento con el mismo administrador",
        ),
        "6963994": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Diez «campañas» de publicidad de 3.000–6.000 en seis semanas, varias el mismo "
            "día, repartidas entre un diario y una televisión del mismo grupo (66.845)",
        ),
        "14636462": _DA54_SAN,
        "18031367": (
            "legitimo_explicable",
            "objetos_distintos",
            "Alojamientos para tribunales y congresos distintos en dos hoteles del mismo "
            "grupo (universidad)",
        ),
        "19117730": (
            "legitimo_explicable",
            "objetos_distintos",
            "Alojamientos para tribunales y congresos distintos (universidad)",
        ),
        "14398877": (
            "legitimo_explicable",
            "objetos_distintos",
            "Reactivos y kits para proyectos distintos de un instituto de investigación "
            "(61.239: supera también los 50.000 de la DA 54.ª)",
        ),
        "regcon:2023-16317": (
            *_DA54[:2],
            _DA54[2] + ". Es además el mismo contrato que una alerta de PLACSP",
        ),
        "11676793": (
            "legitimo_explicable",
            "objetos_distintos",
            "Equipos distintos (dermatoscopios, videolaringoscopio, carros) a lo largo de un año",
        ),
        "8950849": (
            "legitimo_explicable",
            "da54_ciencia",
            "Autoclave, esterilizadores y una camilla (24.088) a dos empresas del mismo grupo "
            "en dos días: centro del SNS, por debajo de los 50.000 de la DA 54.ª",
        ),
        "regcon:2022-6871": _DA54_SAN,
        "3205393": (
            "legitimo_explicable",
            "objetos_distintos",
            "Obras en colegios distintos (Paiporta, València)",
        ),
        "9324481": _GRUPO_OBRAS,
        "regcon:2019-16562": _RECURRENTE_SAN,
        "regcon:2022-28078": _GRUPO_OBRAS,
        "regcon:2022-7877": _DA54_SAN,
        "regcon:2022-8144": _RECURRENTE_SAN,
        "16444983": (
            "legitimo_explicable",
            "objetos_distintos",
            "Un curso de formación (794) y una campaña en medios (14.861) sin relación",
        ),
        "regcon:2025-32193": (
            "señal_plausible",
            "mismo_proyecto",
            "Dos actuaciones en la misma instalación de climatización (13.140 y 14.393) a "
            "dos empresas del mismo grupo",
        ),
        "regcon:2023-14613": (
            "indeterminado",
            "objetos_distintos",
            "Puertas en una residencia (6.174) y mampara y mantenimiento (37.900) en otra "
            "dependencia",
        ),
        "regcon:2020-570": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Docentes para cursos de hostelería repartidos entre dos academias del mismo "
            "administrador (cuatro cursos el mismo día)",
        ),
        "regcon:2022-26498": (
            "señal_plausible",
            "mismo_proyecto",
            "Dos producciones audiovisuales (13.500 y 11.900) en tres semanas a dos "
            "productoras del mismo grupo",
        ),
        "regcon:2022-28916": (
            "señal_plausible",
            "serie_al_umbral",
            "Equipamiento hospitalario en compras de 14.720–14.995 (cama de partos, mesillas, "
            "ecógrafo, monitores) a dos distribuidoras del mismo grupo: 102.055",
        ),
        "regcon:2022-990": (
            "señal_plausible",
            "serie_al_umbral",
            "Atención en albergues juveniles: 14.981 y 14.994 a dos empresas del mismo grupo",
        ),
        "16335361": (
            "señal_plausible",
            "mismo_proyecto",
            "Pantalla LED (11.500) y escenario (14.900) para la misma sala, con nueve días de "
            "diferencia, a dos empresas del mismo administrador",
        ),
        "18922677": (
            "indeterminado",
            "objetos_distintos",
            "Reparaciones en edificios distintos de la AEAT por empresas del grupo que "
            "aparece también en Requena",
        ),
        "5294636": (
            "señal_plausible",
            "mismo_proyecto",
            "Mantenimiento de jardines de los parques arqueológicos repartido entre dos "
            "empresas del mismo grupo (9.900, 5.051 y 3.448)",
        ),
        "9628829": (
            *_MEDIOS[:2],
            "Publicidad en prensa (6.000) y programas de televisión (9.000) del mismo grupo "
            "el mismo día (15.000 justos). Confianza baja",
        ),
        "3064257": (
            "señal_plausible",
            "recurrente_mismo_tipo",
            "Catering de dos actos (14.995 y 13.994) en tres semanas a dos empresas del "
            "mismo grupo",
        ),
    },
}


# =============================================================================
# Reglas propuestas: fraccionamiento (recalculo del indicador en SQL)
# =============================================================================
def _umbral_sql(fecha: bool, da54: bool) -> str:
    """Expresión SQL del umbral por fila (columnas ``tipo``, ``f``, ``organo_nombre``,
    ``objeto``)."""
    obras = f"CASE WHEN f < DATE '{FECHA_LCSP}' THEN 50000 ELSE 40000 END" if fecha else "40000"
    otros = f"CASE WHEN f < DATE '{FECHA_LCSP}' THEN 18000 ELSE 15000 END" if fecha else "15000"
    if da54:
        otros = (
            f"CASE WHEN f >= DATE '{FECHA_DA54}' "
            f"AND regexp_matches(coalesce(organo_nombre, ''), '{RE_AGENTE_CIENCIA_SQL}') "
            f"AND NOT regexp_matches(coalesce(objeto, ''), '{RE_SERV_GENERALES_SQL}') "
            f"THEN {UMBRAL_DA54:.0f} ELSE {otros} END"
        )
    return f"CASE WHEN tipo = 'Obras' THEN {obras} ELSE {otros} END"


# Clave de órgano cuando falta el id de plataforma: el DIR3 o, si tampoco está, el nombre
# sin acentos ni mayúsculas («Alcaldía» y «Alcaldia» son el mismo órgano).
ORG_SQL = (
    "coalesce(c.organo_id, 'dir3:' || c.organo_dir3, "
    "'nom:' || lower(strip_accents(c.organo_nombre)))"
)


# Etapas acumulativas: cada una recalcula el indicador con sus correcciones y las anteriores.
ETAPAS_FRACCIONAMIENTO: list[tuple[str, str, dict[str, Any]]] = [
    ("original", "Indicador actual", {}),
    (
        "F1_organo",
        "Agrupar por id de órgano o, si falta, por DIR3 o nombre (no juntar los NULL)",
        {"org": True},
    ),
    (
        "F2_grandes",
        "Sacar de la ventana los contratos que por sí solos alcanzan el umbral",
        {"org": True, "grandes": True},
    ),
    (
        "F3_duplicados",
        "Quitar republicaciones (mismo órgano, adjudicatario, importe y fecha; expediente "
        "igual o con sufijo)",
        {"org": True, "grandes": True, "dup": True},
    ),
    (
        "F4_emergencias",
        "Quitar emergencias (tramitación 3 u objeto «emergencia»/DANA)",
        {"org": True, "grandes": True, "dup": True, "emerg": True},
    ),
    (
        "F5_umbral_fecha",
        "Umbral del TRLCSP antes del 9-3-2018 (18.000/50.000)",
        {"org": True, "grandes": True, "dup": True, "emerg": True, "fecha": True},
    ),
    (
        "F6_da54",
        "Umbral de 50.000 para suministros y servicios de agentes de ciencia (DA 54.ª)",
        {"org": True, "grandes": True, "dup": True, "emerg": True, "fecha": True, "da54": True},
    ),
    (
        "F7_concentrado",
        "(Opcional) Solo fraccionamiento concentrado: ≥ umbral en 30 días, dos o más "
        "contratos ≥ 80 % del umbral, u objetos similares que suman el umbral en 12 meses",
        {
            "org": True,
            "grandes": True,
            "dup": True,
            "emerg": True,
            "fecha": True,
            "da54": True,
            "concentrado": True,
        },
    ),
]


def sql_fraccionamiento(
    org: bool = False,
    grandes: bool = False,
    dup: bool = False,
    emerg: bool = False,
    fecha: bool = False,
    da54: bool = False,
    filas: bool = False,
) -> str:
    """SQL del indicador ``fraccionamiento`` con las correcciones indicadas; devuelve los
    ``id`` de contrato con alerta (o, con ``filas``, los menores que entran en las ventanas,
    para ``concentrado``)."""
    org_expr = ORG_SQL if org else "c.organo_id"
    adj = (
        "(SELECT DISTINCT contrato_id, adjudicatario_nif FROM adjudicaciones)"
        if dup
        else "adjudicaciones"
    )
    filtros = []
    if emerg:
        filtros.append(
            f"coalesce(tramitacion_code, '') <> '3' "
            f"AND NOT (regexp_matches(coalesce(objeto, ''), '{RE_EMERGENCIA_SQL}') "
            f"AND NOT regexp_matches(coalesce(objeto, ''), '{RE_NO_EMERGENCIA_SQL}'))"
        )
    if grandes:
        filtros.append("importe < umbral")
    if dup:
        filtros.append("NOT duplicado")
    where = " AND ".join(filtros) or "TRUE"
    final = (
        "SELECT id, org, nif, tipo, f, importe, umbral, objeto FROM m"
        if filas
        else """SELECT DISTINCT id FROM (
              SELECT id, umbral, sum(importe) OVER v AS acumulado, count(*) OVER v AS n
              FROM m
              WINDOW v AS (PARTITION BY org, nif, tipo ORDER BY f
                           RANGE BETWEEN INTERVAL 365 DAYS PRECEDING AND CURRENT ROW))
            WHERE n >= 2 AND acumulado >= umbral"""
    )
    return f"""
    WITH m0 AS (
        SELECT c.id, {org_expr} AS org, c.organo_nombre, a.adjudicatario_nif AS nif,
               c.tipo_contrato AS tipo, c.fecha_ref AS f, c.objeto, c.tramitacion_code,
               c.expediente, c.updated,
               coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva) AS importe
        FROM contratos c JOIN {adj} a ON a.contrato_id = c.id
        WHERE c.feed = 'menores' AND a.adjudicatario_nif IS NOT NULL
          AND c.tipo_contrato IN ('Obras', 'Servicios', 'Suministros')),
    d AS (
        SELECT DISTINCT a.id
        FROM m0 a JOIN m0 b
          ON coalesce(a.org, '') = coalesce(b.org, '') AND a.nif = b.nif
         AND a.importe = b.importe AND a.f = b.f AND a.id <> b.id
        WHERE (starts_with(b.expediente, a.expediente) OR starts_with(a.expediente, b.expediente))
          AND (b.updated > a.updated OR (b.updated = a.updated AND b.id > a.id))),
    m1 AS (
        SELECT m0.*, {_umbral_sql(fecha, da54)} AS umbral, d.id IS NOT NULL AS duplicado
        FROM m0 LEFT JOIN d USING (id)),
    m AS (SELECT * FROM m1 WHERE {where})
    {final}"""


def concentrado(filas: pd.DataFrame) -> set[str]:
    """Fraccionamiento «concentrado» en las ventanas de ``filas`` (órgano, adjudicatario y
    tipo): el contrato completa (a) dos o más menores que en 30 días alcanzan el umbral,
    (b) dos o más menores de al menos el 80 % del umbral en 12 meses, o (c) menores de objeto
    similar (Jaccard ≥ ``SIM_OBJETO``) que en 12 meses alcanzan el umbral."""
    df = filas.assign(importe=filas["importe"].fillna(0.0)).sort_values(
        ["org", "nif", "tipo", "f", "id"]
    )
    out: set[str] = set()
    d365, d30 = np.timedelta64(365, "D"), np.timedelta64(30, "D")
    for _, g in df.groupby(["org", "nif", "tipo"], sort=False):
        if len(g) < 2 or g["importe"].sum() < g["umbral"].min():
            continue
        f = g["f"].to_numpy().astype("datetime64[D]")
        imp, um, ids = g["importe"].to_numpy(), g["umbral"].to_numpy(), g["id"].to_numpy()
        toks = [tokens(o) for o in g["objeto"]]
        # Como RANGE en SQL, la ventana incluye los contratos de la misma fecha.
        hi_de = np.searchsorted(f, f, side="right") - 1
        lo = lo30 = 0
        for i in range(len(g)):
            hi = hi_de[i]
            while f[lo] < f[i] - d365:
                lo += 1
            while f[lo30] < f[i] - d30:
                lo30 += 1
            if hi > lo30 and imp[lo30 : hi + 1].sum() >= um[i]:
                out.add(ids[i])
                continue
            if (imp[lo : hi + 1] >= 0.8 * um[i]).sum() >= 2:
                out.add(ids[i])
                continue
            if hi == lo or imp[lo : hi + 1].sum() < um[i]:
                continue
            acc = imp[i]
            for j in range(lo, hi + 1):
                if j != i and jaccard(toks[i], toks[j]) >= SIM_OBJETO:
                    acc += imp[j]
                    if acc >= um[i]:
                        out.add(ids[i])
                        break
    return out


def etapas_fraccionamiento(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Para cada contrato con alerta en el indicador actual: si sobrevive a cada etapa."""
    base = None
    for nombre, _, kw in ETAPAS_FRACCIONAMIENTO:
        kw = dict(kw)
        if kw.pop("concentrado", False):
            ids = concentrado(con.sql(sql_fraccionamiento(**kw, filas=True)).df())
        else:
            ids = set(con.sql(sql_fraccionamiento(**kw)).df()["id"])
        if base is None:
            base = pd.DataFrame({"id": sorted(ids)})
        base[nombre] = base["id"].isin(ids)
    assert base is not None
    return base


# =============================================================================
# Reglas propuestas: cerca y supera el umbral
# =============================================================================
RE_FRACCION_TEMPORAL = re.compile(
    r"trimestre|durante \d+ mes|\bmes(?:es)? de\b|ejercicio 20\d\d|anualidad 20\d\d|"
    r"temporada 20\d\d|\bdel? \d{1,2}(?: de)? \w+ al \d{1,2}",
    re.IGNORECASE,
)


def es_emergencia_objeto(objeto: pd.Series) -> pd.Series:
    o = objeto.fillna("")
    return o.str.contains(RE_EMERGENCIA) & ~o.str.contains(RE_NO_EMERGENCIA)


def _es_emergencia(df: pd.DataFrame) -> pd.Series:
    return df["tramitacion_code"].eq("3") | es_emergencia_objeto(df["objeto"])


def _da54(df: pd.DataFrame) -> pd.Series:
    return (
        df["organo_nombre"].fillna("").str.contains(RE_AGENTE_CIENCIA)
        & df["tipo_contrato"].ne("Obras")
        & ~df["objeto"].fillna("").str.contains(RE_SERV_GENERALES)
        & (pd.to_datetime(df["fecha_ref"]).dt.date >= FECHA_DA54)
    )


def _pre_lcsp(df: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(df["fecha_ref"]).dt.date < FECHA_LCSP


def reglas_supera(df: pd.DataFrame) -> pd.DataFrame:
    """Reglas de ``menor_supera_umbral`` (True = la alerta se descarta)."""
    imp, um = df["importe"], df["umbral"]
    ps, pc = df["presupuesto_sin_iva"], df["presupuesto_con_iva"]
    ac = df["importe_adjudicacion_con_iva"]
    emerg = _es_emergencia(df)
    trl = np.where(df["tipo_contrato"] == "Obras", UMBRAL_OBRAS_TRLCSP, UMBRAL_OTROS_TRLCSP)
    iva = (imp <= um * 1.21) & (
        ((ps > 0) & (imp > ps * 1.05) & (imp <= pc * 1.005))
        | (((ac - imp).abs() < 0.01) & (pc / ps > 1.05))
    )
    return pd.DataFrame(
        {
            "S1_emergencia": emerg,
            "S2_magnitud": ~emerg & (imp >= 10 * um),
            "S3_iva": iva.fillna(False),
            "S4_tipo_obra": df["tipo_contrato"].ne("Obras")
            & df["objeto"].fillna("").str.contains(RE_OBRA_INICIO)
            & (imp < UMBRAL_OBRAS),
            "S5_pre_lcsp": _pre_lcsp(df) & (imp < trl),
            "S6_da54": _da54(df) & (imp <= UMBRAL_DA54),
            "S7_igual_umbral": (imp - um).abs() < 0.005,
        },
        index=df.index,
    )


def reglas_cerca(df: pd.DataFrame) -> pd.DataFrame:
    """Reglas de ``menor_cerca_umbral`` (True = la alerta se descarta). Necesita las
    columnas de ``rasgos_hermanos``."""
    acompanado = (
        (df["acum_mismo_nif"] >= df["umbral"])
        | (df["acum_similar"] >= df["umbral"])
        | df["objeto"].fillna("").str.contains(RE_FRACCION_TEMPORAL)
    )
    return pd.DataFrame(
        {
            "C1_emergencia": _es_emergencia(df),
            "C2_pre_lcsp": _pre_lcsp(df),
            "C3_da54": _da54(df),
            "C4_aislado": ~acompanado,
        },
        index=df.index,
    )


TIPO_REGLA = {
    "S7_igual_umbral": "opcional",
    "C4_aislado": "opcional",
    "F7_concentrado": "opcional",
    "V4_concentrado": "opcional",
}


def hermanos_todos(con: duckdb.DuckDBPyConnection, al: pd.DataFrame) -> pd.DataFrame:
    """``rasgos_hermanos`` para todas las alertas de ``al`` (con ``org``)."""
    allm = menores_de_organos(con, al["org"])
    nif = allm.drop_duplicates("id").set_index("id")["nif"]
    al = al.assign(nif=al["id"].map(nif))
    filas = []
    for org, g in al.groupby("org"):
        otros = allm[allm["org"] == org]
        for _, c in g.iterrows():
            filas.append({"id": c["id"], **rasgos_hermanos(c, otros)})
    return al.merge(pd.DataFrame(filas), on="id", how="left")


# =============================================================================
# Reglas propuestas: fraccionamiento_vinculadas
# =============================================================================
def reglas_vinculadas(al: pd.DataFrame, vent: pd.DataFrame) -> pd.DataFrame:
    """Reglas de ``fraccionamiento_vinculadas`` sobre todas sus alertas (``al``) y sus
    ventanas (``vent``, de ``ventanas_vinculadas``)."""
    imp_r = al["importe"].round(0)
    placsp = set(
        zip(
            al.loc[al["fuente"] == "placsp", "grupo_id"],
            al.loc[al["fuente"] == "placsp", "tipo_contrato"],
            pd.to_datetime(al.loc[al["fuente"] == "placsp", "fecha"]),
            imp_r[al["fuente"] == "placsp"],
            strict=True,
        )
    )
    dup = [
        f == "regcon" and (g, t, pd.Timestamp(d), i) in placsp
        for f, g, t, d, i in zip(
            al["fuente"], al["grupo_id"], al["tipo_contrato"], al["fecha"], imp_r, strict=True
        )
    ]
    conc = {}
    for aid, v in vent.groupby("alerta_id"):
        a = al.loc[al["id"] == aid].iloc[0]
        f = pd.Timestamp(a["fecha"])
        v = v.drop_duplicates("id")
        v30 = v[pd.to_datetime(v["fecha"]) >= f - pd.Timedelta(days=30)]
        um = a["umbral"]
        t0 = tokens(a["objeto"])
        sim = v[[jaccard(t0, tokens(o)) >= SIM_OBJETO for o in v["objeto"]]]
        conc[aid] = bool(
            (len(v30) >= 2 and v30["importe"].sum() >= um)
            or (v["importe"] >= 0.8 * um).sum() >= 2
            or (len(sim) >= 2 and sim["importe"].sum() >= um)
        )
    da54 = _da54(al) & (al["valor"] <= UMBRAL_DA54)
    return pd.DataFrame(
        {
            "V1_duplicado_fuentes": dup,
            "V2_da54": da54,
            "V3_emergencia": _es_emergencia(al),
            "V4_concentrado": ~al["id"].map(conc).fillna(False).astype(bool),
        },
        index=al.index,
    )


# =============================================================================
# Preparación completa, estimación y efecto de las reglas
# =============================================================================
def clave_muestra(fuente: str, contrato_id: str) -> str:
    return f"regcon:{contrato_id}" if fuente == "regcon" else clave(contrato_id)


def _descartes(flags: pd.DataFrame, opcionales: bool = True) -> pd.Series:
    cols = [c for c in flags.columns if opcionales or TIPO_REGLA.get(c) != "opcional"]
    return flags[cols].apply(lambda r: [c for c in cols if r[c]], axis=1)


def preparar(con: duckdb.DuckDBPyConnection | None = None) -> dict[str, Any]:
    """Alertas de cada indicador con las reglas que las descartan, y muestras clasificadas."""
    con = con or conectar()
    d = preparar_muestras(con)
    todos, muestras = d["alertas"], d["muestras"]
    reglas: dict[str, list[str]] = {}

    # fraccionamiento: etapas acumulativas (la regla es la primera etapa que la elimina)
    et = etapas_fraccionamiento(con)
    nombres = [n for n, _, _ in ETAPAS_FRACCIONAMIENTO]

    def primera(r: pd.Series) -> list[str]:
        for n in nombres[1:]:
            if not r[n]:
                return [n]
        return []

    et["reglas"] = et.apply(primera, axis=1)
    reglas["fraccionamiento"] = nombres[1:]
    todos["fraccionamiento"] = todos["fraccionamiento"].merge(et, on="id", how="left")

    # supera
    t = todos["menor_supera_umbral"]
    fs = reglas_supera(t)
    t["reglas"] = _descartes(fs)
    reglas["menor_supera_umbral"] = list(fs.columns)
    todos["menor_supera_umbral"] = pd.concat([t, fs], axis=1)

    # cerca (con los contratos «hermanos» de cada alerta)
    t = todos["menor_cerca_umbral"].copy()
    t["org"] = t["organo_id"].fillna(t["organo_nombre"])
    t = hermanos_todos(con, t)
    fc = reglas_cerca(t)
    t["reglas"] = _descartes(fc)
    reglas["menor_cerca_umbral"] = list(fc.columns)
    todos["menor_cerca_umbral"] = pd.concat([t, fc], axis=1)

    # vinculadas
    t = todos["fraccionamiento_vinculadas"]
    vv = ventanas_vinculadas(con, t)
    fv = reglas_vinculadas(t, vv)
    t["reglas"] = _descartes(fv)
    reglas["fraccionamiento_vinculadas"] = list(fv.columns)
    todos["fraccionamiento_vinculadas"] = pd.concat([t, fv], axis=1)

    for ind, m in muestras.items():
        tt = todos[ind]
        extra = [c for c in tt.columns if c not in m.columns or c in ("reglas",)]
        m = m.drop(columns=[c for c in ("reglas",) if c in m.columns])
        m = m.merge(
            tt[["id", "fuente", *[c for c in extra if c not in ("id", "fuente")]]],
            on=["id", "fuente"],
            how="left",
        )
        k = [clave_muestra(f, i) for f, i in zip(m["fuente"], m["id"], strict=True)]
        falta = sorted(set(k) - set(ETIQUETAS[ind]))
        if falta:
            raise KeyError(f"{ind}: casos de la muestra sin clasificar: {falta}")
        m["clave"] = k
        m["clase"] = [ETIQUETAS[ind][x][0] for x in k]
        m["causa"] = [ETIQUETAS[ind][x][1] for x in k]
        m["nota"] = [ETIQUETAS[ind][x][2] for x in k]
        muestras[ind] = m
    return {"todos": todos, "muestras": muestras, "reglas": reglas, "ventanas": d["ventanas"]}


def proporciones(m: pd.DataFrame, total: int, col: str = "clase") -> pd.DataFrame:
    """Proporción ponderada de cada valor de ``col`` (pesos = inversa de la fracción de
    muestreo del estrato), IC de Wilson sobre el tamaño efectivo de Kish y extrapolación."""
    w = m["peso"]
    n_eff = w.sum() ** 2 / (w**2).sum()
    filas = []
    valores = CLASES if col == "clase" else sorted(m[col].unique())
    for v in valores:
        sel = m[col] == v
        if not sel.any():
            continue
        p = float(w[sel].sum() / w.sum())
        lo, hi = wilson(p, n_eff)
        filas.append(
            {
                col: v,
                "n": int(sel.sum()),
                "pct": p,
                "ic_bajo": lo,
                "ic_alto": hi,
                "estimado": p * total,
                "est_bajo": lo * total,
                "est_alto": hi * total,
            }
        )
    out = pd.DataFrame(filas)
    out.attrs["n_eff"] = n_eff
    return out


def efecto_reglas(
    m: pd.DataFrame, todos: pd.DataFrame, reglas: list[str], secuencial: bool = False
) -> pd.DataFrame:
    """Por regla: alertas que descarta en la muestra (por clase) y en el total. Con
    ``secuencial`` cuenta solo las que no descartó una regla anterior."""
    filas = []
    ya_m = pd.Series(False, index=m.index)
    ya_t = pd.Series(False, index=todos.index)
    for r in reglas:
        en_m = m["reglas"].map(lambda lst, r=r: r in lst)
        en_t = todos["reglas"].map(lambda lst, r=r: r in lst)
        if secuencial:
            en_m, en_t = en_m & ~ya_m, en_t & ~ya_t
            ya_m, ya_t = ya_m | en_m, ya_t | en_t
        fila = {"regla": r, "tipo": TIPO_REGLA.get(r, "básica")}
        for c in CLASES:
            fila[f"m_{c}"] = int((en_m & (m["clase"] == c)).sum())
        fila["total_quita"] = int(en_t.sum())
        fila["total_quedan"] = int((~(ya_t if secuencial else en_t)).sum())
        filas.append(fila)
    for tipo in ("básica", "todas"):
        sel = [r for r in reglas if tipo == "todas" or TIPO_REGLA.get(r, "básica") == "básica"]
        en_m = m["reglas"].map(lambda lst, s=sel: any(x in s for x in lst))
        en_t = todos["reglas"].map(lambda lst, s=sel: any(x in s for x in lst))
        fila = {"regla": f"TODAS ({tipo})", "tipo": tipo}
        for c in CLASES:
            fila[f"m_{c}"] = int((en_m & (m["clase"] == c)).sum())
        fila["total_quita"] = int(en_t.sum())
        fila["total_quedan"] = int((~en_t).sum())
        filas.append(fila)
    return pd.DataFrame(filas)


def composicion_restante(m: pd.DataFrame, reglas: list[str]) -> pd.DataFrame:
    """Clases (ponderadas) de los casos de la muestra que sobreviven a ``reglas``."""
    queda = m[~m["reglas"].map(lambda lst: any(x in reglas for x in lst))]
    if queda.empty:
        return pd.DataFrame()
    w = queda.groupby("clase")["peso"].sum()
    return pd.DataFrame({"n": queda.groupby("clase").size(), "pct": w / w.sum()})


def errores_datos(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Cuantifica los errores de la fuente o del almacén que afectan a los menores."""
    q = lambda s: con.sql(s).fetchall()  # noqa: E731
    out: dict[str, Any] = {}
    out["menores"], out["organo_id_nulo"] = q(
        """SELECT count(*), count(*) FILTER (WHERE organo_id IS NULL)
           FROM contratos WHERE feed = 'menores'"""
    )[0]
    out["organo_id_nulo_hasta"] = q(
        """SELECT max(updated)::DATE FROM contratos
           WHERE feed = 'menores' AND organo_id IS NULL"""
    )[0][0]
    out["ayto_como_estatal"], out["ayto_como_autonomico"] = q(
        """SELECT count(*) FILTER (WHERE ambito = 'estatal_en_cv'),
                  count(*) FILTER (WHERE ambito = 'autonomica')
           FROM contratos
           WHERE regexp_matches(organo_nombre, 'Ayuntamiento|Ajuntament|Alcald')"""
    )[0]
    out["magnitud_10x"] = q(
        f"""SELECT count(*), sum(coalesce(importe_adjudicacion_sin_iva, presupuesto_sin_iva))
            FROM contratos WHERE feed = 'menores'
              AND tipo_contrato IN ('Obras', 'Servicios', 'Suministros')
              AND coalesce(tramitacion_code, '') <> '3'
              AND NOT (regexp_matches(coalesce(objeto, ''), '{RE_EMERGENCIA_SQL}')
                       AND NOT regexp_matches(coalesce(objeto, ''), '{RE_NO_EMERGENCIA_SQL}'))
              AND coalesce(importe_adjudicacion_sin_iva, presupuesto_sin_iva)
                  >= 10 * CASE WHEN tipo_contrato = 'Obras' THEN 40000 ELSE 15000 END"""
    )[0]
    out["republicados"] = q(
        """WITH m AS (
             SELECT c.id, coalesce(c.organo_id, c.organo_nombre) AS org, c.expediente,
                    c.importe_adjudicacion_sin_iva AS imp, c.fecha_ref AS f, c.updated,
                    a.adjudicatario_nif AS nif
             FROM contratos c JOIN adjudicaciones a ON a.contrato_id = c.id
             WHERE c.feed = 'menores' AND c.importe_adjudicacion_sin_iva > 0)
           SELECT count(DISTINCT a.id), sum(a.imp)
           FROM m a JOIN m b ON a.org = b.org AND a.nif = b.nif AND a.imp = b.imp
                AND a.f = b.f AND a.id <> b.id
           WHERE (starts_with(b.expediente, a.expediente)
                  OR starts_with(a.expediente, b.expediente))
             AND (b.updated > a.updated OR (b.updated = a.updated AND b.id > a.id))"""
    )[0]
    out["iva_igual"] = q(
        """SELECT count(*) FILTER (WHERE abs(presupuesto_con_iva - presupuesto_sin_iva) < 0.01),
                  count(*)
           FROM contratos WHERE feed = 'menores' AND presupuesto_sin_iva > 0"""
    )[0]
    out["filas_fraccionamiento"] = q(
        """SELECT count(*), count(DISTINCT contrato_id) FROM alertas_contratos
           WHERE indicador = 'fraccionamiento'"""
    )[0]
    return out


COLUMNAS_CSV = (
    "indicador",
    "clave",
    "id",
    "fuente",
    "link",
    "estrato",
    "peso",
    "tipo_organo",
    "organo_nombre",
    "objeto",
    "tipo_contrato",
    "fecha_ref",
    "importe",
    "valor",
    "umbral",
    "presupuesto_sin_iva",
    "presupuesto_con_iva",
    "importe_adjudicacion_con_iva",
    "tramitacion_code",
    "n_versiones",
    "iva_presupuesto",
    "n_ventana",
    "organos_ventana",
    "sim_max",
    "n_mismo_nif",
    "acum_mismo_nif",
    "acum_similar",
    "grupo_id",
    "empresas_en_ventana",
    "clase",
    "causa",
    "nota",
    "reglas",
)


def main() -> None:
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)
    con = conectar()
    r = preparar(con)
    partes = []
    for ind in INDICADORES:
        m, t = r["muestras"][ind], r["todos"][ind]
        print(f"\n=== {ind}: {len(t)} alertas (contratos), muestra {len(m)} ===")
        pc = proporciones(m, len(t))
        print(f"n efectivo {pc.attrs['n_eff']:.0f}")
        print(pc.round(3).to_string(index=False))
        print(proporciones(m, len(t), "causa").round(3).to_string(index=False))
        print("Reglas (independientes):")
        print(efecto_reglas(m, t, r["reglas"][ind]).to_string(index=False))
        print("Reglas en orden:")
        print(efecto_reglas(m, t, r["reglas"][ind], secuencial=True).to_string(index=False))
        basicas = [x for x in r["reglas"][ind] if TIPO_REGLA.get(x) != "opcional"]
        print("Composición de la muestra que queda tras las reglas básicas / todas:")
        print(composicion_restante(m, basicas).round(3).to_string())
        print(composicion_restante(m, r["reglas"][ind]).round(3).to_string())
        per = t["objeto"].fillna("").str.contains(RE_PERIODICO)
        print(f"Objetos de suministro periódico (energía, combustible, postal...): {per.sum()}")
        mm = m.copy()
        for c in COLUMNAS_CSV:
            if c not in mm.columns:
                mm[c] = None
        partes.append(mm[list(COLUMNAS_CSV)])
    out = pd.concat(partes, ignore_index=True)
    out["objeto"] = out["objeto"].fillna("").str.split().str.join(" ")
    out["reglas"] = out["reglas"].map(lambda x: ";".join(x) if isinstance(x, list) else "")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(SALIDA, index=False)
    print(f"\nMuestra clasificada: {SALIDA} ({len(out)} casos)")
    print("\nErrores de datos:")
    for k, v in errores_datos(con).items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
