"""Revisión manual de los indicadores de procedimiento: ``oferta_unica``,
``negociado_sin_publicidad`` y ``emergencia``.

Los tres indicadores (``analysis/indicadores/contratos.py``) se basan en códigos de PLACSP
(procedimiento, tramitación y nº de ofertas). Este módulo:

1. Extrae, para cada indicador, una muestra estratificada y reproducible de sus alertas
   (tipo de órgano × periodo × tamaño, más los contratos de mayor importe con certeza).
2. Calcula, a partir de la entrada completa de PLACSP (última versión de cada ``id``), los
   rasgos que explican el patrón: sistema de contratación (acuerdo marco, SDA), ofertas
   mínima y máxima, lotes y resultados desiertos, objeto (DANA, COVID, exclusividad,
   espectáculos, licitación desierta previa...), y el registro paralelo de la Generalitat
   (REGCON), que repite procedimiento, tramitación y nº de licitadores.
3. Une la clasificación manual de cada caso (``ETIQUETAS``) en cuatro clases
   (``señal_plausible``, ``legitimo_explicable``, ``artefacto_datos``, ``indeterminado``) y
   una subcausa, y estima su proporción en el total de alertas con IC de Wilson.
4. Evalúa las reglas de depuración propuestas (``REGLAS``) en la muestra y en el total, y
   revisa una muestra aleatoria de 15 alertas de las que sobreviven a las reglas básicas
   (``ETIQUETAS_RESIDUAL``) para medir cuántas señales quedan.

Escribe ``data/raw/revisiones/procedimientos_muestra.csv``. Resultados en
``docs/analisis/revision_procedimientos.md``.

Uso:  uv run python -m analysis.revision_procedimientos
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
from collections import defaultdict
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from analysis.revision_sobre_presupuesto import (
    _instante,
    clave,
    conectar,
    tipo_organo,
    wilson,
)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "placsp" / "cv"
SALIDA = ROOT / "data" / "raw" / "revisiones" / "procedimientos_muestra.csv"

INDICADORES = ("oferta_unica", "negociado_sin_publicidad", "emergencia")
SEMILLA = 20261211
N_MUESTRA = 45
N_MAYORES = 8  # contratos de mayor importe incluidos con certeza en cada indicador
CORTE_PERIODO = date(2023, 7, 1)  # cambio de gobierno autonómico (objetivo del observatorio)
CLASES = ("señal_plausible", "legitimo_explicable", "artefacto_datos", "indeterminado")

# Inicio de la emergencia por la DANA (29-10-2024) y del estado de alarma por la COVID.
INICIO_DANA = date(2024, 10, 29)
INICIO_COVID = date(2020, 3, 1)
INICIO_ALARMA, FIN_ALARMA = date(2020, 3, 14), date(2020, 6, 21)  # primer estado de alarma
FIN_COVID = date(2022, 6, 30)

# ContractingSystemCode (CODICE): 1 establece acuerdo marco, 2 establece SDA,
# 3 basado en acuerdo marco, 4 basado en SDA.
SISTEMA = {"0": "ninguno", "1": "AM", "2": "SDA", "3": "basado_AM", "4": "basado_SDA"}

RE_DANA = re.compile(
    r"\bdana\b|riada|inundaci|inundad|\bavenida|\btemporal de lluvia|29 de octubre|"
    r"29 d.octubre|depresi[oó]n aislada|barranc|crecida|\bdesbord|lluvias torrenciales|"
    r"pluges|episodio de lluvias|fenómenos meteorol|tempestad",
    re.IGNORECASE,
)
RE_COVID = re.compile(
    r"covid|coronavirus|sars.?cov|pandemia|mascarilla|\bepi'?s\b|equipos? de protecci[oó]n|"
    r"hidroalcoh|respirador|\bpcr\b|ant[ií]geno|vacun|estado de alarma|papeal|"
    r"material sanitario de protecci|guantes de nitrilo|batas|hospital de campaña",
    re.IGNORECASE,
)
RE_OTRA_EMERGENCIA = re.compile(
    r"incendi|derrumb|desprendim|hundimient|socav|\bgloria\b|filomena|sequ[ií]a|"
    r"averi|aver[ií]a|rotura|colapso|ruina|da[ñn]os|urgente|seguridad de las personas|"
    r"refugiad|ucrania|desalojo|riesgo inminente|estabilizaci|apuntalam|reparaci[oó]n urgente|"
    r"emergencia|emerg[eè]ncia|plaga|picudo|mosquito|vector|terremoto|sism|xylella|"
    r"temporal|viento|granizo|nevada|ola de calor|reparaci",
    re.IGNORECASE,
)
RE_EXCLUSIVIDAD = re.compile(
    r"exclusiv|[uú]nic[oa] (proveedor|fabricante|distribuidor)|derechos? exclusiv|"
    r"propiedad intelectual|propiedad industrial|patente|168\.?\s*a\)?\.?\s*2|"
    r"razones t[eé]cnicas|fabricante|distribuidor oficial|titular de los derechos",
    re.IGNORECASE,
)
RE_ARTISTICO = re.compile(
    r"actuaci[oó]n(?:es)? (?:musical|art[ií]stic|del grupo|de la orquesta|de)|\bconcierto de\b|"
    r"espect[aá]culo|orquesta|grupo musical|\bartista|obra de arte|representaci[oó]n "
    r"(?:teatral|de)|actuaci[oó]|\bgira\b|festival|cantante|\bmusical\b|teatro|"
    r"\bdj\b|disco m[oó]vil|charanga|banda de m[uú]sica|cachet|exposici[oó]n|escultura|"
    r"exhibici[oó]n|esc[eé]nic",
    re.IGNORECASE,
)
RE_MEDICAMENTO = re.compile(
    r"medicament|f[aá]rmaco|especialidad(?:es)? farmac|principio activo|inmunoterap|"
    r"\bvacuna|oncol|antirretrov|biol[oó]gico|hemoderiv|nutrici[oó]n (?:enteral|parenteral)|"
    r"\bmg\b|viales?|jeringa precargada|anticuerpo|\bmab\b|mab\b",
    re.IGNORECASE,
)
RE_SOFTWARE = re.compile(
    r"licencias?|software|aplicaci[oó]n inform|programa inform|mantenimiento (?:del |de la |de "
    r"los |)(?:sistema|aplicaci|programa|plataforma|equipos?|equipamiento|licencia)|"
    r"soporte|actualizaci[oó]n de (?:la |los )?(?:licencia|versi)|suscripci",
    re.IGNORECASE,
)
RE_LICENCIA = re.compile(
    r"licencia|derechos? de uso|suscripci[oó]n|"
    r"mantenimiento\b(?:\W+\w+){0,6}?\W+(?:aplicaci|app\b|programa|software|m[oó]dulo|"
    r"plataforma|sistema de (?:informaci|gesti)|soluci[oó]n)",
    re.IGNORECASE,
)
RE_DESIERTA = re.compile(
    r"desiert|desert|sin ofertas|ninguna oferta|no se present|sin licitadores|"
    r"ofertas? (?:inadecuad|irregular|inaceptabl)|168\.?\s*a\)?\.?\s*1",
    re.IGNORECASE,
)
RE_CONTINUIDAD = re.compile(
    r"continuidad|hasta la (?:nueva )?adjudicaci|hasta (?:la )?formalizaci|"
    r"mientras se tramit|transitori|puente|nuevo contrato|nueva licitaci|"
    r"prestaci[oó]n del servicio hasta|tr[aá]mite de licitaci",
    re.IGNORECASE,
)
RE_COMPLEMENTARIO = re.compile(
    r"complementari|adicional|ampliaci[oó]n|repetici[oó]n|similares|reposici[oó]n de piezas",
    re.IGNORECASE,
)
# Contratos basados en un acuerdo marco (o adhesiones) que PLACSP publica con el procedimiento
# del acuerdo (abierto) o como negociado sin publicidad.
RE_BASADO_AM = re.compile(
    r"basad[oa]s? en (?:el |un |l.|)(?:acuerdo marco|acord marc|a\.\s?m\.|am\b)|"
    r"contrato basado|derivado del? (?:acuerdo marco|am\b)|acord marc|"
    r"adhesi[oó]n (?:espec[ií]fica )?al acuerdo marco|\bAM\s?\d|\bAMS\s?\d|central de compras|"
    r"central de contrataci[oó]n",
    re.IGNORECASE,
)
RE_SDA = re.compile(r"sistema din[aá]mico|\bSDA\b", re.IGNORECASE)
RE_PRORROGA = re.compile(
    r"^\W*pr[oò]rr?[oó]ga|pr[oò]rroga (?:primera|segunda|tercera|cuarta|[uú]nica|del contrato|"
    r"n\.?[ºo°])|\.\s*pr[oò]rroga|continuidad del servicio|resoluci[oó]n de continuidad",
    re.IGNORECASE,
)
RE_MENCIONA_EMERGENCIA = re.compile(
    r"emerg|urgen|covid|coronav|\bdana\b|riada|cat[aá]strof|estado de alarma|pandemia|"
    r"art(?:[íi]culo|\.)?\s*120|ciberataque|incendi|inundaci|derrumb|temporal|plaga",
    re.IGNORECASE,
)
# Emergencia usada para dar continuidad a un servicio ordinario o para servicios previsibles
RE_EMERGENCIA_CONTINUIDAD = re.compile(
    r"en tr[aá]mite (?:la |el )?(?:adjudicaci|licitaci|nuevo)|no (?:poder|puede|se puede) "
    r"suspender|continuidad|hasta la (?:nueva )?adjudicaci|finalizaci[oó]n del contrato|"
    r"vencimiento|servicio esencial|expirad|caducad|reversi[oó]n|actualmente presta",
    re.IGNORECASE,
)
RE_SERVICIO_RECURRENTE = re.compile(
    r"transporte (?:regular )?de viajeros|servicio p[uú]blico de transporte|socorrismo|"
    r"salvamento|transporte p[uú]blico|campa[ñn]a (?:de )?(?:publicidad|informativa|"
    r"institucional|divulgativa|\d{4})|publicidad|difusi[oó]n|desratizaci",
    re.IGNORECASE,
)
RE_INMUEBLE = re.compile(
    r"arrendamiento (?:de(?:l)? )?(?:local|inmueble|nave|edificio|vivienda|solar|parcela|"
    r"terreno|oficina)|adquisici[oó]n (?:directa )?(?:de(?:l)? )?(?:terreno|inmueble|solar|"
    r"parcela|finca|local|edificio)",
    re.IGNORECASE,
)
RE_MOTIVO_TECNICO = re.compile(
    r"propiedad tecnol|especificidad t[eé]cnica|raz[oó]n(?:es)? t[eé]cnicas|"
    r"compatib|servicio t[eé]cnico oficial|exclusiv",
    re.IGNORECASE,
)
RE_AL_ALZA = re.compile(
    r"\b(canon|enajenaci|alienaci|subasta|subhasta|venta de|aprovechamiento|aprofitament|"
    r"explotaci[oó]n\b(?:\W+\w+){0,6}?\W+(?:bar|barras?|cafeter[ií]a|quiosco|kiosco|"
    r"m[aáà]quinas|cantina|restaurante|chiringuito)|autorizaci[oó]n(?:es)? demanial|"
    r"concesi[oó]n (?:demanial|administrativa)|uso privativo|dominio p[uú]blico)",
    re.IGNORECASE,
)


# =============================================================================
# Carga
# =============================================================================
def cargar_alertas(con: duckdb.DuckDBPyConnection, indicador: str) -> pd.DataFrame:
    """Alertas de ``indicador`` con los campos del contrato y, si lo hay, su registro en
    REGCON (enlazado por la URL de PLACSP)."""
    return con.sql(
        f"""WITH r AS (
              SELECT url_placsp, any_value(procedimiento) AS regcon_procedimiento,
                     any_value(tipo_tramitacion) AS regcon_tramitacion,
                     max(try_cast(num_licitadores AS INT)) AS regcon_licitadores,
                     bool_or(dana) AS regcon_dana
              FROM regcon WHERE url_placsp IS NOT NULL GROUP BY 1),
            md AS (SELECT DISTINCT codigo_ine FROM municipios_dana)
            SELECT c.id, c.feed, c.link, c.organo_nombre, c.organo_id, c.organo_jerarquia,
                   c.ambito, c.administracion, c.objeto, c.tipo_contrato, c.procedimiento,
                   c.tramitacion_code, c.cpv_principal, c.presupuesto_sin_iva,
                   c.valor_estimado, c.importe_adjudicacion_sin_iva, c.n_ofertas_min,
                   c.n_ofertas_max, c.n_lotes, c.n_resultados, c.n_adjudicatarios,
                   c.fecha_publicacion, c.fecha_adjudicacion, c.fecha_ref, c.estado,
                   r.regcon_procedimiento, r.regcon_tramitacion, r.regcon_licitadores,
                   r.regcon_dana, md.codigo_ine IS NOT NULL AS municipio_dana
            FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
            LEFT JOIN r ON r.url_placsp = c.link
            LEFT JOIN md ON md.codigo_ine = c.codigo_ine
            WHERE a.indicador = '{indicador}'
            ORDER BY c.id"""
    ).df()


def _id_de_linea(line: str) -> str | None:
    i = line.find('"id": "')
    if i < 0:
        return None
    j = line.find('"', i + 7)
    return line[i + 7 : j]


def cargar_entradas(ids: set[str], raw_dir: Path = RAW) -> dict[str, dict[str, Any]]:
    """Última versión (por instante de ``updated``) y nº de versiones de cada entrada de
    ``ids`` en los feeds de licitaciones y menores. Guarda también procedimiento y tramitación
    de las versiones anteriores para detectar cambios de código."""
    vers: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in sorted(raw_dir.glob("*/*.jsonl.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                if _id_de_linea(line) not in ids:
                    continue
                e = json.loads(line)
                vers[e["id"]].append(e)
    out = {}
    for k, v in vers.items():
        v.sort(key=_instante)
        e = dict(v[-1])
        e["_n_versiones"] = len(v)
        e["_procedimientos"] = sorted({x.get("procedimiento") or "" for x in v})
        e["_tramitaciones"] = sorted({x.get("tramitacion_code") or "" for x in v})
        e["_ofertas_hist"] = sorted(
            {r.get("n_ofertas") for x in v for r in x.get("resultados") or []} - {None}
        )
        out[k] = e
    return out


def cargar_desiertas(raw_dir: Path = RAW / "licitaciones") -> set[str]:
    """Ids de las licitaciones cuya última versión tiene algún resultado desierto (códigos
    3, 6 y 7 de TenderResultCode)."""
    ultimas: dict[str, dict[str, Any]] = {}
    for f in sorted(raw_dir.glob("*.jsonl.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                if not re.search(r'"resultado_code": "[367]"', line):
                    continue
                e = json.loads(line)
                prev = ultimas.get(e["id"])
                if prev is None or _instante(e) >= _instante(prev):
                    ultimas[e["id"]] = e
    return {
        k
        for k, e in ultimas.items()
        if {r.get("resultado_code") for r in e.get("resultados") or []} & {"3", "6", "7"}
    }


def cargar_licitaciones(
    con: duckdb.DuckDBPyConnection, desiertas: set[str]
) -> dict[str, list[dict[str, Any]]]:
    """Licitaciones con publicidad (abierto, simplificado, restringido, con negociación) por
    órgano: fecha de publicación, palabras del objeto y si quedó desierta. Sirven para
    detectar negociados sin publicidad tras una licitación fallida (art. 168.a.1 LCSP)."""
    df = con.sql(
        """SELECT id, coalesce(organo_id, organo_nif, organo_nombre) AS organo,
                  objeto, coalesce(fecha_publicacion, fecha_ref) AS fecha,
                  n_ofertas_max, importe_adjudicacion_sin_iva
           FROM contratos
           WHERE feed = 'licitaciones'
             AND procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido',
                                   'Negociado con publicidad', 'Licitación con negociación')"""
    ).df()
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in df.itertuples(index=False):
        out[r.organo].append(
            {
                "id": r.id,
                "fecha": _fecha(r.fecha),
                "palabras": _palabras(r.objeto),
                # desierta: resultado desierto o sin adjudicación registrada
                "desierta": r.id in desiertas or pd.isna(r.importe_adjudicacion_sin_iva),
            }
        )
    return out


def _palabras(texto: str | None) -> set[str]:
    return {w for w in re.findall(r"\w+", (texto or "").lower()) if len(w) >= 4 and not w.isdigit()}


# =============================================================================
# Estratos y muestra
# =============================================================================
def estratos(al: pd.DataFrame) -> pd.DataFrame:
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
    al["periodo"] = np.where(
        pd.to_datetime(al["fecha_ref"]).dt.date >= CORTE_PERIODO, "desde_jul2023", "hasta_jun2023"
    )
    importe = al["importe_adjudicacion_sin_iva"].fillna(al["presupuesto_sin_iva"]).fillna(0)
    al["importe_alerta"] = importe
    al["tamano"] = np.where(importe >= importe.median(), "grande", "pequeño")
    rk = importe.rank(ascending=False, method="first")
    al["top"] = rk <= N_MAYORES
    al["estrato"] = np.where(
        al["top"],
        f"top{N_MAYORES}",
        al["tipo_organo"] + " | " + al["periodo"] + " | " + al["tamano"],
    )
    return al


def muestra(al: pd.DataFrame, n: int = N_MUESTRA, semilla: int = SEMILLA) -> pd.DataFrame:
    """Muestra estratificada: los ``N_MAYORES`` de mayor importe con certeza y el resto
    repartido entre estratos de forma proporcional, con al menos uno por estrato (dos si
    tiene 20 o más). ``peso`` = tamaño del estrato / casos muestreados del estrato."""
    al = estratos(al)
    rng = np.random.default_rng(semilla)
    resto = al[~al["top"]]
    tam = resto.groupby("estrato").size().sort_index()
    cupo = n - int(al["top"].sum())
    asig = {e: (2 if k >= 20 else 1) for e, k in tam.items()}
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
    return pd.concat(partes, ignore_index=True)


# =============================================================================
# Rasgos de la entrada completa
# =============================================================================
def _fecha(x: Any) -> date | None:
    if x is None or (not isinstance(x, (str, list)) and pd.isna(x)):
        return None
    try:
        t = pd.Timestamp(str(x)[:10])
    except ValueError:
        return None
    return None if pd.isna(t) else t.date()


def licitacion_previa(
    e: dict[str, Any], previas: dict[str, list[dict[str, Any]]], dias: int = 455
) -> dict[str, Any] | None:
    """Licitación con publicidad del mismo órgano publicada en los ``dias`` anteriores (15
    meses) con objeto parecido: al menos 3 palabras de 4+ letras en común y que cubran el 60 %
    del objeto más corto. Se prefiere la que quedó desierta y, después, la más parecida."""
    o = e.get("organo") or {}
    org = o.get("id_plataforma") or o.get("nif") or o.get("nombre") or ""
    f = _fecha(e.get("fecha_adjudicacion")) or _fecha(e.get("fecha_publicacion"))
    if not org or f is None:
        return None
    pal = _palabras(e.get("objeto"))
    if len(pal) < 2:
        return None
    mejor = None
    for d in previas.get(org, []):
        if d["id"] == e["id"] or d["fecha"] is None or not (0 <= (f - d["fecha"]).days <= dias):
            continue
        comunes = len(pal & d["palabras"])
        j = comunes / max(1, min(len(pal), len(d["palabras"])))
        if comunes < 3 or j < 0.6:
            continue
        clave_orden = (d["desierta"], j)
        if mejor is None or clave_orden > (mejor["desierta"], mejor["jaccard"]):
            mejor = {**d, "jaccard": round(j, 2)}
    return mejor


def rasgos(e: dict[str, Any], previas: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Rasgos de la última versión de una entrada PLACSP útiles para los tres indicadores."""
    res = e.get("resultados") or []
    adj = [r for r in res if r.get("adjudicatarios")]
    cods = [r.get("resultado_code") for r in res]
    lotes_res = {r.get("lote") or "_" for r in res}
    lotes_desiertos = {
        r.get("lote") or "_" for r in res if r.get("resultado_code") in ("3", "4", "5", "6", "7")
    }
    ofertas = [r.get("n_ofertas") for r in adj]
    # oferta mínima ≠ máxima con «1 oferta»: hubo al menos dos ofertas
    incoherente = any(
        r.get("n_ofertas") == 1
        and r.get("oferta_minima")
        and r.get("oferta_maxima")
        and abs(r["oferta_maxima"] - r["oferta_minima"]) > 0.01 * r["oferta_maxima"]
        for r in adj
    )
    nifs_por_lote: dict[str, set[str]] = defaultdict(set)
    for r in adj:
        for a in r["adjudicatarios"]:
            nifs_por_lote[r.get("lote") or "_"].add(a.get("nif_norm") or a.get("nombre") or "")
    texto = " ".join(str(e.get(k) or "") for k in ("objeto", "titulo"))
    motivos = " ".join(str(r.get("motivo") or "") for r in res)
    f = _fecha(e.get("fecha_adjudicacion")) or _fecha(e.get("fecha_publicacion"))
    if f is None:
        f = _fecha(e.get("updated"))
    cpv = e.get("cpv") or []
    todo = f"{texto} {motivos}"
    lp = (
        licitacion_previa(e, previas)
        if e.get("procedimiento") == "Negociado sin publicidad"
        else None
    )
    return {
        "fecha": f,
        "sistema": SISTEMA.get(e.get("sistema_contratacion_code") or "", "—"),
        "n_versiones": e.get("_n_versiones"),
        "procedimientos_hist": ";".join(e.get("_procedimientos") or []),
        "tramitaciones_hist": ";".join(e.get("_tramitaciones") or []),
        "ofertas_hist": ";".join(str(x) for x in e.get("_ofertas_hist") or []),
        "resultados_codes": ";".join(sorted({c or "" for c in cods})),
        "n_lotes_resultado": len(lotes_res) if res else 0,
        "n_lotes_desiertos": len(lotes_desiertos),
        "ofertas_por_resultado": ";".join(str(x) for x in ofertas),
        "oferta_minima": min(
            (r["oferta_minima"] for r in adj if r.get("oferta_minima")), default=None
        ),
        "oferta_maxima": max(
            (r["oferta_maxima"] for r in adj if r.get("oferta_maxima")), default=None
        ),
        "ofertas_incoherentes": incoherente,
        "varios_adjudicatarios_lote": any(len(v) > 1 for v in nifs_por_lote.values()),
        "n_adjudicatarios_distintos": len(set().union(*nifs_por_lote.values()))
        if nifs_por_lote
        else 0,
        "cpv": ";".join(cpv[:3]),
        "cpv_sanitario": any(c.startswith("33") for c in cpv),
        "cpv_medicamento": any(c.startswith("336") for c in cpv),
        "dana_texto": bool(RE_DANA.search(todo)),
        "dana_fecha": f is not None and f >= INICIO_DANA,
        "covid_texto": bool(RE_COVID.search(todo)),
        "covid_fecha": f is not None and INICIO_COVID <= f <= FIN_COVID,
        "otra_emergencia_texto": bool(RE_OTRA_EMERGENCIA.search(texto)),
        "exclusividad_texto": bool(RE_EXCLUSIVIDAD.search(texto + " " + motivos)),
        "artistico_texto": bool(RE_ARTISTICO.search(texto)),
        "medicamento_texto": bool(RE_MEDICAMENTO.search(texto)),
        "software_texto": bool(RE_SOFTWARE.search(texto)),
        "licencia_texto": bool(RE_LICENCIA.search(texto)),
        "desierta_texto": bool(RE_DESIERTA.search(texto + " " + motivos)),
        "continuidad_texto": bool(RE_CONTINUIDAD.search(texto)),
        "complementario_texto": bool(RE_COMPLEMENTARIO.search(texto)),
        "al_alza_texto": bool(RE_AL_ALZA.search(texto))
        or e.get("tipo_contrato") in ("Patrimonial", "Administrativo especial"),
        "basado_am_texto": bool(RE_BASADO_AM.search(texto)),
        "sda_texto": bool(RE_SDA.search(texto)),
        "prorroga_texto": bool(RE_PRORROGA.search(texto) or RE_PRORROGA.search(motivos)),
        "menciona_emergencia": bool(RE_MENCIONA_EMERGENCIA.search(todo)),
        "emergencia_continuidad": bool(RE_EMERGENCIA_CONTINUIDAD.search(todo))
        or bool(RE_SERVICIO_RECURRENTE.search(texto))
        or e.get("tipo_contrato") in ("Concesión de Servicios", "Gestión de Servicios Públicos"),
        "dias_desde_dana": (f - INICIO_DANA).days if f and f >= INICIO_DANA else None,
        "covid_alarma": f is not None and INICIO_ALARMA <= f <= FIN_ALARMA,
        "licitacion_previa": lp["id"] if lp else None,
        "licitacion_previa_desierta": bool(lp and lp["desierta"]),
        "licitacion_previa_jaccard": lp["jaccard"] if lp else None,
        "motivos": motivos.strip()[:200] or None,
        "duracion": f"{e.get('duracion') or ''} {e.get('duracion_unidad') or ''}".strip(),
        "titulo": e.get("titulo"),
    }


# =============================================================================
# Reglas de depuración propuestas
# =============================================================================
# Cada regla recibe una alerta (campos del contrato + rasgos) y devuelve True si la alerta
# debería descartarse o reclasificarse. ``sql`` es su traducción aproximada para
# ``analysis/indicadores/contratos.py`` (las columnas marcadas con * habría que añadirlas a
# ``contratos``).
def _b(x: Any) -> bool:
    return bool(x) and not (isinstance(x, float) and math.isnan(x))


def _dias(x: Any) -> float:
    return -1.0 if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


def _regcon_acuerdo(r: dict[str, Any]) -> bool:
    p = r.get("regcon_procedimiento")
    return isinstance(p, str) and bool(re.search(r"acuerdo marco|sistema din", p, re.I))


Regla = tuple[str, str, Callable[[dict[str, Any]], bool], str]

# Subindicador propuesto: emergencia para un servicio ordinario o previsible (continuidad
# mientras se licita, reversión de concesiones, transporte de viajeros, socorrismo,
# campañas...). Las reglas EM1 y EM2 no la descartan: se prioriza.
PRIORIZA_EMERGENCIA = "emergencia_continuidad"

REGLAS: dict[str, list[Regla]] = {
    "oferta_unica": [
        (
            "OU1_basado_acuerdo_marco",
            "artefacto",
            lambda r: (
                (r["sistema"] == "basado_AM" or _b(r["basado_am_texto"]))
                and r["sistema"] != "basado_SDA"
                and not _b(r["sda_texto"])
            ),
            "(sistema_contratacion_code* = '3' OR regexp_matches(objeto, RE_BASADO_AM, 'i')) "
            "AND sistema_contratacion_code* IS DISTINCT FROM '4'",
        ),
        (
            "OU2_al_alza",
            "legitimo",
            lambda r: r["tipo_contrato"] == "Patrimonial" or _b(r["al_alza_texto"]),
            "tipo_contrato IN ('Patrimonial', 'Administrativo especial') "
            "OR regexp_matches(objeto, RE_AL_ALZA_SQL, 'i')",
        ),
        (
            "OU3_prorroga_continuidad",
            "artefacto",
            lambda r: _b(r["prorroga_texto"]),
            "regexp_matches(objeto, RE_PRORROGA, 'i')",
        ),
        (
            "OU4_medicamento",
            "legitimo",
            lambda r: _b(r["cpv_medicamento"]),
            "cpv_principal LIKE '336%'",
        ),
    ],
    "negociado_sin_publicidad": [
        (
            "NSP1_emergencia",
            "duplicado",
            lambda r: r["tramitacion_code"] == "3",
            "tramitacion_code IS DISTINCT FROM '3'  -- ya la cuenta el indicador emergencia",
        ),
        (
            "NSP2_basado_acuerdo_marco",
            "artefacto",
            lambda r: r["sistema"] == "basado_AM" or _b(r["basado_am_texto"]) or _regcon_acuerdo(r),
            "sistema_contratacion_code* = '3' OR regexp_matches(objeto, RE_BASADO_AM, 'i')",
        ),
        (
            "NSP3_artistico",
            "legitimo",
            lambda r: (
                _b(r["artistico_texto"])
                or str(r["cpv_principal"] or "").startswith(("92312", "92311", "9236"))
            ),
            "regexp_matches(objeto, RE_ARTISTICO, 'i') OR cpv_principal LIKE '92312%' ...",
        ),
        (
            "NSP4_exclusividad",
            "legitimo",
            lambda r: (
                _b(r["exclusividad_texto"]) or _b(r["cpv_medicamento"]) or _b(r["licencia_texto"])
            ),
            "regexp_matches(objeto || motivo_resultado*, RE_EXCLUSIVIDAD, 'i') "
            "OR regexp_matches(objeto, RE_LICENCIA, 'i') OR cpv_principal LIKE '336%'",
        ),
        (
            "NSP5_licitacion_desierta",
            "legitimo",
            lambda r: _b(r["licitacion_previa_desierta"]) or _b(r["desierta_texto"]),
            "EXISTS (licitación del mismo órgano, 0–15 meses antes, objeto parecido, sin "
            "adjudicar o desierta)",
        ),
        # Opcionales: propuestas tras revisar las alertas que sobreviven a las básicas.
        (
            "NSP6_patrimonial",
            "opcional",
            lambda r: (
                r["tipo_contrato"] == "Patrimonial"
                or _b(r["al_alza_texto"])
                or bool(RE_INMUEBLE.search(str(r["objeto"] or "")))
            ),
            "tipo_contrato = 'Patrimonial' OR regexp_matches(objeto, RE_AL_ALZA_SQL || "
            "RE_INMUEBLE, 'i')  -- arrendamientos y compras de inmuebles: fuera de la LCSP",
        ),
        (
            "NSP8_prorroga",
            "opcional",
            lambda r: _b(r["prorroga_texto"]),
            "regexp_matches(objeto, RE_PRORROGA, 'i')  -- prórrogas publicadas como contrato",
        ),
        (
            "NSP7_motivo_tecnico",
            "opcional",
            lambda r: bool(RE_MOTIVO_TECNICO.search(str(r["motivos"] or ""))),
            "regexp_matches(motivo_resultado*, RE_MOTIVO_TECNICO, 'i')",
        ),
    ],
    "emergencia": [
        (
            "EM1_dana",
            "legitimo",
            lambda r: (
                (_b(r["dana_texto"]) or r.get("regcon_dana") is True or _b(r["municipio_dana"]))
                and 0 <= _dias(r["dias_desde_dana"]) <= 180
                and not _b(r[PRIORIZA_EMERGENCIA])
            ),
            "(regexp_matches(objeto, RE_DANA, 'i') OR codigo_ine IN (SELECT codigo_ine FROM "
            "municipios_dana)) AND fecha_ref BETWEEN '2024-10-29' AND DATE '2024-10-29' + 180"
            "  -- las posteriores se priorizan",
        ),
        (
            "EM2_covid",
            "legitimo",
            lambda r: (
                ((_b(r["covid_texto"]) and _b(r["covid_fecha"])) or _b(r["covid_alarma"]))
                and not _b(r[PRIORIZA_EMERGENCIA])
            ),
            "((regexp_matches(objeto || motivo*, RE_COVID, 'i') AND fecha_ref BETWEEN "
            "'2020-03-01' AND '2022-06-30') OR fecha_ref BETWEEN '2020-03-14' AND '2020-06-21')",
        ),
        (
            "EM3_menor_sin_motivo",
            "artefacto",
            lambda r: r["feed"] == "menores" and not _b(r["menciona_emergencia"]),
            "feed = 'menores' AND NOT regexp_matches(objeto || motivo*, RE_MENCIONA_EMERG, 'i')",
        ),
        (
            "EM4_con_competencia",
            "opcional",
            lambda r: (
                r["procedimiento"] in ("Abierto", "Abierto simplificado", "Restringido")
                and (r["n_ofertas_max"] or 0) >= 3
            ),
            "procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido') AND "
            "n_ofertas_max >= 3  -- hubo licitación: la tramitación está mal codificada",
        ),
    ],
}


def reglas_que_descartan(r: dict[str, Any], indicador: str) -> list[str]:
    return [n for n, _, f, _ in REGLAS[indicador] if f(r)]


# =============================================================================
# Clasificación manual de la muestra
# =============================================================================
# Clave: número final del id de PLACSP. Valor: (clase, subcausa, nota). La nota resume la
# evidencia mirada en la entrada completa; los campos numéricos se añaden desde los rasgos.
_OU = ("señal_plausible", "oferta_unica_real", "Licitación con una sola oferta registrada")
_OU_SDA = (
    "señal_plausible",
    "oferta_unica_sda",
    "Contrato específico de un sistema dinámico de adquisición (PLACSP lo codifica como "
    "restringido) con una sola oferta entre las empresas admitidas",
)
_OU_AM = (
    "artefacto_datos",
    "basado_acuerdo_marco",
    "Contrato basado en un acuerdo marco: PLACSP repite el procedimiento abierto del acuerdo, "
    "pero el contrato no se licita en abierto",
)
_NSP_ART = (
    "legitimo_explicable",
    "exclusividad_artistica",
    "Actuación, espectáculo u obra artística: art. 168.a.2 LCSP (único empresario posible)",
)
_NSP_TEC = (
    "legitimo_explicable",
    "exclusividad_tecnica",
    "Licencias, mantenimiento del fabricante o derechos exclusivos: art. 168.a.2 LCSP",
)
_NSP_EM = (
    "legitimo_explicable",
    "emergencia",
    "Tramitación de emergencia (art. 120 LCSP) registrada como negociado sin publicidad; "
    "ya la cuenta el indicador emergencia",
)
_NSP_AM = (
    "artefacto_datos",
    "basado_acuerdo_marco",
    "Contrato basado en el acuerdo marco de medicamentos de Sanidad, codificado como negociado "
    "sin publicidad (REGCON: basado en acuerdo marco)",
)
_EM_DANA = ("legitimo_explicable", "dana", "Emergencia por la DANA de octubre-noviembre de 2024")
_EM_COVID = ("legitimo_explicable", "covid", "Emergencia sanitaria por la COVID-19")
_EM_OTRA = (
    "legitimo_explicable",
    "otra_emergencia",
    "Daño o riesgo concreto e inmediato (rotura, derrumbe, avería, accidente)",
)

ETIQUETAS: dict[str, dict[str, tuple[str, str, str]]] = {
    "oferta_unica": {
        "10940010": (
            "señal_plausible",
            "oferta_unica_real",
            "Tranvías serie 4500 de FGV (84,3 M€): una sola oferta en un abierto de 90,5 M€; "
            "mercado muy concentrado, pero merece revisión",
        ),
        "1597747": _OU_AM,
        "17275278": (
            "señal_plausible",
            "oferta_unica_real",
            "Recogida de residuos y limpieza viaria de El Campello, 10 años y 60,2 M€, una sola "
            "oferta",
        ),
        "17776494": (
            "legitimo_explicable",
            "al_alza_ingreso",
            "Venta de parcelas (patrimonial): es un ingreso, no un gasto",
        ),
        "19596378": (
            "señal_plausible",
            "oferta_unica_real",
            "Concesión de residuos del Plan Zonal V5 (106,5 M€) con una oferta; adjudicada en "
            "2009 y publicada en PLACSP en 2026",
        ),
        "8610345": (
            "legitimo_explicable",
            "exclusividad_medicamento",
            "Acuerdo marco de antipsicóticos por principio activo: 8 lotes desiertos y el resto "
            "con la única oferta del titular del medicamento",
        ),
        "8667002": (
            "legitimo_explicable",
            "exclusividad_medicamento",
            "Anticuerpos monoclonales (L01XC) en 20 lotes, uno por medicamento: cada lote solo "
            "puede ofertarlo el titular de la patente",
        ),
        "8696738": (
            "señal_plausible",
            "oferta_unica_real",
            "Transporte sanitario terrestre de toda la Comunitat (368,5 M€) con una sola oferta "
            "(confirmado en REGCON: 1 licitador)",
        ),
        "13688899": (
            "artefacto_datos",
            "prorroga_o_continuidad",
            "Prórroga de una autorización demanial publicada como licitación nueva; además, al "
            "alza (canon)",
        ),
        "15395927": _OU,
        "15589596": _OU,
        "20234230": _OU,
        "20497452": _OU,
        "13364068": _OU,
        "13775417": _OU,
        "14189087": _OU,
        "15358903": _OU,
        "17247316": (
            "artefacto_datos",
            "basado_acuerdo_marco",
            "Mediación de seguros contratada a través del acuerdo marco de la central de la FEMP",
        ),
        "11260425": _OU,
        "6225555": _OU,
        "9105602": _OU,
        "11756322": (
            "legitimo_explicable",
            "al_alza_ingreso",
            "Concesión de un quiosco-bar por canon (presupuesto 5 €): ingreso, no gasto",
        ),
        "2655812": _OU,
        "6340806": _OU,
        "6362789": _OU,
        "17125547": (
            "señal_plausible",
            "oferta_unica_sda",
            "Licencias de una plataforma de datos (1,93 M€) por SDA con una sola oferta",
        ),
        "18712760": (
            "artefacto_datos",
            "prorroga_o_continuidad",
            "«Resolución de continuidad del servicio» de un contrato anterior: no hay licitación",
        ),
        "19542769": _OU_AM,
        "20611505": _OU_AM,
        "14343472": _OU_SDA,
        "15649797": _OU_AM,
        "17794744": _OU_SDA,
        "19596823": _OU_SDA,
        "10701551": _OU,
        "6883158": _OU,
        "11650689": _OU_SDA,
        "7133552": _OU,
        "19279050": (
            "señal_plausible",
            "oferta_unica_real",
            "Una sola oferta; la oferta mínima/máxima registrada (12.319.399) es el importe "
            "adjudicado ×100 (separador decimal perdido)",
        ),
        "19846890": _OU,
        "15310900": (
            "señal_plausible",
            "oferta_unica_real",
            "Carburantes: una sola oferta; el importe adjudicado (3) es el % de descuento",
        ),
        "17502187": _OU,
        "8363753": _OU,
        "8863108": _OU,
        "3597850": _OU,
        "7717265": _OU,
    },
    "negociado_sin_publicidad": {
        "10954080": (
            "indeterminado",
            "licitacion_previa",
            "Acuerdo marco de electricidad de la Diputación de Alicante (146 M€) con «único "
            "candidato», tres meses después de un abierto con el mismo objeto y una sola oferta "
            "(crisis de precios de 2022): probable art. 168.a.1, sin confirmar",
        ),
        "10954290": _NSP_AM,
        "13175267": _NSP_AM,
        "13450691": _NSP_AM,
        "13458651": _NSP_AM,
        "17125850": _NSP_EM,
        "17645205": _NSP_AM,
        "8249308": _NSP_AM,
        "14395212": (
            "indeterminado",
            "exclusividad_tecnica",
            "Migración a la nube de la aplicación de RR. HH. (106 k€): probablemente del mismo "
            "proveedor, pero la entrada no da el motivo",
        ),
        "16208243": _NSP_EM,
        "16316400": _NSP_TEC,
        "20480063": _NSP_ART,
        "20697883": (
            "legitimo_explicable",
            "exclusividad_artistica",
            "Concierto (110 k€) contratado a la promotora con los derechos del artista",
        ),
        "13506110": _NSP_TEC,
        "14014525": _NSP_TEC,
        "14456756": _NSP_ART,
        "15624595": _NSP_ART,
        "16921082": _NSP_ART,
        "11533668": (
            "legitimo_explicable",
            "licitacion_desierta",
            "Obras del consultorio tras un abierto simplificado desierto dos meses antes",
        ),
        "6324204": (
            "legitimo_explicable",
            "licitacion_desierta",
            "Recogida de animales tras el abierto de diciembre de 2019; la entrada está "
            "duplicada en PLACSP (5805934, mismo objeto, importe y fecha)",
        ),
        "8952537": (
            "legitimo_explicable",
            "licitacion_desierta",
            "Vestuarios del Plan Renace tras un abierto simplificado desierto",
        ),
        "11925438": _NSP_ART,
        "2846813": _NSP_ART,
        "6135635": _NSP_ART,
        "6142799": _NSP_EM,
        "16567299": _NSP_EM,
        "18926144": _NSP_TEC,
        "20742704": _NSP_ART,
        "16395924": _NSP_EM,
        "16830971": (
            "señal_plausible",
            "negociado_sin_causa",
            "Servicios para actos institucionales de la AVSRE (19 k€, «única empresa»): no hay "
            "exclusividad aparente",
        ),
        "11693124": _NSP_ART,
        "3252766": _NSP_ART,
        "3674776": (
            "legitimo_explicable",
            "exclusividad_artistica",
            "Compra de un incunable y un manuscrito (pieza única)",
        ),
        "7241643": _NSP_EM,
        "11628289": (
            "legitimo_explicable",
            "exclusividad_tecnica",
            "Patrocinio de un foro: solo lo puede vender su organizador",
        ),
        "12744612": (
            "legitimo_explicable",
            "exclusividad_artistica",
            "Producción audiovisual de una exposición «por el proyecto artístico» (confianza baja)",
        ),
        "7483010": _NSP_EM,
        "19429825": (
            "legitimo_explicable",
            "emergencia",
            "Emergencia de EGEVASA; los 12 resultados con 12 adjudicatarios distintos parecen "
            "un registro anómalo",
        ),
        "20067897": (
            "legitimo_explicable",
            "exclusividad_tecnica",
            "Salida de etapa de la Vuelta: la organizadora es la titular de los derechos",
        ),
        "16016352": _NSP_TEC,
        "17695095": _NSP_ART,
        "8619016": (
            "legitimo_explicable",
            "licitacion_desierta",
            "Tráfico portuario de Gandía tras un abierto con el mismo objeto sin adjudicar",
        ),
        "8977704": (
            "señal_plausible",
            "emergencia_sin_causa",
            "Equipamiento del TAU 2 (381 k€) por emergencia, con lotes y «criterios de "
            "valoración»: ni el objeto ni el motivo explican la emergencia (la UV tramitó por "
            "emergencia en 2020-2021 sillas, mesas, ordenadores y licencias por varios M€)",
        ),
        "5050227": _NSP_TEC,
        "7784597": _NSP_TEC,
    },
    "emergencia": {
        "16051975": _EM_DANA,
        "16328295": _EM_DANA,
        "16794876": _EM_DANA,
        "17125850": (
            "legitimo_explicable",
            "dana",
            "Gestión de los residuos de la DANA (162,7 M€, 3 lotes, una oferta por lote)",
        ),
        "18972693": (
            "señal_plausible",
            "emergencia_tardia",
            "Residuos de la DANA (40,8 M€) adjudicados por emergencia en enero de 2026, 14 meses "
            "después de la catástrofe: el art. 120 exige actuar de inmediato",
        ),
        "5767191": _EM_COVID,
        "6291856": (
            "artefacto_datos",
            "tramitacion_mal_codificada",
            "Acuerdo marco «post-emergencia» COVID por procedimiento abierto con 82 licitadores "
            "(REGCON): no es una adjudicación de emergencia; sin adjudicar en PLACSP",
        ),
        "7420536": (
            "señal_plausible",
            "emergencia_impropia",
            "Limpieza y DDD de Sanidad (37,9 M€) por emergencia «por ser servicio esencial, "
            "estando en trámite la adjudicación del nuevo contrato»: continuidad, no emergencia",
        ),
        "18696103": (
            "legitimo_explicable",
            "otra_emergencia",
            "Planta de carbón activo por agua no apta para el consumo (informe de Sanidad); "
            "615 k€ publicados en el feed de menores",
        ),
        "16264092": _EM_DANA,
        "19820934": _EM_DANA,
        "16269164": _EM_DANA,
        "18194177": (
            "artefacto_datos",
            "tramitacion_mal_codificada",
            "Contrato menor de material eléctrico (1.115 €) sin ningún motivo de emergencia",
        ),
        "16960166": _EM_OTRA,
        "17739155": _EM_OTRA,
        "18908831": (
            "legitimo_explicable",
            "otra_emergencia",
            "Material para la Policía Local tras el ciberataque de agosto de 2025",
        ),
        "10923489": (
            "señal_plausible",
            "emergencia_impropia",
            "Socorrismo de playas en julio por emergencia: servicio de temporada previsible",
        ),
        "8527083": _EM_COVID,
        "7787309": _EM_OTRA,
        "7328031": (
            "legitimo_explicable",
            "covid",
            "Cita previa web en junio de 2020 (atención al público durante la pandemia)",
        ),
        "13505824": _EM_OTRA,
        "16635049": _EM_DANA,
        "16658424": _EM_DANA,
        "16760954": (
            "legitimo_explicable",
            "dana",
            "Reubicación de archivo (REGCON lo marca como contrato DANA)",
        ),
        "15724154": _EM_OTRA,
        "19235289": _EM_OTRA,
        "6397478": (
            "señal_plausible",
            "emergencia_impropia",
            "Campaña publicitaria de atención primaria (180 k€) por emergencia COVID",
        ),
        "6854147": (
            "señal_plausible",
            "emergencia_impropia",
            "Concesión de transporte de viajeros València-Benifaió por emergencia: continuidad "
            "de un servicio con concesión caducada",
        ),
        "7296289": _EM_COVID,
        "7522488": _EM_COVID,
        "8723059": _EM_OTRA,
        "9332195": (
            "señal_plausible",
            "emergencia_impropia",
            "Fitosanitario contra el cotonet para «la campaña 2022» (3,6 M€): plaga real, pero "
            "campaña anual previsible",
        ),
        "5996947": _EM_COVID,
        "3407057": (
            "señal_plausible",
            "emergencia_impropia",
            "Concesión de transporte de viajeros por carretera por emergencia (continuidad)",
        ),
        "5742605": _EM_OTRA,
        "6007716": (
            "señal_plausible",
            "emergencia_sin_causa",
            "Mosquiteras para un centro (1.344 €) invocando la COVID-19: el objeto no lo justifica",
        ),
        "7229047": (
            "legitimo_explicable",
            "covid",
            "Puerta automática de la UCI de Alcoi en octubre de 2020",
        ),
        "7440862": _EM_COVID,
        "18248450": _EM_OTRA,
        "16142107": _EM_DANA,
        "15796637": (
            "legitimo_explicable",
            "otra_emergencia",
            "Remolque de un buque en el puerto (salvamento)",
        ),
        "8551013": _EM_COVID,
        "8977704": (
            "señal_plausible",
            "emergencia_sin_causa",
            "Equipamiento del TAU 2 (381 k€) por emergencia, con lotes y «criterios de "
            "valoración»: ni el objeto ni el motivo explican la emergencia (la UV tramitó por "
            "emergencia en 2020-2021 sillas, mesas, ordenadores y licencias por varios M€)",
        ),
        "5742581": _EM_COVID,
        "6052397": _EM_COVID,
    },
}


# Revisión de las alertas que sobreviven a las reglas básicas (``muestra_residual``).
ETIQUETAS_RESIDUAL: dict[str, dict[str, tuple[str, str, str]]] = {
    "negociado_sin_publicidad": {
        "12036600": (
            "señal_plausible",
            "negociado_sin_causa",
            "Pavimento de la pista de atletismo del Velòdrom (538,8 k€) por negociado con una "
            "oferta; quizá exclusividad técnica del sistema, pero la entrada no da causa",
        ),
        "19814098": (
            "legitimo_explicable",
            "al_alza_ingreso",
            "Concesión del quiosco de la piscina (canon): ingreso",
        ),
        "5539774": (
            "señal_plausible",
            "negociado_sin_causa",
            "Redacción del proyecto de un colegio (211,3 k€) por negociado sin causa aparente",
        ),
        "16567699": (
            "indeterminado",
            "negociado_sin_causa",
            "Carretilla elevadora (52 k€) por «elección directa» en Algemesí tres meses después "
            "de la DANA; tramitación ordinaria",
        ),
        "3522661": (
            "legitimo_explicable",
            "exclusividad_tecnica",
            "Patrocinio de una serie de televisión: solo lo vende la productora",
        ),
        "4186575": (
            "legitimo_explicable",
            "exclusividad_tecnica",
            "Mantenimiento de estaciones de guerra electrónica (defensa), dos ofertas",
        ),
        "11707559": (
            "señal_plausible",
            "negociado_sin_causa",
            "Mantenimiento de alta tensión (2,7 k€) porque la empresa «conoce el edificio»; la "
            "fecha de adjudicación es «0022-05-11»",
        ),
        "8334449": (
            "señal_plausible",
            "negociado_sin_causa",
            "Renovación del CCTV de València Sud (166 k€) por negociado con 4 ofertas: había "
            "competencia y no consta causa para omitir la publicidad",
        ),
        "12702916": (
            "indeterminado",
            "exclusividad_tecnica",
            "Emisión de tarjetas del bono de transporte: probablemente el operador del sistema",
        ),
        "19035065": (
            "legitimo_explicable",
            "exclusividad_tecnica",
            "Stand en una feria: lo vende su organizador",
        ),
        "16998914": (
            "artefacto_datos",
            "prorroga_o_continuidad",
            "Segunda prórroga de un contrato publicada como negociado nuevo",
        ),
        "16141927": (
            "indeterminado",
            "procedimiento_mal_codificado",
            "Puntos de recarga con 5 ofertas, adjudicado a la segunda tras la renuncia de la "
            "primera: parece una licitación, no un negociado",
        ),
        "20067777": (
            "señal_plausible",
            "negociado_sin_causa",
            "Actividad de vela y remo para jóvenes (17,5 k€) por negociado sin causa aparente",
        ),
        "14598660": (
            "legitimo_explicable",
            "exclusividad_tecnica",
            "Stand en una feria: lo vende su organizador",
        ),
        "6244830": (
            "legitimo_explicable",
            "patrimonial",
            "Arrendamiento de un inmueble (contrato patrimonial)",
        ),
    },
    "emergencia": {
        "16276901": (
            "legitimo_explicable",
            "dana",
            "Asistencia técnica de las obras de emergencia de la DANA en carreteras del Estado "
            "(406,6 k€, publicada en el feed de menores)",
        ),
        "18735700": (
            "legitimo_explicable",
            "otra_emergencia",
            "Filtros de carbón activo para recuperar la potabilidad del agua de un instituto",
        ),
        "10187131": _EM_OTRA,
        "16316446": (
            "legitimo_explicable",
            "dana",
            "Raciones de comida de la agencia de emergencias en diciembre de 2024 (DANA)",
        ),
        "6231508": (
            "señal_plausible",
            "emergencia_impropia",
            "Concesión de transporte de viajeros CE-906 por emergencia: continuidad",
        ),
        "6389376": (
            "legitimo_explicable",
            "otra_emergencia",
            "Dirección de obra por la DANA de septiembre de 2019 en la Vega Baja",
        ),
        "11251407": _EM_COVID,
        "7146374": (
            "señal_plausible",
            "emergencia_sin_causa",
            "Dirección de las obras de cimentación de la ampliación del Clínico (57,4 k€) por "
            "emergencia: obra planificada",
        ),
        "20499934": (
            "señal_plausible",
            "emergencia_tardia",
            "Adecuación del río Magro en Utiel (3,6 M€, 6 ofertas) por emergencia 654 días "
            "después de la DANA",
        ),
        "7455663": (
            "indeterminado",
            "emergencia_sin_causa",
            "Vigilancia de fin de semana en una residencia (1,7 k€) sin motivo",
        ),
        "16276956": (
            "legitimo_explicable",
            "dana",
            "Obras de emergencia de la DANA en carreteras del Estado (14,6 M€) publicadas en el "
            "feed de menores",
        ),
        "16366842": (
            "legitimo_explicable",
            "dana",
            "Material de protección de la agencia de emergencias en diciembre de 2024",
        ),
        "8676122": (
            "señal_plausible",
            "emergencia_impropia",
            "Valija y transporte de muestras de Torrevieja por emergencia por la reversión del "
            "hospital (fecha conocida)",
        ),
        "9563213": (
            "legitimo_explicable",
            "covid",
            "Diez camas hospitalarias en enero de 2021 (tercera ola; confianza baja)",
        ),
        "18449365": (
            "legitimo_explicable",
            "otra_emergencia",
            "Pruebas del virus del Nilo Occidental por alerta sanitaria",
        ),
    },
}


# =============================================================================
# Estimación y efecto de las reglas
# =============================================================================
def _orden_clase(v: str) -> tuple[int, str]:
    return (CLASES.index(v) if v in CLASES else len(CLASES), v)


def proporciones(m: pd.DataFrame, total: int, col: str = "clase") -> pd.DataFrame:
    """Proporción ponderada de cada valor de ``col`` (pesos = inversa de la fracción de
    muestreo), IC de Wilson sobre el tamaño efectivo de Kish y extrapolación a ``total``."""
    w = m["peso"]
    n_eff = w.sum() ** 2 / (w**2).sum()
    filas = []
    for v in sorted(m[col].unique(), key=_orden_clase):
        sel = m[col] == v
        p = float(w[sel].sum() / w.sum())
        lo, hi = wilson(p, n_eff)
        filas.append(
            {
                col: v,
                "n_muestra": int(sel.sum()),
                "pct": p,
                "ic95_bajo": lo,
                "ic95_alto": hi,
                "estimado": p * total,
                "estimado_bajo": lo * total,
                "estimado_alto": hi * total,
                "meur_estimado": float((w[sel] * m.loc[sel, "importe_alerta"]).sum() / 1e6),
            }
        )
    return pd.DataFrame(filas)


def _tiene(serie: pd.Series, nombres: list[str]) -> pd.Series:
    return serie.map(lambda lst: any(x in nombres for x in lst))


def efecto_reglas(m: pd.DataFrame, todos: pd.DataFrame, indicador: str) -> pd.DataFrame:
    """Por regla: alertas que quita en la muestra (por clase) y en el total; aplicadas en
    orden, las que añade cada una y las que quedan. Al final, el efecto conjunto de las
    básicas y de todas."""
    filas = []
    acum = pd.Series(False, index=todos.index)
    clases_m = {c: m["clase"] == c for c in CLASES}

    def fila(nombre: str, tipo: str, en_m: pd.Series, en_t: pd.Series, nuevas: int) -> dict:
        return {
            "regla": nombre,
            "tipo": tipo,
            **{f"m_{c.split('_')[0]}": int((en_m & sel).sum()) for c, sel in clases_m.items()},
            "total_quita": int(en_t.sum()),
            "nuevas": nuevas,
            "quedan": int((~acum).sum()),
            "meur_quedan": float(todos.loc[~acum, "importe_alerta"].sum() / 1e6),
        }

    for nombre, tipo, _, _ in REGLAS[indicador]:
        en_m = _tiene(m["reglas"], [nombre])
        en_t = _tiene(todos["reglas"], [nombre])
        nuevas = int((en_t & ~acum).sum())
        acum |= en_t
        filas.append(fila(nombre, tipo, en_m, en_t, nuevas))
    for etiqueta, nombres in (
        ("BÁSICAS", basicas(indicador)),
        ("TODAS", [n for n, *_ in REGLAS[indicador]]),
    ):
        en_m = _tiene(m["reglas"], nombres)
        en_t = _tiene(todos["reglas"], nombres)
        acum = en_t.copy()
        filas.append(fila(etiqueta, "", en_m, en_t, int(en_t.sum())))
    return pd.DataFrame(filas)


N_RESIDUAL = 15  # alertas que sobreviven a las reglas básicas, revisadas para medir lo que queda


def basicas(indicador: str) -> list[str]:
    return [n for n, t, _, _ in REGLAS[indicador] if t != "opcional"]


def muestra_residual(
    todos: pd.DataFrame, indicador: str, n: int = N_RESIDUAL, semilla: int = SEMILLA
) -> pd.DataFrame:
    """Muestra aleatoria simple de las alertas que no quita ninguna regla básica: las ``n``
    con menor hash SHA-256 de ``semilla:id``."""
    b = basicas(indicador)
    resto = todos[~_tiene(todos["reglas"], b)]
    k = min(n, len(resto))
    # Orden pseudoaleatorio fijo por id: si las reglas cambian, la muestra solo cambia en los
    # casos que entran o salen del residuo.
    orden = resto["id"].map(lambda i: hashlib.sha256(f"{semilla}:{i}".encode()).hexdigest())
    return resto.loc[orden.sort_values().index[:k]].assign(peso=len(resto) / k, estrato="residual")


def _etiquetar(m: pd.DataFrame, et: dict[str, tuple[str, str, str]], nombre: str) -> pd.DataFrame:
    k = m["id"].map(clave)
    falta = sorted(set(k) - set(et))
    if falta:
        raise KeyError(f"{nombre}: casos sin clasificar: {falta}")
    m = m.copy()
    m["clase"] = k.map(lambda x: et[x][0])
    m["subcausa"] = k.map(lambda x: et[x][1])
    m["nota"] = k.map(lambda x: et[x][2])
    return m


Resultado = dict[str, tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame | None]]


def preparar(con: duckdb.DuckDBPyConnection | None = None) -> Resultado:
    """Para cada indicador: (todas las alertas con rasgos y reglas, muestra clasificada,
    muestra residual clasificada o None)."""
    con = con or conectar()
    alertas = {i: cargar_alertas(con, i) for i in INDICADORES}
    ids = set().union(*(set(a["id"]) for a in alertas.values()))
    entradas = cargar_entradas(ids)
    previas = cargar_licitaciones(con, cargar_desiertas())
    ras = {k: rasgos(e, previas) for k, e in entradas.items()}
    out: Resultado = {}
    for ind, al in alertas.items():
        rs = pd.DataFrame([{"id": i, **ras[i]} for i in al["id"]])
        todos = estratos(al).merge(rs, on="id", how="left")
        todos["reglas"] = [reglas_que_descartan(r, ind) for r in todos.to_dict("records")]
        m = todos.loc[todos["id"].isin(muestra(al)["id"])].drop(columns="peso", errors="ignore")
        m = muestra(al)[["id", "peso"]].merge(m, on="id")
        m = _etiquetar(m, ETIQUETAS[ind], ind).assign(indicador=ind, revision="muestra")
        r = None
        if ind in ETIQUETAS_RESIDUAL:
            r = muestra_residual(todos, ind)
            r = _etiquetar(r, ETIQUETAS_RESIDUAL[ind], ind + " (residual)")
            r = r.assign(indicador=ind, revision="residual")
        out[ind] = (todos, m, r)
    return out


COLUMNAS_CSV = (
    "indicador",
    "revision",
    "id",
    "link",
    "estrato",
    "peso",
    "tipo_organo",
    "periodo",
    "organo_nombre",
    "objeto",
    "tipo_contrato",
    "procedimiento",
    "tramitacion_code",
    "cpv",
    "presupuesto_sin_iva",
    "importe_adjudicacion_sin_iva",
    "importe_alerta",
    "n_ofertas_max",
    "ofertas_por_resultado",
    "n_lotes_desiertos",
    "sistema",
    "regcon_procedimiento",
    "regcon_tramitacion",
    "regcon_licitadores",
    "fecha",
    "licitacion_previa",
    "motivos",
    "clase",
    "subcausa",
    "nota",
    "reglas",
)


def main() -> None:
    res = preparar()
    pd.set_option("display.width", 220)
    pd.set_option("display.max_colwidth", 70)
    partes = []
    for ind, (todos, m, r) in res.items():
        print(f"\n{'=' * 25} {ind}: {len(todos)} alertas, muestra {len(m)} {'=' * 25}")
        print(proporciones(m, len(todos)).round(3).to_string(index=False))
        print(proporciones(m, len(todos), "subcausa").round(3).to_string(index=False))
        print("\nReglas (m_* = casos de la muestra que quita, por clase):")
        print(efecto_reglas(m, todos, ind).round(1).to_string(index=False))
        if r is not None:
            print(f"\nResidual tras las reglas básicas ({r['peso'].iloc[0] * len(r):.0f} alertas):")
            print(
                proporciones(r, round(r["peso"].iloc[0] * len(r))).round(3).to_string(index=False)
            )
            opc = [n for n, t, _, _ in REGLAS[ind] if t == "opcional"]
            q = _tiene(r["reglas"], opc)
            print("Opcionales sobre la residual:", r.loc[q, "clase"].value_counts().to_dict())
        s = m[m["clase"] == "señal_plausible"].sort_values("importe_alerta", ascending=False)
        print("\nSeñales plausibles de la muestra:")
        print(s[["organo_nombre", "objeto", "importe_alerta", "subcausa"]].head(10).to_string())
        partes += [m, r] if r is not None else [m]
    out = pd.concat(partes, ignore_index=True)[list(COLUMNAS_CSV)]
    out["objeto"] = out["objeto"].fillna("").str.split().str.join(" ")
    out["motivos"] = out["motivos"].fillna("").str.split().str.join(" ")
    out["reglas"] = out["reglas"].str.join(";")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(SALIDA, index=False)
    print(f"\nMuestra clasificada: {SALIDA} ({len(out)} casos)")
    diagnosticos(res)


def diagnosticos(res: Resultado) -> None:
    """Cifras sobre el total de alertas de los problemas de datos y patrones encontrados."""
    ou, nsp, em = (res[i][0] for i in INDICADORES)
    print("\n--- Diagnósticos ---")
    print("oferta_unica por sistema de contratación (n, M€):")
    print(ou.groupby("sistema")["importe_alerta"].agg(["size", "sum"]).to_string())
    rest = ou["procedimiento"] == "Restringido"
    sda = rest & ((ou["sistema"] == "basado_SDA") | ou["sda_texto"])
    print(f"oferta_unica 'Restringido': {int(rest.sum())}, de ellos SDA: {int(sda.sum())}")
    reg = ou["regcon_licitadores"].notna()
    print(
        f"oferta_unica en REGCON: {int(reg.sum())}; REGCON con >1 licitador: "
        f"{int((ou['regcon_licitadores'] > 1).sum())} (sin AM/SDA: "
        f"{int(((ou['regcon_licitadores'] > 1) & (ou['sistema'] == 'ninguno')).sum())})"
    )
    print(f"oferta_unica con mínima ≠ máxima y 1 oferta: {int(ou['ofertas_incoherentes'].sum())}")
    print("oferta_unica por tramo de importe:")
    tramos = pd.cut(
        ou["importe_alerta"],
        [-1, 15e3, 40e3, 100e3, 1e6, 1e12],
        labels=["<15k", "15-40k", "40-100k", "100k-1M", ">1M"],
    )
    print(ou.groupby(tramos, observed=True).size().to_string())
    nam = _tiene(nsp["reglas"], ["NSP2_basado_acuerdo_marco"])
    print(
        f"negociado con tramitación de emergencia: {int((nsp['tramitacion_code'] == '3').sum())}"
        f"; basado en AM: {int(nam.sum())} ({nsp.loc[nam, 'importe_alerta'].sum() / 1e6:.0f} M€)"
    )
    print("negociado por estado:", nsp["estado"].value_counts().to_dict())
    print("emergencia por feed y procedimiento (n, % que menciona la emergencia):")
    g = em.groupby(["feed", "procedimiento"])["menciona_emergencia"].agg(["size", "mean"])
    print(g.round(2).to_string())
    print("emergencia en REGCON:", em["regcon_tramitacion"].value_counts().to_dict())
    dana = em["dana_texto"] & em["dias_desde_dana"].notna()
    print(
        "emergencia DANA: días hasta la adjudicación (cuartiles):",
        em.loc[dana, "dias_desde_dana"].quantile([0.25, 0.5, 0.75, 0.9]).to_dict(),
    )
    tard = em[dana & (em["dias_desde_dana"] > 180)]
    print(
        f"DANA adjudicadas >180 días después: {len(tard)} "
        f"({tard['importe_alerta'].sum() / 1e6:.1f} M€)"
    )
    cont = em[em[PRIORIZA_EMERGENCIA]]
    print(
        f"emergencias con indicios de continuidad/servicio recurrente: {len(cont)} "
        f"({cont['importe_alerta'].sum() / 1e6:.1f} M€)"
    )
    print(
        cont.sort_values("importe_alerta", ascending=False)[
            ["organo_nombre", "objeto", "importe_alerta", "fecha", "link"]
        ]
        .head(15)
        .to_string()
    )
    print("Emergencias tardías DANA mayores:")
    print(
        tard.sort_values("importe_alerta", ascending=False)[
            ["organo_nombre", "objeto", "importe_alerta", "dias_desde_dana", "link"]
        ]
        .head(10)
        .to_string()
    )


if __name__ == "__main__":
    main()
