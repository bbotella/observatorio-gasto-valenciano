"""Revisión manual de las alertas `linea_directa_recurrente` (subvenciones).

El universo es pequeño: en el almacén del 12-12-2026 hay 727 alertas en 4 convocatorias, todas
de la misma línea (LABORA, centros especiales de empleo, Decretos 227/2022 y 54/2024). No hay
30 convocatorias distintas que muestrear, así que:

- ``lineas``: lista las 9 convocatorias que ``lineas_recurrentes`` marca como repetición (con
  y sin alerta) y las líneas que forma, para revisar la agrupación por títulos;
- ``muestra``: 30 alertas con semilla 2026, estratificadas por convocatoria (asignación
  proporcional con restos mayores; el órgano es único);
- ``contexto``: para cada alerta de la muestra, la línea completa (ejercicios previos y
  posteriores, procedimiento, beneficiarios, importes) y el historial del beneficiario en ella;
- ``csv``: escribe la clasificación manual en data/raw/revisiones/revision_linea_recurrente.csv
  y calcula la precisión (simple, ponderada por estrato y por línea), el IC de Wilson, el
  intervalo de Jeffreys y el peso (``peso_de`` de reevaluacion_contratos.py: 10 % → 0,
  90 % → 1), con la cota prudente (peso del límite inferior).

Uso:  uv run python analysis/revision_pesos/13_revision_linea_recurrente.py [lineas|muestra|contexto|csv]
(REV_DB=ruta permite apuntar a una copia del almacén; por defecto, el almacén en solo lectura).
"""
from comun import *  # noqa: F403  (R, con_ro, pd, np, duckdb)
import math
import os
import sys

from scipy.stats import beta

from analysis.indicadores import subvenciones as S

SEED = 2026
N_MUESTRA = 30
IND = "linea_directa_recurrente"
SALIDA = R + "data/raw/revisiones/revision_linea_recurrente.csv"
P_CERO, P_UNO = 0.10, 0.90


def conectar():
    db = os.environ.get("REV_DB")
    return duckdb.connect(db, read_only=True) if db else con_ro()


def candidatas(con) -> pd.DataFrame:
    """Las mismas convocatorias que ``build_linea_recurrente`` pasa a ``lineas_recurrentes``."""
    return con.execute(
        f"""SELECT num_convocatoria, coalesce(nivel3, nivel2) AS organo,
                   min(year(fecha_concesion)) AS anio, any_value(convocatoria) AS titulo,
                   count(*) AS n, sum(persona_fisica::INT) AS n_pf, sum(importe) AS importe
            FROM subvenciones
            WHERE concesion_directa AND ambito = 'autonomica' AND num_convocatoria IS NOT NULL
              AND regexp_matches(lower(strip_accents(coalesce(convocatoria, ''))), '{S._RE_DECRETO}')
              AND regexp_matches(lower(strip_accents(convocatoria)), '{S._RE_CONCESION}')
              AND NOT regexp_matches(lower(strip_accents(convocatoria)), '{S._RE_NO_LINEA}')
            GROUP BY ALL"""
    ).df()


def lineas(con) -> None:
    pd.set_option("display.width", 250, "display.max_colwidth", 140, "display.max_rows", 80)
    conv = candidatas(con)
    rec = S.lineas_recurrentes(conv[["num_convocatoria", "organo", "anio", "titulo"]])
    al = con.execute(
        f"""SELECT s.num_convocatoria, count(*) AS alertas FROM alertas_subvenciones a
            JOIN subvenciones s ON s.id = a.subvencion_id WHERE a.indicador = '{IND}'
            GROUP BY 1"""
    ).df()
    print(f"candidatas (decreto de concesión directa autonómico): {len(conv)}; "
          f"repeticiones: {len(rec)}; con alerta: {len(al)} ({al.alertas.sum()} alertas)")
    m = conv.merge(rec, on="num_convocatoria").merge(al, on="num_convocatoria", how="left")
    print(m.sort_values(["organo", "anio"]).drop(columns="organo").to_string(index=False))
    # Las líneas completas (incluido el primer ejercicio, que no alerta) de los órganos con repetición.
    org = set(m.organo)
    print("\nconvocatorias candidatas de esos órganos:")
    print(conv[conv.organo.isin(org)].sort_values(["organo", "anio"]).to_string(index=False))


def universo(con) -> pd.DataFrame:
    return con.execute(
        f"""SELECT s.id, s.num_convocatoria, coalesce(s.nivel3, s.nivel2) AS organo,
                   s.fecha_concesion, s.importe, s.beneficiario_nif, s.persona_fisica,
                   CASE WHEN s.persona_fisica THEN NULL ELSE s.beneficiario_nombre END AS beneficiario,
                   s.nominativa, s.prevista_en_ley, s.beneficiario_publico, s.intermediario,
                   a.valor AS anteriores, s.convocatoria AS titulo
            FROM alertas_subvenciones a JOIN subvenciones s ON s.id = a.subvencion_id
            WHERE a.indicador = '{IND}' ORDER BY s.id"""
    ).df()


def muestra(con) -> pd.DataFrame:
    u = universo(con)
    rng = np.random.default_rng(SEED)
    cuota = u.num_convocatoria.value_counts().sort_index() / len(u) * N_MUESTRA
    n = np.floor(cuota).astype(int)
    for c in (cuota - n).sort_values(ascending=False).index[: N_MUESTRA - n.sum()]:
        n[c] += 1
    partes = []
    for c, k in n.items():
        g = u[u.num_convocatoria == c]
        idx = rng.choice(len(g), size=k, replace=False)
        partes.append(g.iloc[np.sort(idx)].assign(estrato=c, peso_estrato=len(g) / k))
    return pd.concat(partes, ignore_index=True)


def contexto(con, m: pd.DataFrame) -> None:
    pd.set_option("display.width", 250, "display.max_colwidth", 120, "display.max_rows", 80)
    # La línea completa: todas las convocatorias del órgano sobre centros especiales de empleo,
    # sean directas o en concurrencia, para ver de dónde viene y cómo sigue.
    linea = con.execute(
        """SELECT num_convocatoria, min(fecha_concesion) AS desde, max(fecha_concesion) AS hasta,
                  bool_and(concesion_directa) AS directa, bool_or(nominativa) AS nominativa,
                  bool_or(prevista_en_ley) AS ley, count(*) AS n,
                  count(DISTINCT beneficiario_nif) AS benef, sum(persona_fisica::INT) AS pf,
                  sum(beneficiario_publico::INT) AS publico, round(sum(importe)) AS importe,
                  round(median(importe)) AS mediana, left(any_value(convocatoria), 110) AS titulo
           FROM subvenciones
           WHERE ambito = 'autonomica' AND coalesce(nivel3, nivel2) = ANY(?)
             AND regexp_matches(lower(strip_accents(convocatoria)), 'centros? especiales? de emple')
           GROUP BY 1 ORDER BY desde""",
        [sorted(set(m.organo))],
    ).df()
    print("Línea completa (órgano de la muestra, títulos de centros especiales de empleo):")
    print(linea.to_string(index=False))
    nifs = sorted(set(m.beneficiario_nif.dropna()))
    hist = con.execute(
        """SELECT beneficiario_nif, num_convocatoria, year(fecha_concesion) AS anio,
                  concesion_directa AS directa, count(*) AS n, round(sum(importe)) AS importe
           FROM subvenciones WHERE beneficiario_nif = ANY(?) AND ambito = 'autonomica'
             AND regexp_matches(lower(strip_accents(convocatoria)), 'centros? especiales? de emple')
           GROUP BY ALL""",
        [nifs],
    ).df()
    otras = con.execute(
        f"""SELECT s.beneficiario_nif, count(DISTINCT s.id) AS concesiones,
                   count(DISTINCT s.num_convocatoria) AS convocatorias,
                   round(sum(s.importe)) AS importe,
                   string_agg(DISTINCT a.indicador, ',') AS otras_alertas
            FROM subvenciones s LEFT JOIN alertas_subvenciones a
                 ON a.subvencion_id = s.id AND a.indicador <> '{IND}'
            WHERE s.beneficiario_nif = ANY(?) GROUP BY 1""",
        [nifs],
    ).df().set_index("beneficiario_nif")
    for _, c in m.iterrows():
        print("=" * 110)
        quien = "(persona física)" if c.persona_fisica else c.beneficiario
        print(f"{c.estrato} | id {c.id} | {c.fecha_concesion:%Y-%m-%d} | {c.importe:,.2f} € | "
              f"anteriores={c.anteriores:.0f} | nominativa={c.nominativa} ley={c.prevista_en_ley} "
              f"público={c.beneficiario_publico} intermediario={c.intermediario}")
        print(f"  {quien} [{str(c.beneficiario_nif)[:1]}…]")
        h = hist[hist.beneficiario_nif == c.beneficiario_nif].sort_values("anio")
        print("  en la línea: " + "; ".join(
            f"{r.anio} {r.num_convocatoria} {'directa' if r.directa else 'concurrencia'} "
            f"{r.n}× {r.importe:,.0f} €" for r in h.itertuples()))
        if c.beneficiario_nif in otras.index:
            o = otras.loc[c.beneficiario_nif]
            print(f"  total en subvenciones: {o.concesiones} concesiones en {o.convocatorias} "
                  f"convocatorias, {o.importe:,.0f} €; otras alertas: {o.otras_alertas}")


# Clasificación manual (subvencion_id -> clase, subcausa, nota). Sin nombres de personas físicas.
L, Sg = "legitimo_explicable", "señal_plausible"
CLASIF: dict[int, tuple[str, str, str]] = {
    # Las 30 alertas son de la misma línea de LABORA (S0456, CEE): Decreto 44/2022 (2022),
    # Decreto 227/2022 (2023) y Decreto 54/2024 (2024), todos de concesión directa; en 2025 y
    # 2026 la misma línea se convoca en concurrencia (Resolución de 7-5-2025 y de 8-5-2026), con
    # los mismos beneficiarios. La Sindicatura (LABORA 2024) y la IGG la califican de irregular.
    # Ningún beneficiario es persona física, público ni intermediario.
    87614457: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) con concesiones en 2022, 2023 y 2024 por decreto y en 2025-2026 por concurrencia. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    87614470: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.A.) presente en todos los ejercicios 2022-2026 de la línea. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    87614494: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en 2022, 2023, 2024 (directa) y 2025-2026 (concurrencia). Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    88992912: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    88992913: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    88992916: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    89563811: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    97836189: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en 2022-2025. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    97836207: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    97845533: (Sg, "cee_coste_salarial_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): cooperativa de taxi con CEE, en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    88993042: (Sg, "cee_eje_complementario_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    88993331: (Sg, "cee_eje_complementario_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    88993332: (Sg, "cee_eje_complementario_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.A.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    97843010: (Sg, "cee_eje_complementario_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): federación deportiva titular de un CEE, en todos los ejercicios 2022-2026; tiene además otras directas con alerta (directa_no_nominativa, beneficiario_recurrente_directa) por otras líneas. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    97865552: (Sg, "cee_eje_complementario_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026 (segunda concesión del año en el mismo eje). Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    97865573: (Sg, "cee_eje_complementario_anual", "Decreto 227/2022 (ejercicio 2023, 2.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    110106490: (Sg, "cee_eje_complementario_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    110107207: (Sg, "cee_eje_complementario_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE de un grupo grande (S.A.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    110589486: (Sg, "cee_eje_complementario_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): asociación titular de un CEE, en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    116023945: (Sg, "cee_eje_complementario_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    109602338: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026 (solo eje principal). Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    109602405: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026 (solo eje principal). Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    110106399: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    110106425: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    110106518: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    116023908: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): cooperativa titular de un CEE, en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    116279326: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    116970226: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    116970227: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026. Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
    118803650: (Sg, "cee_coste_salarial_anual", "Decreto 54/2024 (ejercicio 2024, 3.º de la línea): CEE (S.L.) en todos los ejercicios 2022-2026 (solo eje principal). Repite por decreto una línea que la Sindicatura pide convocar en concurrencia y que el propio órgano pasa a concurrencia en 2025: irregularidad de procedimiento, sin indicio de selección del beneficiario"),
}


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def jeffreys(k, n, a=0.05):
    lo = 0.0 if k == 0 else beta.ppf(a / 2, k + 0.5, n - k + 0.5)
    hi = 1.0 if k == n else beta.ppf(1 - a / 2, k + 0.5, n - k + 0.5)
    return lo, hi


def _logit(p):
    return math.log(p / (1 - p))


def peso_de(p, n_ef):
    """Igual que ``analysis/reevaluacion_contratos.py::peso_de``."""
    ps = (p * n_ef + 0.5) / (n_ef + 1)
    x = (_logit(ps) - _logit(P_CERO)) / (_logit(P_UNO) - _logit(P_CERO))
    return round(min(1.0, max(0.0, x)) * 20) / 20


def peso_en(p):
    """Peso de una precisión dada sin encoger (para la cota prudente)."""
    p = min(max(p, 1e-6), 1 - 1e-6)
    x = (_logit(p) - _logit(P_CERO)) / (_logit(P_UNO) - _logit(P_CERO))
    return round(min(1.0, max(0.0, x)) * 20) / 20


def resumen(etiqueta, k, n, p=None, n_ef=None):
    p = k / n if p is None else p
    n_ef = n if n_ef is None else n_ef
    _, wl, wh = wilson(p * n_ef, n_ef)
    jl, jh = jeffreys(p * n_ef, n_ef)
    print(f"{etiqueta}: {p:.3f} (n={n}, n_ef={n_ef:.1f}) Wilson [{wl:.3f}, {wh:.3f}] "
          f"Jeffreys [{jl:.3f}, {jh:.3f}] -> peso {peso_de(p, n_ef):.2f}; "
          f"cota prudente (Wilson inf.) {peso_en(wl):.2f}, (Jeffreys inf.) {peso_en(jl):.2f}")


def escribir(con, m: pd.DataFrame) -> None:
    m = m.copy()
    faltan = set(m.id) - set(CLASIF)
    if faltan:
        sys.exit(f"faltan clasificaciones: {sorted(faltan)}")
    m[["clase", "subcausa", "nota"]] = [CLASIF[k] for k in m.id]
    m["beneficiario"] = np.where(m.persona_fisica, "(persona física)", m.beneficiario)
    m["fecha_concesion"] = pd.to_datetime(m.fecha_concesion).dt.date
    cols = ["id", "estrato", "peso_estrato", "num_convocatoria", "organo", "fecha_concesion",
            "anteriores", "beneficiario", "importe", "nominativa", "prevista_en_ley", "titulo",
            "clase", "subcausa", "nota"]
    m[cols].to_csv(SALIDA, index=False)
    print(m.groupby(["clase", "subcausa"]).size().to_string())
    s = (m.clase == Sg).to_numpy()
    w = m.peso_estrato.to_numpy(float)
    resumen("alertas, simple", s.sum(), len(m))
    pw = w[s].sum() / w.sum()
    nef = w.sum() ** 2 / (w**2).sum()
    resumen("alertas, ponderada por estrato", s.sum(), len(m), pw, nef)
    # Las alertas de una convocatoria comparten la decisión (el decreto): la unidad
    # independiente es la convocatoria o la línea.
    por_conv = m.groupby("num_convocatoria").apply(lambda g: (g.clase == Sg).mean() >= 0.5)
    resumen("convocatorias (mayoría)", int(por_conv.sum()), len(por_conv))
    dec = m.assign(dec=m.titulo.str.extract(r"(?i)decreto\s+(\d+/\d+)")[0])
    por_dec = dec.groupby("dec").apply(lambda g: (g.clase == Sg).mean() >= 0.5)
    resumen("decretos (mayoría)", int(por_dec.sum()), len(por_dec))


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "csv"
    con = conectar()
    if modo == "lineas":
        lineas(con)
        sys.exit()
    m = muestra(con)
    if modo == "muestra":
        print(m[["estrato", "id", "fecha_concesion", "beneficiario", "importe", "anteriores"]].to_string())
    elif modo == "contexto":
        contexto(con, m)
    else:
        escribir(con, m)
