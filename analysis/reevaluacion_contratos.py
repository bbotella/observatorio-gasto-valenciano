"""Reevaluación de la precisión de los indicadores de contratos tras la depuración.

Las revisiones manuales de diciembre de 2026 (``docs/analisis/revision_*.md``) midieron la
proporción de señales plausibles de cada indicador **antes** de depurarlo y propusieron
reglas que se integraron en ``analysis/indicadores/contratos.py``. Este módulo mide la
precisión **después**, con el mismo criterio de clasificación de cada revisión original:

1. Muestra estratificada reproducible de las alertas actuales de cada indicador de
   ``alertas_contratos`` y de ``fraccionamiento_vinculadas`` (semilla ``20261212``): las 5
   de mayor importe con certeza y el resto repartido de forma proporcional entre los estratos
   ámbito × importe (sobre/bajo la mediana) × periodo (antes/después del 1-7-2023). Los
   indicadores con menos alertas que el tamaño de muestra se revisan enteros.
2. Rasgos de cada caso: la entrada completa de PLACSP (todas las versiones), la ventana de
   12 meses y los menores «hermanos» del órgano, las modificaciones, el cruce con el BORME…
   (reutiliza las funciones de las revisiones originales).
3. Clase sugerida por reglas (``sugerir``) y revisión manual de cada caso (``REVISION``):
   ``señal_plausible``, ``legitimo_explicable``, ``artefacto_datos`` o ``indeterminado``.
4. Precisión (proporción ponderada de señal plausible) con IC de Wilson sobre el n efectivo
   de Kish, comparada con la de la revisión original, y peso propuesto para la puntuación
   compuesta (``riesgo_contratos``).

Escribe ``data/raw/revisiones/reevaluacion_contratos.csv``. Resultados en
``docs/analisis/reevaluacion_contratos.md``.

Uso:  uv run python -m analysis.reevaluacion_contratos            # tablas
      uv run python -m analysis.reevaluacion_contratos --revisar  # fichas de los casos
"""

from __future__ import annotations

import datetime as dt
import math
import re
import sys
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import yaml

from analysis import revision_ejecucion as RE_
from analysis import revision_menores as RM
from analysis import revision_procedimientos as RP
from analysis import revision_sobre_presupuesto as RS
from analysis.indicadores import reglas as R

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "warehouse.duckdb"
SALIDA = ROOT / "data" / "raw" / "revisiones" / "reevaluacion_contratos.csv"

SEMILLA = 20261212
N_MAYORES = 5  # de mayor importe, con certeza
CORTE = pd.Timestamp("2023-07-01")  # cambio de gobierno autonómico
CLASES = ("señal_plausible", "legitimo_explicable", "artefacto_datos", "indeterminado")

# Tamaño de muestra: 30 en los indicadores principales, 20 en los subindicadores (que son
# subconjuntos de otro indicador). Con menos alertas, todas.
N_MUESTRA: dict[str, int] = {
    "oferta_unica": 30,
    "oferta_unica_sda": 20,
    "negociado_sin_publicidad": 30,
    "emergencia": 30,
    "emergencia_impropia": 20,
    "emergencia_dana_tardia": 20,
    "plazo_corto": 30,
    "plazo_corto_un_dia": 20,
    "menor_cerca_umbral": 30,
    "menor_supera_umbral": 30,
    "menor_igual_umbral": 20,
    "fraccionamiento": 30,
    "fraccionamiento_concentrado": 30,
    "fraccionamiento_vinculadas": 30,
    "modificacion_excesiva": 30,
    "prorroga_excesiva": 30,
    "empresa_reciente": 30,
    "empresa_reciente_sin_concurrencia": 20,
    "oferta_sin_baja": 30,
    "oferta_sin_baja_ofertas_encima": 30,
    "oferta_sin_baja_unica_admitida": 20,
    "adjudicacion_sobre_presupuesto": 30,
}
INDICADORES = tuple(N_MUESTRA)

# Subindicadores: subconjunto de otro indicador cuyas alertas suman los dos pesos.
PADRE = {
    "oferta_unica_sda": None,  # disjunto de oferta_unica
    "emergencia_impropia": "emergencia",
    "emergencia_dana_tardia": "emergencia",
    "plazo_corto_un_dia": None,  # disjunto de plazo_corto (falta exactamente un día)
    "menor_igual_umbral": None,  # disjunto de menor_supera_umbral
    "fraccionamiento_concentrado": "fraccionamiento",
    "empresa_reciente_sin_concurrencia": "empresa_reciente",
    "oferta_sin_baja_ofertas_encima": "oferta_sin_baja",
    "oferta_sin_baja_unica_admitida": "oferta_sin_baja",
}


# =============================================================================
# Carga y muestra
# =============================================================================
def conectar(intentos: int = 30) -> duckdb.DuckDBPyConnection:
    return RS.conectar(DB, intentos)


_COLS = """c.id, c.feed, c.link, c.organo_id, c.organo_nombre, c.organo_jerarquia, c.ambito,
    c.administracion, c.objeto, c.tipo_contrato, c.procedimiento, c.tramitacion,
    c.tramitacion_code, c.sistema_contratacion_code, c.sujeto_regulacion_armonizada,
    c.presupuesto_sin_iva, c.presupuesto_con_iva, c.valor_estimado,
    c.importe_adjudicacion_sin_iva, c.importe_adjudicacion_con_iva, c.n_ofertas_max,
    c.n_lotes, c.n_resultados, c.oferta_minima, c.oferta_maxima, c.motivo_resultado,
    c.fecha_publicacion, c.fecha_anuncio_licitacion, c.fecha_fin_ofertas, c.fecha_adjudicacion,
    c.fecha_ref, c.cpv_principal, c.expediente, c.updated, c.publicado_doue,
    c.con_anuncio_previo, c.duracion_meses, c.organo_nif, c.codigo_ine"""


def cargar_alertas(con: duckdb.DuckDBPyConnection, indicador: str) -> pd.DataFrame:
    """Alertas actuales del indicador (una por contrato) con los campos del contrato y sus
    adjudicatarios."""
    if indicador == "fraccionamiento_vinculadas":
        df = RM.cargar_vinculadas(con)
        df["clave"] = df["fuente"] + ":" + df["id"].map(RM.clave)
        df["importe_ref"] = df["importe"]
        df["fecha_ref"] = pd.to_datetime(df["fecha_ref"].fillna(df["fecha"]))
        return df
    df = con.sql(
        f"""SELECT a.valor, a.umbral, {_COLS},
                   coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva, 0)
                     AS importe_ref,
                   (SELECT string_agg(DISTINCT x.adjudicatario_nombre, ' | ')
                    FROM adjudicaciones x WHERE x.contrato_id = c.id) AS adjudicatarios,
                   (SELECT min(x.adjudicatario_nif) FROM adjudicaciones x
                    WHERE x.contrato_id = c.id) AS nif
            FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
            WHERE a.indicador = '{indicador}'
            QUALIFY row_number() OVER (PARTITION BY c.id ORDER BY a.valor DESC) = 1
            ORDER BY c.id"""
    ).df()
    df["fuente"] = "placsp"
    df["clave"] = df["id"].map(RM.clave)
    df["fecha_ref"] = pd.to_datetime(df["fecha_ref"])
    return df


def estratos(al: pd.DataFrame) -> pd.DataFrame:
    al = al.copy()
    al["periodo"] = np.where(al["fecha_ref"] >= CORTE, "estudio", "linea_base")
    med = al["importe_ref"].median()
    al["tramo"] = np.where(al["importe_ref"] >= med, "imp≥med", "imp<med")
    al["estrato"] = al["ambito"].fillna("—") + " | " + al["tramo"] + " | " + al["periodo"]
    rk = al["importe_ref"].rank(ascending=False, method="first")
    al["top"] = rk <= N_MAYORES
    al.loc[al["top"], "estrato"] = "mayores"
    return al


def muestra(al: pd.DataFrame, indicador: str, semilla: int = SEMILLA) -> pd.DataFrame:
    """Las ``N_MAYORES`` de mayor importe con certeza y el resto proporcional a los estratos
    (al menos 1 por estrato). ``peso`` = tamaño del estrato / casos muestreados en él."""
    al = estratos(al)
    n = N_MUESTRA[indicador]
    if len(al) <= n:
        m = al.assign(peso=1.0, estrato="censo")
        m["indicador"] = indicador
        return m.reset_index(drop=True)
    rng = np.random.default_rng(semilla + INDICADORES.index(indicador))
    resto = al[~al["top"]]
    tam = resto.groupby("estrato").size().sort_index()
    cupo = n - int(al["top"].sum())
    asig = {e: 1 for e in tam.index}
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
# Rasgos
# =============================================================================
FESTIVOS = {
    dt.date.fromisoformat(str(x["fecha"]))
    for fs in yaml.safe_load((ROOT / "config" / "festivos_cv.yaml").read_text())[
        "festivos"
    ].values()
    for x in fs
}
RE_CORREOS = re.compile(r"correos|aena|autoridad portuaria|puertos del estado", re.IGNORECASE)
RE_MEDIOS = re.compile(
    r"prensa|editorial|radio|televisi|mediterr[aá]neo|levante|informaci[oó]n|publicidad|"
    r"comunicaci[oó]n|diario|peri[oó]dic|medios",
    re.IGNORECASE,
)


def _f(x: Any) -> float | None:
    return RE_._f(x)


def _d(x: Any) -> dt.date | None:
    return RE_._fecha(x)


def _ultima(versiones: list[dict[str, Any]]) -> dict[str, Any]:
    """Última versión con los campos históricos que espera ``revision_procedimientos``."""
    e = dict(versiones[-1])
    e["_n_versiones"] = len(versiones)
    e["_procedimientos"] = sorted({x.get("procedimiento") or "" for x in versiones})
    e["_tramitaciones"] = sorted({x.get("tramitacion_code") or "" for x in versiones})
    e["_ofertas_hist"] = sorted(
        {r.get("n_ofertas") for x in versiones for r in x.get("resultados") or []} - {None}
    )
    return e


def rasgos_plazo(a: pd.Series, versiones: list[dict[str, Any]]) -> dict[str, Any]:
    """Plazo de ofertas: fechas de todos los anuncios de licitación y de fin de ofertas,
    festivos dentro del plazo y motivos de exclusión de la revisión original."""
    avisos = [x for v in versiones for x in v.get("avisos") or []]
    cn = sorted({_d(f) for x in avisos if x["tipo"] == "DOC_CN" for f in x["fechas"]} - {None})
    fins = sorted({_d(v.get("fecha_fin_ofertas")) for v in versiones} - {None})
    pub, fin = _d(a["fecha_anuncio_licitacion"]), _d(a["fecha_fin_ofertas"])
    texto = RE_._texto(versiones)
    fest = []
    if pub and fin:
        fest = [str(d) for d in sorted(FESTIVOS) if pub < d <= fin and d.weekday() < 5]
    pres_hist = sorted({_f(v.get("presupuesto_sin_iva")) for v in versiones} - {None})
    return {
        "plazo": a["valor"],
        "minimo": a["umbral"],
        "pub": pub,
        "fin": fin,
        "primer_cn": cn[0] if cn else None,
        "n_cn": len(cn),
        "fins": [str(x) for x in fins],
        "fin_max": fins[-1] if fins else None,
        "festivos_en_plazo": fest,
        "excluido": RE_._excluido_lcsp(a["tipo_contrato"], texto, al_alza=False),
        "prtr": bool(RE_.RE_PRTR.search(texto)),
        "dana": bool(RE_.RE_DANA.search(texto)),
        "correos": bool(RE_CORREOS.search(str(a["organo_nombre"] or ""))),
        "sara": str(a["sujeto_regulacion_armonizada"]).lower() == "true"
        or bool(a["publicado_doue"]),
        "pin": bool(a["con_anuncio_previo"]),
        "ve": _f(a["valor_estimado"]) or _f(a["presupuesto_sin_iva"]),
        "presupuestos_hist": pres_hist,
        "procedimientos_hist": sorted({v.get("procedimiento") or "" for v in versiones}),
        "tramitacion": a["tramitacion"],
        "n_versiones": len(versiones),
    }


def rasgos_prorroga(con: duckdb.DuckDBPyConnection, ids: list[str]) -> dict[str, dict]:
    con.register("_ids", pd.DataFrame({"id": ids}))
    df = con.sql(
        """SELECT m.contrato_id, m.nota, m.duracion_modificacion_meses AS dm,
                  m.duracion_final_meses AS df, m.importe_modificacion_sin_iva AS imp,
                  m.es_prorroga
           FROM modificaciones m JOIN _ids ON _ids.id = m.contrato_id ORDER BY 1, m.id"""
    ).df()
    con.unregister("_ids")
    out = {}
    for i, g in df.groupby("contrato_id"):
        out[i] = {
            "registros": [
                f"{'P' if p else 'M'} {imp or 0:,.0f} € +{dm or 0:g}m →{dfm or 0:g}m "
                f"«{str(n or '')[:60]}»"
                for n, dm, dfm, imp, p in g[["nota", "dm", "df", "imp", "es_prorroga"]].itertuples(
                    index=False
                )
            ]
        }
    return out


def _lista_ventana(v: pd.DataFrame, k: int = 12) -> list[str]:
    v = v.sort_values("fecha_ref")
    return [
        f"{str(f)[:10]} {i or 0:>9,.0f} {str(o or '')[:70]}"
        for f, i, o in v[["fecha_ref", "importe", "objeto"]].head(k).itertuples(index=False)
    ]


def rasgos_menores(
    con: duckdb.DuckDBPyConnection, m: pd.DataFrame, versiones: dict[str, list]
) -> pd.DataFrame:
    """Hermanos (±12 meses, mismo órgano: objeto parecido o mismo adjudicatario) y rasgos de
    la entrada para cerca/supera/igual; ventana del indicador para el fraccionamiento."""
    org = m["organo_id"].fillna(m["organo_nombre"])
    otros = RM.menores_de_organos(con, org)
    filas = []
    vent = None
    if m["indicador"].iloc[0].startswith("fraccionamiento"):
        vent = RM.ventanas(con, m["id"])
    for (_, a), o in zip(m.iterrows(), org, strict=True):
        c = pd.Series(
            {
                "id": a["id"],
                "fecha_ref": a["fecha_ref"],
                "objeto": a["objeto"],
                "importe": a["importe_ref"],
                "nif": a.get("nif"),
            }
        )
        h = RM.rasgos_hermanos(c, otros[otros["org"] == o])
        r = {"id": a["id"], **h, **RM.rasgos_entrada(versiones.get(a["id"]))}
        f = pd.Timestamp(a["fecha_ref"])
        mismo = otros[
            (otros["org"] == o)
            & (otros["nif"] == a.get("nif"))
            & (otros["fecha_ref"] >= f - pd.Timedelta(days=365))
            & (otros["fecha_ref"] <= f + pd.Timedelta(days=365))
        ]
        r["lista_mismo_nif"] = _lista_ventana(mismo)
        if vent is not None:
            v = vent[vent["alerta_id"] == a["id"]]
            alerta = pd.Series(
                {
                    "id": a["id"],
                    "objeto": a["objeto"],
                    "importe": a["importe_ref"],
                    "umbral": a["umbral"],
                }
            )
            r.update({f"v_{k}": x for k, x in RM.rasgos_ventana(v, alerta).items()})
            r["lista_ventana"] = _lista_ventana(v)
        filas.append(r)
    return pd.DataFrame(filas)


def rasgos_vinculadas(con: duckdb.DuckDBPyConnection, m: pd.DataFrame) -> pd.DataFrame:
    vent = RM.ventanas_vinculadas(con, m)
    vinc = RM.vinculos_hojas(con, vent["hoja"].dropna())
    filas = []
    for _, a in m.iterrows():
        v = vent[vent["alerta_id"] == a["id"]].drop_duplicates("id")
        hojas = set(v["hoja"].dropna())
        vv = vinc[vinc["hoja_a"].isin(hojas) & vinc["hoja_b"].isin(hojas)]
        t0 = RM.tokens(a["objeto"])
        sims = [RM.jaccard(t0, RM.tokens(o)) for o in v["objeto"] if o != a["objeto"]]
        filas.append(
            {
                "id": a["id"],
                "n_ventana": len(v),
                "empresas": sorted(set(v["empresa"].dropna()))[:4],
                "personas_compartidas": int(vv["personas"].max()) if len(vv) else 0,
                "cargos": "; ".join(vv["cargos"].astype(str))[:120],
                "sim_max": max(sims) if sims else 0.0,
                "lista_ventana": [
                    f"{str(f)[:10]} {i or 0:>9,.0f} {str(e or '')[:22]:22} {str(o or '')[:55]}"
                    for f, i, e, o in v.sort_values("fecha")[
                        ["fecha", "importe", "empresa", "objeto"]
                    ]
                    .head(12)
                    .itertuples(index=False)
                ],
            }
        )
    return pd.DataFrame(filas)


def preparar(con: duckdb.DuckDBPyConnection | None = None) -> dict[str, pd.DataFrame]:
    """Muestras de todos los indicadores con sus rasgos (columna ``r``: dict)."""
    con = con or conectar()
    muestras = {i: muestra(cargar_alertas(con, i), i) for i in INDICADORES}
    ids = set()
    for m in muestras.values():
        ids |= set(m.loc[m["fuente"] == "placsp", "id"])
    versiones = RE_.cargar_entradas(ids)
    ctx_emp = RE_.ContextoEmpresas(con)
    for i, m in muestras.items():
        extra: dict[str, dict[str, Any]] = {x: {} for x in m["id"]}
        if i == "fraccionamiento_vinculadas":
            for _, r in rasgos_vinculadas(con, m).iterrows():
                extra[r["id"]] = r.to_dict()
        elif i.startswith(("menor_", "fraccionamiento")):
            for _, r in rasgos_menores(con, m, versiones).iterrows():
                extra[r["id"]] = r.to_dict()
        elif i == "prorroga_excesiva":
            extra.update(rasgos_prorroga(con, list(m["id"])))
        for _, a in m.iterrows():
            v = versiones.get(a["id"])
            if not v:
                continue
            r = extra[a["id"]]
            e = _ultima(v)
            r.update({f"p_{k}": x for k, x in RP.rasgos(e, {}).items()})
            r["n_versiones"] = len(v)
            aa = a.copy()
            aa["importe_alerta"] = a["importe_ref"]
            if i.startswith("plazo_corto"):
                r.update(rasgos_plazo(a, v))
            elif i == "modificacion_excesiva":
                r.update(RE_.rasgos_modificacion(aa, v))
            elif i.startswith("empresa_reciente"):
                try:
                    r.update(RE_.rasgos_empresa(aa, v, ctx_emp))
                except IndexError:
                    r["sin_cruce"] = True
            elif i.startswith("oferta_sin_baja"):
                r.update(RE_.rasgos_oferta(aa, v))
            elif i == "adjudicacion_sobre_presupuesto":
                rs = RS.rasgos(v)
                r.update({f"s_{k}": x for k, x in rs.items()})
                r["s_causa"], r["s_evidencia"] = RS.causa_sugerida(rs)
        m["r"] = [extra[x] for x in m["id"]]
    return muestras


# =============================================================================
# Revisión manual de cada caso
# =============================================================================
# Clave: número final del id de PLACSP (en las vinculadas, «fuente:número»); «*» es la
# clasificación por defecto del indicador para los casos que la siguen sin matices. Valor:
# (clase, subcausa, nota). Cada caso se revisó en la entrada completa de PLACSP y en los
# rasgos de ``preparar`` con el criterio de la revisión original del indicador.
SP, LE, AD, IN = CLASES

REVISION: dict[str, dict[str, tuple[str, str, str]]] = {
    "menor_cerca_umbral": {
        "*": (
            LE,
            "aislado",
            "Menor aislado: ningún otro menor del órgano al mismo adjudicatario ni de "
            "objeto parecido suma el umbral en ±12 meses; un importe cerca del límite es "
            "legal",
        ),
        "19044350": (
            SP,
            "acompañado",
            "IVIA: dos encargos de análisis de suelos y alimentos de 49.998 y 49.860 € al "
            "mismo laboratorio en 10 meses (99.859 €, sobre los 50.000 € de la DA 54.ª)",
        ),
        "19044403": (
            SP,
            "acompañado",
            "IVIA: 53 menores a VWR en ±12 meses (214.853 €), compras de laboratorio sin contrato",
        ),
        "21082965": (
            SP,
            "acompañado",
            "UV: servidor para GPU (49.995 €) más 3 GPU (13.500 €) y mantenimiento al mismo"
            " proveedor: 69.015 €",
        ),
        "17260289": (
            SP,
            "acompañado",
            "Circuit del Motor: mantenimiento contra incendios a AIRFEU, tres menores "
            "anuales de 14.500 € y otros (61.978 €)",
        ),
        "9157516": (
            SP,
            "acompañado",
            "Dr. Peset: mantenimientos de equipos Siemens y arrendamiento de un arco "
            "(33.636 €); servicio general, umbral de 15.000 €",
        ),
        "20308533": (
            SP,
            "acompañado",
            "Fira València: nueve menores a Fulton en 8 meses (197.411 €), varios de obras "
            "de 28.000–40.000 €",
        ),
        "21076352": (
            SP,
            "acompañado",
            "Dr. Peset: obras de climatización e iluminación a Eiffage de 37.190, 39.425 y "
            "39.814 € (132.531 €): serie al umbral",
        ),
        "17584072": (
            SP,
            "acompañado",
            "Autoridad Portuaria de Castellón: cuatro asistencias técnicas de 14.200–14.800"
            " € a la misma consultora (57.950 €)",
        ),
        "8116921": (
            SP,
            "objeto_similar",
            "APV: «servicio provisional de telecomunicaciones» a Telefónica en cuatro "
            "menores en 5 meses (43.620 €)",
        ),
        "13336304": (
            SP,
            "acompañado",
            "Demarcación de Carreteras: siete obras de 29.000–39.200 € a CHM en dos años "
            "(251.965 €): serie al umbral",
        ),
        "13344748": (
            SP,
            "fraccion_temporal",
            "«Plan Corresponsables ejercicio 2023»: tramo anual de un servicio continuo",
        ),
        "14003416": (
            SP,
            "objeto_similar",
            "Castelló: dos estudios de explotación (limpieza viaria y recogida de residuos)"
            " de 13.800 y 14.200 € a dos consultoras en 7 meses (28.000 €)",
        ),
        "16296067": (
            SP,
            "acompañado",
            "Betxí: prevención de legionela de 14.999 € y 15.000 € en años sucesivos y "
            "control de plagas a la misma empresa (36.428 €)",
        ),
        "18731263": (
            SP,
            "acompañado",
            "Picassent: parque infantil (39.562 €) y suministros de parques a la misma "
            "empresa (46.063 €)",
        ),
        "11455002": (
            SP,
            "fraccion_temporal",
            "Algueña: limpieza de parques y operario de servicios múltiples en tramos "
            "semestrales a la misma empresa (117.563 €)",
        ),
        "8950925": (
            LE,
            "aislado",
            "Procurador del aeropuerto de Alicante: la «similitud» con unas mejoras de "
            "montacargas es solo por el nombre del aeropuerto",
        ),
    },
    "fraccionamiento_concentrado": {
        "13566633": (
            SP,
            "compra_recurrente",
            "UJI: máquinas de marcado láser (49.945 €) y 122 compras de laboratorio al "
            "mismo distribuidor (101.864 €)",
        ),
        "19044346": (
            SP,
            "serie_al_umbral",
            "IVIA: sistema de PCR digital (49.902 €) y analizador genético (49.919 €) al "
            "mismo proveedor en tres semanas, más sus reactivos (64.650 € en la ventana)",
        ),
        "19044347": (
            SP,
            "serie_al_umbral",
            "IVIA: analizador genético (49.919 €) tras el sistema de PCR digital (49.902 €)"
            " al mismo proveedor (114.569 €)",
        ),
        "19044403": (
            SP,
            "compra_recurrente",
            "IVIA: 24 compras de laboratorio a VWR (148.748 €)",
        ),
        "8367674": (
            SP,
            "serie_al_umbral",
            "Fundación de investigación: secuenciación (49.946 €) y servicios de "
            "laboratorio al mismo proveedor (112.148 €)",
        ),
        "13914695": (
            LE,
            "objetos_distintos",
            "UJI: 174 billetes y alojamientos de viajes distintos",
        ),
        "3208740": (
            IN,
            "da54_2018",
            "Fundación de investigación, 2018: 60 compras de reactivos (44.649 €): por "
            "debajo de 50.000 € si la DA 54.ª se aplica desde la Ley 6/2018",
        ),
        "13300031": (
            SP,
            "serie_al_umbral",
            "Conselleria de Obras Públicas: dos asesorías portuarias de 14.500 y 13.400 € a"
            " la misma firma en 3 meses",
        ),
        "18577600": (
            SP,
            "serie_al_umbral",
            "Educación (Valencia): tres obras en colegios de 38.000, 35.151 y 39.034 € a la"
            " misma empresa en 7 meses",
        ),
        "13136295": (
            SP,
            "recurrente_mismo_tipo",
            "IVAJ: reparaciones, mantenimiento y proyecto de instalaciones eléctricas al "
            "mismo instalador (23.867 €) (señal débil)",
        ),
        "3178873": (
            SP,
            "mismo_proyecto",
            "Hospital de Elda: dos SAS pasamateriales idénticos de 12.184 € el mismo día "
            "con expedientes 50 y 52/2018 (24.369 €)",
        ),
        "18709385": (
            LE,
            "ediciones_anuales",
            "Autoridad Portuaria de Castellón: encendido de luces de Navidad de 2024 y de "
            "2025 (justo 365 días) y otro evento",
        ),
        "12187854": (
            SP,
            "compra_recurrente",
            "APV: 13 compras de «material industrial diverso» al mismo proveedor (39.799 €)",
        ),
        "13971291": (
            SP,
            "compra_recurrente",
            "APV: siete compras de material eléctrico al mismo proveedor (47.190 €), tres "
            "de 10.000–12.600 €",
        ),
        "7093782": (
            SP,
            "mismo_proyecto",
            "Confederación del Júcar: memoria (6.822 €) y proyecto (14.794 €) del acceso al"
            " sifón del Turia a la misma firma en 3 días",
        ),
        "13104756": (
            LE,
            "objetos_distintos",
            "Albuixech: reparaciones distintas (colectores, cloración, conexión de freáticas)",
        ),
        "14985709": (
            LE,
            "objetos_distintos",
            "Alicante: 51 billetes y alojamientos de viajes distintos",
        ),
        "16203383": (
            LE,
            "ediciones_anuales",
            "Càlig: productos de la piscina de las temporadas 2023 y 2024",
        ),
        "19072142": (
            SP,
            "mismo_proyecto",
            "Onil: tres proyectos de 7.500 € el mismo día al mismo técnico para los "
            "polígonos cuya obra se licita después en un contrato por lotes",
        ),
        "10295022": (
            SP,
            "mismo_proyecto",
            "Xirivella: plan Smart City (14.500 €) y solución smart de aparcamiento (8.979 "
            "€) a la misma empresa en dos días",
        ),
        "12647965": (
            SP,
            "serie_al_umbral",
            "Real: obras de 38.881, 39.665 y 39.984 € a la misma empresa en el año (153.008 €)",
        ),
        "8470430": (
            LE,
            "objetos_distintos",
            "Diputación de Alicante: funciones de teatro en localidades distintas de una "
            "campaña (exclusividad artística)",
        ),
        "8599136": (
            SP,
            "recurrente_mismo_tipo",
            "Compras de informática al mismo proveedor (38.957 €), con dos servidores de "
            "14.230 € en días consecutivos (señal débil)",
        ),
        "15906250": (
            SP,
            "serie_al_umbral",
            "Peñíscola: cabalgata, espectáculo de verano y mercado de Halloween de "
            "14.945–14.980 € a la misma empresa",
        ),
        "16612844": (
            LE,
            "objetos_distintos",
            "Benaguasil: obras distintas (caminos y una parcela), ninguna cerca del umbral",
        ),
        "19602266": (
            LE,
            "objetos_distintos",
            "Alginet: mobiliario urbano y señalización vertical, 11 meses aparte",
        ),
        "20353670": (
            SP,
            "mismo_proyecto",
            "Alcàsser: dos anteproyectos del barranco de Picassent (13.852 y 14.480 €) y "
            "otras asistencias técnicas al mismo técnico (62.401 €)",
        ),
        "12677809": (
            SP,
            "mismo_proyecto",
            "Les Useres: pavimentación de caminos rurales en cuatro obras (106.134 €), dos "
            "el mismo día",
        ),
        "12748626": (
            LE,
            "objetos_distintos",
            "Montserrat: redacción y dirección de proyectos distintos",
        ),
        "9337335": (
            SP,
            "serie_al_umbral",
            "Traiguera: dos documentos urbanísticos de 14.990 y 14.900 € al mismo equipo en"
            " 7 meses",
        ),
    },
    "emergencia": {
        "16276956": (
            LE,
            "dana_sin_marca",
            "Carreteras del Estado dañadas por la DANA (14,6 M€) a los 41 días: órgano "
            "estatal sin municipio y objeto sin la palabra DANA (EM1 no lo reconoce)",
        ),
        "16276867": (
            LE,
            "dana_sin_marca",
            "Misma emergencia de Carreteras del Estado (DANA, 41 días)",
        ),
        "16276971": (
            LE,
            "dana_sin_marca",
            "Misma emergencia de Carreteras del Estado (DANA, 41 días)",
        ),
        "16095563": (
            SP,
            "emergencia_impropia",
            "Transporte de viajeros CE-705 Alicante metropolitano (11 M€) por emergencia: "
            "continuidad de una concesión",
        ),
        "18972693": (
            SP,
            "dana_tardia",
            "Recogida de residuos de construcción y voluminosos depositados (40,8 M€) a los"
            " 437 días de la DANA",
        ),
        "19338295": (
            SP,
            "dana_tardia",
            "Obra de reducción del riesgo de inundación del barranco de Picassent a los 498"
            " días, con 8 ofertas: obra planificable",
        ),
        "7420536": (
            SP,
            "emergencia_impropia",
            "Limpieza y DDD de la Conselleria de Sanidad (37,9 M€) «estando en trámite la "
            "adjudicación del nuevo contrato»",
        ),
        "15667183": (
            LE,
            "otra_emergencia",
            "Alojamiento de pilotos durante el incendio de Taberna",
        ),
        "15724154": (
            LE,
            "otra_emergencia",
            "Consolidación de muros del castillo de Xàtiva",
        ),
        "7343817": (
            AD,
            "tramitacion_mal_codificada",
            "Menor de adecuación de la zona de rehabilitación del servicio de «urgencias»: "
            "la mención es al servicio, no a una emergencia",
        ),
        "7302367": (
            IN,
            "sin_causa_registrada",
            "Esterilizadora del Hospital Vega Baja en noviembre de 2020: ni objeto ni "
            "motivo dan la causa (¿avería o COVID?)",
        ),
        "7420459": (
            LE,
            "covid",
            "Informadores de accesos del campus de Burjassot por la COVID-19 (prestados por"
            " la empresa del servicio ordinario)",
        ),
        "7789510": (
            LE,
            "otra_emergencia",
            "Consolidación estructural de la cubierta de un CEIP",
        ),
        "14456584": (
            SP,
            "emergencia_impropia",
            "Alimentación de pacientes del Hospital de Dénia por la reversión (fecha "
            "conocida de antemano)",
        ),
        "16722283": (
            SP,
            "dana_tardia",
            "Punto de tratamiento de residuos de la DANA en Quart de Poblet a los 304 días",
        ),
        "20417558": (
            SP,
            "dana_tardia",
            "Reparación y mejora de la presa de Buseo a los 639 días de la DANA, con 8 ofertas",
        ),
        "6723690": (
            LE,
            "covid_sin_marca",
            "Purificadores de aire y mamparas para sedes judiciales (diciembre de 2020): "
            "COVID-19 sin la palabra en el texto",
        ),
        "7079331": (
            SP,
            "emergencia_impropia",
            "Concesión de transporte de viajeros CVV258 por emergencia («adjudicación directa»)",
        ),
        "7309195": (
            LE,
            "covid_sin_marca",
            "Habitación de aislamiento con presión negativa en el Hospital Vega Baja "
            "(noviembre de 2020)",
        ),
        "7522480": (
            SP,
            "emergencia_sin_causa",
            "120 portátiles de LABORA «para cumplir con las acciones programadas»: "
            "necesidad planificable",
        ),
        "7758153": (
            LE,
            "covid_sin_marca",
            "Sistema del Certificado Verde Digital (mayo de 2021): COVID-19 sin la palabra "
            "en el texto",
        ),
        "10041280": (
            SP,
            "emergencia_impropia",
            "Ciberseguridad de la APV «ante el vencimiento del actual servicio» mientras se licita",
        ),
        "10242651": (
            LE,
            "otra_emergencia",
            "Daños de los temporales de lluvia de marzo-mayo de 2022 (Confederación del Júcar)",
        ),
        "15008183": (
            LE,
            "averia",
            "Aire acondicionado del CPD de un casal (1.463 €): avería",
        ),
        "20317189": (
            SP,
            "emergencia_sin_causa",
            "Trabajos de pintura en un colegio de La Vilavella (7.250 €) por emergencia",
        ),
        "12009096": (
            LE,
            "averia",
            "Sustitución de un split averiado en un aula (1.443 €)",
        ),
        "6656689": (
            IN,
            "sin_causa_registrada",
            "Ampliación del wifi corporativo de Castelló en noviembre de 2020: posiblemente"
            " teletrabajo por la COVID-19, sin mención",
        ),
        "17457701": (
            SP,
            "dana_tardia",
            "Derribo de una nave junto al barranco del Poyo en Torrent a los 223 días de la DANA",
        ),
        "18182263": (
            SP,
            "dana_tardia",
            "Reposición del alumbrado del polideportivo de Montserrat a los 359 días de la "
            "DANA, con 3 ofertas",
        ),
        "9380404": (
            LE,
            "otra_emergencia",
            "Demolición de edificios en ruina inminente en Xixona",
        ),
    },
    "emergencia_impropia": {
        "*": (
            SP,
            "emergencia_impropia",
            "Emergencia para dar continuidad a un servicio ordinario o previsible "
            "(reversión, concesión caducada, contrato en licitación, temporada)",
        ),
        "16095563": (
            SP,
            "continuidad_concesion",
            "Transporte de viajeros CE-705 por emergencia (11 M€)",
        ),
        "19714942": (
            SP,
            "continuidad_concesion",
            "Transporte público CE-710 Vega Baja-Alacant por emergencia (7,5 M€)",
        ),
        "6970300": (
            SP,
            "continuidad_concesion",
            "Concesión CVV251 Área Metropolitana València Oest por «adjudicación directa» "
            "de emergencia (9 M€)",
        ),
        "7420536": (
            SP,
            "en_licitacion",
            "Limpieza y DDD de Sanidad «estando en trámite la adjudicación del nuevo "
            "contrato» (37,9 M€)",
        ),
        "8676174": (
            SP,
            "reversion",
            "Análisis clínicos de Torrevieja por la reversión del departamento (fecha conocida)",
        ),
        "15078463": (
            SP,
            "reversion",
            "Mantenimiento de alta tecnología de Manises por la reversión",
        ),
        "15088404": (
            SP,
            "reversion",
            "Mantenimiento de equipos de alta tecnología de Manises por la reversión",
        ),
        "8715414": (
            SP,
            "reversion",
            "Mantenimiento de servidores de Torrevieja tras la reversión",
        ),
        "14456448": (
            SP,
            "reversion",
            "Limpieza de los centros del Departamento de Dénia por la reversión",
        ),
        "14456566": (
            SP,
            "reversion",
            "Laboratorio y banco de sangre del Hospital de Dénia por la reversión (5,5 M€)",
        ),
        "8676017": (
            SP,
            "reversion",
            "Codificación de informes de alta de Torrevieja tras la reversión",
        ),
        "10041280": (
            SP,
            "en_licitacion",
            "Ciberseguridad de la APV mientras se licita el nuevo contrato",
        ),
        "17350853": (
            SP,
            "temporada",
            "Socorrismo de Guardamar por emergencia (temporada previsible)",
        ),
        "11553449": (
            SP,
            "servicio_ordinario",
            "Desinsectación y desratización del término de Torrevieja por emergencia",
        ),
        "3931458": (
            SP,
            "temporada",
            "Salvamento en las playas de Alicante por emergencia en junio de 2019 (681.458 €)",
        ),
        "6545689": (
            LE,
            "otra_emergencia",
            "Dirección de obra de una impulsión de agua potable (Callosa d'En Sarrià): "
            "«servicio esencial» del abastecimiento, no continuidad de un contrato",
        ),
        "6537581": (
            LE,
            "otra_emergencia",
            "Sustitución de un tramo de la impulsión Margene-Onaer: avería del "
            "abastecimiento de agua",
        ),
        "7425742": (
            LE,
            "covid",
            "Limpieza extraordinaria COVID-19 del campus de Blasco Ibáñez por la empresa "
            "del servicio ordinario",
        ),
        "6979597": (
            LE,
            "covid",
            "Detectores de CO2 en edificios de la UV (diciembre de 2020, ventilación COVID-19)",
        ),
        "16176243": (
            LE,
            "dana",
            "Equipos para la «continuidad» de los servicios de ayuntamientos afectados por "
            "la DANA, a los 23 días",
        ),
    },
    "emergencia_dana_tardia": {
        "*": (
            SP,
            "dana_tardia",
            "Emergencia de la DANA adjudicada más de 6 meses después: la urgencia ya no "
            "justifica prescindir de la licitación",
        ),
        "18006206": (
            AD,
            "tramitacion_mal_codificada",
            "Reconstrucción del barrio del Raval de Algemesí por procedimiento abierto con "
            "10 ofertas: no es una emergencia",
        ),
        "20077639": (
            IN,
            "basado_acuerdo_marco",
            "Restablecimiento de servicios del barrio de la Fuente de Utiel (2,8 M€) como "
            "contrato basado en un acuerdo marco, a los 275 días",
        ),
        "20957943": (
            LE,
            "otra_dana",
            "Daños de la «DANA Adam» en Pego (otra DANA posterior): los días se cuentan "
            "desde el 29-10-2024 por error",
        ),
        "20957885": (
            LE,
            "otra_dana",
            "Obras por los daños de la «DANA Adam» en Pego: no es la DANA de 2024",
        ),
        "18100973": (
            AD,
            "menor_sin_emergencia",
            "Menor de cartelería y mampara de un juzgado de paz (1.830 €): marca DANA solo "
            "por el municipio",
        ),
        "20155350": (
            AD,
            "menor_sin_emergencia",
            "Menor para vinilar puertas «debido a su mal estado» (8.015 €): marca DANA solo"
            " por el municipio",
        ),
        "18319838": (
            AD,
            "tramitacion_mal_codificada",
            "Equipos informáticos de Alzira por abierto simplificado con 2 ofertas: ni "
            "emergencia ni DANA (marca por el municipio)",
        ),
        "19429825": (
            AD,
            "tramitacion_mal_codificada",
            "Rehabilitación del depósito de la Vall d'Albaida con 12 ofertas: ni emergencia"
            " ni DANA",
        ),
        "19338295": (
            SP,
            "dana_tardia",
            "Barranco de Picassent (11,8 M€) a los 498 días: obra de defensa planificable, "
            "con 8 ofertas invitadas",
        ),
    },
    "empresa_reciente": {
        "*": (
            LE,
            "sin_materialidad",
            "El contrato y lo adjudicado por el órgano a la empresa en su primer año no "
            "llegan a 15.000 €",
        ),
        "15169218": (
            SP,
            "adjudicacion_sin_concurrencia",
            "Termalismo Valenciano 2024-2027 (11,6 M€) por negociado a Baños y Tratamientos"
            " Termales SL, constituida 280 días antes",
        ),
        "15778792": (
            SP,
            "adjudicacion_sin_concurrencia",
            "Patrocinio de los festivales «Som de la Terreta» de Presidencia (2,8 M€) por "
            "negociado a Iron Stage SL, constituida 235 días antes",
        ),
        "16831162": (
            LE,
            "gana_en_concurrencia",
            "Autorizaciones de servicios de temporada de Torrevieja (al alza, 3 ofertas)",
        ),
        "6827067": (
            SP,
            "adjudicacion_sin_concurrencia",
            "Mascarillas FFP2/FFP3 de Sanidad por emergencia (944.800 €) a Enviramat SL, "
            "constituida 179 días antes (COVID-19)",
        ),
        "7065111": (
            SP,
            "adjudicacion_sin_concurrencia",
            "Mascarillas FFP2 de Educación por emergencia (3,05 M€) a JPOV Sanitary Textil,"
            " constituida 288 días antes (COVID-19)",
        ),
        "19091608": (
            SP,
            "menor_a_empresa_nueva",
            "Consorcio de Museos: dos menores en el primer año de Verticalia 360 (18.342 €)",
        ),
        "8080577": (
            LE,
            "gana_en_concurrencia",
            "Aena: abierto con 2 ofertas",
        ),
        "9418883": (
            LE,
            "sin_materialidad",
            "Tarjetas de visita de la APV (2.000 €, 3 ofertas)",
        ),
        "15741774": (
            SP,
            "menor_a_empresa_nueva",
            "Manises: cinco menores en el primer año de la empresa (16.772 €)",
        ),
        "19624436": (
            SP,
            "menor_a_empresa_nueva",
            "Agost: dos menores de obra en el primer año de Endurance Infraestructuras (51.327 €)",
        ),
    },
    "empresa_reciente_sin_concurrencia": {
        "*": (
            SP,
            "sin_concurrencia_material",
            "Empresa de menos de un año que obtiene sin concurrencia (negociado, una oferta"
            " o menores) 15.000 € o más del órgano en su primer año",
        ),
        "8287259": (
            SP,
            "menor_con_varias_ofertas",
            "Autoridad Portuaria de Castellón: siete menores a Vijosa en su primer año "
            "(115.235 €); este, con 3 ofertas",
        ),
        "7903191": (
            SP,
            "menor_con_varias_ofertas",
            "Agencia Tributaria: dos menores de obra a Plena Instalser (33.580 €); este, "
            "con 2 ofertas",
        ),
        "7150228": (
            SP,
            "menor_con_varias_ofertas",
            "L'Alcora: menores de obra a una inmobiliaria de 5 meses (55.665 €); este, con "
            "4 ofertas",
        ),
        "10789925": (
            SP,
            "adjudicacion_sin_concurrencia",
            "Retirada de colchones del ecoparque de Santa Pola por emergencia (900.000 €) a"
            " Ecoaqua Colchones, constituida 231 días antes, por «tecnología patentada»",
        ),
    },
    "fraccionamiento": {
        "13566633": (
            SP,
            "compra_recurrente",
            "UJI: máquinas de marcado láser (49.945 €) y 122 compras de laboratorio al "
            "mismo distribuidor en 12 meses (101.864 €, sobre los 50.000 € de la DA 54.ª)",
        ),
        "18718031": (
            LE,
            "objetos_distintos",
            "UJI: sistema de purificación de disolventes (49.990 €) y dos repuestos de otro"
            " equipo (2.855 €): objetos distintos",
        ),
        "19044403": (
            SP,
            "compra_recurrente",
            "IVIA: 24 compras de laboratorio a VWR en 12 meses (148.748 €)",
        ),
        "21082965": (
            SP,
            "mismo_proyecto",
            "UV: servidor para GPU (49.995 €) y las 3 GPU que lleva (13.500 €) al mismo "
            "proveedor en 7 semanas",
        ),
        "8367674": (
            SP,
            "serie_al_umbral",
            "Fundación de investigación: secuenciación y bioinformática (49.946 €) y otros "
            "nueve servicios de laboratorio al mismo proveedor (112.148 €)",
        ),
        "16434521": (
            SP,
            "recurrente_mismo_tipo",
            "UJI: 56 compras de informática al mismo proveedor (55.271 €): suministro "
            "recurrente sin contrato (señal débil)",
        ),
        "18663383": (
            LE,
            "objetos_distintos",
            "UJI: 169 billetes y alojamientos de viajes distintos a la misma agencia",
        ),
        "8384118": (
            SP,
            "recurrente_mismo_tipo",
            "UJI: 413 compras de material informático al mismo proveedor (125.121 €) (señal débil)",
        ),
        "9180349": (
            SP,
            "compra_recurrente",
            "UJI: 280 compras de reactivos al mismo proveedor (107.420 €)",
        ),
        "9649217": (
            SP,
            "compra_recurrente",
            "UJI: 218 compras de material de laboratorio al mismo proveedor (142.474 €)",
        ),
        "19968905": (
            LE,
            "ediciones_anuales",
            "IVC: producción de Promercat 2025 y 2026, dos ediciones anuales separadas que "
            "caen en la misma ventana de 12 meses",
        ),
        "8067070": (
            SP,
            "serie_al_umbral",
            "La Fe: equipos de endoscopia al mismo proveedor, dos de 14.999 y 14.950 € el "
            "mismo día (71.514 €)",
        ),
        "13554219": (
            LE,
            "medios_distintos",
            "APV: patrocinio, especiales y un anuncio en Levante-EMV: plan de medios",
        ),
        "8490199": (
            SP,
            "serie_al_umbral",
            "Centro Nacional de Dosimetría: anillos (14.800 €) y filtros (14.738 €) para "
            "dosímetros al mismo proveedor en 4 meses",
        ),
        "16102003": (
            SP,
            "mismo_proyecto",
            "Cuartel General Terrestre: equipamiento de lavandería (11.332 €) y "
            "dispositivos de tratamiento de ropa (5.700 €) del mismo establecimiento el "
            "mismo día",
        ),
        "10733168": (
            SP,
            "recurrente_mismo_tipo",
            "APV: dos ediciones del Advanced Management Program al mismo proveedor (20.100 "
            "€) (señal débil)",
        ),
        "14850300": (
            SP,
            "recurrente_mismo_tipo",
            "Catarroja: siete compras de material eléctrico al mismo proveedor (24.307 €) "
            "(señal débil)",
        ),
        "16323363": (
            SP,
            "recurrente_mismo_tipo",
            "Castelló: impresión de material gráfico de varias programaciones a la misma "
            "imprenta (34.294 €) (señal débil)",
        ),
        "17424535": (
            LE,
            "objetos_distintos",
            "Benimodo: escuela matinera del curso y dos escuelas de Pascua (16.535 €): "
            "servicios distintos",
        ),
        "10280652": (
            SP,
            "recurrente_mismo_tipo",
            "Alzira: 27 servicios y alquileres informáticos de la oficina de proyectos "
            "europeos (21.201 €) (señal débil)",
        ),
        "8974504": (
            SP,
            "recurrente_mismo_tipo",
            "Santa Pola: 22 compras de ferretería y fontanería (20.048 €) (señal débil)",
        ),
        "9323864": (
            SP,
            "recurrente_mismo_tipo",
            "Alzira: 149 compras de pintura y material (19.091 €) (señal débil)",
        ),
        "13294692": (
            LE,
            "ediciones_anuales",
            "El Verger: barrido de fiestas de 2022 y de 2023, una necesidad por año",
        ),
        "14421157": (
            SP,
            "recurrente_mismo_tipo",
            "Sagunto: tres talleres de robótica y tecnología a la misma empresa en un año "
            "(15.496 €) (señal débil)",
        ),
        "17568011": (
            SP,
            "mismo_proyecto",
            "Puçol: dos obras de saneamiento el mismo día (19.136 y 18.362 €) a la misma "
            "empresa y otras tres en el año (54.575 €)",
        ),
        "17614425": (
            LE,
            "objetos_distintos",
            "Tavernes: actividades de ocio de eventos distintos (Holi, Navidad, Sant Joan, playa)",
        ),
        "19005757": (
            SP,
            "fraccion_temporal",
            "L'Alcora: talleres de cerámica de 12.000, 6.600 y 12.000 € en 12 meses (30.600"
            " €): programa anual partido",
        ),
        "12233079": (
            LE,
            "objetos_distintos",
            "Rafelguaraf: honorarios de proyectos y direcciones de obras distintas",
        ),
        "3579284": (
            IN,
            "certificaciones",
            "Gandia: «certificaciones nº 1 y final» de obras de duchas provisionales para "
            "eventos publicadas como menores; no se sabe si son obras distintas",
        ),
        "6263056": (
            SP,
            "mismo_proyecto",
            "Diputación de Alicante: actualización del software de los servidores en dos "
            "contratos (9.756 y 5.237 €) en un mes",
        ),
    },
    "menor_igual_umbral": {
        "*": (
            SP,
            "igual_umbral",
            "Importe exactamente igual al umbral (el art. 118 exige que sea inferior): "
            "infracción formal de importe nulo, señal mínima como en la revisión",
        ),
    },
    "modificacion_excesiva": {
        "2750574": (
            AD,
            "registros_incoherentes",
            "Hospital de Ontinyent: un registro repite el adjudicado y el otro (31,8 M€) no"
            " encadena; el final (34,8 M€) supone un 38 % sobre lo adjudicado",
        ),
        "3922866": (
            SP,
            "modificado_sobre_limite",
            "Limpieza de edificios de Gandia: la incorporación del CD Grau (4,5 M€) supone "
            "un 61 % del contrato, fuera de lo previsto",
        ),
        "6563910": (
            AD,
            "registros_incoherentes",
            "Edificio de Juez Borrull: dos cadenas de registros; la coherente suma un 36 % "
            "(el registro de 14,2 M€ es el nuevo total del proyecto modificado)",
        ),
        "8551012": (
            SP,
            "modificado_sobre_limite",
            "Vacunas de la gripe (basado en el acuerdo marco estatal): ampliación de "
            "205.000 dosis en un lote (+512 %)",
        ),
        "9380627": (
            SP,
            "modificado_sobre_limite",
            "Instalación de residuos orgánicos del CRiV (2015): cinco modificados "
            "encadenados suman 31,8 M€ (65 %)",
        ),
        "14923969": (
            IN,
            "sin_nota",
            "Renting de una copiadora basado en acuerdo marco: un registro sin nota de +60 "
            "% (posible ampliación de plazo)",
        ),
        "5539458": (
            AD,
            "pedido_como_modificacion",
            "«Tercera petición» de papel de un acuerdo marco registrada como modificación",
        ),
        "9400981": (
            IN,
            "adjudicado_parcial",
            "Menús de FGV: adjudicado 2.784 € frente a 13.352 € de presupuesto; la "
            "modificación (3.600 €) puede ser la estimación de consumo",
        ),
        "9528330": (
            SP,
            "modificado_sobre_limite",
            "Telefonía móvil de la UJI: dos ampliaciones sin nota en el lote 2 (+146 %)",
        ),
        "14568185": (
            IN,
            "daños_temporales",
            "Litoral de Turisme: un lote +55 % «por ser prioritario acometer las "
            "actuaciones de reposición» tras daños; justo sobre el límite",
        ),
        "16208138": (
            AD,
            "en_el_limite",
            "Modificación exactamente del 50 % (436.363,64 de 872.727,27 €): el límite "
            "legal se respeta; el indicador da 50,0000006 % por redondeo. Además es una "
            "emergencia de la DANA",
        ),
        "2645119": (
            AD,
            "registros_incoherentes",
            "Proyecto y dirección del Colegio Mayor Luis Vives: los importes finales "
            "encadenan sobre 565.748 €, no sobre los 343.084 € adjudicados (37 %)",
        ),
        "2775364": (
            SP,
            "modificado_sobre_limite",
            "Soporte a usuarios de aplicaciones educativas: incremento de horas del 52 %",
        ),
        "2816750": (
            SP,
            "modificado_sobre_limite",
            "FISABIO, material oftalmológico: incrementos de unidades del 70 % en un lote",
        ),
        "5571106": (
            LE,
            "previstas_en_pliego",
            "Línea 10 de FGV: las no previstas son el 49,99 % (ejemplo de la revisión)",
        ),
        "6628504": (
            LE,
            "previstas_en_pliego",
            "Gas de la UJI: 26 % previsto y 33 % no previsto (ejemplo de la revisión)",
        ),
        "12483540": (
            AD,
            "en_el_limite",
            "Instituto Social de la Marina: modificación del 50,0 % del lote",
        ),
        "16940265": (
            AD,
            "registros_incoherentes",
            "Actuación musical de Manuel: «modificación» de 1.400 € con importe final de "
            "475 € (es una reducción)",
        ),
        "13711772": (
            LE,
            "prorroga_sin_nota",
            "Seguros de Sant Joan d'Alacant: cada lote duplica su importe (renovación "
            "anual) sin nota de prórroga",
        ),
        "14775404": (
            LE,
            "prorroga_sin_nota",
            "Indumentaria fallera de Borriana: los registros «previstos» añaden 12 meses: "
            "son prórrogas",
        ),
        "11553238": (
            SP,
            "modificado_sobre_limite",
            "Programa de nóminas de La Vila Joiosa (negociado): dos módulos nuevos y 50 "
            "empleados más (+95 %)",
        ),
        "1638392": (
            SP,
            "modificado_sobre_limite",
            "Retirada de vehículos de Almoradí (2017): +62 % sin nota",
        ),
        "2393509": (
            AD,
            "en_el_limite",
            "Señalización de Novelda: modificación exactamente del 50 %",
        ),
        "3424343": (
            IN,
            "prorroga_mixta",
            "Gestión urbanística: modificación que amplía 36 meses y addenda; no se separa "
            "la prórroga del modificado",
        ),
        "5805806": (
            LE,
            "prorroga_sin_nota",
            "Plagas de Novelda: las dos modificaciones son la primera y la segunda prórroga",
        ),
        "13298078": (
            AD,
            "registros_incoherentes",
            "Albergue de animales de Torrevieja: el «modificado» de 1,17 M€ es el nuevo "
            "total; el incremento real es del 23 %",
        ),
        "16017494": (
            LE,
            "emergencia",
            "Emergencia de la DANA en carreteras de la Diputación: ampliación de "
            "presupuesto y plazo",
        ),
        "16921242": (
            AD,
            "registros_incoherentes",
            "Ayuntamiento de Albatera: modificación de 8,3 M€ con importe final de 1 € "
            "(registro erróneo)",
        ),
        "3389834": (
            AD,
            "registros_duplicados",
            "Piscinas de Elche: la misma ampliación de 28.600 € registrada tres veces (40 % real)",
        ),
        "5471132": (
            LE,
            "prorroga_sin_nota",
            "Ayuda a domicilio de Novelda: dos registros de medio año del importe "
            "(prórrogas sin nota)",
        ),
    },
    "negociado_sin_publicidad": {
        "14277205": (
            LE,
            "exclusividad_tecnica",
            "Extensión del ATP de FGV: el motivo justifica que el software del sistema "
            "TBS-500 es del mismo proveedor (art. 168.a.2)",
        ),
        "15169218": (
            IN,
            "posible_exclusividad",
            "Termalismo Valenciano 2024-2027 (11,6 M€): solo los balnearios pueden "
            "prestarlo y se adjudica a varios; sin el pliego no se sabe la causa del "
            "negociado",
        ),
        "8548455": (
            IN,
            "posible_exclusividad",
            "Termalismo Valenciano 2021-2023 (9,7 M€), tramitación urgente: mismo caso que "
            "2024-2027",
        ),
        "2973788": (
            LE,
            "exclusividad_derechos",
            "Novación del Host Venue Agreement con Volvo Ocean Race (13,5 M€): derechos "
            "exclusivos del organizador; es la modificación de un contrato de 2016",
        ),
        "5761323": (
            LE,
            "emergencia_covid",
            "Vales de comedor escolar en abril de 2020: «Resolución de Emergencia» con "
            "tramitación urgente (código 2), no de emergencia (3): NSP1 no lo quita",
        ),
        "20447066": (
            AD,
            "prorroga",
            "«Prórroga del servicio de transporte en taxi» publicada como contrato (2.391 €)",
        ),
        "6320404": (
            LE,
            "exclusividad_tecnica",
            "Sistema SPME «acoplable al automuestreador» existente: compatibilidad con un "
            "equipo de marca",
        ),
        "6670279": (
            LE,
            "exclusividad_artistica",
            "«Servicios artísticos» de Les Arts (CPV 92310000, que NSP3 no cubre: solo "
            "92311/92312/9236)",
        ),
        "16105843": (
            LE,
            "exclusividad_tecnica",
            "Equipamiento complementario de la resonancia de 7T de la UV: «única empresa "
            "licitadora (art. 168 LCSP)»",
        ),
        "16303290": (
            AD,
            "prorroga",
            "Mantenimiento de cromatógrafos de la UA: el motivo es una «Resolución de "
            "prórroga 1-2024»",
        ),
        "12666450": (
            IN,
            "posible_exclusividad_artistica",
            "Compra de un contrafagot por Les Arts (43.663 €): puede ser un instrumento de "
            "un constructor concreto",
        ),
        "6085827": (
            LE,
            "exclusividad_tecnica",
            "Mantenimiento evolutivo de sistemas de información propios de la UPV "
            "(AUTOMATRICULA…): el desarrollador",
        ),
        "6381520": (
            SP,
            "negociado_sin_causa_aparente",
            "Dos equipos de supercomputación de la UA (341.000 €) por negociado sin causa "
            "en el objeto ni en el motivo",
        ),
        "15132466": (
            LE,
            "patrocinio",
            "Patrocinio de acciones de Las Provincias por la APV: soporte concreto (exclusividad)",
        ),
        "7798097": (
            IN,
            "sector_especial",
            "Gasóleo del aeropuerto de Valencia: Aena contrata con sus instrucciones "
            "internas por debajo de los umbrales",
        ),
        "13202311": (
            IN,
            "sector_especial",
            "Sistema de gestión portuaria de la APV (313.000 €), una oferta: autoridad "
            "portuaria con instrucciones propias",
        ),
        "2674762": (
            LE,
            "patrocinio",
            "Campaña de publicidad de la APV en un medio concreto (Valenmar)",
        ),
        "13506030": (
            LE,
            "importe_de_menor",
            "6.912 €: podía adjudicarse como menor; además «única empresa capacitada»",
        ),
        "17336307": (
            SP,
            "negociado_sin_causa_aparente",
            "Dirección de obra en Catarroja (25.579 €, presupuesto 42.249 €) por negociado "
            "sin causa",
        ),
        "17474800": (
            LE,
            "importe_de_menor",
            "10.995 €: importe de contrato menor; el negociado no reduce la concurrencia exigible",
        ),
        "18210946": (
            LE,
            "importe_de_menor",
            "14.800 €: importe de contrato menor",
        ),
        "11570793": (
            LE,
            "patrimonial",
            "Compra de una parcela para el cementerio de Llaurí (patrimonial, fuera de la LCSP)",
        ),
        "12883822": (
            LE,
            "importe_de_menor",
            "11.380 € (personal de fiestas de Almassora): importe de contrato menor",
        ),
        "2887190": (
            SP,
            "negociado_sin_causa_aparente",
            "Vehículo 4x4 del Consorcio de Aguas de la Marina Baja (29.158 €) por negociado"
            " sin causa",
        ),
        "15837833": (
            IN,
            "posible_concurso_proyectos",
            "Redacción de proyecto y dirección de obra de València (826.446 €): puede ser "
            "el negociado con el ganador de un concurso de proyectos (art. 168.d)",
        ),
        "16577594": (
            SP,
            "negociado_sin_causa_aparente",
            "Seis motocicletas de la Policía Local de Algemesí (45.223 €): «la elección del"
            " contratista se realiza de forma directa»",
        ),
        "20622921": (
            SP,
            "negociado_sin_causa_aparente",
            "Producción de la Feria de Navidad (35.385 €) por negociado con dos ofertas y "
            "sin causa",
        ),
        "8707024": (
            LE,
            "patrimonial",
            "Enajenación de un solar de Benijófar (al alza, fuera de la LCSP)",
        ),
        "9497514": (
            LE,
            "patrimonial",
            "Enajenación del mismo solar de Benijófar (registrado dos veces)",
        ),
        "9257789": (
            IN,
            "posible_exclusividad",
            "Mantenimiento de los terminales de control horario de València y 6 terminales "
            "nuevos: probablemente el fabricante del sistema",
        ),
    },
    "oferta_unica": {
        "*": (
            SP,
            "oferta_unica_real",
            "Licitación abierta, simplificada o restringida con una sola oferta registrada "
            "en todas las versiones y en el motivo",
        ),
        "10940010": (
            SP,
            "oferta_unica_real",
            "Tranvías serie 4500 de FGV (84,3 M€): «única oferta presentada y admitida» "
            "(Stadler, fabricante con planta en Albuixech)",
        ),
        "17275278": (
            SP,
            "oferta_unica_real",
            "Recogida de residuos y limpieza viaria de El Campello (60,2 M€), una oferta "
            "(FCC): contrato de 10+ años sin competencia",
        ),
        "8696738": (
            SP,
            "oferta_unica_real",
            "Transporte sanitario de la Comunitat (368 M€), una oferta por lote registrada "
            "(UTE Ambulancias Ayuda)",
        ),
        "9591459": (
            SP,
            "oferta_unica_real",
            "Energía eléctrica 2023-2024 de EGEVASA (55 M€) por restringido con una oferta "
            "(crisis de precios de 2022)",
        ),
        "19596378": (
            SP,
            "oferta_unica_real",
            "Gestión de residuos del área 2 (106,5 M€, 2009, TRLCSP): una oferta y "
            "adjudicado al presupuesto",
        ),
        "7770359": (
            SP,
            "oferta_unica_real",
            "Una oferta real; el presupuesto registrado (210 €) es un error de la fuente "
            "(adjudicado 38.998 €)",
        ),
        "18942859": (
            SP,
            "oferta_unica_real",
            "Una oferta real; la oferta mínima registrada (4.857.823) está en céntimos: "
            "error de la fuente",
        ),
    },
    "oferta_sin_baja": {
        "*": (
            IN,
            "sin_datos_de_ofertas",
            "Varias ofertas y adjudicado al presupuesto, pero sin ofertas mínima y máxima "
            "registradas ni motivo que permita distinguir precio fijado, presupuesto máximo"
            " o acompañamiento",
        ),
        "17474863": (
            AD,
            "ofertas_en_otras_unidades",
            "Depuradora de Castelló (17,2 M€): ofertas registradas como 85,9 y 94,0 "
            "(porcentajes); el adjudicado registrado es el presupuesto, no la oferta",
        ),
        "4335326": (
            AD,
            "ofertas_en_otras_unidades",
            "ORA de València: ofertas registradas en otra unidad (1e-8 × presupuesto); el "
            "importe es el presupuesto",
        ),
        "19265878": (
            AD,
            "ofertas_en_otras_unidades",
            "Residuos de Les Arts: ofertas de 87 y 93 veces el presupuesto (céntimos); la "
            "adjudicación real fue inferior",
        ),
        "3938750": (
            LE,
            "presupuesto_maximo",
            "Energía eléctrica de la APV: precios unitarios, el presupuesto es el máximo de"
            " consumo",
        ),
        "19429357": (
            LE,
            "presupuesto_maximo",
            "Material de oficina de la APV: ofertas por precios unitarios (máxima 0,49 × "
            "presupuesto)",
        ),
        "19930944": (
            LE,
            "presupuesto_maximo",
            "Agencia de viajes de la Autoridad Portuaria de Alicante: el presupuesto es el "
            "gasto máximo en viajes",
        ),
        "6785055": (
            LE,
            "presupuesto_maximo",
            "Material eléctrico de Aena por precios unitarios",
        ),
        "12624659": (
            LE,
            "presupuesto_maximo",
            "Asistencia letrada de Crevillent: honorarios por precios unitarios (máxima "
            "0,45 × presupuesto)",
        ),
        "4436544": (
            LE,
            "presupuesto_maximo",
            "Campañas de difusión de Sagunto: el presupuesto es el de inserciones; se "
            "oferta la comisión",
        ),
        "6514887": (
            LE,
            "presupuesto_maximo",
            "Botellas de aire de los bomberos «en función de las necesidades» (precios "
            "unitarios): única admitida, pero el importe es el máximo",
        ),
        "14844687": (
            SP,
            "unica_oferta_admitida",
            "Renting de reprografía de Benetússer: «primera y única clasificada» al "
            "presupuesto; la otra oferta (0,75) quedó fuera",
        ),
    },
    "oferta_sin_baja_ofertas_encima": {
        "*": (
            SP,
            "resto_por_encima",
            "Ganadora exactamente en el presupuesto y las demás ofertas por encima "
            "(inadmisibles): patrón de ofertas de acompañamiento",
        ),
        "14891699": (
            AD,
            "ofertas_en_otras_unidades",
            "Material de construcción de Requena: oferta máxima de 100 × presupuesto "
            "(unidades erróneas)",
        ),
        "14250406": (
            AD,
            "ofertas_en_otras_unidades",
            "Alcorques: 13 ofertas y máxima de 9,75 × presupuesto: no son importes",
        ),
        "8334253": (
            AD,
            "ofertas_en_otras_unidades",
            "Firmes de Xàtiva: 7 ofertas y máxima de 10,2 × presupuesto: no son importes",
        ),
        "14672987": (
            AD,
            "prorroga",
            "«Prórroga 1» de un renting de Istec publicada como licitación",
        ),
        "16567236": (
            LE,
            "emergencia_presupuesto_de_oferta",
            "Ordenadores por emergencia de la DANA (restringido): el presupuesto se fija "
            "con la oferta elegida",
        ),
        "12162274": (
            LE,
            "emergencia_presupuesto_de_oferta",
            "Refuerzo de fachada en Ibi por emergencia: presupuesto = oferta elegida entre "
            "las pedidas",
        ),
        "9298954": (
            LE,
            "emergencia_presupuesto_de_oferta",
            "Colector industrial de Ibi por emergencia",
        ),
        "18180320": (
            LE,
            "emergencia_presupuesto_de_oferta",
            "Colector de la calle Alicante de Ibi por emergencia (rotura)",
        ),
        "7697162": (
            LE,
            "emergencia_presupuesto_de_oferta",
            "Control de aforo de playas de Calp por emergencia (COVID-19, 2021)",
        ),
        "7065203": (
            SP,
            "resto_por_encima",
            "Consell Jurídic Consultiu: mantenimiento de Veeam; ganadora en el presupuesto "
            "y otras dos por encima (también en Fortinet y VMware el mismo mes)",
        ),
        "20000983": (
            SP,
            "resto_por_encima",
            "Centro Sanitario Integrado de Buñol (3,7 M€): ganadora al 99,9 % y las otras "
            "dos por encima del presupuesto",
        ),
    },
    "oferta_sin_baja_unica_admitida": {
        "*": (
            SP,
            "unica_oferta_admitida",
            "Única oferta admitida y adjudicada por el importe del presupuesto",
        ),
        "3322451": (
            LE,
            "presupuesto_maximo",
            "Combustible de la APV: precios unitarios, el importe es el máximo de consumo",
        ),
        "13673419": (
            LE,
            "presupuesto_maximo",
            "Consumibles de impresora de Xàtiva por precios unitarios",
        ),
        "15370409": (
            LE,
            "presupuesto_maximo",
            "Licencias de Office 365 de tracto sucesivo (precios unitarios)",
        ),
        "10790022": (
            LE,
            "presupuesto_maximo",
            "Vestuario y EPI de Gandia por precios unitarios",
        ),
        "5539712": (
            LE,
            "presupuesto_maximo",
            "Combustible de L'Alcora por precios unitarios",
        ),
        "7447845": (
            SP,
            "unica_oferta_admitida",
            "UV: aplicación de propiedad industrial; la oferta más baja (0,74) quedó fuera "
            "y la admitida va al presupuesto",
        ),
    },
    "plazo_corto": {
        "*": (
            SP,
            "plazo_insuficiente",
            "Plazo de ofertas inferior en dos o más días al mínimo legal desde el primer "
            "anuncio de licitación",
        ),
        "11197726": (
            SP,
            "plazo_insuficiente",
            "Acuerdo marco de seguros de la Diputación de Alicante (8,7 M€, armonizado, sin"
            " anuncio previo): 15 días frente a 30 desde el DOUE",
        ),
        "15636769": (
            AD,
            "presupuesto_erroneo",
            "Cubierta de la escuela de música de Les Coves: presupuesto de 44,5 M€ (serían "
            "44.489 €); con el real es sumario y 10 días hábiles cumplen (ya señalado en la"
            " revisión)",
        ),
        "18041502": (
            SP,
            "plazo_insuficiente",
            "Concesión del centro de residuos voluminosos (50 M€, armonizada): 23 días "
            "desde PLACSP frente a 30 desde el DOUE",
        ),
        "18170873": (
            AD,
            "fin_ofertas_modificado",
            "Zonas verdes de Alicante: el anuncio fijó el fin de ofertas el 17-11-2025 (32 "
            "días); las versiones posteriores lo cambian al 1-11 y el almacén toma la "
            "última",
        ),
        "5571094": (
            SP,
            "plazo_insuficiente",
            "Obra del espacio sanitario Rois de Corella de Gandia (15,2 M€, armonizada): 20 días",
        ),
        "20010370": (
            AD,
            "sara_erroneo",
            "Valor estimado de 116.894 € (bajo el umbral armonizado) marcado como "
            "armonizado: el mínimo es 15 días y se dieron 15",
        ),
        "7555132": (
            LE,
            "patrimonial_o_al_alza",
            "Explotación de una tienda en el campus de la UPV (canon): aprovechamiento al alza",
        ),
        "11367637": (
            LE,
            "sector_especial_art318",
            "Correos (poder adjudicador que no es Administración): instrucciones propias "
            "bajo el umbral (art. 318); obra en Baleares",
        ),
        "7535951": (
            LE,
            "sector_especial_art318",
            "Correos: instrucciones propias bajo el umbral; obra en Mallorca",
        ),
        "14633877": (
            LE,
            "sector_especial_art318",
            "Aena (sectores especiales): bajo el umbral, instrucciones propias",
        ),
        "2674914": (
            LE,
            "sector_especial_art318",
            "Aena (sectores especiales): bajo el umbral, instrucciones propias",
        ),
        "12581035": (
            LE,
            "patrimonial_o_al_alza",
            "Caseta del mesón de la tapa de Nules (1 €): aprovechamiento al alza",
        ),
        "5986758": (
            LE,
            "patrimonial_o_al_alza",
            "Quiosco-bar del polideportivo de Sant Joanet: aprovechamiento al alza",
        ),
        "14630439": (
            AD,
            "sara_erroneo",
            "Jardinería de Alquerías (valor estimado 197.160 €, bajo el umbral de 221.000 €"
            " de 2024) marcada como armonizada: 15 días cumplen",
        ),
        "14742931": (
            LE,
            "importe_de_menor",
            "Mantenimiento de fotocopiadoras (14.456 €): podía adjudicarse como contrato "
            "menor, sin plazo de ofertas",
        ),
    },
    "plazo_corto_un_dia": {
        "*": (
            SP,
            "falta_un_dia",
            "Plazo un día inferior al mínimo legal (probable cómputo del día de "
            "publicación): incumplimiento leve",
        ),
        "17817761": (
            LE,
            "importe_de_menor",
            "7.280 €: podía adjudicarse como menor",
        ),
        "2754058": (
            LE,
            "importe_de_menor",
            "688 €: podía adjudicarse como menor",
        ),
        "9711810": (
            LE,
            "importe_de_menor",
            "11.650 €: podía adjudicarse como menor",
        ),
        "10083842": (
            LE,
            "sector_especial_art318",
            "Aena: instrucciones propias bajo el umbral",
        ),
        "16559725": (
            LE,
            "sector_especial_art318",
            "Aena: instrucciones propias bajo el umbral",
        ),
        "19235428": (
            SP,
            "falta_un_dia",
            "Guardia Civil de Castellón, sumario: 9 días hábiles contando el 19-3-2026 como"
            " festivo (calendario por contrastar)",
        ),
        "15179626": (
            SP,
            "falta_un_dia",
            "Daya Nueva, sumario de obras: 9 días hábiles contando el 24-6-2024 como festivo",
        ),
    },
    "prorroga_excesiva": {
        "12073061": (
            AD,
            "prorrogas_por_lote_sumadas",
            "Socorrismo de Borriana: una prórroga de 24 meses por lote (duración final 48 "
            "meses); el indicador suma las de los dos lotes y llega a 72",
        ),
        "1474561": (
            IN,
            "ampliacion_plazo_ejecucion",
            "Asistencia técnica del castillo de Peñíscola (2017): ampliaciones del plazo de"
            " ejecución hasta 2025 (86 meses); no es un servicio de prestación sucesiva, "
            "pero el retraso es llamativo",
        ),
        "1597651": (
            SP,
            "prorroga_sobre_limite",
            "Mantenimiento de Fundanet de FISABIO (negociado por exclusividad): 48 meses "
            "más 24 de prórroga (72) y modificaciones del importe",
        ),
        "8386710": (
            LE,
            "servicio_vinculado_a_obra",
            "Proyecto y dirección de obra del pabellón de Gandia: la duración va ligada a "
            "la obra (art. 29.7), prorrogada por quedar desierta la licitación",
        ),
        "857497": (
            SP,
            "prorroga_sobre_limite",
            "Propaganda de la Casa de Cultura de El Campello (2014): 48 + 24 + 2 meses, por"
            " encima incluso de los 6 años del TRLCSP",
        ),
    },
    "oferta_unica_sda": {
        "*": (
            SP,
            "oferta_unica_sda",
            "Contrato específico de un SDA con una sola oferta: todas las empresas "
            "admitidas pudieron ofertar",
        ),
        "17173622": (
            LE,
            "exclusividad_fabricante",
            "Renovación de licencias de software de SAS: solo el fabricante puede ofertar",
        ),
        "7212261": (
            IN,
            "mantenimiento_fabricante",
            "Mantenimiento con materiales del sistema Pyxis (BD): probablemente solo el "
            "fabricante; abierto simplificado con código de SDA",
        ),
        "11553443": (
            SP,
            "oferta_unica_sda",
            "«Continuación» de la reingeniería del sistema del Centro Nacional de "
            "Dosimetría por SDA con una oferta (374.876 €)",
        ),
        "18117794": (
            SP,
            "oferta_unica_sda",
            "Un lote desierto y otro con una oferta",
        ),
    },
    "adjudicacion_sobre_presupuesto": {
        "14923976": (
            LE,
            "acuerdo_marco",
            "Acuerdo marco de energía del Consorci de la Ribera: suma los techos de dos "
            "adjudicatarias (precios unitarios)",
        ),
        "16095848": (
            AD,
            "plurianual",
            "Cafetería de los depósitos de la EMT: adjudicado exactamente 2,5 × el "
            "presupuesto (36 meses): el presupuesto no cubre toda la duración",
        ),
        "17620248": (
            AD,
            "plurianual",
            "Ayuda a domicilio de Utiel: 1,997 × el presupuesto con 24 meses de duración "
            "(presupuesto anual)",
        ),
        "2651694": (
            IN,
            "iva_mixto",
            "Mantenimiento de viales y zonas verdes de Riba-roja: +6 %, con el presupuesto "
            "a un IVA mixto (1,163) y la adjudicación al 21 %",
        ),
        "8234670": (
            IN,
            "sin_explicacion",
            "Obras en Rojales con 13 ofertas: adjudicado 1,35 × el presupuesto, sin que "
            "encaje el IVA ni los lotes",
        ),
        "18376623": (
            LE,
            "acuerdo_marco",
            "Alquiler de un vehículo basado en acuerdo marco (85 € frente a 136 €)",
        ),
        "20337823": (
            LE,
            "acuerdo_marco",
            "Mobiliario de un estand de Fira València basado en acuerdo marco",
        ),
        "12276464": (
            LE,
            "licitacion_al_alza",
            "Restauración en eventos del Circuit: el licitador paga un canon (al alza)",
        ),
        "18876953": (
            AD,
            "prorroga",
            "«Prórroga del expediente IV-MY02/2023 lote I» del IVASS publicada como licitación",
        ),
        "3687261": (
            SP,
            "posible_infraccion",
            "Monitores de radiología de La Fe: adjudicados 45.267 € con presupuesto de "
            "43.000 € (+5,3 %), un lote y el mismo IVA",
        ),
        "6785012": (
            SP,
            "posible_infraccion",
            "Mantenimiento del software contable de la UNED de Alzira: 2.256 € frente a "
            "2.210 € (+2 %)",
        ),
        "12751585": (
            IN,
            "sin_explicacion",
            "Talleres Feldenkrais de Albatera: +47 % en 24 meses; puede ser un presupuesto anual",
        ),
        "17457738": (
            AD,
            "prorroga",
            "«3.ª y última prórroga» de un SDA de material eléctrico de Ondara",
        ),
        "19140368": (
            IN,
            "sin_explicacion",
            "Xirimiters de Calp (negociado artístico): +39 % con 36 meses de duración",
        ),
        "19570739": (
            LE,
            "acuerdo_marco",
            "Comunicaciones móviles de Fuenterrobles basadas en acuerdo marco",
        ),
        "19861842": (
            SP,
            "posible_infraccion",
            "Concierto de Carlos Núñez en Xàtiva: adjudicado 30.000 € con presupuesto de "
            "16.000 € (× 1,875) al representante en exclusiva",
        ),
        "20337991": (
            LE,
            "acuerdo_marco",
            "Agencia de viajes de Cullera basada en acuerdo marco",
        ),
        "12459265": (
            LE,
            "acuerdo_marco",
            "Portátiles de Ondara por un SDA",
        ),
        "12744463": (
            SP,
            "posible_infraccion",
            "Festejos taurinos de Ondara (negociado): 2.500 € frente a 2.250 € (+11 %)",
        ),
        "3661914": (
            LE,
            "licitacion_al_alza",
            "Bar del polideportivo de Rafelcofer: precio del canon y mejoras (al alza)",
        ),
        "6826959": (
            SP,
            "posible_infraccion",
            "Refuerzo de limpieza COVID de colegios de Chiva (negociado): 20.294 € frente a"
            " 18.690 € (+8,6 %)",
        ),
        "16634956": (
            IN,
            "presupuesto_erroneo",
            "Concierto de El Barrio en Onda: 140.000 € frente a 25.000 € (× 5,6); el "
            "presupuesto publicado parece erróneo",
        ),
        "17942383": (
            SP,
            "posible_infraccion",
            "Gestor de expedientes SIMPLIFICA de Alboraia (negociado por exclusividad): "
            "395.710 € frente a 351.960 € (+12 %)",
        ),
        "18703953": (
            LE,
            "acuerdo_marco",
            "Equipamiento audiovisual de Elche basado en acuerdo marco",
        ),
        "19724438": (
            SP,
            "posible_infraccion",
            "Orquesta Panorama en Vila-real (negociado): 33.800 € frente a 32.500 € (+4 %)",
        ),
        "20497490": (
            IN,
            "sin_explicacion",
            "Educación ambiental del Consorcio Mare: +30 % con 5 ofertas; puede ser otra "
            "duración o lotes",
        ),
        "11682505": (
            SP,
            "posible_infraccion",
            "Renting de dos camiones de la SAG de Sagunt: 149.040 € frente a 132.000 € "
            "(+12,9 %), con ofertas de hasta 165.880 €",
        ),
        "3413129": (
            AD,
            "plurianual",
            "Desbroce de Catarroja: 73.109 € frente a 44.334 € anuales con 20 meses de duración",
        ),
        "6585586": (
            LE,
            "precios_unitarios",
            "Gas propano canalizado de Monòver: suministro por consumo",
        ),
        "8550764": (
            SP,
            "posible_infraccion",
            "Mobiliario del albergue de La Yesa (negociado): 59.111 € frente a 55.182 € (+7 %)",
        ),
    },
    "menor_supera_umbral": {
        "*": (
            SP,
            "supera",
            "Contrato menor cuyo importe supera el umbral legal aplicable (fecha, tipo y DA 54.ª)",
        ),
        "16372945": (
            AD,
            "magnitud",
            "Forcall: presupuesto 24.854 € y adjudicado 248.545 €: un cero de más (S2 solo "
            "mira ≥ 10 × umbral)",
        ),
        "17506403": (
            AD,
            "magnitud",
            "Guardamar: presupuesto 14.881 € y adjudicado 148.881 €: dígito de más",
        ),
        "20451554": (
            AD,
            "magnitud",
            "Chilches: presupuesto 1.431 € y adjudicado 143.135 €: decimales perdidos (× 100)",
        ),
        "9836266": (
            AD,
            "magnitud",
            "Sant Vicent del Raspeig: presupuesto 1.490 € y adjudicado 149.009 €: decimales"
            " perdidos (× 100)",
        ),
        "6850717": (
            AD,
            "tipo_erroneo",
            "Adecuación y reparación de la base del SAMU (39.800 €) registrada como "
            "servicio: es una obra, bajo los 40.000 €",
        ),
        "18749916": (
            AD,
            "prorroga",
            "«Prórroga contrato vigilancia y seguridad» de la Subdelegación del Gobierno "
            "publicada como contrato menor",
        ),
        "8497318": (
            AD,
            "ofertas_como_resultados",
            "Cable para el CP de Villena: tres «resultados» de 10.944–11.206 € a tres "
            "empresas (las tres ofertas); el almacén los suma (33.155 €) frente a un "
            "presupuesto de 12.397 €",
        ),
        "16203259": (
            AD,
            "varios_contratos",
            "Xert: «Hi ha dos contractes diferents» (dirección de obra y coordinación de "
            "seguridad) en una entrada",
        ),
        "21055567": (
            LE,
            "da54_ciencia",
            "Consorcio Espacial Valenciano (agente de ciencia previsible, como en la "
            "revisión; 21.782 €)",
        ),
        "3173210": (
            IN,
            "da54_2018",
            "FISABIO, noviembre de 2018 (40.000 €): la DA 54.ª la añadió la Ley 6/2018 "
            "(5-7-2018) y la regla la aplica desde el 9-2-2019; depende de la redacción "
            "aplicable",
        ),
        "19866492": (
            LE,
            "da54_ciencia",
            "ISABIAL (fundación de investigación sanitaria de Alicante), 49.448 €: "
            "RE_AGENTE_CIENCIA no reconoce el nombre",
        ),
        "14076129": (
            IN,
            "id_art8",
            "Las Naves: «investigación y desarrollo de un sensor» (23.579 €): puede ser un "
            "servicio de I+D excluido (art. 8 LCSP)",
        ),
        "19327564": (
            SP,
            "supera_exclusividad",
            "UV: paquete de revistas de ProQuest (142.637 €) como menor: proveedor "
            "exclusivo, debió tramitarse por negociado",
        ),
        "19624283": (
            SP,
            "supera_exclusividad",
            "UV: paquete de revistas de Elsevier (93.414 €) como menor: proveedor exclusivo",
        ),
        "10294538": (
            SP,
            "supera",
            "Escola d'estiu 2022 de la Mancomunidad del Barrio del Cristo: 146.000 € como "
            "contrato menor",
        ),
    },
    "fraccionamiento_vinculadas": {
        "placsp:11976444": (
            SP,
            "grupo_obras_umbral",
            "Departamento de Salud de Alcoy: megafonía (39.850 €) y contra incendios "
            "(31.455 €) el mismo día a dos empresas con administrador común",
        ),
        "placsp:21082746": (
            LE,
            "objetos_distintos",
            "Albocàsser: fotovoltaica (39.900 €) y una actuación de 2.460 €; sin cargos de "
            "control compartidos",
        ),
        "placsp:6400601": (
            SP,
            "grupo_obras_umbral",
            "Departamento de Salud de Alcoy: obras de 25.917–39.971 € repartidas entre tres"
            " constructoras con administradores comunes (117.259 €)",
        ),
        "placsp:9307748": (
            SP,
            "grupo_obras_umbral",
            "Departamento de Salud de Alcoy: seis obras, tres de 39.443–39.940 €, entre las"
            " tres constructoras vinculadas (154.100 €)",
        ),
        "regcon:2021-28367": (
            AD,
            "duplicado_fuentes",
            "Es la misma obra que la alerta de PLACSP 9307748 (39.892 €), con otra fecha "
            "(17-9 frente a 14-10-2021): V1 no la reconoce porque exige la misma fecha",
        ),
        "placsp:18131053": (
            SP,
            "mismo_proyecto",
            "IVC: la vigilancia del Espai Turia repartida el mismo día entre dos empresas "
            "del mismo grupo (2024 y 2025)",
        ),
        "placsp:11677278": (
            LE,
            "medios_distintos",
            "Consell Valencià de Cultura: esquelas en cabeceras distintas del grupo Prensa Ibérica",
        ),
        "regcon:2021-6171": (
            SP,
            "compra_recurrente",
            "Departamento de Salud: material sanitario a dos distribuidoras con los mismos "
            "administradores (91.523 €, sobre 50.000 € de la DA 54.ª)",
        ),
        "regcon:2022-17454": (
            SP,
            "compra_recurrente",
            "Departamento de Salud: material sanitario a Sumedex y Bioclar (53.655 €)",
        ),
        "regcon:2022-22090": (
            SP,
            "compra_recurrente",
            "Departamento de Salud: material sanitario a Medilevel y Midox (75.158 €)",
        ),
        "regcon:2022-30949": (
            SP,
            "compra_recurrente",
            "Departamento de Salud: material sanitario a Sumedex y Bioclar (58.770 €)",
        ),
        "regcon:2022-8144": (
            SP,
            "compra_recurrente",
            "Departamento de Salud: material sanitario a Medilevel y Midox (51.275 €)",
        ),
        "placsp:17685762": (
            SP,
            "compra_recurrente",
            "IVIA: reactivos a Gallini y Sumilab, con administradores comunes (50.882 €)",
        ),
        "regcon:2024-14082": (
            SP,
            "grupo_obras_umbral",
            "Departamento de Salud de Alcoy: obras de hasta 39.482 € entre las "
            "constructoras vinculadas (119.116 €)",
        ),
        "placsp:11914238": (
            SP,
            "mismo_proyecto",
            "Presidencia de la Generalitat: dos vídeos casi iguales a Prime TV Valenciana "
            "(13.500 €) y Prime TV Alicantina (11.900 €) en tres semanas",
        ),
        "placsp:3098140": (
            IN,
            "objetos_distintos",
            "La Fe: videobroncoscopio (14.931 €) y motor quirúrgico (10.124 €) el mismo día"
            " a dos distribuidoras vinculadas: objetos distintos, pero uno al 99,5 % del "
            "umbral",
        ),
        "placsp:9324481": (
            SP,
            "grupo_obras_umbral",
            "Departamento de Salud de Alcoy: mostrador (7.315 €) junto a obras de 39.443 y "
            "39.892 € de las constructoras vinculadas",
        ),
        "placsp:17333134": (
            SP,
            "recurrente_mismo_tipo",
            "APV: material eléctrico a Cronus y Sindel, con administrador común (24.084 €) "
            "(señal débil)",
        ),
        "placsp:7168865": (
            SP,
            "recurrente_mismo_tipo",
            "APV: material eléctrico a Cronus y Sindel (19.629 €), uno de 14.175 € (señal débil)",
        ),
        "placsp:18408937": (
            LE,
            "objetos_distintos",
            "Agencia Tributaria: obras distintas en edificios distintos",
        ),
        "placsp:7169092": (
            SP,
            "recurrente_mismo_tipo",
            "APV: material eléctrico a Cronus (14.175 €) y Sindel en tres semanas (señal débil)",
        ),
        "placsp:14354765": (
            LE,
            "medios_distintos",
            "Peñíscola: publicidad en cabeceras distintas de Prensa Ibérica, Mediterráneo y"
            " Prime TV",
        ),
        "placsp:14452489": (
            LE,
            "medios_distintos",
            "Peñíscola: publicidad en cabeceras distintas (plan de medios)",
        ),
        "placsp:11752463": (
            LE,
            "medios_distintos",
            "Peñíscola: publicidad en cabeceras distintas (plan de medios)",
        ),
        "placsp:11052310": (
            SP,
            "recurrente_mismo_tipo",
            "Mancomunidad del Barrio del Cristo: material eléctrico a Sindel y Cronus "
            "(15.115 €) (señal débil)",
        ),
        "placsp:13521113": (
            LE,
            "objetos_distintos",
            "Manises: escenarios y sillas a una empresa y una orquesta a otra",
        ),
        "placsp:16590628": (
            LE,
            "objetos_distintos",
            "Visitelche: alquiler de equipos y compra de un proyector láser a empresas distintas",
        ),
        "placsp:19167230": (
            LE,
            "medios_distintos",
            "Mislata: difusión en Prime TV y en Levante-EMV, sin cargos de control compartidos",
        ),
        "placsp:7124327": (
            SP,
            "serie_al_umbral",
            "Neteja, Manteniment i Servicis: alquiler de vehículos de 13.096–14.400 € a "
            "Wasterent y a una empresa vinculada (56.275 €)",
        ),
        "placsp:8319146": (
            SP,
            "mismo_proyecto",
            "Sant Vicent del Raspeig: dos obras de protección contra incendios (18.000 y "
            "24.874 €) a empresas vinculadas en dos meses",
        ),
    },
}


# =============================================================================
# Precisión antes de la depuración (revisiones originales)
# =============================================================================
# (proporción de señal plausible, IC inferior, IC superior, nota). None si no hay medida
# comparable. Los subindicadores nuevos heredan, cuando existe, la proporción de su patrón
# dentro de la muestra original.
PRECISION_ANTES: dict[str, tuple[float | None, float | None, float | None, str]] = {
    "oferta_unica": (0.80, 0.64, 0.90, "revision_procedimientos: 26.180 alertas"),
    "oferta_unica_sda": (1.00, 0.57, 1.00, "5 de 5 SDA de la muestra de oferta única"),
    "negociado_sin_publicidad": (0.06, 0.02, 0.19, "11.453; residuo previsto 33 % (15–58)"),
    "emergencia": (0.20, 0.10, 0.36, "4.117; residuo previsto 27 % (11–52)"),
    "emergencia_impropia": (0.86, 0.49, 0.97, "6 de 7 marcados por el patrón"),
    "emergencia_dana_tardia": (1.00, 0.21, 1.00, "1 de 1 (entre los 8 mayores)"),
    "plazo_corto": (0.47, 0.32, 0.63, "2.904 con el día de falta incluido (26 % sin él)"),
    "plazo_corto_un_dia": (None, None, None, "subconjunto nuevo: el 21 % del total original"),
    "menor_cerca_umbral": (0.65, 0.48, 0.79, "23.724"),
    "menor_supera_umbral": (0.36, 0.22, 0.53, "1.898; previsto 90 % tras S1–S6"),
    "menor_igual_umbral": (1.00, 0.57, 1.00, "señal mínima: 5 de 5 en la muestra de supera"),
    "fraccionamiento": (0.32, 0.19, 0.48, "85.657; previsto 51 % tras F1–F6"),
    "fraccionamiento_concentrado": (None, None, None, "previsto 55 % tras F7"),
    "fraccionamiento_vinculadas": (0.40, 0.25, 0.57, "909; previsto 50 % tras V1–V3"),
    "modificacion_excesiva": (0.06, 0.02, 0.18, "814"),
    "prorroga_excesiva": (None, None, None, "indicador nuevo"),
    "empresa_reciente": (0.13, 0.06, 0.28, "3.985"),
    "empresa_reciente_sin_concurrencia": (None, None, None, "subconjunto nuevo (E5+E6)"),
    "oferta_sin_baja": (0.05, 0.02, 0.18, "5.370"),
    "oferta_sin_baja_ofertas_encima": (None, None, None, "subconjunto nuevo (29 en el censo)"),
    "oferta_sin_baja_unica_admitida": (1.00, 0.34, 1.00, "2 de 2 en la muestra original"),
    "adjudicacion_sobre_presupuesto": (0.028, 0.008, 0.091, "814; 16 candidatos de 44"),
}

# Asociación con las incidencias de la Sindicatura del mismo tipo, a nivel de contrato
# (docs/analisis/validacion_sindicatura.md, analysis/validacion_contratos.py): p < 0,05.
SINDICATURA = {
    "menor_cerca_umbral": "fraccionamiento: OR 6,8 (p = 0,002)",
    "fraccionamiento": "fraccionamiento: OR 3,7 (p = 0,03)",
    "emergencia": "emergencia injustificada: OR 21 (p = 0,002)",
    "plazo_corto": "plazos: OR 7,7 (p = 0,002)",
    "plazo_corto_un_dia": "cualquier incidencia: 7 de 7 (p = 0,045)",
    "oferta_unica": "cualquier incidencia: OR 2,7 (p = 0,004)",
}
BONO_SINDICATURA = 0.10
P_CERO, P_UNO = 0.10, 0.90  # precisión que da peso 0 y peso 1


# =============================================================================
# Clasificación, precisión y pesos
# =============================================================================
def clasificar(
    muestras: dict[str, pd.DataFrame], con: duckdb.DuckDBPyConnection | None = None
) -> pd.DataFrame:
    """Clase de cada caso (``REVISION``) y los demás indicadores de su contrato (``en``)."""
    en: dict[str, list[str]] = {}
    if con is not None:
        ids = sorted({x for m in muestras.values() for x in m["id"]})
        con.register("_ids", pd.DataFrame({"id": ids}))
        for i, ind in con.execute(
            "SELECT contrato_id, indicador FROM alertas_contratos JOIN _ids ON id = contrato_id"
        ).fetchall():
            en.setdefault(i, []).append(ind)
        con.unregister("_ids")
    filas = []
    for ind, m in muestras.items():
        et = REVISION[ind]
        for _, a in m.iterrows():
            clase, sub, nota = et.get(a["clave"]) or et["*"]
            filas.append(
                {
                    "indicador": ind,
                    "clave": a["clave"],
                    "id": a["id"],
                    "link": a.get("link"),
                    "estrato": a["estrato"],
                    "peso": a["peso"],
                    "ambito": a.get("ambito"),
                    "periodo": "estudio" if a["fecha_ref"] >= CORTE else "linea_base",
                    "fecha_ref": a["fecha_ref"].date() if pd.notna(a["fecha_ref"]) else None,
                    "organo_nombre": a.get("organo_nombre"),
                    "objeto": str(a.get("objeto") or "")[:200],
                    "tipo_contrato": a.get("tipo_contrato"),
                    "procedimiento": a.get("procedimiento"),
                    "importe": a["importe_ref"],
                    "valor": a.get("valor"),
                    "umbral": a.get("umbral"),
                    "clase": clase,
                    "subcausa": sub,
                    "nota": nota,
                    "por_defecto": a["clave"] not in et,
                    "en": sorted(en.get(a["id"], [])),
                }
            )
    return pd.DataFrame(filas)


def wilson(p: float, n: float, z: float = 1.96) -> tuple[float, float]:
    return RS.wilson(p, n, z)


# Gravedad de las señales que la revisión original calificó de débiles o mínimas: cuentan
# como esa fracción de señal al calcular el peso (no la precisión comparable).
GRAVEDAD = {
    "recurrente_mismo_tipo": 0.5,  # revision_menores: necesidad recurrente, «señal débil»
    "falta_un_dia": 0.5,  # revision_ejecucion: «incumplimiento, pero de poca gravedad»
    "oferta_unica_sda": 0.5,  # revision_procedimientos: «pesan menos» que en abierto
    "supera_exclusividad": 0.5,  # menor sobre el umbral a un proveedor exclusivo
    "igual_umbral": 0.1,  # revision_menores: «infracción formal de 0 €»
}


def precision(g: pd.DataFrame) -> dict[str, Any]:
    """Proporción ponderada de señal plausible (sobre todos los casos y sobre los
    determinados), con IC de Wilson sobre el n efectivo de Kish; ``p_grave`` cuenta las
    señales débiles por su gravedad."""
    if g.empty:
        return {"n": 0, "n_ef": 0.0, "p": float("nan"), "p_grave": float("nan")}
    w = g["peso"].to_numpy(float)
    s = (g["clase"] == "señal_plausible").to_numpy()
    det = (g["clase"] != "indeterminado").to_numpy()
    grav = np.where(s, g["subcausa"].map(GRAVEDAD).fillna(1.0).to_numpy(float), 0.0)
    n_ef = w.sum() ** 2 / (w**2).sum()
    p = float(w[s].sum() / w.sum())
    lo, hi = wilson(p, n_ef)
    out = {"n": len(g), "n_ef": n_ef, "p": p, "lo": lo, "hi": hi}
    for c in CLASES:
        out[c] = float(w[(g["clase"] == c).to_numpy()].sum() / w.sum())
    out["p_det"] = float(w[s].sum() / w[det].sum()) if det.any() else float("nan")
    out["p_grave"] = float((w * grav).sum() / w.sum())
    return out


def _logit(p: float) -> float:
    return math.log(p / (1 - p))


def peso_de(p: float, n_ef: float) -> float:
    """Peso en [0, 1] proporcional al log-odds de la precisión (encogida hacia 0,5 con medio
    caso de cada clase, como el estimador de Jeffreys): 0 con una precisión del 10 %, 0,5 con
    el 50 % y 1 con el 90 %. Redondeado a 0,05."""
    k = p * n_ef
    ps = (k + 0.5) / (n_ef + 1)
    x = (_logit(ps) - _logit(P_CERO)) / (_logit(P_UNO) - _logit(P_CERO))
    return round(min(1.0, max(0.0, x)) * 20) / 20


def tabla_precision(clas: pd.DataFrame, pesos_actuales: dict[str, float]) -> pd.DataFrame:
    """Precisión por indicador, comparada con la original, y peso propuesto.

    Peso: ``peso_de`` sobre la precisión ponderada por gravedad, más ``BONO_SINDICATURA`` si
    el indicador coincide con las incidencias de su tipo de la Sindicatura. Las alertas de un
    subindicador suman su peso al del padre en ``riesgo_contratos``: el padre recibe el peso de
    sus alertas que **no** están en ningún subindicador (``p_resto``) y el subindicador, la
    diferencia hasta el peso de su propia precisión."""
    filas = []
    for ind in INDICADORES:
        g = clas[clas["indicador"] == ind]
        r = precision(g)
        hijos = [h for h, p in PADRE.items() if p == ind]
        resto = g[~g["en"].map(lambda x, h=hijos: bool(set(x) & set(h)))] if hijos else g
        rr = precision(resto)
        antes = PRECISION_ANTES[ind]
        filas.append(
            {
                "indicador": ind,
                **r,
                "p_resto": rr["p_grave"],
                "n_ef_resto": rr["n_ef"],
                "p_antes": antes[0],
                "lo_antes": antes[1],
                "hi_antes": antes[2],
                "nota_antes": antes[3],
                "peso_actual": pesos_actuales.get(ind),
            }
        )
    t = pd.DataFrame(filas).set_index("indicador")
    bono = {i: BONO_SINDICATURA * (i in SINDICATURA) for i in t.index}
    total = {i: min(1.0, peso_de(t.at[i, "p_grave"], t.at[i, "n_ef"]) + bono[i]) for i in t.index}
    base = {
        i: min(1.0, peso_de(t.at[i, "p_resto"], t.at[i, "n_ef_resto"]) + bono[i]) for i in t.index
    }
    t["peso_total"] = pd.Series(total)
    t["peso_propuesto"] = [
        round(max(0.0, total[i] - base[PADRE[i]]), 2) if PADRE.get(i) else base[i] for i in t.index
    ]
    t["sindicatura"] = [SINDICATURA.get(i, "") for i in t.index]
    return t


def pesos_actuales(con: duckdb.DuckDBPyConnection) -> dict[str, float]:
    return dict(con.execute("SELECT indicador, peso FROM indicadores_def").fetchall())


# =============================================================================
# Reglas adicionales propuestas: alertas actuales que descartarían
# =============================================================================
_RE_ARTISTICO_EXTRA = r"(?i)servicios? art[ií]stic|servei art[ií]stic|servicis art[ií]stic"
_RE_PRORROGA = r"(?i)pr[oòó]rrog"
_RE_OTRA_DANA = r"(?i)dana adam|dana (?:de|del) (?:septiembre|marzo|abril|mayo) de 202[5-9]"
_RE_VIAJES = r"(?i)billete|alojamiento|allotjament|hotel|bitllet|desplazamiento|viaje"
_RE_AL_ALZA_RESTAURACION = r"(?i)\bbar\b|cafeter|restauraci[oó]n|quiosc|kiosco|chiringuito"
# Umbrales armonizados mínimos de 2018 a 2026 (servicios y suministros de la Administración
# General del Estado; obras): por debajo, ningún contrato es armonizado.
SARA_MIN_SERV, SARA_MIN_OBRAS = 139_000, 5_350_000

REGLAS_PROPUESTAS: list[tuple[str, str, str, str]] = [
    (
        "NSP9_importe_de_menor",
        "negociado_sin_publicidad",
        "Importe por debajo del umbral del contrato menor: podía adjudicarse directamente",
        "importe_ref < CASE WHEN tipo_contrato = 'Obras' THEN 40000 ELSE 15000 END",
    ),
    (
        "NSP10_artistico_y_emergencia",
        "negociado_sin_publicidad",
        "CPV 92310 o «servicios artísticos»; o «emergencia» en el motivo con tramitación urgente",
        f"""cpv_principal LIKE '92310%' OR regexp_matches(coalesce(objeto, ''),
            {R.sql(_RE_ARTISTICO_EXTRA)}) OR (regexp_matches(coalesce(motivo_resultado, ''),
            '(?i)emergen') AND coalesce(tramitacion_code, '') <> '3')""",
    ),
    (
        "NSP8b_prorroga_en_motivo",
        "negociado_sin_publicidad",
        "«Prórroga» en el objeto o en el motivo (hoy solo matiz y solo en el objeto)",
        f"""regexp_matches(coalesce(objeto, '') || ' ' || coalesce(motivo_resultado, ''),
            {R.sql(_RE_PRORROGA)})""",
    ),
    (
        "EM5_dana_estatal",
        "emergencia",
        "Órgano estatal, objeto de daños o reconstrucción, en los 180 días tras la DANA",
        """ambito = 'estatal_en_cv' AND fecha_ref BETWEEN DATE '2024-10-29'
            AND DATE '2024-10-29' + 180 AND regexp_matches(coalesce(objeto, ''),
            '(?i)da[ñn]os|reconstrucci|reparaci|reposici')""",
    ),
    (
        "EM6_dana_tardia_sin_texto",
        "emergencia_dana_tardia",
        "La marca DANA viene solo del municipio (ni objeto ni motivo ni REGCON la nombran)",
        f"""NOT regexp_matches(coalesce(objeto, '') || ' ' || coalesce(motivo_resultado, ''),
            {R.sql(R.RE_DANA)}) AND NOT coalesce(regcon_dana, FALSE)""",
    ),
    (
        "EM7_otra_dana",
        "emergencia_dana_tardia",
        "El texto nombra otra DANA posterior (p. ej. «DANA Adam»)",
        f"""regexp_matches(coalesce(objeto, '') || ' ' || coalesce(motivo_resultado, ''),
            {R.sql(_RE_OTRA_DANA)})""",
    ),
    (
        "EM4_con_competencia",
        "emergencia_dana_tardia",
        "Abierto o restringido con 3 o más ofertas (hoy solo matiz)",
        """procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
            AND coalesce(n_ofertas_max, 0) >= 3""",
    ),
    (
        "P7_sara_bajo_umbral",
        "plazo_corto",
        "Marcado armonizado con valor estimado bajo cualquier umbral armonizado",
        f"""procedimiento = 'Abierto' AND (coalesce(sujeto_regulacion_armonizada, '') = 'true'
            OR coalesce(publicado_doue, FALSE)) AND coalesce(nullif(valor_estimado, 0),
            presupuesto_sin_iva, 0) < CASE WHEN tipo_contrato = 'Obras'
            THEN {SARA_MIN_OBRAS} ELSE {SARA_MIN_SERV} END""",
    ),
    (
        "P9_importe_de_menor",
        "plazo_corto",
        "Valor estimado por debajo del umbral del contrato menor",
        """coalesce(nullif(valor_estimado, 0), presupuesto_sin_iva, 0)
            < CASE WHEN tipo_contrato = 'Obras' THEN 40000 ELSE 15000 END""",
    ),
    (
        "P10_correos_aena",
        "plazo_corto",
        "Correos, Aena y autoridades portuarias bajo el umbral armonizado (art. 318 y "
        "sectores especiales)",
        f"""regexp_matches(coalesce(organo_nombre, ''), {R.sql("(?i)" + RE_CORREOS.pattern)})
            AND coalesce(nullif(valor_estimado, 0), presupuesto_sin_iva, 0) < 431000""",
    ),
    (
        "S8_magnitud_presupuesto",
        "menor_supera_umbral",
        "Adjudicado ≈ 10 o 100 veces el presupuesto (decimales o un cero de más)",
        """presupuesto_sin_iva > 0 AND (importe_ref / presupuesto_sin_iva BETWEEN 9.5 AND 10.5
            OR importe_ref / presupuesto_sin_iva BETWEEN 95 AND 105)""",
    ),
    (
        "S9_varios_resultados",
        "menor_supera_umbral",
        "Menor con varios resultados a empresas distintas que el almacén suma (ofertas o "
        "contratos agrupados)",
        """coalesce(n_resultados, 0) > 1 AND presupuesto_sin_iva > 0
            AND importe_ref > 1.5 * presupuesto_sin_iva""",
    ),
    (
        "S10_prorroga",
        "menor_supera_umbral",
        "«Prórroga» en el objeto del menor",
        f"regexp_matches(coalesce(objeto, ''), {R.sql(_RE_PRORROGA)})",
    ),
    (
        "F8_viajes",
        "fraccionamiento",
        "Billetes, alojamientos y desplazamientos (objetos distintos por naturaleza)",
        f"regexp_matches(coalesce(objeto, ''), {R.sql(_RE_VIAJES)})",
    ),
    (
        "M6_redondeo_limite",
        "modificacion_excesiva",
        "Modificación del 50 % exacto (el límite legal se cumple): exigir más del 50,01 %",
        "valor <= 50.01",
    ),
    (
        "M7_importe_final_incoherente",
        "modificacion_excesiva",
        "Algún registro con importe final menor que la modificación (reducción o registro erróneo)",
        """EXISTS (SELECT 1 FROM modificaciones m WHERE m.contrato_id = _alx.id
            AND m.importe_final_sin_iva < m.importe_modificacion_sin_iva)""",
    ),
    (
        "O8_unica_precios_unitarios",
        "oferta_sin_baja_unica_admitida",
        "Precios unitarios o consumo en el objeto (O5, hoy solo matiz)",
        f"regexp_matches(coalesce(objeto, ''), {R.sql(R.RE_PRECIOS_UNITARIOS)})",
    ),
    (
        "O9_encima_emergencia",
        "oferta_sin_baja_ofertas_encima",
        "Tramitación de emergencia: el presupuesto se fija con la oferta elegida",
        "tramitacion_code = '3'",
    ),
    (
        "O10_ofertas_otras_unidades",
        "oferta_sin_baja",
        "Oferta máxima de más de 3 veces el presupuesto o menor del 1 %: no son importes",
        """presupuesto_sin_iva > 0 AND (oferta_maxima > 3 * presupuesto_sin_iva
            OR oferta_maxima < 0.01 * presupuesto_sin_iva)""",
    ),
    (
        "R10_basado_am_sda",
        "adjudicacion_sobre_presupuesto",
        "Contrato basado en un acuerdo marco o en un SDA (sistema 3 o 4)",
        "coalesce(sistema_contratacion_code, '') IN ('3', '4')",
    ),
    (
        "R11_prorroga_al_alza",
        "adjudicacion_sobre_presupuesto",
        "«Prórroga» en el objeto, o bar, cafetería o restauración (canon)",
        f"""regexp_matches(coalesce(objeto, ''), {R.sql(_RE_PRORROGA)})
            OR regexp_matches(coalesce(objeto, ''), {R.sql(_RE_AL_ALZA_RESTAURACION)})""",
    ),
]


def efecto_reglas(con: duckdb.DuckDBPyConnection, clas: pd.DataFrame | None = None) -> pd.DataFrame:
    """Alertas actuales que descartaría cada regla propuesta (sin aplicarla) y, si se da la
    clasificación de la muestra, cuántos casos de cada clase quitaría en ella."""
    if clas is not None:
        con.register("_clas", clas[["indicador", "id", "clase"]])
    con.execute(
        """CREATE OR REPLACE TEMP VIEW _alx AS
           SELECT a.indicador, a.valor, c.*,
                  coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva, 0)
                    AS importe_ref,
                  coalesce(r.regcon_dana, FALSE) AS regcon_dana
           FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
           LEFT JOIN (SELECT r.url_placsp, bool_or(coalesce(r.dana, FALSE)) AS regcon_dana
                      FROM regcon r GROUP BY 1) r ON r.url_placsp = c.link"""
    )
    filas = []
    for nombre, ind, desc, cond in REGLAS_PROPUESTAS:
        n, imp = con.execute(
            f"""SELECT count(*), sum(importe_ref) FROM _alx
                WHERE indicador = '{ind}' AND ({cond})"""
        ).fetchall()[0]
        total = con.execute(
            f"SELECT count(*) FROM alertas_contratos WHERE indicador = '{ind}'"
        ).fetchall()[0][0]
        muestra_quita = ""
        if clas is not None:
            q = con.execute(
                f"""SELECT k.clase, count(*) FROM _alx JOIN _clas k
                      ON k.id = _alx.id AND k.indicador = _alx.indicador
                    WHERE _alx.indicador = '{ind}' AND ({cond}) GROUP BY 1"""
            ).fetchall()
            muestra_quita = ", ".join(f"{c.split('_')[0]} {k}" for c, k in sorted(q))
        filas.append(
            {
                "regla": nombre,
                "indicador": ind,
                "descripcion": desc,
                "alertas": n,
                "de": total,
                "importe": imp or 0.0,
                "muestra": muestra_quita,
            }
        )
    filas.append(efecto_fin_ofertas(con))
    filas.append(efecto_v1_fechas(con))
    return pd.DataFrame(filas)


def efecto_fin_ofertas(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """P8: el fin de ofertas de alguna versión anterior es posterior al de la última y, con
    él, el plazo cumple el mínimo."""
    al = con.sql(
        """SELECT a.contrato_id AS id, a.valor, a.umbral, c.fecha_anuncio_licitacion AS pub,
                  c.fecha_fin_ofertas AS fin, c.procedimiento,
                  coalesce(nullif(c.valor_estimado, 0), c.presupuesto_sin_iva, 0) AS ve,
                  c.tipo_contrato
           FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
           WHERE a.indicador IN ('plazo_corto', 'plazo_corto_un_dia')"""
    ).df()
    vers = RE_.cargar_entradas(set(al["id"]))
    n = 0
    for _, a in al.iterrows():
        fins = [_d(v.get("fecha_fin_ofertas")) for v in vers.get(a["id"], [])]
        fins = [f for f in fins if f]
        if not fins or a["fin"] is None or pd.isna(a["fin"]):
            continue
        fmax, fin = max(fins), _d(a["fin"])
        if fmax <= fin:
            continue
        extra = (fmax - fin).days
        if a["valor"] + extra >= a["umbral"]:  # cota: días naturales (en hábiles, menos)
            n += 1
    return {
        "regla": "P8_fin_ofertas_original",
        "indicador": "plazo_corto + un_dia",
        "descripcion": "Fin de ofertas de la última versión anterior al publicado en versiones "
        "previas: con el plazo original, cumple",
        "alertas": n,
        "de": len(al),
        "importe": float("nan"),
        "muestra": "",
    }


def efecto_v1_fechas(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """V1 sin exigir la misma fecha: alerta de REGCON con una de PLACSP del mismo grupo, tipo e
    importe redondeado a menos de 60 días."""
    n, total = con.execute(
        """SELECT count(DISTINCT r.contrato_id) FILTER (WHERE p.contrato_id IS NOT NULL),
                  count(DISTINCT r.contrato_id)
           FROM fraccionamiento_vinculadas r
           LEFT JOIN fraccionamiento_vinculadas p
             ON p.fuente = 'placsp' AND p.grupo_id = r.grupo_id
            AND p.tipo_contrato = r.tipo_contrato AND round(p.importe) = round(r.importe)
            AND abs(date_diff('day', p.fecha, r.fecha)) <= 60
           WHERE r.fuente = 'regcon'"""
    ).fetchall()[0]
    return {
        "regla": "V1b_duplicado_fuentes_fecha",
        "indicador": "fraccionamiento_vinculadas",
        "descripcion": "Alerta de REGCON con gemela de PLACSP (grupo, tipo e importe) a ±60 días",
        "alertas": n,
        "de": total,
        "importe": float("nan"),
        "muestra": "",
    }


def precision_tras_reglas(con: duckdb.DuckDBPyConnection, clas: pd.DataFrame) -> pd.DataFrame:
    """Precisión de la muestra sin los casos que quitarían las reglas propuestas (con los
    mismos pesos: aproxima la composición de lo que quedaría)."""
    efecto_reglas(con, None)  # crea la vista _alx
    con.register("_clas", clas[["indicador", "id", "clase"]])
    quitar: set[tuple[str, str]] = set()
    for _, ind, _, cond in REGLAS_PROPUESTAS:
        quitar |= set(
            con.execute(
                f"""SELECT _alx.indicador, _alx.id FROM _alx JOIN _clas k
                      ON k.id = _alx.id AND k.indicador = _alx.indicador
                    WHERE _alx.indicador = '{ind}' AND ({cond})"""
            ).fetchall()
        )
    filas = []
    for ind in sorted({i for i, _ in quitar}):
        g = clas[clas["indicador"] == ind]
        resto = g[[(ind, x) not in quitar for x in g["id"]]]
        r = precision(resto)
        filas.append({"indicador": ind, "quitados": len(g) - len(resto), **r})
    return pd.DataFrame(filas).set_index("indicador")


# =============================================================================
# Salida
# =============================================================================
COLUMNAS_CSV = (
    "indicador", "clave", "id", "link", "estrato", "peso", "ambito", "periodo", "fecha_ref",
    "organo_nombre", "objeto", "tipo_contrato", "procedimiento", "importe", "valor", "umbral",
    "clase", "subcausa", "nota", "por_defecto",
)  # fmt: skip


def ficha(a: pd.Series) -> str:
    r = a["r"] or {}
    lineas = [
        f"--- {a['clave']} [{a['estrato']} p={a['peso']:.0f}] {str(a['fecha_ref'])[:10]} "
        f"{a.get('ambito')} | {str(a['organo_nombre'])[:70]}",
        f"    {a.get('tipo_contrato')} | {a.get('procedimiento')} | "
        f"tram {a.get('tramitacion_code')} | importe {a['importe_ref'] or 0:,.0f} | "
        f"valor {a.get('valor')} umbral {a.get('umbral')}",
        f"    {str(a['objeto'])[:200]}",
    ]
    for k, v in r.items():
        if k.startswith("lista") and isinstance(v, list):
            lineas += [f"      {x}" for x in v]
    return "\n".join(lineas)


def _miles(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def _pct(x: float | None) -> str:
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.0f} %"


def main() -> None:
    con = conectar()
    muestras = preparar(con)
    if "--revisar" in sys.argv:
        for ind, m in muestras.items():
            print(f"\n===== {ind}")
            for _, a in m.iterrows():
                print(ficha(a))
        return
    clas = clasificar(muestras, con)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    clas[list(COLUMNAS_CSV)].to_csv(SALIDA, index=False)
    t = tabla_precision(clas, pesos_actuales(con))
    pd.set_option("display.width", 200)
    print("\n## Precisión por indicador\n")
    for i, r in t.iterrows():
        antes = (
            "—"
            if r["p_antes"] is None or pd.isna(r["p_antes"])
            else f"{_pct(r['p_antes'])} ({_pct(r['lo_antes'])}–{_pct(r['hi_antes'])})"
        )
        print(
            f"| `{i}` | {r['n']} ({r['n_ef']:.0f}) | {antes} | **{_pct(r['p'])}** "
            f"({_pct(r['lo'])}–{_pct(r['hi'])}) | {_pct(r['legitimo_explicable'])} | "
            f"{_pct(r['artefacto_datos'])} | {_pct(r['indeterminado'])} | "
            f"{r['p_grave']:.2f} | {r['peso_actual'] if pd.notna(r['peso_actual']) else '—'} "
            f"→ **{r['peso_propuesto']:.2f}** |"
        )
    print("\n## Subcausas\n")
    sub = (
        clas.groupby(["indicador", "clase", "subcausa"])
        .agg(n=("clave", "size"), peso=("peso", "sum"))
        .reset_index()
    )
    tot = clas.groupby("indicador")["peso"].sum()
    sub["pct"] = sub.apply(lambda x: x["peso"] / tot[x["indicador"]], axis=1)
    for _, x in sub.iterrows():
        print(f"{x['indicador']:36} {x['clase']:20} {x['subcausa']:32} {x['n']:3} {_pct(x['pct'])}")
    print("\n## Reglas propuestas\n")
    for _, x in efecto_reglas(con, clas).iterrows():
        print(
            f"| {x['regla']} | `{x['indicador']}` | {x['descripcion']} | "
            f"{_miles(x['alertas'])} de {_miles(x['de'])} | {x['muestra']} |"
        )
    print("\n## Precisión de la muestra tras las reglas propuestas\n")
    for i, r in precision_tras_reglas(con, clas).iterrows():
        print(f"| `{i}` | {r['quitados']} | {_pct(r['p'])} ({_pct(r['lo'])}–{_pct(r['hi'])}) |")


if __name__ == "__main__":
    main()
