"""Validación del «adjudicatario que repite» en las alertas `criterios_subjetivos_depurado`.

En la revisión del script 15 (semilla 2026), el adjudicatario que gana al menos otros dos
contratos del mismo órgano separaba 6 de las 7 señales de la muestra depurada. La condición se
descubrió a posteriori, así que aquí se mide con una muestra nueva.

Definición (la misma de ``15_revision_criterios_subjetivos.py::repeticion`` y ``condiciones``,
fijada antes de muestrear): una alerta «repite» si alguno de sus adjudicatarios (mismo NIF, no
nulo) gana al menos otros DOS contratos distintos del mismo órgano (``organo_id``), de cualquier
tipo y en cualquier fecha del almacén. No hay ventana temporal; como referencia se cuenta también
la variante con ±24 meses (``fecha_ref``).

- ``muestra``: del universo de alertas depuradas, sin las 30 ya revisadas (solo la columna
  ``id`` de revision_criterios_subjetivos.csv), 30 que repiten y 15 que no, al azar con semilla
  2027 (muestreo aleatorio simple dentro de cada grupo; primero el grupo «repite»);
- ``contexto``: el mismo contexto por caso que el script 15 (criterios, adjudicatario sin nombre
  si es persona física, cuántas veces gana en el órgano, otras alertas, enlace);
- ``csv`` (por defecto): escribe la clasificación manual en
  data/raw/revisiones/revision_criterios_subjetivos_repite.csv y calcula la precisión de cada
  grupo (Wilson y Jeffreys), Fisher entre grupos, el peso por fórmula (10 % → 0, 90 % → 1) y la
  cota prudente, y cuenta las alertas del universo que cumplen la condición.

Uso:  REV_DB=ruta uv run python analysis/revision_pesos/16_revision_criterios_repite.py [muestra|contexto|csv]
"""
import importlib.util
import sys
from pathlib import Path

from scipy.stats import fisher_exact

_spec = importlib.util.spec_from_file_location(
    "rev15", Path(__file__).with_name("15_revision_criterios_subjetivos.py"))
r15 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r15)
pd, np, R = r15.pd, r15.np, r15.R

SEED = 2027
N_REPITE, N_NO = 30, 15
IND = "criterios_subjetivos_depurado"
MIN_OTROS = 2  # otros contratos del mismo NIF en el mismo órgano
PREVIA = R + "data/raw/revisiones/revision_criterios_subjetivos.csv"
SALIDA = R + "data/raw/revisiones/revision_criterios_subjetivos_repite.csv"

# Condición en SQL (la que usaría el subindicador `criterios_subjetivos_repite`).
REPITE_SQL = f"""
SELECT DISTINCT a.contrato_id
FROM alertas_contratos a
JOIN contratos c ON c.id = a.contrato_id
JOIN adjudicaciones ad ON ad.contrato_id = c.id
WHERE a.indicador = '{IND}' AND ad.adjudicatario_nif IS NOT NULL
  AND (SELECT count(DISTINCT c2.id)
       FROM adjudicaciones ad2 JOIN contratos c2 ON c2.id = ad2.contrato_id
       WHERE ad2.adjudicatario_nif = ad.adjudicatario_nif
         AND c2.organo_id = c.organo_id AND c2.id <> c.id) >= {MIN_OTROS}"""
# Variante de referencia con ventana de ±24 meses sobre fecha_ref.
REPITE_24M_SQL = REPITE_SQL.replace(
    "AND c2.id <> c.id)",
    "AND c2.id <> c.id\n         AND abs(date_diff('day', c2.fecha_ref, c.fecha_ref)) <= 730)")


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
    rep = {r[0] for r in con.execute(REPITE_SQL).fetchall()}
    u["repite"] = u.id.isin(rep)
    u["grupo"] = np.where(u.repite, "repite", "no_repite")
    u["estrato"] = u.grupo  # para reutilizar el contexto del script 15
    return u


def muestra(con) -> pd.DataFrame:
    u = universo(con)
    previas = set(pd.read_csv(PREVIA, usecols=["id"]).id)
    u = u[~u.id.isin(previas)].reset_index(drop=True)
    rng = np.random.default_rng(SEED)
    partes = []
    for g, k in (("repite", N_REPITE), ("no_repite", N_NO)):
        sub = u[u.grupo == g]
        idx = rng.choice(len(sub), size=k, replace=False)
        partes.append(sub.iloc[np.sort(idx)].assign(peso_grupo=len(sub) / k))
    return pd.concat(partes, ignore_index=True)


# Clasificación manual (id corto -> clase, subcausa, nota). Sin nombres de personas físicas.
L, Sg = r15.L, r15.Sg
M_ = r15.M_
# Regla de coherencia con el script 15: mismas subcausas y mismo umbral de «señal» para la misma
# configuración (contratos basados sin precio en la segunda fase, obras con juicio de valor
# mayoritario o mejoras decisivas, criterios de arraigo o de solvencia como adjudicación, pauta
# 80/20 de formación). La repetición del adjudicatario se ve en el contexto, pero no basta por sí
# sola para clasificar como señal; las dos notas que sí se apoyan en ella van en REP_DEPENDE.
CLASIF: dict[str, tuple[str, str, str]] = {
    # --- grupo «repite» ---
    "10186943": (L, "servicio_social_sanitario", "Acompañamiento social en la adjudicación de viviendas públicas: equipo, trayectoria y propuestas sociales (60 %) frente a precio (40 %), 3 ofertas; servicio de atención a personas donde la calidad es esencial, como la atención temprana de la revisión anterior"),
    "10652911": (Sg, "basado_am_sin_precio", M_ + "Contrato basado en el acuerdo marco estatal de resonancias magnéticas (703.000 €): 100 % «condicionantes técnicos», sin precio en la segunda fase; 4 ofertas. Elegir equipo sin precio permite dirigir la marca"),
    "11219172": (L, "tipo_criterio_mal_codificado", "Obra de un campo de fútbol 7: el plazo de ejecución (10) es cuantificable y está codificado como SUBJ; sin él, el juicio de valor (mejoras 40 y maquinaria 5) queda en el 45 % frente a un 45 % de precio. 3 ofertas"),
    "11321346": (Sg, "suministro_commodity_sin_precio", M_ + "Acuerdo marco de nitrato cálcico de una empresa mixta de aguas con 100 % juicio de valor («prestación» 70, «garantía del suministro» 30) y sin precio informado; es la misma plantilla de criterios que el acuerdo marco de reactivos de la revisión anterior. Puede faltar el precio solo en los datos"),
    "11571137": (Sg, "basado_am_sin_precio", M_ + "Contrato basado en el acuerdo marco estatal de equipos de hemodinámica (718.000 €): 100 % «condicionantes técnicos», sin precio; 4 ofertas"),
    "11810491": (L, "mediacion_seguros", "Mediación de seguros: sin coste directo para el ayuntamiento (presupuesto 0, la retribución es la comisión de las aseguradoras), por eso pesan la metodología y la gestión de siniestros (79 %). 3 ofertas"),
    "12152714": (L, "servicio_intelectual", "Asistencia técnica a la dirección de obra de un muelle: servicio intelectual en el que la calidad debe pesar al menos el 51 % (art. 145.4 LCSP); juicio de valor del 51 %, 3 ofertas"),
    "13598375": (L, "basado_am_catalogo", "Pedido de material de oficina (2.220 €) del acuerdo marco centralizado de la Generalitat: «preferencia por la marca» 100 % describe la elección de artículo en un catálogo con precios fijados; importe ínfimo"),
    "13901094": (Sg, "criterios_a_medida", M_ + "Rehabilitación de un edificio histórico (412.500 €) con precio al 25 % y criterios de solvencia usados para adjudicar (certificados ISO 9001 y ambiental, 20 %), muestras 20 % y medios humanos 20 %; oferta única con una baja del 0,1 %. No todo es juicio de valor, pero el diseño deja el precio en segundo plano"),
    "14743011": (Sg, "obras_peso_subjetivo_alto", "Obra de acceso provisional al puerto (413.000 €), contrato basado en el acuerdo marco municipal de obras, con 70 % de juicio de valor (SAJV-1 50, SAJV-2 20) y 30 % precio: es la misma plantilla que la electrificación del puerto de la revisión anterior. 6 ofertas"),
    "14826623": (Sg, "servicio_estandar_peso_subjetivo_alto", M_ + "Mantenimiento básico de edificios municipales (239.000 €) con 70 % de juicio de valor (medios y organización 40) y 30 % de precio: servicio estandarizado, no intelectual, en el que el precio suele decidir. 6 ofertas"),
    "15476867": (L, "servicios_arquitectura", "Redacción de proyecto y dirección de obra de unas urgencias hospitalarias: servicio intelectual (art. 145.4 LCSP), juicio de valor 51 %, 4 ofertas"),
    "15731599": (L, "servicio_intelectual", "Dirección de obra y coordinación de seguridad y salud en un puerto: servicio intelectual, 51 % juicio de valor, 5 ofertas"),
    "15906949": (L, "servicio_intelectual", "Redacción de proyecto y dirección de obra de una nave portuaria: servicio intelectual, 51 % juicio de valor, 5 ofertas"),
    "16225514": (L, "justo_umbral", "Catering de actos en 11 lotes: memoria 52 % frente a precio 45 % en los lotes de restauración; justo por encima del umbral, varios adjudicatarios"),
    "16920580": (Sg, "formacion_adjudicatario_repetido", M_ + "Formación en prevención (1.194 €, restringido, 2 ofertas) con la pauta 80/20 del mismo hospital de la revisión anterior; la empresa gana otros 7 contratos del órgano, 5 con esta alerta. La señal se apoya en la repetición"),
    "16990097": (L, "basado_am_catalogo", "Pedido de material de oficina (1.895 €) del acuerdo marco centralizado: «preferencia por la marca» 100 % en un catálogo con precios fijados; importe ínfimo"),
    "17328691": (Sg, "basado_am_sin_precio", M_ + "Ecógrafo (68.333 €) basado en el acuerdo marco estatal de ecografía: 100 % «criterios técnicos», sin precio, oferta única; mismo caso que el ecógrafo de la revisión anterior"),
    "17363055": (Sg, "formacion_adjudicatario_repetido", M_ + "Formación de directivos (960 €, restringido, 3 ofertas) con la pauta 80/20 del mismo hospital; la empresa gana otros 3 contratos del órgano, 2 con esta alerta. La señal se apoya en la repetición y el importe es ínfimo"),
    "17494157": (Sg, "basado_am_sin_precio", M_ + "Siete ecógrafos (42.000 €) basados en el acuerdo marco estatal de ecografía: 100 % «criterios técnicos», sin precio, oferta única"),
    "17637298": (Sg, "basado_am_sin_precio", M_ + "Arco quirúrgico (75.950 €) basado en el acuerdo marco estatal: 100 % «documentación juicio de valor», sin precio, oferta única"),
    "17810671": (L, "suministro_sanitario_calidad", "Instrumental de endoscopia en 32 lotes (5,4 M€): calidad técnica 55 % y precio 45 %, hasta 9 ofertas y 11 adjudicatarios distintos; producto sanitario justo por encima del umbral"),
    "17922160": (Sg, "basado_am_sin_precio", M_ + "Ecógrafo (15.900 €) basado en el acuerdo marco estatal de ecografía: 100 % «juicios valor», sin precio, oferta única"),
    "18055371": (L, "criterio_mal_informado", "El único criterio es «No hay licitación posterior» (SUBJ 100): dato no fiable, como en la revisión anterior. Ecógrafo con 11 ofertas"),
    "18074216": (L, "criterio_mal_informado", "El único criterio es «No hay licitación posterior» (SUBJ 100): dato no fiable. Arco quirúrgico con 3 ofertas"),
    "19861958": (L, "servicio_intelectual", "Asesoramiento fiscal y financiero de una empresa municipal: propuesta metodológica 51 %, resto cuantificable; servicio intelectual. Tiene oferta única, que ya marca su indicador"),
    "20416737": (Sg, "basado_am_sin_precio", M_ + "Ecógrafo de cardiología (92.100 €) basado en el acuerdo marco estatal: «ecógrafo mejor valorado para el servicio» 100 %, sin precio, oferta única"),
    "20499771": (L, "tipo_criterio_mal_codificado", "Artefacto: el único criterio es «Mayor % de baja», precio puro codificado como SUBJ. Estudio acústico de 3.000 €"),
    "8952241": (L, "justo_umbral", "Uniformidad laboral en 12 lotes: calidad técnica 55 % y precio 45 %, hasta 8 ofertas y 7 adjudicatarios; justo por encima del umbral"),
    "9659326": (L, "tipo_criterio_mal_codificado", "Salvamento en playas: «mejora en el horario» (44) y la acreditación de calidad (4) son cuantificables y están codificados como SUBJ; el juicio de valor real ronda el 13 %. 2 ofertas"),
    # --- grupo «no repite» ---
    "10877137": (Sg, "obras_mejoras_vagas", "Renovación de un colector (45.000 €) con «ejecución de mejoras» 55 %, experiencia (solvencia) 15 %, plazo 10 % y precio 20 %: en una obra con proyecto deciden las mejoras, como en la obra de camino de la revisión anterior. 3 ofertas"),
    "11689412": (Sg, "criterios_a_medida", M_ + "Asesoría laboral, fiscal y contable de una fundación universitaria sin ningún criterio de precio: experiencia en universidades, titulaciones, proximidad de los centros y valenciano. No es juicio de valor estricto, sino criterios de solvencia y arraigo como adjudicación. 3 ofertas"),
    "12125858": (L, "servicio_intelectual", "Actualización de la cartografía y el GIS de un puerto: servicio técnico, 51 % juicio de valor, 2 ofertas"),
    "12590431": (Sg, "obras_peso_subjetivo_alto", "Obra de asfaltado (4,7 M€) basada en el acuerdo marco municipal de obras con 70 % de juicio de valor y 30 % precio: misma plantilla que la electrificación del puerto. Sin adjudicatario en los datos, por eso no cuenta como repetido"),
    "12845694": (Sg, "obras_peso_subjetivo_alto", "Senda peatonal (3,6 M€) basada en el mismo acuerdo marco municipal de obras: 70 % juicio de valor (SAJV-1 50, SAJV-2 20). La adjudicataria es una UTE con NIF propio cuya socia sí repite en el órgano: la definición por NIF no la ve"),
    "12852848": (Sg, "suministro_peso_subjetivo_alto", M_ + "Sistema de vigilancia tecnológica (17.700 €) con 75 % de juicio de valor, del que el 30 % es una «defensa oral de la oferta»; oferta única y adjudicación por encima del presupuesto informado"),
    "13836850": (L, "concesion_explotacion_menor", "Barra de las fiestas de Navidad (300 €) por concesión de servicios: proyecto de explotación frente a canon, como las ocupaciones de dominio público de la revisión anterior"),
    "14142217": (L, "servicio_intelectual", "Coordinación de seguridad y salud de obras portuarias: 51 % juicio de valor, 9 ofertas"),
    "14726444": (L, "tipo_criterio_mal_codificado", "Telegestión del agua: ampliación de garantía (20) y gateways adicionales (23) son cuantificables y están codificados como SUBJ; el juicio de valor real (memoria técnica) es del 48 %. 4 ofertas"),
    "18972975": (Sg, "servicio_estandar_peso_subjetivo_alto", M_ + "Mantenimiento de las instalaciones contra incendios (61.578 €) con memoria 40 % y mejoras 24 % frente a precio 36 %: servicio reglado y estandarizado. 8 ofertas"),
    "18997098": (L, "tipo_criterio_mal_codificado", "Salvamento en playas: sillas anfibias adicionales (20) y formación adicional (10) son cuantificables y están codificadas como SUBJ; el juicio de valor real es del 45 %. 5 ofertas"),
    "19596805": (L, "patrimonial_dominio_publico", "Autorización de ocupación temporal de una plaza del puerto para un mercadillo: dominio público, proyecto y explotación frente a tasa"),
    "5571106": (L, "justo_umbral", "Superestructura de la línea 10 de metro (5,1 M€): memoria, BIM, programa y RAMS suman el 51 %, con 10 ofertas; obra compleja justo por encima del umbral"),
    "9407661": (L, "concurso_proyectos", "Concurso de proyectos con jurado (70 viviendas, 50 propuestas) codificado como procedimiento abierto, por eso escapa a la depuración"),
    "9940743": (L, "equipamiento_cientifico", "Amplificador láser de femtosegundo para un servicio científico universitario: las prestaciones técnicas deciden en un equipo singular; garantía, servicio técnico y formación (30) son probablemente cuantificables. 2 ofertas"),
}
REP_DEPENDE = {"16920580", "17363055"}


def resumen(etiqueta, k, n):
    p, wl, wh = r15.wilson(k, n)
    jl, jh = r15.jeffreys(k, n)
    print(f"{etiqueta}: {p:.3f} ({k}/{n}) Wilson [{wl:.3f}, {wh:.3f}] Jeffreys [{jl:.3f}, {jh:.3f}]"
          f" -> peso {r15.peso_de(p, n):.2f}; cota prudente (Wilson inf.) {r15.peso_en(wl):.2f},"
          f" (Jeffreys inf.) {r15.peso_en(jl):.2f}")


def _fisher(k):
    (a, n1), (c, n2) = k["repite"], k["no_repite"]
    odds, p = fisher_exact([[a, n1 - a], [c, n2 - c]])
    _, p1 = fisher_exact([[a, n1 - a], [c, n2 - c]], alternative="greater")
    return f"OR={odds:.2f}, p bilateral={p:.3f}, p unilateral (repite > no)={p1:.3f}"


def escribir(con, m: pd.DataFrame) -> None:
    m = m.copy()
    m["id_corto"] = m.id.str.rsplit("/", n=1).str[1]
    faltan = set(m.id_corto) - set(CLASIF)
    if faltan:
        sys.exit(f"faltan clasificaciones: {sorted(faltan)}")
    m[["clase", "subcausa", "nota"]] = [CLASIF[k] for k in m.id_corto]
    m["intensidad"] = np.where(m.clase != Sg, "", np.where(m.nota.str.startswith("Indicio moderado"),
                                                               "moderada", "clara"))
    m["depende_repeticion"] = m.id_corto.isin(REP_DEPENDE)
    adj = r15.adjudicatarios(con, m.id)
    rep = r15.repeticion(con, m, adj)
    m["gana_organo"] = m.id.map(rep.groupby("id").gana_organo.max()).fillna(0).astype(int)
    assert (m.gana_organo.ge(MIN_OTROS) == m.repite).all(), "SQL y pandas no coinciden"
    m["fecha_ref"] = pd.to_datetime(m.fecha_ref).dt.date
    cols = ["id", "link", "grupo", "peso_grupo", "ambito", "tipo_contrato", "procedimiento",
            "fecha_ref", "organo_nombre", "objeto", "cpv_principal", "importe", "n_ofertas_max",
            "cuota_subj", "gana_organo", "intensidad", "depende_repeticion", "clase", "subcausa",
            "nota"]
    m[cols].to_csv(SALIDA, index=False)
    print(m.groupby(["grupo", "clase", "subcausa"]).size().to_string())
    s_all = m.clase == Sg
    variantes = {
        "principal": s_all,
        "sin señales que dependen de la repetición": s_all & ~m.depende_repeticion,
        "solo claras": s_all & m.intensidad.eq("clara"),
        "sin la familia basado_am_sin_precio": s_all & m.subcausa.ne("basado_am_sin_precio"),
    }
    for nombre, s in variantes.items():
        print(f"\n== {nombre}")
        k = {}
        for g in ("repite", "no_repite"):
            d = s[m.grupo == g]
            k[g] = (int(d.sum()), len(d))
            resumen(f"  {g}", *k[g])
        print("  Fisher:", _fisher(k))
    print("\n== moderadas a la mitad")
    for g in ("repite", "no_repite"):
        d = m[m.grupo == g]
        r = np.where(d.clase == Sg, np.where(d.intensidad == "moderada", 0.5, 1.0), 0.0).mean()
        print(f"  {g}: {r:.3f} -> peso {r15.peso_de(r, len(d)):.2f}")
    u = universo(con)
    r24 = {r[0] for r in con.execute(REPITE_24M_SQL).fetchall()}
    print(f"\nuniverso {IND}: {len(u)} alertas; repiten {u.repite.sum()} ({u.repite.mean():.0%}); "
          f"con ventana ±24 meses {len(r24)}")
    print(u.groupby(["grupo", "tipo_contrato"]).size().unstack(0).fillna(0).astype(int).to_string())
    # Precisión del depurado reconstruida con la muestra nueva (pesos de grupo).
    w = m.peso_grupo.to_numpy(float)
    s = s_all.to_numpy()
    pw = w[s].sum() / w.sum()
    nef = w.sum() ** 2 / (w**2).sum()
    _, wl, wh = r15.wilson(pw * nef, nef)
    jl, jh = r15.jeffreys(pw * nef, nef)
    print(f"depurado (muestra nueva, ponderada por grupo): {pw:.3f}, n_ef={nef:.1f}, Wilson "
          f"[{wl:.3f}, {wh:.3f}], Jeffreys [{jl:.3f}, {jh:.3f}] -> peso {r15.peso_de(pw, nef):.2f}; "
          f"cota prudente {r15.peso_en(wl):.2f} / {r15.peso_en(jl):.2f}")


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "csv"
    con = r15.conectar()
    m = muestra(con)
    if modo == "muestra":
        print(m[["grupo", "id", "tipo_contrato", "importe", "cuota_subj"]].to_string())
        u = universo(con)
        print(f"universo: {len(u)}; repiten {u.repite.sum()}")
    elif modo == "contexto":
        r15.contexto(con, m)
    else:
        escribir(con, m)
