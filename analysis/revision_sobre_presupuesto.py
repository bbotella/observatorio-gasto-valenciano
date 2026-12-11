"""Revisión manual del indicador ``adjudicacion_sobre_presupuesto``.

El indicador (``analysis/indicadores/contratos.py``) marca licitaciones cuyo importe de
adjudicación sin IVA supera el presupuesto base de licitación sin IVA. Muchas son errores de
registro y no infracciones. Este módulo:

1. Extrae una muestra estratificada y reproducible de las alertas (tramo de ratio × tipo de
   órgano × tamaño, más los 20 contratos de mayor importe con certeza).
2. Calcula, a partir de la entrada completa de PLACSP (última versión de cada ``id`` en
   ``data/raw/placsp/cv/licitaciones``), los rasgos que explican el exceso: resultados
   duplicados, varios adjudicatarios, IVA incluido en el importe, duración, tipo de contrato
   (patrimoniales y concesiones se licitan al alza), emergencia, prórrogas...
3. Une la clasificación manual de cada contrato de la muestra (``ETIQUETAS``) y estima la
   proporción de cada causa en las 814 alertas, ponderando por estrato.
4. Evalúa las reglas de depuración propuestas (``REGLAS``): cuántos falsos positivos quitan en
   la muestra, cuántos casos ``posible_infraccion`` perderían y cuántas alertas quitarían del
   total.

Escribe ``data/raw/revisiones/sobre_presupuesto_muestra.csv`` (muestra clasificada) y
``sobre_presupuesto_restantes.csv`` (alertas que sobreviven a las reglas básicas). Resultados en
``docs/analisis/revision_sobre_presupuesto.md``.

Uso:  uv run python -m analysis.revision_sobre_presupuesto
"""

from __future__ import annotations

import gzip
import json
import math
import re
import statistics
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "warehouse.duckdb"
RAW_LICITACIONES = ROOT / "data" / "raw" / "placsp" / "cv" / "licitaciones"
SALIDA = ROOT / "data" / "raw" / "revisiones" / "sobre_presupuesto_muestra.csv"

INDICADOR = "adjudicacion_sobre_presupuesto"
SEMILLA = 20261211
N_MAYORES = 20  # contratos de mayor importe incluidos con certeza
N_MUESTRA = 100
TRAMOS = ((1.01, 1.2, "1,01–1,2"), (1.2, 2.0, "1,2–2"), (2.0, 5.0, "2–5"), (5.0, 9.5, "5–9,5"))

# Tipos de contrato que se licitan "al alza": el presupuesto es un precio o canon mínimo
# (enajenaciones y arrendamientos patrimoniales, autorizaciones demaniales, concesiones con
# canon, explotación de bares o máquinas, publicidad). Superarlo es lo esperado.
TIPOS_AL_ALZA = {
    "Patrimonial",
    "Concesión de Servicios",
    "Gestión de Servicios Públicos",
    "Administrativo especial",
}
# En los demás tipos (incluido "Privado", que también recoge conciertos y otros gastos) solo
# cuenta como al alza si el objeto lo dice.
RE_AL_ALZA = re.compile(
    r"\b(canon|enajenaci|alienaci|subasta|subhasta|venta de|chatarra|aprovechamiento|"
    r"aprofitament|(?:explotaci[oó]n?|gesti[oó]n)\b(?:\W+\w+){0,6}?\W+(?:bar|barras?|"
    r"cafeter[ií]a|quiosco|kiosco|kiosko|m[aáà]quinas|cantina|restaurante|chiringuito|"
    r"feria|puntos de venta)\b|barras? de bar|barras? (?:en|durante)|"
    r"autorizaci[oó]n(?:es)? (?:demanial|de uso|administrativa|para la ocupaci)|"
    r"concesi[oó]n (?:demanial|administrativa)|uso (?:com[uú]n )?especial|uso privativo|"
    r"dominio p[uú]blico|licencia de uso|publicidad (?:exterior|en)|"
    # retirada de vehículos al final de su vida útil: el gestor paga por vehículo
    r"descontaminaci[oó]n|veh[ií]culos abandonados)",
    re.IGNORECASE,
)
RE_PRORROGA = re.compile(r"pr[oò]rr[oo]g", re.IGNORECASE)
RE_EMERGENCIA = re.compile(r"emerg[eè]ncia", re.IGNORECASE)
RE_ACUERDO_MARCO = re.compile(r"acuerdo marco|acord marc|homologaci", re.IGNORECASE)
RE_PRECIOS_UNITARIOS = re.compile(
    r"precios? unitari|preus unitaris|combustible|carburante|gas propano|gas natural|"
    r"energ[ií]a el[eé]ctrica",
    re.IGNORECASE,
)

# ContractingSystemCode (CODICE): 1 establece acuerdo marco, 2 establece SDA,
# 3 basado en acuerdo marco, 4 basado en SDA.
SISTEMA_ACUERDO = {"1", "2", "3", "4"}


# =============================================================================
# Carga
# =============================================================================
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


def cargar_alertas(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.sql(
        f"""SELECT a.valor AS ratio, c.id, c.link, c.organo_nombre, c.organo_jerarquia,
                   c.ambito, c.administracion, c.objeto, c.tipo_contrato, c.procedimiento,
                   c.tramitacion, c.presupuesto_sin_iva, c.presupuesto_con_iva,
                   c.valor_estimado, c.importe_adjudicacion_sin_iva, c.n_ofertas_max,
                   c.n_lotes, c.n_modificaciones, c.fecha_ref
            FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
            WHERE a.indicador = '{INDICADOR}'
            ORDER BY c.id"""
    ).df()


def cargar_entradas(
    ids: set[str], raw_dir: Path = RAW_LICITACIONES
) -> dict[str, list[dict[str, Any]]]:
    """Todas las versiones de las entradas PLACSP de ``ids``, ordenadas por ``updated``."""
    out: dict[str, list[dict[str, Any]]] = {}
    for f in sorted(raw_dir.glob("*.jsonl.gz")):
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


def _instante(e: dict[str, Any]) -> pd.Timestamp:
    """``updated`` como instante (las cadenas mezclan +01:00 y +02:00: no se ordenan bien
    como texto)."""
    return pd.Timestamp(e.get("updated") or "1970-01-01T00:00:00+00:00")


# =============================================================================
# Estratos
# =============================================================================
def tramo_ratio(r: float) -> str:
    for lo, hi, nombre in TRAMOS:
        if lo <= r < hi:
            return nombre
    return TRAMOS[-1][2] if r >= TRAMOS[-1][1] else TRAMOS[0][2]


def tipo_organo(nombre: str | None, ambito: str | None, administracion: str | None, jer) -> str:
    """``generalitat`` (Generalitat y su sector público, FGV incluida), ``ayuntamiento``
    (ayuntamientos y sus organismos) u ``otros`` (diputaciones, Estado, universidades...)."""
    n = nombre if isinstance(nombre, str) else ""
    jer = list(jer) if jer is not None else []
    adm = administracion if isinstance(administracion, str) else ""
    if re.search(r"Ayuntamiento|Ajuntament|Alcald|Municipal|Concejal", n) or (
        ambito == "local" and not adm.startswith("DIP")
    ):
        return "ayuntamiento"
    local = any("ENTIDADES LOCALES" in x for x in jer)
    if adm == "GVA" and ambito == "autonomica" and not local and "Diputaci" not in n:
        return "generalitat"
    return "otros"


def estratos(al: pd.DataFrame) -> pd.DataFrame:
    al = al.copy()
    al["tramo"] = al["ratio"].map(tramo_ratio)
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
    mediana = al["importe_adjudicacion_sin_iva"].median()
    al["tamano"] = np.where(al["importe_adjudicacion_sin_iva"] >= mediana, "grande", "pequeño")
    rk = al["importe_adjudicacion_sin_iva"].rank(ascending=False, method="first")
    al["top"] = rk <= N_MAYORES
    al["estrato"] = np.where(
        al["top"], "top20", al["tramo"] + " | " + al["tipo_organo"] + " | " + al["tamano"]
    )
    return al


def muestra(al: pd.DataFrame, n: int = N_MUESTRA, semilla: int = SEMILLA) -> pd.DataFrame:
    """Muestra estratificada: los ``N_MAYORES`` de mayor importe con certeza y el resto
    repartido entre estratos (tramo × órgano × tamaño) de forma proporcional, con al menos
    un contrato por estrato (dos si tiene diez o más). Añade el peso de extrapolación
    (``peso`` = tamaño del estrato / contratos muestreados del estrato)."""
    al = estratos(al)
    rng = np.random.default_rng(semilla)
    resto = al[~al["top"]]
    tam = resto.groupby("estrato").size().sort_index()
    cupo = n - int(al["top"].sum())
    asig = {e: (2 if k >= 10 else 1) for e, k in tam.items()}
    libre = cupo - sum(asig.values())
    if libre > 0:  # resto proporcional al tamaño (mayores restos)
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
def _meses(duracion: Any, unidad: str | None) -> float | None:
    try:
        d = float(duracion)
    except (TypeError, ValueError):
        return None
    if d <= 0:
        return None
    return {"ANN": d * 12, "MON": d, "DAY": d / 30.4}.get(unidad or "", None)


def _cerca(x: float | None, objetivos: tuple[float, ...], tol: float = 0.02) -> bool:
    return x is not None and any(abs(x / o - 1) <= tol for o in objetivos)


def rasgos(versiones: list[dict[str, Any]]) -> dict[str, Any]:
    """Rasgos de la última versión de una entrada PLACSP que ayudan a explicar por qué la
    adjudicación supera el presupuesto."""
    e = versiones[-1]
    pres = e.get("presupuesto_sin_iva") or 0.0
    res = [r for r in e.get("resultados") or [] if r.get("importe_sin_iva") is not None]
    imps = [r["importe_sin_iva"] for r in res]
    total = sum(imps) if imps else None
    con = [r.get("importe_con_iva") for r in res]
    total_con = sum(c for c in con if c) if any(con) else None
    iva_adj = [
        round(c / s, 3) for c, s in zip(con, imps, strict=True) if c and s and s > 0 and c > 0
    ]
    ofmax = [r["oferta_maxima"] for r in res if r.get("oferta_maxima")]
    ofmin = [r["oferta_minima"] for r in res if r.get("oferta_minima")]
    meses = _meses(e.get("duracion"), e.get("duracion_unidad"))
    anios = meses / 12 if meses else None
    ratio = total / pres if total and pres else None
    texto = " ".join(str(e.get(k) or "") for k in ("objeto", "titulo"))
    contratos = {r.get("contrato_id") for r in res if r.get("contrato_id")}
    adjud = {(a.get("nif"), a.get("nombre")) for r in res for a in r.get("adjudicatarios") or []}
    mods = e.get("modificaciones") or []
    pres_hist = sorted(
        {v["presupuesto_sin_iva"] for v in versiones if v.get("presupuesto_sin_iva")}
    )
    imp_hist = sorted(
        {
            v["importe_adjudicacion_sin_iva"]
            for v in versiones
            if v.get("importe_adjudicacion_sin_iva")
        }
    )
    return {
        "ratio": ratio,
        "presupuesto": pres,
        "presupuesto_con_iva": e.get("presupuesto_con_iva"),
        "iva_presupuesto": round(e["presupuesto_con_iva"] / pres, 3)
        if pres and e.get("presupuesto_con_iva")
        else None,
        "valor_estimado": e.get("valor_estimado"),
        "importe": total,
        "importe_con_iva": total_con,
        "n_resultados": len(res),
        "importes_resultados": imps,
        "max_resultado_ratio": max(imps) / pres if imps and pres else None,
        "resultados_duplicados": len(imps) - len(set(imps)),
        "n_contratos": len(contratos),
        "n_adjudicatarios": len(adjud),
        "lotes_resultados": len({r.get("lote") for r in res if r.get("lote")}),
        "n_lotes_entrada": len(e.get("lotes") or []),
        "iva_adjudicacion": statistics.median(iva_adj) if iva_adj else None,
        "oferta_maxima": max(ofmax) if ofmax else None,
        "oferta_minima": min(ofmin) if ofmin else None,
        "meses": meses,
        "ratio_por_anio": ratio / anios if ratio and anios and anios >= 1.5 else None,
        "tipo_contrato": e.get("tipo_contrato"),
        "procedimiento": e.get("procedimiento"),
        "tramitacion": e.get("tramitacion"),
        "sistema_contratacion": e.get("sistema_contratacion_code"),
        "n_modificaciones": len(mods),
        "importe_modificaciones": sum(m.get("importe_modificacion_sin_iva") or 0 for m in mods),
        "presupuestos_historicos": pres_hist,
        "importes_historicos": imp_hist,
        "n_versiones": len(versiones),
        "menciona_prorroga": bool(RE_PRORROGA.search(texto)),
        "menciona_emergencia": bool(RE_EMERGENCIA.search(texto))
        or e.get("tramitacion_code") == "3",
        "menciona_acuerdo_marco": bool(RE_ACUERDO_MARCO.search(texto)),
        "menciona_precios_unitarios": bool(RE_PRECIOS_UNITARIOS.search(texto)),
        "menciona_al_alza": bool(RE_AL_ALZA.search(texto)),
        "objeto": e.get("objeto"),
    }


# =============================================================================
# Reglas de depuración propuestas
# =============================================================================
# Cada regla recibe los rasgos de un contrato y devuelve True si el exceso sobre el
# presupuesto queda explicado (la alerta debería descartarse). Las "básicas" se proponen
# para integrar en el indicador; las "opcionales" son más especulativas.
def _n(x: Any) -> float:
    return float(x) if x is not None and not (isinstance(x, float) and math.isnan(x)) else 0.0


def regla_resultados_repetidos(r: dict[str, Any]) -> bool:
    """El mismo resultado aparece varias veces (adjudicado + formalizado, UTE + socias) y
    el importe agregado los suma: ningún resultado supera el presupuesto."""
    return (
        r["n_resultados"] > 1
        and r["resultados_duplicados"] > 0
        and _n(r["max_resultado_ratio"]) <= 1.01
    )


def regla_varios_adjudicatarios(r: dict[str, Any]) -> bool:
    """Varios resultados (lotes no declarados, acuerdo marco o SDA con varias empresas):
    cada uno por separado no supera el presupuesto."""
    return r["n_resultados"] > 1 and _n(r["max_resultado_ratio"]) <= 1.01


def regla_al_alza(r: dict[str, Any]) -> bool:
    """Patrimoniales, concesiones, especiales y objetos de explotación, enajenación o
    aprovechamiento: se licitan al alza y el presupuesto es un mínimo."""
    return r["tipo_contrato"] in TIPOS_AL_ALZA or r["menciona_al_alza"]


def regla_emergencia(r: dict[str, Any]) -> bool:
    """Tramitación de emergencia: no hay licitación y el presupuesto es una estimación."""
    return r["tramitacion"] == "Emergencia"


def regla_iva(r: dict[str, Any]) -> bool:
    """Incoherencias de IVA: el importe "sin IVA" lleva IVA o el presupuesto sin IVA está
    mal desglosado. Se compara siempre en términos homogéneos con IVA."""
    pres, imp = r["presupuesto"], _n(r["importe"])
    pci = _n(r["presupuesto_con_iva"])
    if pci and imp <= pci / 1.21 * 1.005:  # presupuesto sin IVA infravalorado
        return True
    if pci and abs(imp / pci - 1) < 0.001:  # adjudicado justo al presupuesto con IVA
        return True
    if pci and r["importe_con_iva"] and r["importe_con_iva"] <= pci * 1.005:
        return True  # adjudicación con IVA dentro del presupuesto con IVA
    om = _n(r["oferta_maxima"])
    if pci > pres and pres < om <= pci * 1.005 and imp <= pci * 1.005:
        return True  # ofertas registradas con IVA
    return _cerca(r["ratio"], (1.04, 1.21 * 1.21, 1.21 * 1.10), tol=0.003)


def regla_ofertas_en_presupuesto(r: dict[str, Any]) -> bool:
    """Todas las ofertas registradas están dentro del presupuesto, pero la adjudicación
    no: el importe adjudicado está mal registrado."""
    om = _n(r["oferta_maxima"])
    return om > 0 and om <= r["presupuesto"] * 1.01


def regla_valor_estimado_iva(r: dict[str, Any]) -> bool:
    """El importe cabe en el valor estimado (que incluye prórrogas) con IVA."""
    ve = _n(r["valor_estimado"])
    return ve > r["presupuesto"] * 1.01 and _n(r["importe"]) <= ve * 1.21 * 1.005


def regla_plurianual(r: dict[str, Any]) -> bool:
    """(Opcional) Servicio o suministro de dos o más años con un ratio no mayor que el
    número de años: presupuesto anual frente a importe total."""
    anios = _n(r["meses"]) / 12
    return (
        r["tipo_contrato"] in ("Servicios", "Suministros")
        and anios >= 2
        and _n(r["ratio"]) <= anios * 1.01
    )


def regla_basado_acuerdo(r: dict[str, Any]) -> bool:
    """(Opcional) Contratos basados en acuerdo marco o SDA: el precio viene del acuerdo."""
    return r["sistema_contratacion"] in ("3", "4")


REGLAS: list[tuple[str, str, Callable[[dict[str, Any]], bool]]] = [
    ("R1_resultados_repetidos", "básica", regla_resultados_repetidos),
    ("R2_varios_adjudicatarios", "básica", regla_varios_adjudicatarios),
    ("R3_al_alza", "básica", regla_al_alza),
    ("R4_emergencia", "básica", regla_emergencia),
    ("R5_iva", "básica", regla_iva),
    ("R6_ofertas_en_presupuesto", "básica", regla_ofertas_en_presupuesto),
    ("R7_valor_estimado_iva", "básica", regla_valor_estimado_iva),
    ("R8_plurianual", "opcional", regla_plurianual),
    ("R9_basado_acuerdo", "opcional", regla_basado_acuerdo),
]


def reglas_que_descartan(r: dict[str, Any], tipo: str = "básica") -> list[str]:
    tipos = ("básica",) if tipo == "básica" else ("básica", "opcional")
    return [nombre for nombre, t, f in REGLAS if t in tipos and f(r)]


# =============================================================================
# Causa sugerida a partir de los rasgos
# =============================================================================
CAUSAS = (
    "resultado_duplicado",
    "lotes",
    "acuerdo_marco",
    "licitacion_al_alza",
    "emergencia",
    "iva",
    "error_tecleo",
    "plurianual",
    "precios_unitarios",
    "modificado_incluido",
    "posible_infraccion",
    "indeterminado",
)


def _eur(x: float | None) -> str:
    return "—" if x is None else f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def causa_sugerida(r: dict[str, Any]) -> tuple[str, str]:
    """Causa más probable según las reglas, con la evidencia (campos y valores)."""
    pres, imp, n = r["presupuesto"], r["importe"], r["n_resultados"]
    if regla_resultados_repetidos(r):
        return (
            "resultado_duplicado",
            f"{n} resultados con importes {sorted(set(r['importes_resultados']))}; el mayor es "
            f"{r['max_resultado_ratio']:.2f} × presupuesto ({_eur(pres)})",
        )
    if regla_emergencia(r):
        return ("emergencia", f"tramitación de emergencia; presupuesto estimado {_eur(pres)}")
    if regla_varios_adjudicatarios(r):
        am = r["sistema_contratacion"] in SISTEMA_ACUERDO or r["menciona_acuerdo_marco"]
        return (
            "acuerdo_marco" if am else "lotes",
            f"{n} resultados / {r['n_adjudicatarios']} adjudicatarios; el mayor es "
            f"{r['max_resultado_ratio']:.2f} × presupuesto; el agregado los suma",
        )
    if regla_al_alza(r):
        return ("licitacion_al_alza", f"tipo {r['tipo_contrato']}; objeto al alza")
    if regla_iva(r) or (
        r["iva_adjudicacion"] is not None
        and abs(r["iva_adjudicacion"] - 1) < 0.01
        and _n(r["ratio"]) <= max(_n(r["iva_presupuesto"]), 1.0) * 1.005
    ):
        return (
            "iva",
            f"IVA presupuesto {r['iva_presupuesto']}, IVA adjudicación {r['iva_adjudicacion']}, "
            f"importe con IVA {_eur(r['importe_con_iva'])} vs presupuesto con IVA "
            f"{_eur(r['presupuesto_con_iva'])}",
        )
    if regla_ofertas_en_presupuesto(r):
        return (
            "error_tecleo",
            f"oferta máxima {_eur(r['oferta_maxima'])} ≤ presupuesto {_eur(pres)}; "
            f"adjudicación {_eur(imp)}",
        )
    k = round(_n(r["ratio"]))
    anios = _n(r["meses"]) / 12
    if (
        r["menciona_prorroga"]
        or regla_valor_estimado_iva(r)
        or (k >= 2 and anios >= k - 0.01 and _cerca(r["ratio"], (float(k),), tol=0.02))
    ):
        return (
            "plurianual",
            f"duración {r['meses']} meses; valor estimado {_eur(r['valor_estimado'])}; "
            f"ratio {_n(r['ratio']):.3f}",
        )
    if r["sistema_contratacion"] in SISTEMA_ACUERDO or r["menciona_acuerdo_marco"]:
        return ("acuerdo_marco", f"sistema de contratación {r['sistema_contratacion']}")
    if r["menciona_precios_unitarios"]:
        return ("precios_unitarios", "suministro por consumo (combustible, gas, energía)")
    if r["importe_modificaciones"] and imp and imp <= (pres + r["importe_modificaciones"]) * 1.01:
        return ("modificado_incluido", f"modificaciones por {_eur(r['importe_modificaciones'])}")
    return ("indeterminado", "ninguna regla lo explica: revisar")


# =============================================================================
# Clasificación manual de la muestra (revisión de la entrada completa de PLACSP)
# =============================================================================
# Clave: número final del id de PLACSP. Valor: (causa, confianza, nota). La evidencia
# numérica de cada caso se añade automáticamente desde los rasgos.
_DUP = (
    "resultado_duplicado",
    "alta",
    "Adjudicación y formalización (o UTE y socias) "
    "registradas como resultados distintos con el mismo importe; el agregado las suma",
)
_ALZA = (
    "licitacion_al_alza",
    "alta",
    "Explotación, enajenación o concesión con canon: el "
    "presupuesto es un mínimo y se adjudica a la mejor oferta al alza",
)
_IVA = (
    "iva",
    "alta",
    "Importe con IVA = importe sin IVA: la adjudicación se registró con IVA "
    "y no supera el presupuesto con IVA",
)
ETIQUETAS: dict[str, tuple[str, str, str]] = {
    "10005733": _DUP,
    "10882730": _DUP,
    "10923146": _DUP,
    "10953826": _DUP,
    "11570826": _DUP,
    "12180330": (
        "resultado_duplicado",
        "alta",
        "Basado en acuerdo marco: dos resultados iguales al presupuesto",
    ),
    "12518365": _DUP,
    "12688551": _DUP,
    "12751773": _DUP,
    "13931390": (
        "licitacion_al_alza",
        "alta",
        "Concesión de aparcamiento regulado adjudicada por «canon y mejoras»",
    ),
    "16440040": _DUP,
    "3322576": _DUP,
    "3602619": (
        "resultado_duplicado",
        "alta",
        "Cinco resultados idénticos de 21,3 M€ "
        "(0,995 × presupuesto); además, dos modificados por 10,6 M€",
    ),
    "3662150": _DUP,
    "3922696": _DUP,
    "3938841": _DUP,
    "4039609": _DUP,
    "5598196": _DUP,
    "8727925": (
        "iva",
        "media",
        "Servicio de residuos (IVA 10 %): el importe «sin IVA» "
        "(11.014.240) es el con IVA (11.015.240) y no supera el presupuesto con IVA",
    ),
    "9837784": _DUP,
    "11824210": _ALZA,
    "13214785": (
        "licitacion_al_alza",
        "media",
        "Concesión del control de acceso a una ruta turística: el concesionario cobra a los "
        "visitantes y ofrece un canon",
    ),
    "15088306": (
        "iva",
        "alta",
        "Presupuesto con IVA = 1,44 × sin IVA (IVA aplicado dos veces): el presupuesto real "
        "sin IVA es 316.400 y la adjudicación (315.000) cabe",
    ),
    "15112202": (
        "iva",
        "alta",
        "Presupuesto con IVA = 1,44 × sin IVA: el presupuesto real sin IVA es 158.929 y la "
        "adjudicación (156.911) cabe",
    ),
    "15339799": _IVA,
    "7348239": (
        "iva",
        "alta",
        "Importe con IVA = sin IVA (1.031.496) y oferta máxima = presupuesto con IVA "
        "(1.147.382): ofertas registradas con IVA",
    ),
    "7789725": _ALZA,
    "7876957": _IVA,
    "7899107": _IVA,
    "8142402": _IVA,
    "10335066": _ALZA,
    "13208549": _ALZA,
    "15158350": _ALZA,
    "15189364": _ALZA,
    "19753388": _IVA,
    "19753574": _IVA,
    "20050612": _ALZA,
    "6826959": (
        "posible_infraccion",
        "media",
        "Negociado sin publicidad: las dos ofertas (24.556 y 24.752 con IVA) superan el "
        "presupuesto con IVA (22.615); adjudicado por 20.294 sin IVA, un 8,6 % por encima del "
        "presupuesto",
    ),
    "9041592": _ALZA,
    "9797112": _ALZA,
    "11693039": (
        "indeterminado",
        "baja",
        "Compra de obra de arte por negociado: la única oferta registrada (217.830) es igual "
        "al presupuesto, pero la adjudicación es 230.780 (¿gastos de transporte o seguro?)",
    ),
    "3931119": _ALZA,
    "16838549": (
        "emergencia",
        "alta",
        "Emergencia DANA (VAERSA): adjudicación con IVA = presupuesto con IVA",
    ),
    "6461599": _IVA,
    "7822186": _IVA,
    "8303899": _IVA,
    "12982203": _ALZA,
    "6833385": _IVA,
    "14860318": _DUP,
    "15088104": _DUP,
    "16085380": _DUP,
    "19587913": _DUP,
    "4364784": _DUP,
    "6183988": _DUP,
    "8370058": _IVA,
    "9711384": _ALZA,
    "10041243": _ALZA,
    "10632784": _ALZA,
    "12314385": _ALZA,
    "12751585": (
        "indeterminado",
        "baja",
        "Talleres de 24 meses con una sola oferta: 15.557 (igual con y sin IVA) frente a "
        "10.560; cabría si el presupuesto fuera anual, pero el valor estimado no lo indica",
    ),
    "13711749": _ALZA,
    "14072932": _ALZA,
    "17371996": _ALZA,
    "18360944": _ALZA,
    "3733614": _ALZA,
    "4125864": _ALZA,
    "5926121": _ALZA,
    "9442853": _ALZA,
    "16424660": _DUP,
    "3740004": _DUP,
    "3760530": _DUP,
    "4151514": _DUP,
    "9846386": _DUP,
    "6363047": _DUP,
    "18819354": _DUP,
    "3810822": (
        "lotes",
        "media",
        "Renting de dos vehículos: dos resultados distintos (50.799 y 48.000), uno por "
        "vehículo; cada uno ≤ presupuesto",
    ),
    "5603313": _DUP,
    "13134174": (
        "posible_infraccion",
        "baja",
        "Presupuesto rebajado de 66.000 a 33.000 € "
        "(1 año) durante la licitación y adjudicado por 66.000 € con una sola oferta: "
        "error de registro u oferta por encima del presupuesto",
    ),
    "13688899": _ALZA,
    "17664196": (
        "plurianual",
        "alta",
        "Negociado de mantenimiento de 4 años: ratio exacto 4,000 (presupuesto anual 13.070 × "
        "4 = 52.280)",
    ),
    "4026918": _DUP,
    "12571450": _ALZA,
    "13139049": _ALZA,
    "13317310": _ALZA,
    "15139806": _ALZA,
    "17140928": _ALZA,
    "18897024": _ALZA,
    "4039583": (
        "plurianual",
        "media",
        "Valor estimado 18.600 (con prórrogas) frente a presupuesto anual 6.000; la "
        "adjudicación 21.780 = 18.000 × 1,21 lleva IVA",
    ),
    "7476716": _DUP,
    "12036558": _DUP,
    "17922613": (
        "acuerdo_marco",
        "media",
        "Acuerdo marco: presupuesto anual 14.597 y valor estimado 43.790 (3 años); la "
        "adjudicación 48.015 se refiere al total",
    ),
    "5800035": _DUP,
    "12889915": (
        "acuerdo_marco",
        "alta",
        "Acuerdo marco con 3 adjudicatarios; cada oferta ≤ presupuesto y el agregado las suma",
    ),
    "2214060": _ALZA,
    "3999566": _ALZA,
    "12093354": _ALZA,
    "3765263": _ALZA,
    "9981435": _ALZA,
    "16217064": _ALZA,
    "19386008": _ALZA,
}

# Causas que son errores o artefactos de los datos (no infracción del art. 84 RGLCAP)
NO_INFRACCION = set(CAUSAS) - {"posible_infraccion", "indeterminado"}


# =============================================================================
# Estimación y efecto de las reglas
# =============================================================================
def clave(contrato_id: str) -> str:
    return contrato_id.rstrip("/").rsplit("/", 1)[-1]


def wilson(p: float, n: float, z: float = 1.96) -> tuple[float, float]:
    """Intervalo de Wilson para una proporción con tamaño (efectivo) ``n``."""
    if n <= 0:
        return (0.0, 1.0)
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def proporciones(m: pd.DataFrame, total: int) -> pd.DataFrame:
    """Proporción ponderada de cada causa en la muestra (pesos = inversa de la fracción de
    muestreo del estrato), con IC de Wilson sobre el tamaño efectivo de Kish, y su
    extrapolación a las ``total`` alertas."""
    w = m["peso"]
    n_eff = w.sum() ** 2 / (w**2).sum()
    filas = []
    for causa in CAUSAS:
        sel = m["causa"] == causa
        p = float(w[sel].sum() / w.sum())
        lo, hi = wilson(p, n_eff)
        filas.append(
            {
                "causa": causa,
                "n_muestra": int(sel.sum()),
                "pct_muestra": sel.mean(),
                "pct_ponderado": p,
                "ic95_bajo": lo,
                "ic95_alto": hi,
                "estimado_814": p * total,
                "estimado_bajo": lo * total,
                "estimado_alto": hi * total,
                "importe_estimado_meur": float(
                    (w[sel] * m.loc[sel, "importe_adjudicacion_sin_iva"]).sum() / 1e6
                ),
            }
        )
    return pd.DataFrame(filas).query("n_muestra > 0").reset_index(drop=True)


def efecto_secuencial(m: pd.DataFrame, todos: pd.DataFrame) -> pd.DataFrame:
    """Aplicando las reglas en orden: alertas que quita cada una además de las anteriores
    y las que quedan (muestra y total)."""
    filas = []
    quita_m = pd.Series(False, index=m.index)
    quita_t = pd.Series(False, index=todos.index)
    for nombre, tipo, _ in REGLAS:
        en_m = m["reglas"].map(lambda lst, n=nombre: n in lst) & ~quita_m
        en_t = todos["reglas"].map(lambda lst, n=nombre: n in lst) & ~quita_t
        quita_m |= en_m
        quita_t |= en_t
        filas.append(
            {
                "regla": nombre,
                "tipo": tipo,
                "muestra_quita": int(en_m.sum()),
                "muestra_quedan": int((~quita_m).sum()),
                "total_quita": int(en_t.sum()),
                "total_quedan": int((~quita_t).sum()),
                "importe_quedan_meur": float(todos.loc[~quita_t, "importe_alerta"].sum() / 1e6),
            }
        )
    return pd.DataFrame(filas)


def efecto_reglas(m: pd.DataFrame, todos: pd.DataFrame) -> pd.DataFrame:
    """Por regla: alertas que descarta en la muestra (y cuántas de ellas son
    ``posible_infraccion`` o ``indeterminado``) y en el total."""
    filas = []
    for nombre, tipo, _ in REGLAS:
        en_m = m["reglas"].map(lambda lst, n=nombre: n in lst)
        en_t = todos["reglas"].map(lambda lst, n=nombre: n in lst)
        filas.append(
            {
                "regla": nombre,
                "tipo": tipo,
                "muestra_descarta": int(en_m.sum()),
                "muestra_infraccion_perdida": int(
                    (en_m & (m["causa"] == "posible_infraccion")).sum()
                ),
                "muestra_indeterminado_perdido": int(
                    (en_m & (m["causa"] == "indeterminado")).sum()
                ),
                "total_descarta": int(en_t.sum()),
                "total_importe_descarta": float(todos.loc[en_t, "importe_alerta"].sum()),
            }
        )
    for tipo in ("básica", "todas"):
        nombres = [n for n, t, _ in REGLAS if tipo == "todas" or t == tipo]
        en_m = m["reglas"].map(lambda lst, ns=nombres: any(x in ns for x in lst))
        en_t = todos["reglas"].map(lambda lst, ns=nombres: any(x in ns for x in lst))
        filas.append(
            {
                "regla": "TODAS (" + tipo + ")",
                "tipo": tipo,
                "muestra_descarta": int(en_m.sum()),
                "muestra_infraccion_perdida": int(
                    (en_m & (m["causa"] == "posible_infraccion")).sum()
                ),
                "muestra_indeterminado_perdido": int(
                    (en_m & (m["causa"] == "indeterminado")).sum()
                ),
                "total_descarta": int(en_t.sum()),
                "total_importe_descarta": float(todos.loc[en_t, "importe_alerta"].sum()),
            }
        )
    return pd.DataFrame(filas)


def preparar(con: duckdb.DuckDBPyConnection | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (todas las alertas con rasgos y causa sugerida, muestra clasificada)."""
    con = con or conectar()
    al = cargar_alertas(con)
    vers = cargar_entradas(set(al["id"]))
    filas = []
    for _, a in al.iterrows():
        r = rasgos(vers[a["id"]])
        causa, evidencia = causa_sugerida(r)
        filas.append(
            {
                "id": a["id"],
                "causa_sugerida": causa,
                "evidencia": evidencia,
                "reglas": reglas_que_descartan(r, "todas"),
                **{k: r[k] for k in _COLUMNAS_RASGOS},
            }
        )
    rs = pd.DataFrame(filas)
    todos = estratos(al).merge(rs, on="id", how="left")
    todos["importe_alerta"] = todos["importe_adjudicacion_sin_iva"]
    m = muestra(al).merge(rs, on="id", how="left")
    m["importe_alerta"] = m["importe_adjudicacion_sin_iva"]
    k = m["id"].map(clave)
    falta = sorted(set(k) - set(ETIQUETAS))
    if falta:
        raise KeyError(f"contratos de la muestra sin clasificar: {falta}")
    m["causa"] = k.map(lambda x: ETIQUETAS[x][0])
    m["confianza"] = k.map(lambda x: ETIQUETAS[x][1])
    m["nota"] = k.map(lambda x: ETIQUETAS[x][2])
    return todos, m


_COLUMNAS_RASGOS = (
    "importe_con_iva",
    "iva_presupuesto",
    "iva_adjudicacion",
    "n_resultados",
    "resultados_duplicados",
    "max_resultado_ratio",
    "oferta_minima",
    "oferta_maxima",
    "meses",
    "sistema_contratacion",
    "importe_modificaciones",
    "presupuestos_historicos",
)

COLUMNAS_CSV = (
    "id",
    "link",
    "estrato",
    "peso",
    "tramo",
    "tipo_organo",
    "organo_nombre",
    "objeto",
    "tipo_contrato",
    "procedimiento",
    "tramitacion",
    "presupuesto_sin_iva",
    "presupuesto_con_iva",
    "valor_estimado",
    "importe_adjudicacion_sin_iva",
    "ratio",
    *_COLUMNAS_RASGOS,
    "causa",
    "confianza",
    "nota",
    "causa_sugerida",
    "evidencia",
    "reglas",
)


def main() -> None:
    todos, m = preparar()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out = m[list(COLUMNAS_CSV)].copy()
    out["objeto"] = out["objeto"].str.split().str.join(" ")
    out["reglas"] = out["reglas"].str.join(";")
    out.to_csv(SALIDA, index=False)
    print(f"Muestra clasificada: {SALIDA} ({len(m)} contratos de {len(todos)})")

    pd.set_option("display.width", 200)
    prop = proporciones(m, len(todos))
    print("\nCausas (proporción ponderada, IC 95 % Wilson sobre n efectivo):")
    print(prop.round(3).to_string(index=False))
    p_err = float(m.loc[m["causa"].isin(NO_INFRACCION), "peso"].sum() / m["peso"].sum())
    print(f"\nErrores o artefactos de datos: {p_err:.1%} (ponderado)")

    acuerdo = (m["causa"] == m["causa_sugerida"]).mean()
    print(f"Acuerdo causa manual / sugerida por reglas: {acuerdo:.0%}")
    print(pd.crosstab(m["causa"], m["causa_sugerida"]).to_string())

    print("\nEfecto de las reglas:")
    print(efecto_reglas(m, todos).to_string(index=False))
    print("\nAplicadas en orden:")
    print(efecto_secuencial(m, todos).round(1).to_string(index=False))
    n_eff = m["peso"].sum() ** 2 / (m["peso"] ** 2).sum()
    lo, hi = wilson(p_err, n_eff)
    print(f"Errores o artefactos: IC 95 % {lo:.1%}–{hi:.1%} (n efectivo {n_eff:.0f})")
    print("\nCausa sugerida por reglas en las 814 (censo automático):")
    print(todos["causa_sugerida"].value_counts().to_string())

    basicas = [n for n, t, _ in REGLAS if t == "básica"]
    resto = todos[~todos["reglas"].map(lambda lst: any(x in basicas for x in lst))]
    print(
        f"\nQuedan {len(resto)} alertas tras las reglas básicas "
        f"({resto['importe_alerta'].sum() / 1e6:.1f} M€):"
    )
    cols = ["ratio", "importe_alerta", "tipo_contrato", "organo_nombre", "objeto", "link"]
    r = resto.sort_values("importe_alerta", ascending=False)[cols].copy()
    r["objeto"] = r["objeto"].str.split().str.join(" ").str[:70]
    print(r.to_string(index=False))
    resto_csv = SALIDA.with_name("sobre_presupuesto_restantes.csv")
    r.to_csv(resto_csv, index=False)
    print(f"\n{resto_csv}")
    print("\nPosibles infracciones de la muestra:")
    pi = m[m["causa"] == "posible_infraccion"]
    print(
        pi[
            [
                "organo_nombre",
                "objeto",
                "presupuesto_sin_iva",
                "importe_adjudicacion_sin_iva",
                "link",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
