"""Revisión manual de las alertas `criterios_subjetivos` (contratos, informativo, peso 0).

El indicador marca las licitaciones en las que los criterios de juicio de valor (tipo SUBJ)
pesan más del 50 % del total en algún lote (art. 146.2 LCSP). Este script:

- ``muestra``: 30 alertas con semilla 2026, estratificadas por ámbito (autonómica, local y
  estatal en la Comunitat) y tipo de contrato (servicios, suministros, obras y otros), con
  asignación proporcional y restos mayores;
- ``contexto``: para cada caso, objeto, órgano, tipo, procedimiento, importes, CPV, criterios
  (lote, tipo, peso y descripción), número de ofertas, adjudicatario (sin nombre si es persona
  física), cuántas veces gana ese adjudicatario en el mismo órgano, otras alertas y enlace;
- ``csv`` (por defecto): escribe la clasificación manual en
  data/raw/revisiones/revision_criterios_subjetivos.csv, calcula la precisión (simple y
  ponderada por estrato), el IC de Wilson, el intervalo de Jeffreys y el peso (``peso_de``:
  10 % → 0, 90 % → 1), con la cota prudente, y cruza la clase con las condiciones candidatas
  a exclusión o subindicador.

Uso:  uv run python analysis/revision_pesos/15_revision_criterios_subjetivos.py [muestra|contexto|csv]
(REV_DB=ruta permite apuntar a una copia del almacén; por defecto, el almacén en solo lectura).
"""
from comun import *  # noqa: F403  (R, con_ro, pd, np, duckdb)
import math
import os
import sys

from scipy.stats import beta, fisher_exact

SEED = 2026
N_MUESTRA = 30
IND = "criterios_subjetivos"
SALIDA = R + "data/raw/revisiones/revision_criterios_subjetivos.csv"
P_CERO, P_UNO = 0.10, 0.90
CORTE_SUBJ = 0.5  # CRITERIOS_SUBJ_MIN de contratos.py
# NIF de persona física: DNI (dígito inicial) o NIE (X, Y, Z) y los K, L, M.
RE_PF = r"^[0-9XYZKLMxyzklm]"
# CPV de servicios intelectuales: arquitectura e ingeniería (71), informática (72), I+D (73),
# servicios empresariales/jurídicos/consultoría (79), educación (80), sanitarios y sociales (85),
# culturales (92).
CPV_INTELECTUAL = ("71", "72", "73", "79", "80", "85", "92")


def conectar():
    db = os.environ.get("REV_DB")
    return duckdb.connect(db, read_only=True) if db else con_ro()


def universo(con) -> pd.DataFrame:
    u = con.execute(
        f"""SELECT c.id, c.link, c.ambito, c.tipo_contrato, c.procedimiento, c.fecha_ref,
                   c.organo_id, c.organo_nombre, c.objeto, c.cpv_principal,
                   c.valor_estimado, c.presupuesto_sin_iva,
                   c.importe_adjudicacion_sin_iva AS importe, c.n_ofertas_min, c.n_ofertas_max,
                   c.n_lotes, a.valor AS cuota_subj
            FROM alertas_contratos a JOIN contratos c ON c.id = a.contrato_id
            WHERE a.indicador = '{IND}' ORDER BY c.id"""
    ).df()
    u["tipo_g"] = np.where(u.tipo_contrato.isin(["Servicios", "Suministros", "Obras"]),
                           u.tipo_contrato, "Otros")
    u["estrato"] = u.ambito + "/" + u.tipo_g
    return u


def muestra(con) -> pd.DataFrame:
    u = universo(con)
    rng = np.random.default_rng(SEED)
    tam = u.estrato.value_counts().sort_index()
    cuota = tam / len(u) * N_MUESTRA
    n = np.floor(cuota).astype(int)
    for e in (cuota - n).sort_values(ascending=False).index[: N_MUESTRA - n.sum()]:
        n[e] += 1
    partes = []
    for e, k in n.items():
        if k == 0:
            continue
        g = u[u.estrato == e]
        idx = rng.choice(len(g), size=k, replace=False)
        partes.append(g.iloc[np.sort(idx)].assign(peso_estrato=len(g) / k))
    return pd.concat(partes, ignore_index=True)


def adjudicatarios(con, ids) -> pd.DataFrame:
    a = con.execute(
        """SELECT contrato_id AS id, adjudicatario_nif AS nif, adjudicatario_nombre AS nombre
           FROM adjudicaciones WHERE contrato_id = ANY(?)""",
        [list(ids)],
    ).df()
    pf = a.nif.fillna("").str.match(RE_PF)
    a["persona_fisica"] = pf
    a["nombre"] = np.where(pf, "(persona física)", a.nombre)
    return a


def repeticion(con, m: pd.DataFrame, adj: pd.DataFrame) -> pd.DataFrame:
    """Contratos (de cualquier tipo, sin contar este) que el mismo NIF gana en el mismo órgano."""
    pares = adj.merge(m[["id", "organo_id"]], on="id").dropna(subset=["nif"])
    if pares.empty:
        return pd.DataFrame(columns=["id", "nif", "gana_organo", "gana_organo_subj", "importe_organo"])
    con.register("_pares", pares[["id", "nif", "organo_id"]])
    r = con.execute(
        f"""SELECT p.id, p.nif, count(DISTINCT c.id) AS gana_organo,
                   count(DISTINCT c.id) FILTER (WHERE al.contrato_id IS NOT NULL) AS gana_organo_subj,
                   round(sum(c.importe_adjudicacion_sin_iva)) AS importe_organo
            FROM _pares p
            JOIN adjudicaciones a ON a.adjudicatario_nif = p.nif AND a.contrato_id <> p.id
            JOIN contratos c ON c.id = a.contrato_id AND c.organo_id = p.organo_id
            LEFT JOIN alertas_contratos al ON al.contrato_id = c.id AND al.indicador = '{IND}'
            GROUP BY ALL"""
    ).df()
    con.unregister("_pares")
    return r


def contexto(con, m: pd.DataFrame) -> None:
    pd.set_option("display.width", 250, "display.max_colwidth", 110, "display.max_rows", 80)
    ids = list(m.id)
    crit = con.execute(
        """SELECT contrato_id AS id, lote, tipo, peso, descripcion FROM criterios_adjudicacion
           WHERE contrato_id = ANY(?) ORDER BY contrato_id, lote, tipo DESC, peso DESC""",
        [ids],
    ).df()
    adj = adjudicatarios(con, ids)
    rep = repeticion(con, m, adj)
    otras = con.execute(
        f"""SELECT contrato_id AS id, string_agg(indicador, ', ' ORDER BY indicador) AS otras
            FROM alertas_contratos WHERE contrato_id = ANY(?) AND indicador <> '{IND}'
            GROUP BY 1""",
        [ids],
    ).df().set_index("id")
    tot_org = dict(con.execute(
        "SELECT organo_id, count(*) FROM contratos WHERE organo_id = ANY(?) GROUP BY 1",
        [sorted(set(m.organo_id.dropna()))],
    ).fetchall())
    for i, c in m.iterrows():
        print("=" * 120)
        print(f"#{i} {c.estrato} | {c.id.rsplit('/', 1)[1]} | {pd.Timestamp(c.fecha_ref):%Y-%m-%d} | "
              f"{c.organo_nombre} ({tot_org.get(c.organo_id, 0)} contratos del órgano)")
        print(f"  {c.tipo_contrato} | {c.procedimiento} | CPV {c.cpv_principal} | lotes {c.n_lotes} | "
              f"VE {c.valor_estimado or 0:,.0f} € | presup. {c.presupuesto_sin_iva or 0:,.0f} € | "
              f"adj. {c.importe or 0:,.0f} € | ofertas {c.n_ofertas_min}-{c.n_ofertas_max} | "
              f"cuota SUBJ {c.cuota_subj:.0%}")
        print(f"  objeto: {str(c.objeto).replace(chr(10), ' ')[:400]}")
        for r in crit[crit.id == c.id].itertuples():
            print(f"    [{r.lote or '-'}] {r.tipo:4} {r.peso:6.1f}  {str(r.descripcion).replace(chr(10), ' ')[:150]}")
        for a in adj[adj.id == c.id].itertuples():
            rr = rep[(rep.id == c.id) & (rep.nif == a.nif)]
            g = (f"gana otros {int(rr.gana_organo.iloc[0])} en el órgano "
                 f"({int(rr.gana_organo_subj.iloc[0])} con alerta SUBJ, {rr.importe_organo.iloc[0]:,.0f} €)"
                 if len(rr) else "no gana otros en el órgano")
            print(f"  adj: {a.nombre} [{str(a.nif)[:1]}…] — {g}")
        print(f"  otras alertas: {otras.otras.get(c.id, '-')}")
        print(f"  link: {c.link}")


# Clasificación manual (id corto -> clase, subcausa, nota). Sin nombres de personas físicas.
L, Sg = "legitimo_explicable", "señal_plausible"
M_ = "Indicio moderado. "
CLASIF: dict[str, tuple[str, str, str]] = {
    # autonómica / otros
    "19226957": (L, "patrimonial_dominio_publico", "Autorización de ocupación de dominio público para un quiosco de hospital (contrato patrimonial, fuera del art. 146 LCSP); 65 % juicio de valor y 35 % canon, oferta única de un grupo de empleo protegido; canon simbólico"),
    # autonómica / servicios
    "11293006": (L, "concurso_proyectos", "Concurso de ideas con jurado (imagen corporativa, dos lotes, 15 propuestas): el juicio del jurado es el procedimiento previsto en los arts. 183-187 LCSP"),
    "13066985": (L, "nsp_creacion_artistica", "Negociado sin publicidad del Consorcio de Museos (coordinación editorial, 2.500 €) con «calidad artística» 100 %: el criterio es formal porque solo hay un invitado; el riesgo, si lo hay, es el procedimiento, no el peso de los criterios"),
    "14555345": (L, "nsp_creacion_artistica", "Negociado sin publicidad por creación artística (obras de una exposición sobre la propia compañía teatral, 21.488 €); «calidad artística» 100 % es formal con un único invitado"),
    "15624481": (L, "nsp_creacion_artistica", "Comisariado de exposición encargado a una universidad pública por negociado sin publicidad (3.306 €); el criterio 100 % es formal"),
    "16142313": (L, "nsp_creacion_artistica", "Comisariado de exposición a una asociación cultural por negociado sin publicidad (4.959 €); criterio formal con un único invitado"),
    "16578091": (L, "nsp_creacion_artistica", "Diseño expositivo e imagen de una exposición a una empresa de museografía por negociado sin publicidad «creación artística» (7.100 €). La exclusividad artística de un diseño expositivo es discutible, pero eso es del procedimiento; el criterio 100 % es formal"),
    "15476916": (L, "artefacto_lotes", "Artefacto: el criterio SUBJ (oferta técnica, 39) está sin lote y los de precio/mejoras (61) por lote; al juntarlos, cada lote tiene un 39 % de juicio de valor. Mantenimiento hospitalario con 14 ofertas"),
    # autonómica / suministros
    "12371275": (L, "artefacto_lotes", "Artefacto: precio (50) sin lote y las características técnicas (50) por lote; al juntarlos, cada lote queda en el 50 %, que no supera el umbral. Equipamiento de dosimetría para radioterapia"),
    "18074244": (L, "criterio_mal_informado", "El único criterio es «No hay licitación posterior» (SUBJ 100): dato de criterios no fiable, no describe la valoración. Equipos de radiodiagnóstico con 13 ofertas"),
    "19886186": (Sg, "basado_am_sin_precio", M_ + "Contrato basado en el acuerdo marco de ecógrafos de INGESA: 100 % «criterios técnicos», sin precio, una oferta; el mismo distribuidor gana otros 5 contratos en el departamento (3 también con esta alerta). Elegir equipo sin precio en la segunda fase permite dirigir la marca"),
    # estatal en la CV / servicios
    "12571400": (L, "formacion", "Formación en comunicación interpersonal (2.725 €, restringido, 8 ofertas): 80 % oferta técnica razonable en un servicio formativo pequeño con concurrencia"),
    "13378089": (Sg, "formacion_adjudicatario_repetido", M_ + "Formación (12.580 €, restringido, 4 ofertas) con 80 % oferta técnica; la misma empresa de formación gana otros 15 contratos en el hospital, 10 de ellos con esta alerta: la pauta 80/20 en un órgano concentra la adjudicación en un proveedor"),
    "7592046": (L, "servicio_creativo", "Coberturas audiovisuales de la Autoridad Portuaria: servicio creativo, juicio de valor 51 %, justo en el umbral"),
    # local / obras
    "13384928": (Sg, "obras_mejoras_vagas", "Obra de camino (56.600 €) con «Mejoras» 70 %, «Plazo» 20 % y precio 10 %: en una obra con proyecto, el precio casi no cuenta y las mejoras sin concretar deciden. La misma constructora gana otras 2 obras del órgano, ambas con esta alerta"),
    "16416248": (Sg, "obras_peso_subjetivo_alto", "Obra de 2,7 M€ (electrificación del puerto, contrato basado en un acuerdo marco) con 70 % de criterios de juicio de valor (SAJV-1 50 y SAJV-2 20) y 30 % precio; en una obra con proyecto, el juicio de valor mayoritario no es habitual"),
    "16777182": (L, "tipo_criterio_mal_codificado", "Artefacto: «Criterios de valoración automática» (80) codificado como SUBJ; el juicio de valor real es del 20 %. Además tiene oferta única, que ya marca su propio indicador"),
    # local / otros
    "16567276": (L, "patrimonial_dominio_publico", "Concesión de puestos del mercado municipal (patrimonial): experiencia y formación (59 %) en un lote; los otros cinco lotes, solo canon"),
    "17158963": (L, "creacion_artistica", "Construcción y plantà de las hogueras oficiales: la calidad artística es el objeto del contrato (originalidad, crítica, proporcionalidad)"),
    # local / servicios
    "12550488": (Sg, "basado_am_sin_precio", M_ + "Contrato basado en un acuerdo marco de ingeniería (redacción de proyecto, 13.581 €, 4 ofertas) con 100 % juicio de valor y criterios sin nombre («Criterio 1/2/3»); la misma ingeniería gana otros 9 contratos del órgano (5 con esta alerta, 340.487 €)"),
    "12656064": (L, "servicio_social_sanitario", "Atención temprana y estimulación precoz (servicio sociosanitario a menores): calidad técnica esencial, 60 %; 2 ofertas, adjudicataria una asociación"),
    "13398069": (L, "servicios_arquitectura", "Redacción de proyectos y dirección de obra de 24 edificios en 13 lotes, 14 ofertas y 7 adjudicatarios distintos; el 51 % se debe a «experiencia del equipo» (40), que suele ser cuantificable"),
    "14054681": (L, "tipo_criterio_mal_codificado", "Escuelas de verano: «plazas gratuitas» (40) y «reducción de ratios» (10) son cuantificables pero están codificados como SUBJ; el juicio de valor real ronda el 30 %. 5-6 ofertas"),
    "14775412": (L, "servicio_intelectual", "Redacción de una modificación de planeamiento (13.000 €): servicio intelectual, 55 % juicio de valor (memoria y metodología). Tiene oferta única, que ya marca su indicador"),
    "16017494": (L, "emergencia_dana", "Servicio de emergencia por la DANA tramitado como negociado sin publicidad: «inmediatez / disponibilidad de medios» 100 % es un criterio formal; el riesgo es el de la emergencia, no el del peso de los criterios"),
    "16127058": (L, "emergencia_dana", "Asistencia técnica de emergencia por la DANA, negociado sin publicidad: mismo criterio formal de inmediatez 100 %"),
    "17680296": (L, "artefacto_lotes", "Artefacto: el plan de trabajo (SUBJ 40) está sin lote y los criterios económicos (60) por lote; cada lote tiene un 40 % de juicio de valor. 3-4 ofertas"),
    "20068202": (Sg, "criterios_a_medida", M_ + "Servicios postales: el 51 % «subjetivo» son criterios de arraigo y medios («oficina abierta en el municipio» 20, horario 15, vehículos 16) que favorecen al operador con oficina local, que gana; 2 ofertas. No es juicio de valor en sentido estricto, sino criterios restrictivos"),
    # local / suministros
    "15239552": (L, "basado_am_sin_precio", "Contrato basado en el acuerdo marco centralizado de combustibles (importe 0, por tarjetas); el criterio «informes de los responsables» 100 % no tiene contenido de adjudicación"),
    "9128763": (Sg, "suministro_commodity_sin_precio", M_ + "Acuerdo marco de reactivos químicos (cloruro férrico, hipoclorito) con 100 % juicio de valor («prestación» 70, «garantía del suministro» 30) y sin precio informado; los dos adjudicatarios ganan 25 y 29 contratos más en la empresa pública. Puede que falte el criterio de precio en los datos (adjudicación al 64 % del presupuesto)"),
}


def wilson(k, n, z=1.96):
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
    print(f"{etiqueta}: {p:.3f} (k={k}, n={n}, n_ef={n_ef:.1f}) Wilson [{wl:.3f}, {wh:.3f}] "
          f"Jeffreys [{jl:.3f}, {jh:.3f}] -> peso {peso_de(p, n_ef):.2f}; "
          f"cota prudente (Wilson inf.) {peso_en(wl):.2f}, (Jeffreys inf.) {peso_en(jl):.2f}")


# Criterios sin lote junto a criterios por lote: el SQL del indicador los trata como un «lote»
# aparte (el de los criterios sin lote suele quedar con 100 % SUBJ). Aquí los criterios sin lote
# se suman a cada lote numerado. Además se descuentan los SUBJ cuya descripción dice que son
# automáticos, de fórmula o de precio.
_RE_AUTO = "automatic|formula|precio|economic|matematic"
CUOTA_CORREGIDA_SQL = f"""
WITH cr AS (SELECT * FROM criterios_adjudicacion
            WHERE contrato_id IN (SELECT contrato_id FROM alertas_contratos WHERE indicador = '{IND}')),
mezcla AS (SELECT contrato_id FROM cr GROUP BY 1
           HAVING bool_or(lote IS NULL) AND bool_or(lote IS NOT NULL)),
lotes AS (SELECT DISTINCT contrato_id, lote FROM cr WHERE lote IS NOT NULL),
ex AS (SELECT contrato_id, lote, tipo, peso, descripcion FROM cr
       WHERE contrato_id NOT IN (SELECT * FROM mezcla) OR lote IS NOT NULL
       UNION ALL
       SELECT l.contrato_id, l.lote, cr.tipo, cr.peso, cr.descripcion
       FROM cr JOIN lotes l USING (contrato_id)
       WHERE cr.lote IS NULL AND cr.contrato_id IN (SELECT * FROM mezcla)),
q AS (SELECT contrato_id, lote,
             sum(peso) FILTER (WHERE tipo = 'SUBJ') / sum(peso) AS c_lote,
             sum(peso) FILTER (WHERE tipo = 'SUBJ' AND NOT regexp_matches(
                 lower(strip_accents(coalesce(descripcion, ''))), '{_RE_AUTO}')) / sum(peso) AS c_desc
      FROM ex GROUP BY ALL HAVING sum(peso) > 0)
SELECT contrato_id AS id, coalesce(max(c_lote), 0) AS cuota_lotes,
       coalesce(max(c_desc), 0) AS cuota_corregida FROM q GROUP BY 1"""
PROC_EXCL = ("Negociado sin publicidad", "Concurso de proyectos")
TIPO_EXCL = ("Patrimonial", "Privado", "Administrativo especial")


def marcar(con, d: pd.DataFrame) -> pd.DataFrame:
    """Condiciones candidatas y regla de depuración (la misma para la muestra y el universo)."""
    cq = con.execute(CUOTA_CORREGIDA_SQL).df()
    d = d.merge(cq, on="id", how="left")
    d["oferta_unica"] = d.n_ofertas_max.fillna(0).eq(1)
    d["cpv_intelectual"] = d.cpv_principal.fillna("").str[:2].isin(CPV_INTELECTUAL)
    d["servicios"] = d.tipo_contrato.eq("Servicios")
    d["obras_suministros"] = d.tipo_contrato.isin(["Obras", "Suministros"])
    d["nsp_o_concurso"] = d.procedimiento.isin(PROC_EXCL)
    d["patrimonial_privado"] = d.tipo_contrato.isin(TIPO_EXCL)
    d["artefacto"] = d.cuota_corregida.fillna(0).le(CORTE_SUBJ)
    d["depurado"] = ~(d.nsp_o_concurso | d.patrimonial_privado | d.artefacto)
    return d


def condiciones(con, m: pd.DataFrame) -> pd.DataFrame:
    adj = adjudicatarios(con, m.id)
    rep = repeticion(con, m, adj)
    r = rep.groupby("id").gana_organo.max()
    d = marcar(con, m)
    d["repite_organo"] = d.id.map(r).fillna(0).ge(2)
    d["cuota_ge_70"] = d.cuota_subj.ge(0.70)
    return d


def escribir(con, m: pd.DataFrame) -> None:
    m = m.copy()
    m["id_corto"] = m.id.str.rsplit("/", n=1).str[1]
    faltan = set(m.id_corto) - set(CLASIF)
    if faltan:
        sys.exit(f"faltan clasificaciones: {sorted(faltan)}")
    m[["clase", "subcausa", "nota"]] = [CLASIF[k] for k in m.id_corto]
    m["intensidad"] = np.where(m.clase != Sg, "", np.where(m.nota.str.startswith("Indicio moderado"),
                                                               "moderada", "clara"))
    m = condiciones(con, m)
    m["fecha_ref"] = pd.to_datetime(m.fecha_ref).dt.date
    cols = ["id", "link", "estrato", "peso_estrato", "ambito", "tipo_contrato", "procedimiento",
            "fecha_ref", "organo_nombre", "objeto", "cpv_principal", "importe", "n_ofertas_max",
            "cuota_subj", "cuota_corregida", "oferta_unica", "repite_organo", "cpv_intelectual",
            "depurado", "intensidad",
            "clase", "subcausa", "nota"]
    m[cols].to_csv(SALIDA, index=False)
    print(m.groupby(["clase", "subcausa"]).size().to_string())
    s = (m.clase == Sg).to_numpy()
    w = m.peso_estrato.to_numpy(float)
    resumen("\nsimple", int(s.sum()), len(m))
    pw = w[s].sum() / w.sum()
    nef = w.sum() ** 2 / (w**2).sum()
    resumen("ponderada por estrato", int(s.sum()), len(m), pw, nef)
    g = np.where(s, np.where(m.intensidad == "moderada", 0.5, 1.0), 0.0)
    resumen("moderadas a la mitad", int(s.sum()), len(m), g.sum() / len(m))
    print("\nCondiciones candidatas (señales / casos; Fisher bilateral):")
    for col in ["oferta_unica", "repite_organo", "cpv_intelectual", "servicios", "obras_suministros",
                "cuota_ge_70", "nsp_o_concurso", "patrimonial_privado", "artefacto", "depurado"]:
        a = int((m[col] & s).sum()); b = int(m[col].sum())
        c_ = int((~m[col] & s).sum()); d_ = int((~m[col]).sum())
        p = fisher_exact([[a, b - a], [c_, d_ - c_]])[1]
        print(f"  {col:16} sí: {a}/{b}   no: {c_}/{d_}   p={p:.3f}")
    for col in ["ambito", "tipo_g"]:
        print(m.groupby(col).clase.apply(lambda x: f"{(x == Sg).sum()}/{len(x)}").to_string())
    # Regla de depuración: fuera NSP, concursos de proyectos, patrimoniales/privados y artefactos.
    d = m[m.depurado]
    sd = (d.clase == Sg).to_numpy()
    resumen("\ndepurado, simple", int(sd.sum()), len(d))
    gd = np.where(sd, np.where(d.intensidad == "moderada", 0.5, 1.0), 0.0)
    resumen("depurado, moderadas a la mitad", int(sd.sum()), len(d), gd.sum() / len(d))
    wd = d.peso_estrato.to_numpy(float)
    resumen("depurado, ponderada por estrato", int(sd.sum()), len(d), wd[sd].sum() / wd.sum(),
            wd.sum() ** 2 / (wd**2).sum())
    resto = m[~m.depurado]
    print(f"excluidos por la regla: {len(resto)}, señales entre ellos: {(resto.clase == Sg).sum()}")
    u = marcar(con, universo(con))
    print(f"\nuniverso: {len(u)} alertas; artefacto {u.artefacto.sum()}, NSP/concurso "
          f"{u.nsp_o_concurso.sum()}, patrimonial/privado {u.patrimonial_privado.sum()}; "
          f"quedan {u.depurado.sum()} ({u.depurado.mean():.0%})")
    print(u[u.depurado].groupby(["ambito", "tipo_g"]).size().to_string())


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "csv"
    con = conectar()
    m = muestra(con)
    if modo == "muestra":
        print(m[["estrato", "id", "tipo_contrato", "importe", "cuota_subj"]].to_string())
    elif modo == "contexto":
        contexto(con, m)
    else:
        escribir(con, m)
