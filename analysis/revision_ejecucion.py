"""Revisión manual de cuatro indicadores de contratos: ``plazo_corto``,
``modificacion_excesiva``, ``empresa_reciente`` y ``oferta_sin_baja``.

Mismo método que ``analysis/revision_sobre_presupuesto.py``:

1. Muestra estratificada y reproducible de cada indicador (tipo de órgano × tamaño × periodo,
   más los contratos de mayor importe con certeza), con pesos de extrapolación.
2. Rasgos de la entrada completa de PLACSP (todas las versiones de cada ``id`` en
   ``data/raw/placsp/cv``) y del almacén (BORME, NIF) que explican la alerta.
3. Clase sugerida por reglas (``sugerir_*``) y clasificación manual de cada caso de la muestra
   (``REVISION``): ``señal_plausible``, ``legitimo_explicable``, ``artefacto_datos`` o
   ``indeterminado``, con una subcausa y una nota.
4. Proporciones ponderadas con IC de Wilson (n efectivo de Kish), extrapolación al total y
   efecto de las reglas de depuración propuestas (``REGLAS``) en la muestra y en el total.

Escribe ``data/raw/revisiones/ejecucion_muestra.csv``. Resultados en
``docs/analisis/revision_ejecucion.md``.

Uso:  uv run python -m analysis.revision_ejecucion
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import math
import re
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from analysis.revision_sobre_presupuesto import (
    RE_AL_ALZA,
    _instante,
    conectar,
    tipo_organo,
    wilson,
)

ROOT = Path(__file__).resolve().parents[1]
RAW_PLACSP = ROOT / "data" / "raw" / "placsp" / "cv"
SALIDA = ROOT / "data" / "raw" / "revisiones" / "ejecucion_muestra.csv"

INDICADORES = ("plazo_corto", "modificacion_excesiva", "empresa_reciente", "oferta_sin_baja")
CLASES = ("señal_plausible", "legitimo_explicable", "artefacto_datos", "indeterminado")
SEMILLA = 20261211
N_MUESTRA = 45
N_MAYORES = 6  # de mayor importe, con certeza
INICIO_ESTUDIO = pd.Timestamp("2023-07-01")
ENTRADA_LCSP = dt.date(2018, 3, 9)  # Ley 9/2017: antes, TRLCSP (otros plazos y procedimientos)
MOD_LIMITE = 50.0  # art. 205.2 LCSP

RE_PRTR = re.compile(
    r"PRTR|next ?generation|plan de recuperaci|pla de recuperaci|mecanismo de recuperaci|"
    r"\bMRR\b|recuperaci[oó]n,? transformaci|fondos europeos|fons europeus",
    re.IGNORECASE,
)
RE_DANA = re.compile(r"\bDANA\b|riada|inundaci", re.IGNORECASE)
RE_PRORROGA = re.compile(
    r"pr[oòó]rr?[oò]?g|continuidad|continu[iï]tat|ampliaci[oó]n (?:del )?plazo|art\.? ?29",
    re.IGNORECASE,
)
RE_REVISION = re.compile(
    r"revisi[oó]n? de(?:l)? preu|revisi[oó]n de precio|actualizaci[oó]n de precio|\bIPC\b|"
    r"convenio colectivo|convenios colectivos",
    re.IGNORECASE,
)
RE_PRECIOS_UNITARIOS = re.compile(
    r"precios? unitari|preus unitaris|a demanda|seg[uú]n necesidades|por consumo|sucesiv|"
    r"energ[ií]a el[eé]ctrica|combustible|carburante|gas natural|propano|acuerdo marco|"
    r"acord marc|suministro de (?:material|productos|reactivos|medicamentos|vacunas|"
    r"alimentos|vestuario|repuestos|consumibles)|reactivos|medicamentos|vacunas",
    re.IGNORECASE,
)
# Motivo de adjudicación (TenderResult/Description) en oferta_sin_baja.
RE_MOTIVO_MEJORAS = re.compile(
    r"\bmejoras?\b|ampliaci[oó]n (?:del? )?(?:plazo de )?garant[ií]a|reducci[oó]n (?:en |del )?"
    r"(?:el )?plazo|sin coste adicional|incremento (?:de )?garant",
    re.IGNORECASE,
)
RE_MOTIVO_BAJA = re.compile(
    r"\bbaja\b|descuento|porcentaje|precios? unitari|preus unitaris|% (?:sobre|respecto)",
    re.IGNORECASE,
)
RE_MOTIVO_UNICA = re.compile(
    r"[uú]nic[ao] (?:oferta |licitador |empresa )?(?:admitid|clasificad|v[aá]lid|present)|"
    r"(?:resto|dem[aá]s) (?:de )?(?:ofertas|licitadores) (?:han sido )?exclu",
    re.IGNORECASE,
)
# Servicios financieros excluidos de la LCSP (art. 10): préstamos y operaciones de tesorería.
RE_FINANCIERO = re.compile(
    r"pr[eé]stec|pr[eé]stamo|operaci[oó]n(?:es)? de (?:tesorer|cr[eé]dit|endeudamiento)|"
    r"operaci[oó] de tresoreria|p[oó]liza de cr[eé]dito|concertaci[oó]n de (?:una )?"
    r"operaci[oó]n",
    re.IGNORECASE,
)
# Compraventa y arrendamiento de inmuebles: excluidos de la LCSP (art. 9.2).
RE_INMUEBLE = re.compile(
    r"(?:compra|adquisici[oó]n|arrendamiento|alquiler|permuta)\W+(?:\w+\W+){0,3}?"
    r"(?:inmuebles?|locale?s?|edificios?|solar|solares|parcelas?|fincas?|viviendas?|naves?)\b",
    re.IGNORECASE,
)
RE_MODIFICADO = re.compile(
    r"modific|ampliar|ampliaci[oó]n de(?:l)? (?:alcance|objeto|presupuesto)|incremento|"
    r"nuevas necesidades|no previst|adicional",
    re.IGNORECASE,
)
RE_PREVISTA = re.compile(
    r"(?<!no )modificaci[oó]n(?:es)? previstas?|"
    r"(?<!no )previst[ao] en (?:el|los) (?:PCAP|pliego|contrato)|seg[uú]n (?:el )?PCA|"
    r"(?:contemplad|estipulad)[ao]s? en (?:el|los) (?:pliegos?|PCAP)|art(?:[ií]culo|\.)? ?204",
    re.IGNORECASE,
)


# =============================================================================
# Carga
# =============================================================================
def cargar_alertas(con: duckdb.DuckDBPyConnection, indicador: str) -> pd.DataFrame:
    """Alertas del indicador, una por contrato (``empresa_reciente`` repite contratos con
    varios adjudicatarios casados: se queda la de menor valor)."""
    return con.sql(
        f"""SELECT a.valor, a.umbral, c.id, c.feed, c.link, c.organo_id, c.organo_nombre,
                   c.organo_jerarquia, c.ambito, c.administracion, c.objeto, c.tipo_contrato,
                   c.procedimiento, c.tramitacion, c.tramitacion_code,
                   c.sujeto_regulacion_armonizada, c.presupuesto_sin_iva, c.valor_estimado,
                   c.importe_adjudicacion_sin_iva, c.n_ofertas_max, c.n_lotes,
                   c.fecha_publicacion, c.fecha_fin_ofertas, c.fecha_ref,
                   coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva, 0)
                     AS importe_alerta
            FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
            WHERE a.indicador = '{indicador}'
            QUALIFY row_number() OVER (PARTITION BY c.id ORDER BY a.valor) = 1
            ORDER BY c.id"""
    ).df()


def cargar_entradas(ids: set[str], raw: Path = RAW_PLACSP) -> dict[str, list[dict[str, Any]]]:
    """Todas las versiones de las entradas PLACSP de ``ids`` (licitaciones y menores),
    ordenadas por ``updated`` como instante."""
    out: dict[str, list[dict[str, Any]]] = {}
    for f in sorted(raw.glob("*/*.jsonl.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                i = line.find('"id": "')
                j = line.find('"', i + 7)
                if i < 0 or line[i + 7 : j] not in ids:
                    continue
                e = json.loads(line)
                out.setdefault(e["id"], []).append(e)
    for v in out.values():
        v.sort(key=_instante)
    return out


def _f(x: Any) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def _fecha(x: Any) -> dt.date | None:
    if x is None or x is pd.NaT or (isinstance(x, float) and math.isnan(x)):
        return None
    try:
        return pd.Timestamp(str(x)[:10]).date()
    except ValueError:
        return None


def _texto(versiones: list[dict[str, Any]]) -> str:
    return " ".join(str(v.get(k) or "") for v in versiones for k in ("objeto", "titulo"))


def _excluido_lcsp(tipo: str | None, texto: str, al_alza: bool = True) -> str | None:
    """Motivo por el que el negocio queda fuera de las reglas de licitación de la LCSP o se
    licita al alza, o None. Con ``al_alza=False`` (plazos) las concesiones y los contratos
    administrativos especiales no se excluyen: la LCSP sí les fija plazos."""
    if tipo == "Patrimonial" or (al_alza and tipo in TIPOS_AL_ALZA):
        return "patrimonial_o_al_alza"
    if RE_FINANCIERO.search(texto):
        return "financiero_art10"
    if RE_INMUEBLE.search(texto):
        return "inmueble_art9"
    if RE_AL_ALZA.search(texto) and (al_alza or tipo in (None, "", "Privado")):
        return "patrimonial_o_al_alza"
    return None


TIPOS_AL_ALZA = {
    "Patrimonial",
    "Concesión de Servicios",
    "Gestión de Servicios Públicos",
    "Administrativo especial",
}


# =============================================================================
# Plazo corto
# =============================================================================
@cache
def _festivos(anio: int) -> tuple[dt.date, ...]:
    """Festivos nacionales fijos y Viernes Santo (aproximación de los días inhábiles)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 19 * m) // 433
    mes = (h + m - 7 * n + 90) // 25
    dia = (h + m - 7 * n + 33 * mes + 19) % 32
    pascua = dt.date(anio, mes, dia)
    fijos = [(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)]
    return (*(dt.date(anio, mm, dd) for mm, dd in fijos), pascua - dt.timedelta(days=2))


def dias_habiles(desde: dt.date, hasta: dt.date) -> int:
    """Días hábiles (lunes a viernes, sin festivos nacionales) entre el día siguiente a
    ``desde`` y ``hasta``, ambos incluidos (art. 30 Ley 39/2015: sábados inhábiles)."""
    if hasta <= desde:
        return 0
    fest = [f for y in range(desde.year, hasta.year + 1) for f in _festivos(y)]
    return int(
        np.busday_count(desde + dt.timedelta(days=1), hasta + dt.timedelta(days=1), holidays=fest)
    )


def minimo_legal(r: dict[str, Any]) -> tuple[int, str, str]:
    """Plazo mínimo de presentación de ofertas (días, 'naturales' o 'hábiles', artículo de la
    LCSP) según regulación armonizada, tipo de contrato, procedimiento simplificado sumario y
    urgencia (declarada o por fondos PRTR, art. 50 RDL 36/2020)."""
    tipo = r.get("tipo_contrato") or ""
    ve = r.get("valor_ref") or 0.0
    urgente = r.get("urgente")
    if r.get("procedimiento") == "Abierto":
        if r.get("sara"):
            # 35 días, 30 con presentación electrónica; 15 con anuncio previo o urgencia
            if urgente or r.get("anuncio_previo"):
                return (15, "naturales", "156.3")
            return (30, "naturales", "156.3")
        dias = 26 if tipo in ("Obras", "Concesión de Servicios", "Concesión de Obras") else 15
        if urgente:  # art. 119.2.b: plazos a la mitad
            return (math.ceil(dias / 2), "naturales", "156.6 y 119")
        return (dias, "naturales", "156.6")
    if ve < (80_000 if tipo == "Obras" else 60_000):  # simplificado sumario
        if tipo == "Suministros":  # compras corrientes de bienes disponibles en el mercado
            return (5, "hábiles", "159.6.a")
        return (10, "hábiles", "159.6.a")
    dias = 20 if tipo == "Obras" else 15
    if urgente:
        return (math.ceil(dias / 2), "naturales", "159.3 y 119")
    return (dias, "naturales", "159.3")


def rasgos_plazo(a: pd.Series, versiones: list[dict[str, Any]]) -> dict[str, Any]:
    e = versiones[-1]
    avisos = [x for v in versiones for x in v.get("avisos") or []]
    cn = sorted({f for x in avisos if x["tipo"] == "DOC_CN" for f in x["fechas"]})
    tipos = sorted({x["tipo"] for x in e.get("avisos") or []})
    medios = sorted({x["medio"] for x in avisos if x["tipo"] == "DOC_CN" and x["medio"]})
    pub = _fecha(a["fecha_publicacion"])
    fin = _fecha(a["fecha_fin_ofertas"])
    fins = sorted({_fecha(v.get("fecha_fin_ofertas")) for v in versiones} - {None})
    texto = _texto(versiones)
    pub_cn = _fecha(cn[0]) if cn else None
    r: dict[str, Any] = {
        "dias": (fin - pub).days if fin and pub else None,
        "fecha_publicacion": pub,
        "fecha_fin_ofertas": fin,
        "primer_anuncio_cn": pub_cn,
        "fechas_cn": cn,
        "tipos_aviso": tipos,
        "medios_cn": medios,
        "plazos_registrados": [str(x) for x in fins],
        "estado": e.get("estado"),
        "n_versiones": len(versiones),
        "tipo_contrato": a["tipo_contrato"],
        "procedimiento": a["procedimiento"],
        "tramitacion_code": a["tramitacion_code"],
        "sara": str(a["sujeto_regulacion_armonizada"]).lower() == "true"
        or any("DOUE" in m.upper() for m in medios),
        "anuncio_previo": any(x["tipo"].startswith("DOC_PIN") for x in avisos),
        "valor_ref": _f(a["valor_estimado"]) or _f(a["presupuesto_sin_iva"]) or 0.0,
        "prtr": bool(RE_PRTR.search(texto)),
        "dana": bool(RE_DANA.search(texto)) and bool(pub and pub >= dt.date(2024, 10, 29)),
        "excluido": _excluido_lcsp(a["tipo_contrato"], texto, al_alza=False),
        "basado": e.get("sistema_contratacion_code") in ("3", "4"),
    }
    r["urgente"] = a["tramitacion_code"] == "2" or r["prtr"]
    r["dias_habiles"] = dias_habiles(pub, fin) if pub and fin else None
    r["minimo"], r["unidad"], r["articulo"] = minimo_legal(r)
    plazo = r["dias_habiles"] if r["unidad"] == "hábiles" else r["dias"]
    r["falta"] = (r["minimo"] - plazo) if plazo is not None else None
    # La fecha del almacén es el primer DOC_CN de la *última* versión: si una versión
    # posterior republica el anuncio, se pierde la fecha original.
    r["pub_posterior_al_primer_cn"] = bool(pub and pub_cn and pub > pub_cn)
    if fin and pub_cn:
        r2 = dict(r, dias=(fin - pub_cn).days)
        r2["dias_habiles"] = dias_habiles(pub_cn, fin)
        plazo2 = r2["dias_habiles"] if r["unidad"] == "hábiles" else r2["dias"]
        r["dias_desde_primer_cn"] = r2["dias"]
        r["falta_desde_primer_cn"] = r["minimo"] - plazo2
    else:
        r["dias_desde_primer_cn"] = r["falta_desde_primer_cn"] = None
    return r


def sugerir_plazo(r: dict[str, Any]) -> tuple[str, str, str]:
    d = r["dias"]
    ev = f"{d} días naturales ({r['dias_habiles']} hábiles); mínimo {r['minimo']} {r['unidad']}"
    if not r["fechas_cn"]:
        tipos = ", ".join(r["tipos_aviso"])
        return "artefacto_datos", "sin_anuncio_licitacion", f"sin DOC_CN; fecha de {tipos}"
    if r["estado"] == "Anuncio previo":
        return "artefacto_datos", "anuncio_previo", "solo anuncio previo: el plazo no es de ofertas"
    if r["pub_posterior_al_primer_cn"] and (r["falta_desde_primer_cn"] or 0) <= 0:
        return (
            "artefacto_datos",
            "fecha_publicacion_posterior",
            f"primer anuncio {r['primer_anuncio_cn']}, no {r['fecha_publicacion']}: "
            f"{r['dias_desde_primer_cn']} días",
        )
    if d == 0:
        return "artefacto_datos", "plazo_cero", "fin de ofertas el mismo día de la publicación"
    if r["tramitacion_code"] == "3":
        return "legitimo_explicable", "emergencia", "tramitación de emergencia (art. 120)"
    if r["basado"]:
        return (
            "legitimo_explicable",
            "basado_acuerdo_marco",
            ev + "; contrato basado: el plazo lo fija el órgano (art. 221.4.c)",
        )
    if r["excluido"]:
        return "legitimo_explicable", r["excluido"], ev + "; fuera de las reglas de la LCSP"
    if r["fecha_publicacion"] and r["fecha_publicacion"] < ENTRADA_LCSP:
        return "legitimo_explicable", "anterior_lcsp", "publicado antes de la LCSP (TRLCSP)"
    if r["falta"] is not None and r["falta"] <= 0:
        if r["prtr"]:
            sub = "prtr_urgente"
        elif r["unidad"] == "hábiles" and r["tipo_contrato"] == "Suministros":
            sub = "sumario_suministros"
        else:
            sub = "cumple_minimo"
        return "legitimo_explicable", sub, ev
    if r["dana"]:
        return "legitimo_explicable", "dana", ev + "; obra o servicio ligado a la DANA"
    sub = "falta_un_dia" if r["falta"] == 1 else "plazo_insuficiente"
    return "señal_plausible", sub, ev


# =============================================================================
# Modificación excesiva
# =============================================================================
def es_prorroga(m: dict[str, Any]) -> bool:
    """Prórroga (art. 29) y no modificación (art. 203-205): la nota lo dice, o no hay nota
    que hable de modificar y el registro amplía la duración."""
    nota = m.get("nota") or ""
    if RE_PRORROGA.search(nota):
        return True
    if RE_MODIFICADO.search(nota):
        return False
    dur = _f(m.get("duracion_modificacion"))
    return bool(dur and dur > 0)


def _unicas(mods: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Quita los registros repetidos (mismo contrato, importe e importe final)."""
    vistos, out = set(), []
    for m in mods:
        k = (
            m.get("contrato_id"),
            _f(m.get("importe_modificacion_sin_iva")),
            _f(m.get("importe_final_sin_iva")),
        )
        if k not in vistos:
            vistos.add(k)
            out.append(m)
    return out


def cadenas_por_lote(mods: list[dict[str, Any]], importes: list[float]) -> list[dict[str, Any]]:
    """Reconstruye la secuencia de modificaciones de cada contrato o lote: un registro continúa
    una cadena si importe_final − importe_modificación coincide con el importe vigente de la
    cadena, o la empieza si coincide con el importe adjudicado de un resultado. Los registros
    que no encajan en ninguna cadena tienen un importe final incoherente."""
    cadenas: list[dict[str, Any]] = []

    def igual(x: float, y: float) -> bool:
        return abs(x - y) <= max(1.0, 0.005 * abs(y))

    # Varias pasadas: los registros no siempre vienen en orden cronológico.
    pendientes = [
        (m, imp, fin)
        for m in mods
        if (imp := _f(m.get("importe_modificacion_sin_iva"))) is not None
        and (fin := _f(m.get("importe_final_sin_iva"))) is not None
    ]
    avance = True
    while pendientes and avance:
        avance = False
        for item in list(pendientes):
            m, imp, fin = item
            prev = fin - imp
            c = next((c for c in cadenas if igual(prev, c["vigente"])), None)
            if c is None:
                ini = next((x for x in importes if igual(prev, x)), None)
                if ini is None:
                    continue
                c = {"inicial": ini, "vigente": ini, "modificados": 0.0, "total": 0.0, "n": 0}
                cadenas.append(c)
            c["vigente"] = fin
            c["total"] += imp
            c["n"] += 1
            if not es_prorroga(m) and not RE_REVISION.search(m.get("nota") or ""):
                c["modificados"] += imp
            pendientes.remove(item)
            avance = True
    return cadenas


def rasgos_modificacion(a: pd.Series, versiones: list[dict[str, Any]]) -> dict[str, Any]:
    e = versiones[-1]
    brutas = e.get("modificaciones") or []
    mods = _unicas(brutas)
    res = [
        x
        for x in e.get("resultados") or []
        if x.get("importe_sin_iva") and (x.get("resultado_code") or "") not in "34567"
    ]
    adj = _f(a["importe_adjudicacion_sin_iva"]) or 0.0
    pres = _f(a["presupuesto_sin_iva"]) or 0.0
    importes_res = sorted({x["importe_sin_iva"] for x in res} | ({adj} if adj else set()))
    imp = [_f(m.get("importe_modificacion_sin_iva")) or 0.0 for m in mods]
    pro = [es_prorroga(m) for m in mods]
    rev = [bool(RE_REVISION.search(m.get("nota") or "")) for m in mods]
    prev = [bool(RE_PREVISTA.search(m.get("nota") or "")) for m in mods]
    s_total = sum(imp)
    s_mod = sum(i for i, p, r in zip(imp, pro, rev, strict=True) if not p and not r)
    s_no_prev = sum(
        i for i, p, r, v in zip(imp, pro, rev, prev, strict=True) if not p and not r and not v
    )
    cad = cadenas_por_lote(mods, importes_res)
    con_final = sum(
        1
        for m in mods
        if _f(m.get("importe_modificacion_sin_iva")) is not None
        and _f(m.get("importe_final_sin_iva")) is not None
    )
    repite = any(
        abs(i - adj) < 1
        and not p
        and (f := _f(m.get("importe_final_sin_iva"))) is not None
        and abs(f - (adj + i)) > 0.01 * adj
        for i, m, p in zip(imp, mods, pro, strict=True)
    )
    texto = _texto(versiones) + " " + " ".join(m.get("nota") or "" for m in mods)

    def pct(x: float) -> float | None:
        return 100 * x / adj if adj else None

    return {
        "pct_indicador": a["valor"],
        "n_registros": len(brutas),
        "n_modificaciones": len(mods),
        "n_prorrogas": sum(pro),
        "n_revision_precios": sum(rev),
        "n_previstas": sum(prev),
        "n_lotes_resultados": len({x["importe_sin_iva"] for x in res}),
        "importe_modificaciones": s_total,
        "importe_modificados": s_mod,
        "adjudicado": adj,
        "presupuesto": pres,
        "pct_total": pct(s_total),
        "pct_modificados": pct(s_mod),
        "pct_no_previstas": pct(s_no_prev),
        "n_en_cadena": sum(c["n"] for c in cad),
        "n_fuera_de_cadena": con_final - sum(c["n"] for c in cad),
        "pct_lote_total": max((100 * c["total"] / c["inicial"] for c in cad), default=None),
        "pct_lote_modificados": max(
            (100 * c["modificados"] / c["inicial"] for c in cad), default=None
        ),
        "registro_repite_adjudicacion": repite,
        "adjudicado_simbolico": bool(adj and (adj < 100 or (pres and adj < 0.1 * pres))),
        "notas": " | ".join((m.get("nota") or "")[:90] for m in mods if m.get("nota")),
        "emergencia": a["tramitacion_code"] == "3" or bool(RE_DANA.search(texto)),
        "covid": bool(re.search(r"covid|coronavirus|pandemia", texto, re.IGNORECASE)),
        "objeto": e.get("objeto"),
    }


def pct_referencia(r: dict[str, Any]) -> tuple[float | None, float | None]:
    """(% total, % sin prórrogas ni revisiones) de referencia: por lote si las
    modificaciones encadenan sin registros sueltos; si no, sobre el contrato."""
    if r["n_en_cadena"] and not r["n_fuera_de_cadena"]:
        return r["pct_lote_total"], r["pct_lote_modificados"]
    return r["pct_total"], r["pct_modificados"]


def sugerir_modificacion(r: dict[str, Any]) -> tuple[str, str, str]:
    tot, mod = pct_referencia(r)
    ev = (
        f"indicador {r['pct_indicador']:.0f} %; sobre el adjudicado {tot or 0:.0f} % "
        f"(sin prórrogas ni revisiones {mod or 0:.0f} %); {r['n_registros']} registros "
        f"({r['n_modificaciones']} distintos, {r['n_fuera_de_cadena']} con importe final "
        f"incoherente), {r['n_prorrogas']} prórrogas"
    )
    if not r["adjudicado"]:
        return "indeterminado", "sin_importe_base", ev
    if r["registro_repite_adjudicacion"]:
        return "artefacto_datos", "registro_repite_adjudicacion", ev
    if r["adjudicado_simbolico"]:
        return "artefacto_datos", "adjudicado_simbolico", ev + "; adjudicado < 10 % del presupuesto"
    if tot is not None and tot <= MOD_LIMITE + 0.01:
        if r["n_registros"] > r["n_modificaciones"]:
            sub = "registros_duplicados"
        elif r["n_lotes_resultados"] > 1:
            sub = "multilote"
        else:
            sub = "denominador"
        return "artefacto_datos", sub, ev
    if mod is not None and mod <= MOD_LIMITE + 0.01:
        solo_rev = r["n_revision_precios"] and not r["n_prorrogas"]
        return "legitimo_explicable", "revision_precios" if solo_rev else "prorroga", ev
    if r["n_fuera_de_cadena"] and r["n_en_cadena"] and (r["pct_lote_total"] or 0) <= MOD_LIMITE:
        return "artefacto_datos", "registros_incoherentes", ev
    if r["pct_no_previstas"] is not None and r["pct_no_previstas"] <= MOD_LIMITE + 0.01:
        return "legitimo_explicable", "previstas_en_pliego", ev
    if r["emergencia"]:
        return "legitimo_explicable", "emergencia", ev
    return "señal_plausible", "modificado_sobre_limite", ev


# =============================================================================
# Empresa reciente
# =============================================================================
MATERIALIDAD = 15_000.0  # umbral del contrato menor de servicios y suministros


class ContextoEmpresas:
    """Datos del almacén para revisar el cruce adjudicatario ↔ hoja del BORME."""

    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self.cruce = con.sql(
            """SELECT a.contrato_id AS id, a.adjudicatario_nombre AS nombre,
                      a.adjudicatario_nif AS nif, k.clave, x.hoja, x.denominacion,
                      x.fecha_constitucion, x.capital
               FROM alertas_contratos al
               JOIN contratos c ON c.id = al.contrato_id
               JOIN adjudicaciones a ON a.contrato_id = c.id
               JOIN claves_nombres k ON k.nombre = a.adjudicatario_nombre
               JOIN cruce_empresas x ON x.clave = k.clave
               WHERE al.indicador = 'empresa_reciente'
                 AND c.fecha_ref BETWEEN x.fecha_constitucion AND x.fecha_constitucion + 365"""
        ).df()
        nifs = sorted(set(self.cruce["nif"].dropna()))
        hojas = sorted(set(self.cruce["hoja"].dropna()))
        # Primera aparición del NIF en contratos y subvenciones (con cualquier denominación).
        self.primera = dict(
            con.execute(
                """WITH n AS (SELECT unnest(?::VARCHAR[]) AS nif)
                   SELECT nif, min(f) FROM (
                     SELECT a.adjudicatario_nif AS nif, c.fecha_ref AS f
                     FROM adjudicaciones a JOIN contratos c ON c.id = a.contrato_id
                     WHERE a.adjudicatario_nif IN (SELECT nif FROM n)
                     UNION ALL
                     SELECT beneficiario_nif, fecha_concesion FROM subvenciones
                     WHERE beneficiario_nif IN (SELECT nif FROM n))
                   GROUP BY nif""",
                [nifs],
            ).fetchall()
        )
        actos = con.execute(
            """SELECT hoja, list(DISTINCT t ORDER BY t) AS actos
               FROM borme_inscripciones, unnest(tipos_acto) AS u(t)
               WHERE hoja IN (SELECT unnest(?::VARCHAR[])) GROUP BY hoja""",
            [hojas],
        ).df()
        self.actos = dict(zip(actos["hoja"], actos["actos"], strict=True))
        por_nif = con.execute(
            """SELECT a.adjudicatario_nif AS nif, c.organo_id, c.fecha_ref,
                      coalesce(c.importe_adjudicacion_sin_iva, 0) AS importe
               FROM adjudicaciones a JOIN contratos c ON c.id = a.contrato_id
               WHERE a.adjudicatario_nif IN (SELECT unnest(?::VARCHAR[]))""",
            [nifs],
        ).df()
        self.por_nif: dict[tuple[str, str], list[tuple[dt.date | None, float]]] = {}
        for n, o, f, i in por_nif.itertuples(index=False, name=None):
            self.por_nif.setdefault((n, o), []).append((_fecha(f), float(i)))
        self._referencia(con)

    def primer_anio(self, nif: str | None, organo: str, fc: dt.date | None) -> tuple[int, float]:
        """Contratos e importe adjudicados por el órgano a la empresa en su primer año."""
        filas = [
            i
            for f, i in self.por_nif.get((nif, organo), [])
            if f and fc and fc <= f <= fc + dt.timedelta(days=365)
        ]
        return len(filas), sum(filas)

    def _referencia(self, con: duckdb.DuckDBPyConnection) -> None:
        # Referencia NIF -> fecha de constitución de todas las sociedades casadas con el
        # BORME. Desde 2019 la AEAT asigna los NIF de sociedades por series nacionales
        # correlativas, así que la numeración predice la fecha de constitución con un error
        # de días (mediana de |desvío| en las alertas: ~10 días).
        ref = con.sql(
            """SELECT DISTINCT nif, fc FROM (
                 SELECT a.adjudicatario_nif AS nif, x.fecha_constitucion AS fc
                 FROM adjudicaciones a JOIN claves_nombres k ON k.nombre = a.adjudicatario_nombre
                 JOIN cruce_empresas x ON x.clave = k.clave
                 UNION ALL
                 SELECT s.beneficiario_nif, x.fecha_constitucion
                 FROM subvenciones s JOIN claves_nombres k ON k.nombre = s.beneficiario_nombre
                 JOIN cruce_empresas x ON x.clave = k.clave)
               WHERE fc IS NOT NULL AND regexp_matches(nif, '^[AB][0-9]{8}$')"""
        ).df()
        ref["num"] = ref["nif"].str[1:].astype(np.int64)
        ref["t"] = (pd.to_datetime(ref["fc"]) - pd.Timestamp("1970-01-01")).dt.days
        ref = ref.sort_values("num").reset_index(drop=True)
        self._nums = ref["num"].to_numpy()
        self._t = ref["t"].to_numpy()

    def fecha_esperada(self, nif: str | None, k: int = 10, maxd: int = 300_000) -> dt.date | None:
        """Fecha de constitución típica de los NIF de numeración más próxima (mediana de los
        ``k`` vecinos a menos de ``maxd``), o None si hay menos de 3."""
        if not nif or not re.fullmatch(r"[AB]\d{8}", nif):
            return None
        n = int(nif[1:])
        i = int(np.searchsorted(self._nums, n))
        lo, hi = max(0, i - k - 1), min(len(self._nums), i + k + 1)
        cand = sorted(
            (abs(int(self._nums[j]) - n), int(self._t[j]))
            for j in range(lo, hi)
            if self._nums[j] != n and abs(int(self._nums[j]) - n) <= maxd
        )[:k]
        if len(cand) < 3:
            return None
        dias = float(np.median([c[1] for c in cand]))
        return (pd.Timestamp("1970-01-01") + pd.Timedelta(days=dias)).date()


FORMA_LETRA = {"SL": "B", "SA": "A", "COOP": "F", "SC": "J", "CB": "E"}


def rasgos_empresa(
    a: pd.Series, versiones: list[dict[str, Any]], ctx: ContextoEmpresas
) -> dict[str, Any]:
    e = versiones[-1]
    filas = ctx.cruce[ctx.cruce["id"] == a["id"]]
    # Con varios adjudicatarios casados, el de constitución más reciente.
    f = filas.sort_values("fecha_constitucion", ascending=False).iloc[0]
    nif = f["nif"] if isinstance(f["nif"], str) else None
    fc = _fecha(f["fecha_constitucion"])
    primera = _fecha(ctx.primera.get(nif)) if nif else None
    esperada = ctx.fecha_esperada(nif)
    forma = (f["clave"] or "|").split("|")[1]
    letra = nif[0] if nif else None
    res = [x for x in e.get("resultados") or [] if x.get("adjudicatarios")]
    n_ofertas = max((x.get("n_ofertas") or 0 for x in res), default=0) or None
    n_org, imp_org = ctx.primer_anio(nif, a["organo_id"], fc)
    return {
        "adjudicatario": f["nombre"],
        "nif": nif,
        "denominacion_borme": f["denominacion"],
        "hoja": f["hoja"],
        "fecha_constitucion": fc,
        "capital": f["capital"],
        "dias_desde_constitucion": a["valor"],
        "primera_aparicion_nif": primera,
        "dias_nif_antes": (fc - primera).days if fc and primera else None,
        "fecha_esperada_por_nif": esperada,
        "desvio_nif_dias": (fc - esperada).days if fc and esperada else None,
        "forma": forma,
        "nif_incoherente_forma": bool(
            letra and letra.isalpha() and forma in FORMA_LETRA and letra != FORMA_LETRA[forma]
        ),
        "actos_borme": list(ctx.actos.get(f["hoja"], [])),
        "feed": a["feed"],
        "procedimiento": a["procedimiento"],
        "n_ofertas": n_ofertas,
        "importe": float(a["importe_alerta"] or 0),
        "contratos_mismo_organo": n_org,
        "importe_mismo_organo": imp_org,
        "excluido": _excluido_lcsp(a["tipo_contrato"], _texto(versiones)),
        "objeto": e.get("objeto"),
    }


def _concurrencia(r: dict[str, Any]) -> bool:
    return (
        r["feed"] == "licitaciones"
        and r["procedimiento"] in ("Abierto", "Abierto simplificado", "Restringido")
        and (r["n_ofertas"] or 0) >= 2
    )


def sugerir_empresa(r: dict[str, Any]) -> tuple[str, str, str]:
    ev = (
        f"{r['nif']} ↔ hoja {r['hoja']} constituida el {r['fecha_constitucion']}; NIF visto "
        f"desde {r['primera_aparicion_nif']}; su numeración corresponde a "
        f"{r['fecha_esperada_por_nif']}"
    )
    if r["nif_incoherente_forma"]:
        return "artefacto_datos", "forma_no_casa_nif", ev
    if r["dias_nif_antes"] is not None and r["dias_nif_antes"] > 90:
        return "artefacto_datos", "nif_anterior_a_constitucion", ev
    if r["desvio_nif_dias"] is not None and abs(r["desvio_nif_dias"]) > 365:
        return "artefacto_datos", "nif_de_otra_epoca", ev
    if any(re.search(r"Escisi|Fusi|Transformaci", x) for x in r["actos_borme"]):
        return "legitimo_explicable", "reestructuracion", ev + f"; actos {r['actos_borme']}"
    if r["excluido"]:
        return "legitimo_explicable", "adquirente_patrimonial", ev
    if _concurrencia(r):
        return "legitimo_explicable", "gana_en_concurrencia", ev + f"; {r['n_ofertas']} ofertas"
    if max(r["importe"], r["importe_mismo_organo"]) < MATERIALIDAD:
        return "legitimo_explicable", "sin_materialidad", ev
    sub = "menor_a_empresa_nueva" if r["feed"] == "menores" else "adjudicacion_sin_concurrencia"
    return "señal_plausible", sub, ev


# =============================================================================
# Oferta sin baja
# =============================================================================
def rasgos_oferta(a: pd.Series, versiones: list[dict[str, Any]]) -> dict[str, Any]:
    e = versiones[-1]
    pres = _f(a["presupuesto_sin_iva"]) or 0.0
    res = [x for x in e.get("resultados") or [] if x.get("importe_sin_iva")]
    ofmin = [x["oferta_minima"] for x in res if x.get("oferta_minima")]
    ofmax = [x["oferta_maxima"] for x in res if x.get("oferta_maxima")]
    texto = _texto(versiones)
    motivo = " ".join(x.get("motivo") or "" for x in res)
    return {
        "presupuesto": pres,
        "n_ofertas": a["n_ofertas_max"],
        "motivo": motivo[:300],
        "motivo_mejoras": bool(RE_MOTIVO_MEJORAS.search(motivo)),
        "motivo_baja": bool(RE_MOTIVO_BAJA.search(motivo)),
        "motivo_unica": bool(RE_MOTIVO_UNICA.search(motivo)),
        "oferta_min_ratio": min(ofmin) / pres if ofmin and pres else None,
        "oferta_max_ratio": max(ofmax) / pres if ofmax and pres else None,
        "iva_presupuesto": (_f(e.get("presupuesto_con_iva")) or 0) / pres if pres else None,
        "sistema": e.get("sistema_contratacion_code"),
        "precios_unitarios": bool(RE_PRECIOS_UNITARIOS.search(texto)),
        "excluido": _excluido_lcsp(a["tipo_contrato"], texto),
        "tipo_contrato": a["tipo_contrato"],
        "objeto": e.get("objeto"),
    }


def _unica_en_presupuesto(r: dict[str, Any]) -> bool:
    """El motivo dice que solo una oferta fue admitida y no consta que fuera inferior al
    presupuesto (si lo fue, el importe registrado no es la oferta)."""
    mx = r["oferta_max_ratio"]
    return r["motivo_unica"] and (mx is None or mx >= 0.999)


def _cerca1(x: float | None, iva: float | None = None, tol: float = 0.001) -> bool:
    """x ≈ 1 (oferta igual al presupuesto), o ≈ IVA (oferta registrada con IVA)."""
    if x is None:
        return False
    return abs(x - 1) < tol or bool(iva and iva > 1 and abs(x / iva - 1) < tol)


def sugerir_oferta(r: dict[str, Any]) -> tuple[str, str, str]:
    mn, mx, iva = r["oferta_min_ratio"], r["oferta_max_ratio"], r["iva_presupuesto"]
    fmt = lambda x: "—" if x is None else f"{x:.3f}"  # noqa: E731
    ev = (
        f"{r['n_ofertas']} ofertas; mínima {fmt(mn)} y máxima {fmt(mx)} × presupuesto; "
        f"sistema {r['sistema']}"
    )
    if r["excluido"]:
        return "legitimo_explicable", r["excluido"], ev
    if _cerca1(mn, iva) and _cerca1(mx, iva):
        return "legitimo_explicable", "precio_fijado", ev + "; todas las ofertas en el presupuesto"
    if r["sistema"] in ("3", "4"):
        return "legitimo_explicable", "basado_acuerdo_marco", ev
    if _unica_en_presupuesto(r):
        return "señal_plausible", "unica_oferta_admitida", ev + "; motivo: única oferta admitida"
    if mn is not None and mn < 0.999:
        if r["precios_unitarios"] or (mx is not None and mx < 0.5):
            return "legitimo_explicable", "presupuesto_maximo", ev
        if mx is not None and _cerca1(mx, iva):
            return "indeterminado", "ganadora_no_es_la_mas_barata", ev
        return "artefacto_datos", "adjudicado_no_es_la_oferta", ev
    if mn is None and mx is not None and mx < 0.999:
        return "artefacto_datos", "adjudicado_no_es_la_oferta", ev
    if _cerca1(mn, iva) and mx is not None and mx > 1.001:
        return "señal_plausible", "resto_por_encima", ev + "; las demás ofertas por encima"
    if r["precios_unitarios"] or r["motivo_baja"]:
        return "legitimo_explicable", "presupuesto_maximo", ev
    if r["motivo_mejoras"]:
        return "legitimo_explicable", "precio_fijado", ev + "; se compite en mejoras o plazos"
    if mn is None:
        return "indeterminado", "sin_datos_de_ofertas", ev
    return "indeterminado", "ofertas_incoherentes", ev


# =============================================================================
# Reglas de depuración
# =============================================================================
# (nombre, tipo, función(rasgos) -> True si descarta la alerta, implementación propuesta)
Regla = tuple[str, str, Callable[[dict[str, Any]], bool], str]

REGLAS: dict[str, list[Regla]] = {
    "plazo_corto": [
        (
            "P1 sin anuncio de licitación",
            "básica",
            lambda r: not r["fechas_cn"] or r["estado"] == "Anuncio previo" or r["dias"] == 0,
            "fecha de un DOC_CN obligatoria (sin caer en otros avisos); excluir estado "
            "'Anuncio previo' y fecha_fin_ofertas = fecha_publicacion",
        ),
        (
            "P2 fecha del primer anuncio",
            "básica",
            lambda r: r["pub_posterior_al_primer_cn"] and (r["falta_desde_primer_cn"] or 0) <= 0,
            "fecha_publicacion = primer DOC_CN de todas las versiones (no de la última)",
        ),
        (
            "P3 basado, fuera de la LCSP o emergencia",
            "básica",
            lambda r: (
                bool(r["excluido"])
                or r["basado"]
                or r["tramitacion_code"] == "3"
                or bool(r["fecha_publicacion"] and r["fecha_publicacion"] < ENTRADA_LCSP)
            ),
            "excluir contratos basados en acuerdo marco o SDA (art. 221.4.c), patrimoniales, "
            "préstamos y operaciones de tesorería (art. 10), "
            "compraventa o arrendamiento de inmuebles (art. 9), emergencias y anuncios "
            "anteriores al 9-3-2018",
        ),
        (
            "P4 sumario de suministros",
            "básica",
            lambda r: (
                r["unidad"] == "hábiles"
                and r["tipo_contrato"] == "Suministros"
                and (r["dias_habiles"] or 0) >= 5
            ),
            "simplificado sumario de suministros: mínimo 5 días hábiles (≈ 7 naturales, "
            "art. 159.6.a), no 10 naturales",
        ),
        (
            "P5 PRTR: urgencia ex lege",
            "básica",
            lambda r: r["prtr"] and r["falta"] is not None and r["falta"] <= 0,
            "objeto con PRTR / Next Generation / Plan de Recuperación: plazos a la mitad "
            "(art. 50 RDL 36/2020)",
        ),
        (
            "P6 falta un solo día",
            "opcional",
            lambda r: r["falta"] == 1,
            "dias = mínimo - 1: probable cómputo incluyendo el día de publicación; "
            "mejor rebajar el peso que descartar",
        ),
    ],
    "modificacion_excesiva": [
        (
            "M1 sobre el adjudicado y sin duplicados",
            "básica",
            lambda r: (t := pct_referencia(r)[0]) is not None and t <= MOD_LIMITE + 0.01,
            "100 · Σ importe_modificacion (registros distintos por contrato, importe y "
            "final) / importe adjudicado del contrato o del lote, no "
            "max(importe_final) − Σ importe_modificacion",
        ),
        (
            "M2 sin prórrogas ni revisiones de precio",
            "básica",
            lambda r: (t := pct_referencia(r)[1]) is not None and t <= MOD_LIMITE + 0.01,
            "no sumar registros con nota de prórroga/continuidad/art. 29 o, sin nota de "
            "modificación, con duracion_modificacion > 0; ni revisiones de precio (art. 103)",
        ),
        (
            "M3 registros incoherentes",
            "básica",
            lambda r: (
                r["registro_repite_adjudicacion"]
                or r["adjudicado_simbolico"]
                or bool(
                    r["n_fuera_de_cadena"]
                    and r["n_en_cadena"]
                    and (r["pct_lote_total"] or 0) <= MOD_LIMITE
                )
            ),
            "descartar si el registro repite el importe adjudicado con un final incoherente, "
            "si el adjudicado es < 10 % del presupuesto (precio unitario) o si las "
            "modificaciones que encadenan (final − modificación = importe vigente) no "
            "superan el 50 %",
        ),
        (
            "M4 previstas en el pliego",
            "opcional",
            lambda r: (
                r["pct_no_previstas"] is not None and r["pct_no_previstas"] <= MOD_LIMITE + 0.01
            ),
            "el límite del 50 % (art. 205) es para las no previstas; las del art. 204 tienen "
            "el suyo (20 %)",
        ),
        (
            "M5 emergencias",
            "opcional",
            lambda r: r["emergencia"],
            "tramitacion_code = '3' o DANA",
        ),
    ],
    "empresa_reciente": [
        (
            "E1 NIF anterior a la constitución",
            "básica",
            lambda r: r["dias_nif_antes"] is not None and r["dias_nif_antes"] > 90,
            "el NIF aparece en contratos o subvenciones más de 90 días antes de la constitución",
        ),
        (
            "E2 NIF de otra época",
            "básica",
            lambda r: r["desvio_nif_dias"] is not None and abs(r["desvio_nif_dias"]) > 365,
            "la numeración del NIF corresponde a sociedades constituidas en otra fecha",
        ),
        (
            "E3 forma jurídica ≠ letra del NIF",
            "básica",
            lambda r: r["nif_incoherente_forma"],
            "SL ↔ B, SA ↔ A, cooperativa ↔ F",
        ),
        (
            "E4 compraventas y concesiones",
            "básica",
            lambda r: bool(r["excluido"]),
            "tipos al alza, inmuebles: el adquirente suele ser una sociedad vehículo",
        ),
        (
            "E5 gana en concurrencia",
            "opcional",
            _concurrencia,
            "procedimiento abierto o restringido con 2 o más ofertas",
        ),
        (
            "E6 sin materialidad",
            "opcional",
            lambda r: max(r["importe"], r["importe_mismo_organo"]) < MATERIALIDAD,
            "el contrato y lo adjudicado por ese órgano a la empresa < 15.000 €",
        ),
    ],
    "oferta_sin_baja": [
        (
            "O1 todas las ofertas en el presupuesto",
            "básica",
            lambda r: (
                _cerca1(r["oferta_min_ratio"], r["iva_presupuesto"])
                and _cerca1(r["oferta_max_ratio"], r["iva_presupuesto"])
            ),
            "oferta mínima ≈ máxima ≈ presupuesto (con o sin IVA): el precio lo fija el "
            "órgano y se compite en calidad",
        ),
        (
            "O2 basado en acuerdo marco o SDA",
            "básica",
            lambda r: r["sistema"] in ("3", "4"),
            "sistema_contratacion_code IN ('3', '4') (columna nueva)",
        ),
        (
            "O3 hubo ofertas más bajas",
            "básica",
            lambda r: (
                r["oferta_min_ratio"] is not None
                and r["oferta_min_ratio"] < 0.999
                and not _unica_en_presupuesto(r)
            ),
            "oferta_minima < presupuesto: el importe registrado no es la oferta ganadora "
            "(presupuesto máximo, precios unitarios o error de registro)",
        ),
        (
            "O4 fuera de la LCSP o al alza",
            "básica",
            lambda r: bool(r["excluido"]),
            "tipos al alza, préstamos (art. 10), inmuebles (art. 9)",
        ),
        (
            "O7 el motivo explica el precio",
            "básica",
            lambda r: (r["motivo_baja"] or r["motivo_mejoras"]) and not _unica_en_presupuesto(r),
            "motivo de adjudicación con baja sobre precios unitarios, o adjudicación por mejoras, "
            "garantía o plazo (el precio no compite)",
        ),
        (
            "O5 precios unitarios en el objeto",
            "opcional",
            lambda r: r["precios_unitarios"],
            "suministros sucesivos, energía, combustible, reactivos, medicamentos...",
        ),
        (
            "O6 sin datos de ofertas",
            "opcional",
            lambda r: r["oferta_min_ratio"] is None and not _unica_en_presupuesto(r),
            "exigir oferta_minima registrada para poder distinguir precio fijado de colusión",
        ),
    ],
}

RASGOS: dict[str, Callable[..., dict[str, Any]]] = {
    "plazo_corto": rasgos_plazo,
    "modificacion_excesiva": rasgos_modificacion,
    "empresa_reciente": rasgos_empresa,
    "oferta_sin_baja": rasgos_oferta,
}
SUGERIR: dict[str, Callable[[dict[str, Any]], tuple[str, str, str]]] = {
    "plazo_corto": sugerir_plazo,
    "modificacion_excesiva": sugerir_modificacion,
    "empresa_reciente": sugerir_empresa,
    "oferta_sin_baja": sugerir_oferta,
}


def reglas_que_descartan(indicador: str, r: dict[str, Any], tipo: str = "todas") -> list[str]:
    return [n for n, t, f, _ in REGLAS[indicador] if (tipo == "todas" or t == tipo) and f(r)]


# =============================================================================
# Muestra
# =============================================================================
def estratos(al: pd.DataFrame, n_mayores: int = N_MAYORES) -> pd.DataFrame:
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
    med = al["importe_alerta"].median()
    al["tamano"] = np.where(al["importe_alerta"] >= med, "grande", "pequeño")
    al["periodo"] = np.where(
        pd.to_datetime(al["fecha_ref"]) >= INICIO_ESTUDIO, "estudio", "linea_base"
    )
    rk = al["importe_alerta"].rank(ascending=False, method="first")
    al["top"] = rk <= n_mayores
    al["estrato"] = np.where(
        al["top"], "mayores", al["tipo_organo"] + " | " + al["tamano"] + " | " + al["periodo"]
    )
    return al


def muestra(al: pd.DataFrame, n: int = N_MUESTRA, semilla: int = SEMILLA) -> pd.DataFrame:
    """Los ``N_MAYORES`` de mayor importe con certeza y el resto repartido entre estratos
    (tipo de órgano × tamaño × periodo) de forma proporcional, con al menos uno por estrato
    (dos si tiene diez o más). ``peso`` = tamaño del estrato / casos muestreados."""
    al = estratos(al)
    rng = np.random.default_rng(semilla)
    resto = al[~al["top"]]
    tam = resto.groupby("estrato").size().sort_index()
    cupo = n - int(al["top"].sum())
    asig = {e: min(k, 2 if k >= 10 else 1) for e, k in tam.items()}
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


def clave(contrato_id: str) -> str:
    return contrato_id.rstrip("/").rsplit("/", 1)[-1]


# =============================================================================
# Clasificación manual
# =============================================================================
# REVISION[indicador][clave] = nota (confirma la clase y subcausa sugeridas) o
# (clase, subcausa, nota) cuando la revisión corrige la sugerencia. Revisada la entrada
# completa de cada caso (todas las versiones, avisos, resultados, modificaciones, motivo).
SP, LE, AD, IN = CLASES
REVISION: dict[str, dict[str, str | tuple[str, str, str]]] = {
    "plazo_corto": {
        "10579969": "préstamo a largo plazo de 36 M€: servicio financiero excluido (art. 10)",
        "15636769": (
            AD,
            "importe_erroneo",
            "presupuesto de 44,5 M€ para cambiar la cubierta de una escuela de música (error de "
            "registro; serían ~44.489 €): como sumario de obras, 10 días hábiles cumplen",
        ),
        "18025011": "préstamo de 106 M€ de la Diputación: excluido (art. 10)",
        "20417068": "préstamo de 138 M€ de la Diputación: excluido (art. 10)",
        "7212392": "operación de tesorería de 49,5 M€: excluida (art. 10)",
        "9272833": "operación de tesorería de 28 M€: excluida (art. 10)",
        "13689496": "obras por simplificado con 15 días naturales; la ley exige 20 (art. 159.3)",
        "15340176": "anuncio el 17-7 republicado el 24-7; desde el primero hay 20 días: cumple",
        "15482579": "obras por simplificado con 15 días; mínimo 20",
        "20269572": "obras por simplificado con 15 días; mínimo 20",
        "20446936": "concesión publicada el 4-9-2026 con plazo prorrogado al 23-11; el almacén "
        "toma la republicación del 16-11 (7 días): artefacto",
        "10583239": "14 días frente a 15: cuenta el día de publicación",
        "11112308": "obras por simplificado con 15 días; mínimo 20",
        "11412555": "sumario de suministros: 5 días hábiles cumplen",
        "12656746": "14 días frente a 15",
        "3850752": "obras por simplificado con 19 días frente a 20",
        "12927535": "enajenación de aprovechamiento cinegético (tipo Privado): patrimonial",
        "14465555": "sumario de suministros: 5 días hábiles cumplen",
        "17817382": (
            AD,
            "registro_sin_contenido",
            "objeto «servicios varios», 300 € de valor y 30 € adjudicados: registro de prueba o "
            "incompleto",
        ),
        "18055306": "sumario de suministros: 5 días hábiles cumplen",
        "20262089": "solo hay aviso de adjudicación: la «publicación» es la adjudicación",
        "2965053": "autorizaciones demaniales para las Fallas: patrimonial",
        "3829206": "14 días frente a 15 (contrato administrativo especial de stands)",
        "4323580": "sumario de suministros: 5 días hábiles cumplen",
        "7813488": "autorización de chiringuitos de playa: patrimonial",
        "9074754": "enajenación de pastos: patrimonial",
        "9478777": "aprovechamientos cinegéticos: patrimonial",
        "13121165": "14 días frente a 15",
        "18293439": "obras por simplificado (VAERSA) con 17 días; mínimo 20",
        "11563163": "servicio por sumario con 6 días hábiles; mínimo 10 hábiles",
        "12021169": "14 días frente a 15",
        "13080524": "sumario de suministros (licencias): 5 días hábiles cumplen",
        "18421768": "sin anuncio de licitación en ninguna versión",
        "11520209": "sumario de suministros: 5 días hábiles cumplen",
        "7019849": "autorización de ocupación de espacios: patrimonial",
        "19337675": "SARA con fondos PRTR (urgente: 15 días) y 13 días",
        "19871879": "SARA con anuncio previo: mínimo 15 días; 14",
        "2927789": "Aena, suministro de 38.500 € por abierto con 13 días frente a 15",
        "5947383": "Aena, suministros COVID (junio de 2020) con 14 días frente a 15",
        "18377385": "renting por simplificado con 12 días frente a 15 (empresa pública)",
        "19645760": "servicio por sumario con 5 días hábiles; mínimo 10 hábiles",
        "2709804": "sumario de suministros: 5 días hábiles cumplen",
        "3661898": "sumario de suministros: 5 días hábiles cumplen",
        "7482830": (
            LE,
            "adjudicacion_directa_posible",
            "Correos (poder adjudicador no Administración): obra de 25.800 € que podía "
            "adjudicarse directamente (art. 318.a)",
        ),
        "7784553": "sumario de suministros (vestuario militar): 5 días hábiles cumplen",
    },
    "modificacion_excesiva": {
        "17125850": "emergencia DANA: dos registros de 8,9 y 13,8 M€ sobre lotes de 54,2 M€ "
        "(26 %); el 50 % sale del denominador max(final) − Σ",
        "6526807": (
            IN,
            "lote_sin_aclarar",
            "lote 10 de la alimentación hospitalaria: +5 % por menús y +2,3 M€ (76 %) con 12 meses "
            "y la nota «incremeto de pensiones»: puede ser prórroga o ampliación; el contrato "
            "entero (79 M€) solo sube un 3 %",
        ),
        "6708684": "conservación de carreteras: tres registros de 5,1 M€ (el mismo modificado) "
        "sobre 25,6 M€ = 20 %",
        "7497668": "tres registros iguales de 5,1 M€ sobre 16,4 M€ por lote: 21 %",
        "9007075": "limpieza de centros docentes, 25 lotes: 58 modificaciones pequeñas (4 %)",
        "9380627": "planta de residuos del Plan Zonal 5 (concesión de 2015): cuatro modificados "
        "encadenados de 48,9 a 80,8 M€ (+65 %)",
        "13214473": "prórroga de 2 años (vales de compra)",
        "13584697": "prórroga de la cabalgata",
        "1750761": "prórroga de 12 meses sin nota",
        "8174079": "dos lotes con modificados del 38 % y 47 %",
        "8916839": "el mismo modificado de 1,41 M€ registrado tres veces: 49,6 %",
        "13073582": "dos prórrogas anuales",
        "13728416": "prórroga de 2 años",
        "11553238": "programa de nóminas (negociado): dos ampliaciones de módulos, +95 %",
        "12877312": (
            IN,
            "lote_sin_aclarar",
            "telefonía basada en acuerdo marco: +2.352 € sobre una partida de 2.869 € (82 %), un "
            "15 % del total; importe pequeño, probablemente consumo",
        ),
        "3006121": "prórroga de 12 meses (ordenadores)",
        "12964980": "dos prórrogas y dos ajustes de consumo (48 % sin prórrogas)",
        "14931048": "dos prórrogas anuales",
        "17329334": "prórroga de un año",
        "10174357": "obra de emergencia ampliada tras la inspección del emisario",
        "1527924": "prórroga de dos años y una modificación de 0 €",
        "2281398": "prórroga anual",
        "2320636": "prórrogas anuales de los dos lotes",
        "5959148": "prórroga anual y prórroga de 3 meses hasta el nuevo contrato",
        "5993742": "dos prórrogas",
        "6151103": "registro de 1.357.996 € (= adjudicado) con importe final de 1,5 M€",
        "8747329": "FGV, dirección de obra: dos «modificaciones no previstas» (+75 %)",
        "13384660": "prórroga de 2 años",
        "16316517": "prórroga de un año",
        "18493023": "prórroga de un año",
        "11673571": "dos prórrogas anuales",
        "2634608": "prórrogas de un suministro por necesidades (DA 33ª)",
        "3288234": "prórroga anual",
        "4126834": "prórroga de un año sin nota",
        "6998642": "prórroga de 12 meses sin nota",
        "17458065": "Aena: «MODIFICACION - PRORROGA»",
        "17580494": "Aena: «MODIFICACION - PRORROGA»",
        "4089856": "continuidad hasta el nuevo contrato (art. 29.4)",
        "6628504": "gas: modificación prevista (26 %) más no prevista (33 %), cada una en su "
        "límite; crisis energética de 2021",
        "17085479": "Aena: «MODIFICACION - PRORROGA»",
        "17788632": "Aena: «MODIFICACION - PRORROGA»",
        "3371820": "dos ampliaciones pequeñas (17 %) y una prórroga",
        "4265795": "prórroga de un mes: 49 % sobre el adjudicado",
        "6693653": "Aena: dos prórrogas",
        "7127268": "Aena: dos prórrogas",
    },
    "empresa_reciente": {
        "15169218": "Termalismo Valenciano 2024-2027 (11,6 M€) por negociado sin publicidad a una "
        "SL de 3.000 € constituida 9 meses antes",
        "15778792": "patrocinio de eventos festivos (2,8 M€) por negociado sin publicidad a una "
        "sociedad recién constituida",
        "16254755": "permuta de suelo de la EVHA: sociedad vehículo, 4 ofertas",
        "16586527": "explotación de camping: concesión al alza, 2 ofertas",
        "18773455": "venta de parcela industrial: sociedad vehículo",
        "7065111": "mascarillas FFP2 (3,1 M€, negociado, 2020) a una sociedad constituida 8 meses "
        "antes; contexto COVID",
        "14390155": "menor de 3.500 €",
        "16311009": "menor de 7.040 €",
        "16486369": "menor de 8.400 €",
        "13919114": "abierto con 2 ofertas",
        "17132439": "abierto con 5 ofertas",
        "17716652": "abierto con 3 ofertas",
        "18486300": "simplificado con una sola oferta (21.865 €)",
        "11138914": "menor de 4.600 €",
        "11375846": "menor de 20.431 € (punto limpio de caravanas) a una sociedad del sector",
        "13123836": "menor de 8.000 €",
        "7034168": "concesión de bar-cafetería",
        "13226534": "menores de ferretería por 1.446 €",
        "14213777": "menor de 235 €",
        "15334349": "comidas de mayores, 2.200 €",
        "18158394": "menor de 39 €",
        "18296600": "menor de 550 €",
        "18364930": "menor de 500 €",
        "18544761": "menor de 496 €",
        "12892720": "menor de 1.510 €",
        "12904132": "menor de 1.240 €",
        "6812453": "menor de 90 €",
        "7679165": "menor de 0 €",
        "9937295": "menor de 2.438 €",
        "16601830": "espectáculo de 6.000 €",
        "17505887": "catering de 9.725 €",
        "11188114": "formación, 2.843 €",
        "4307109": "abierto con 4 ofertas",
        "17377645": "menor de 1.310 €",
        "19633182": "menor de 2.000 €",
        "11868348": "menor de 350 €",
        "8164727": "nueve menores en su primer año con el mismo órgano (31.305 €)",
        "17205402": "menor de 8.000 €",
        "18325963": "menor de 3.500 €",
        "3698291": "Unión de Mutuas: sumario con una oferta (18.978 €)",
        "5439260": "simplificado con 14 ofertas",
        "17564733": "menor de 2.250 €",
        "18076935": "menor de 142 €",
        "5727390": "taller de camiones: 29 menores de la Diputación en su primer año (27.973 €)",
        "8055965": "cuatro menores de consultoría en su primer año (18.514 €)",
    },
    "oferta_sin_baja": {
        "12058717": "transporte por carretera: ofertas de 0,74 a 0,96 × presupuesto y "
        "adjudicado = presupuesto",
        "12058719": "transporte por carretera: ofertas de 0,72 a 0,97 × presupuesto",
        "12751747": "transporte por carretera: ofertas de 0,82 a 0,91 × presupuesto",
        "15462880": "electricidad basada en acuerdo marco",
        "18025011": "préstamo de 106 M€: se compite en tipo de interés",
        "3493234": "concesión del agua: precio/canon",
        "13343019": "cinco ofertas, todas en el presupuesto: precio fijado",
        "14632486": "electricidad basada en acuerdo marco",
        "14836573": "combustible basado en acuerdo marco",
        "19893920": "motivo «oferta más ventajosa»; sin ofertas mínima y máxima",
        "20350611": "concesión de escuela infantil",
        "10763154": "ofertas de 0,88 y 0,93 × presupuesto; adjudicado = presupuesto",
        "11309207": "dos ofertas en el presupuesto",
        "11316690": "combustible: dos ofertas en el presupuesto",
        "11702412": "dos ofertas en el presupuesto",
        "2679893": "el motivo dice «baja del 39,5 % sobre los precios unitarios»",
        "4136481": "compra de inmueble (art. 9)",
        "9067985": "el motivo enumera mejoras y garantía: no se compite en precio",
        "14425553": "tres ofertas con IVA iguales al presupuesto con IVA",
        "15630393": "motivo genérico; sin ofertas mínima y máxima",
        "17890207": "el motivo puntúa plazo, acabado y garantía",
        "17922184": "renting: motivo sin precio; sin ofertas registradas",
        "18067179": "auditoría basada en acuerdo marco",
        "3972398": "el motivo puntúa plazo y garantía",
        "5598042": "el motivo dice «mejor oferta sin coste adicional»",
        "6929192": "motivo genérico (limpieza COVID por restringido)",
        "7575265": "ofertas de 0,12–0,40 × presupuesto: precios unitarios",
        "9622863": "99 puntos sobre 100; sin ofertas registradas",
        "16015716": "dos ofertas (0,94 y 1,00): gana la más cara por puntuación",
        "16152012": "basado en acuerdo marco",
        "3693205": "oferta máxima = presupuesto; sin mínima",
        "6437856": "cuatro ofertas en el presupuesto",
        "14965607": "basado en acuerdo marco",
        "19697644": "merchandising con precios unitarios",
        "20060867": "basado en acuerdo marco",
        "2913231": "motivo «mejor oferta»; sin ofertas registradas",
        "7681372": "oferta máxima 0,84 × presupuesto; adjudicado = presupuesto",
        "14870770": "fitosanitarios: ofertas de 0,72 y 0,86 (precios unitarios)",
        "15414384": "ofertas de 0,98 y 0,99; adjudicado = presupuesto",
        "8280823": "100 puntos; sin ofertas registradas",
        "8585033": "electricidad: dos ofertas en el presupuesto",
        "15488376": (
            SP,
            "unica_oferta_admitida",
            "«único clasificado»: la oferta más barata (0,75) quedó fuera y gana la del "
            "presupuesto (2.469 €)",
        ),
        "16396191": "recambios y lubricantes: probablemente por precios unitarios",
        "6249278": "el motivo dice «la única oferta admitida»",
        "8303717": "tres ofertas (0,83 a 1,00): gana la más cara por puntuación",
    },
}


# =============================================================================
# Estimación
# =============================================================================
def proporciones(m: pd.DataFrame, total: int, columna: str = "clase") -> pd.DataFrame:
    w = m["peso"]
    n_eff = w.sum() ** 2 / (w**2).sum()
    filas = []
    for valor in m[columna].dropna().unique():
        sel = m[columna] == valor
        p = float(w[sel].sum() / w.sum())
        lo, hi = wilson(p, n_eff)
        filas.append(
            {
                columna: valor,
                "n_muestra": int(sel.sum()),
                "pct_ponderado": p,
                "ic95_bajo": lo,
                "ic95_alto": hi,
                "estimado": p * total,
                "estimado_bajo": lo * total,
                "estimado_alto": hi * total,
            }
        )
    orden = {c: i for i, c in enumerate(CLASES)}
    out = pd.DataFrame(filas)
    out["_o"] = out[columna].map(lambda x: orden.get(x, 99))
    return out.sort_values(["_o", "n_muestra"], ascending=[True, False]).drop(columns="_o")


def efecto_reglas(indicador: str, m: pd.DataFrame, todos: pd.DataFrame) -> pd.DataFrame:
    filas = []
    reglas = REGLAS[indicador]
    grupos = [(n, t, [n]) for n, t, _, _ in reglas] + [
        ("TODAS (básicas)", "básica", [n for n, t, _, _ in reglas if t == "básica"]),
        ("TODAS", "todas", [n for n, _, _, _ in reglas]),
    ]
    for nombre, tipo, ns in grupos:
        en_m = m["reglas"].map(lambda lst, ns=ns: any(x in ns for x in lst))
        en_t = todos["reglas"].map(lambda lst, ns=ns: any(x in ns for x in lst))
        filas.append(
            {
                "regla": nombre,
                "tipo": tipo,
                "muestra_descarta": int(en_m.sum()),
                "muestra_señal_perdida": int((en_m & (m["clase"] == "señal_plausible")).sum()),
                "muestra_artefacto_o_legitimo": int(
                    (en_m & m["clase"].isin(["artefacto_datos", "legitimo_explicable"])).sum()
                ),
                "total_descarta": int(en_t.sum()),
                "total_quedan": int((~en_t).sum()),
            }
        )
    return pd.DataFrame(filas)


def preparar_indicador(
    con: duckdb.DuckDBPyConnection,
    indicador: str,
    versiones: dict[str, list[dict[str, Any]]],
    ctx: ContextoEmpresas | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    al = cargar_alertas(con, indicador)
    filas = []
    for _, a in al.iterrows():
        v = versiones[a["id"]]
        r = (
            RASGOS[indicador](a, v, ctx)
            if indicador == "empresa_reciente"
            else RASGOS[indicador](a, v)
        )
        clase_s, sub_s, ev = SUGERIR[indicador](r)
        filas.append(
            {
                "id": a["id"],
                "clase_sugerida": clase_s,
                "subcausa_sugerida": sub_s,
                "evidencia": ev,
                "reglas": reglas_que_descartan(indicador, r),
                "rasgos": r,
            }
        )
    rs = pd.DataFrame(filas)
    todos = estratos(al).merge(rs, on="id", how="left")
    m = muestra(al).merge(rs, on="id", how="left")
    rev = REVISION[indicador]
    k = m["id"].map(clave)
    falta = sorted(set(k) - set(rev))
    if falta and rev:
        raise KeyError(f"{indicador}: casos de la muestra sin revisar: {falta}")
    clase, sub, nota = [], [], []
    for kk, cs, ss in zip(k, m["clase_sugerida"], m["subcausa_sugerida"], strict=True):
        x = rev.get(kk, "")
        if isinstance(x, tuple):
            clase.append(x[0])
            sub.append(x[1])
            nota.append(x[2])
        else:
            clase.append(cs)
            sub.append(ss)
            nota.append(x)
    m["clase"], m["subcausa"], m["nota"] = clase, sub, nota
    m["indicador"] = indicador
    todos["indicador"] = indicador
    return todos, m


def preparar(
    con: duckdb.DuckDBPyConnection | None = None,
) -> dict[str, tuple[pd.DataFrame, pd.DataFrame]]:
    con = con or conectar()
    ids = {
        r[0]
        for r in con.execute(
            "SELECT DISTINCT contrato_id FROM alertas_contratos WHERE indicador IN "
            f"({', '.join(repr(i) for i in INDICADORES)})"
        ).fetchall()
    }
    versiones = cargar_entradas(ids)
    ctx = ContextoEmpresas(con)
    return {i: preparar_indicador(con, i, versiones, ctx) for i in INDICADORES}


COLUMNAS_CSV = (
    "indicador",
    "id",
    "link",
    "estrato",
    "peso",
    "tipo_organo",
    "organo_nombre",
    "objeto",
    "tipo_contrato",
    "procedimiento",
    "importe_alerta",
    "valor",
    "umbral",
    "clase",
    "subcausa",
    "nota",
    "clase_sugerida",
    "subcausa_sugerida",
    "evidencia",
    "reglas",
)


def main() -> None:
    res = preparar()
    pd.set_option("display.width", 220)
    salida = []
    for ind, (todos, m) in res.items():
        print(f"\n{'=' * 80}\n{ind}: {len(todos)} alertas, muestra {len(m)}")
        print(proporciones(m, len(todos)).round(3).to_string(index=False))
        print(proporciones(m, len(todos), "subcausa").round(3).to_string(index=False))
        print(f"Acuerdo clase manual / sugerida: {(m['clase'] == m['clase_sugerida']).mean():.0%}")
        print("Censo automático (clase sugerida en todas las alertas):")
        print(todos["clase_sugerida"].value_counts().to_string())
        print(todos["subcausa_sugerida"].value_counts().to_string())
        print(efecto_reglas(ind, m, todos).to_string(index=False))
        salida.append(m)
    out = pd.concat(salida, ignore_index=True)[list(COLUMNAS_CSV)].copy()
    out["objeto"] = out["objeto"].fillna("").str.split().str.join(" ")
    out["reglas"] = out["reglas"].str.join(";")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(SALIDA, index=False)
    print(f"\nMuestra clasificada: {SALIDA} ({len(out)} casos)")


if __name__ == "__main__":
    main()
