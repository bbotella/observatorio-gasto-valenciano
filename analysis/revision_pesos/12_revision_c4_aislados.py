"""Revisión manual de menores «aislados» (matiz C4 de menor_cerca_umbral).

Muestra aleatoria de 30 alertas menor_cerca_umbral con matiz C4 (semilla 2026), 15 del periodo
base (fecha_ref < 2023-07-01) y 15 del de estudio, proporcional por ámbito dentro de cada
periodo; excluye los casos de reevaluacion_contratos.csv. Para cada caso imprime el contexto
que la regla C4 no mira (objetos parecidos de otros adjudicatarios u órganos hermanos, el mismo
adjudicatario en otras unidades de la administración, años contiguos, licitaciones del mismo
objeto, grupos empresariales) y escribe la clasificación manual en
data/raw/revisiones/revision_c4_aislados.csv.

Uso:  uv run python analysis/revision_pesos/12_revision_c4_aislados.py [muestra|contexto|csv]
(REV_DB=ruta permite apuntar a una copia del almacén; por defecto, el almacén en solo lectura).
"""
from comun import *  # noqa: F403  (R, con_ro, pd, np, duckdb)
import math
import os
import sys

from analysis.indicadores.contratos import _jaccard, _tokens

SEED = 2026
N_PERIODO = 15
CORTE = pd.Timestamp("2023-07-01")
SALIDA = R + "data/raw/revisiones/revision_c4_aislados.csv"


def conectar():
    db = os.environ.get("REV_DB")
    return duckdb.connect(db, read_only=True) if db else con_ro()


def muestra(con) -> pd.DataFrame:
    prev = pd.read_csv(R + "data/raw/revisiones/reevaluacion_contratos.csv")
    excl = set(prev.loc[prev.indicador == "menor_cerca_umbral", "id"])
    u = con.execute(
        """SELECT c.id, c.link, c.ambito, c.fecha_ref, c.organo_nombre, c.organo_id, c.objeto,
                  c.tipo_contrato, c.importe_adjudicacion_sin_iva AS importe, a.umbral,
                  c.administracion
           FROM matices_contratos m
           JOIN alertas_contratos a ON a.contrato_id = m.contrato_id
                AND a.indicador = 'menor_cerca_umbral'
           JOIN contratos c ON c.id = m.contrato_id
           WHERE m.regla = 'C4' AND m.indicador = 'menor_cerca_umbral'
           ORDER BY c.id"""
    ).df()
    u = u[~u.id.isin(excl)].copy()
    u["fecha_ref"] = pd.to_datetime(u.fecha_ref)
    u["periodo"] = np.where(u.fecha_ref < CORTE, "linea_base", "estudio")
    rng = np.random.default_rng(SEED)
    partes = []
    for per in ["linea_base", "estudio"]:
        g = u[u.periodo == per]
        cuota = g.ambito.value_counts().sort_index() / len(g) * N_PERIODO
        n = np.floor(cuota).astype(int)
        resto = (cuota - n).sort_values(ascending=False)
        for amb in resto.index[: N_PERIODO - n.sum()]:
            n[amb] += 1
        for amb, k in n.items():
            gg = g[g.ambito == amb]
            idx = rng.choice(len(gg), size=k, replace=False)
            partes.append(gg.iloc[np.sort(idx)].assign(estrato=f"{per}/{amb}"))
    return pd.concat(partes, ignore_index=True)


def _sim(df: pd.DataFrame, objeto: str, minimo: float) -> pd.DataFrame:
    t0 = _tokens(objeto)
    j = [_jaccard(t0, _tokens(o)) for o in df.objeto]
    return df.assign(jac=np.round(j, 2))[lambda d: d.jac >= minimo]


def _p(df: pd.DataFrame) -> str:
    d = df.copy()
    for c in ["objeto", "organo_nombre"]:
        if c in d:
            d[c] = d[c].fillna("").str.replace("\n", " ").str.slice(0, 85 if c == "objeto" else 40)
    if "fecha_ref" in d:
        d["fecha_ref"] = d.fecha_ref.dt.strftime("%Y-%m-%d")
    return d.to_string(index=False) if len(d) else "  (ninguno)"


COLS = ["id", "fecha_ref", "organo_nombre", "adj", "tipo_contrato", "importe", "objeto"]


def contexto(con, caso: pd.Series) -> None:
    pd.set_option("display.width", 250, "display.max_colwidth", 90, "display.max_rows", 60)
    f = caso.fecha_ref
    adj = con.execute(
        "SELECT adjudicatario_nombre, adjudicatario_nif FROM adjudicaciones WHERE contrato_id = ?",
        [caso.id],
    ).fetchall()
    nifs = [a[1] for a in adj if a[1]]
    print("=" * 120)
    print(f"{caso.estrato} | {caso.id.rsplit('/', 1)[1]} | {caso.fecha_ref:%Y-%m-%d} | {caso.organo_nombre}")
    print(f"  {caso.tipo_contrato} {caso.importe:,.2f} € (umbral {caso.umbral:,.0f}) adj={adj}")
    print(f"  objeto: {caso.objeto}\n  link: {caso.link}")
    base = con.execute(
        """SELECT c.id, c.feed, c.fecha_ref, c.organo_id, c.organo_nombre, c.tipo_contrato,
                  c.procedimiento, c.importe_adjudicacion_sin_iva AS importe, c.objeto,
                  c.valor_estimado, c.duracion_meses,
                  string_agg(a.adjudicatario_nombre, ' | ') AS adj,
                  list(a.adjudicatario_nif) AS nifs
           FROM contratos c LEFT JOIN adjudicaciones a ON a.contrato_id = c.id
           WHERE (c.administracion = ?::VARCHAR OR c.organo_id = ?::VARCHAR) AND c.id <> ?
             AND c.fecha_ref BETWEEN ?::DATE - INTERVAL 36 MONTH AND ?::DATE + INTERVAL 36 MONTH
           GROUP BY ALL""",
        [caso.administracion if isinstance(caso.administracion, str) else None, caso.organo_id, caso.id, f, f],
    ).df()
    base["fecha_ref"] = pd.to_datetime(base.fecha_ref)
    base["id"] = base.id.str.rsplit("/", n=1).str[1]
    base["adj"] = base.adj.fillna("").str.slice(0, 40)
    cerca = base[(base.fecha_ref - f).abs() <= pd.Timedelta(days=730)]
    men = cerca[cerca.feed == "menores"]
    org = men[men.organo_id == caso.organo_id]
    print(f"\n[a] menores del órgano ±24m: {len(org)} ({org.importe.sum():,.0f} €); parecidos (J≥0,25):")
    print(_p(_sim(org, caso.objeto, 0.25).sort_values("fecha_ref")[COLS + ["jac"]]))
    otros = men[men.organo_id != caso.organo_id]
    print(f"\n[b] menores de otros órganos de la administración ±24m ({len(otros)}), parecidos (J≥0,4):")
    print(_p(_sim(otros, caso.objeto, 0.4).sort_values("fecha_ref")[COLS + ["jac"]].head(40)))
    mismo = base[base.nifs.map(lambda v: v is not None and any(n in nifs for n in v))]
    print(f"\n[c] mismo adjudicatario en la administración ±36m: {len(mismo)} ({mismo.importe.sum():,.0f} €)")
    print(_p(mismo.sort_values("fecha_ref")[COLS + ["feed"]].head(40)))
    lic = base[base.feed == "licitaciones"]
    print("\n[d] licitaciones de la administración ±36m con objeto parecido (J≥0,25):")
    print(_p(_sim(lic, caso.objeto, 0.25).sort_values("fecha_ref")[COLS + ["procedimiento", "valor_estimado", "duracion_meses", "jac"]]))
    nombres = [a[0] for a in adj if a[0]]
    if nombres:
        g = con.execute(
            """SELECT r2.empresa, r2.contratos, r2.importe FROM redes_grupos r1
               JOIN redes_grupos r2 USING (grupo_id) WHERE upper(r1.empresa) = ANY(?)
               AND r2.empresa <> r1.empresa""",
            [[n.upper() for n in nombres]],
        ).df()
        if len(g):
            vinc = base[base.adj.str.upper().isin(g.empresa.str.upper().str.slice(0, 40))]
            print(f"\n[e] grupo empresarial: {len(g)} vinculadas; contratos con la administración: {len(vinc)}")
            print(_p(vinc.sort_values("fecha_ref")[COLS].head(20)))


# Clasificación manual (id numérico -> clase, subcausa, nota). Sin nombres de personas físicas.
# Los ids citados en las notas son el sufijo de contrataciondelestado.es/sindicacion/datosAbiertosMenores/<id>
# (o licitacionesPerfilContratante/<id> si se indica «lic.»).
L, S = "legitimo_explicable", "señal_plausible"
CLASIF: dict[str, tuple[str, str, str]] = {
    # --- periodo base ---
    "11046378": (L, "puntual", "Plan de emergencia y normas de explotación de una balsa concreta (Relleu); ningún otro encargo igual a ARVUM ni a otros en ±36 meses; ARVUM gana después un abierto distinto (lic. 11354790)"),
    "11914478": (L, "puntual", "Compra única de herramientas para mantenimiento del H. Dr. Balmis; FARELL solo vuelve a contratar en 2024 (16670620, 4.375 €, otro objeto); no hay otros menores de herramientas en ±24 meses"),
    "13140973": (S, "puente_contrato_licitado", "Indicio moderado. Reparación de malla térmica de invernadero (3 meses) a Multigestió i Servicis Camp del Túria, adjudicataria del servicio licitado de «conservación y reparación de invernaderos y mallas» (lic. 8027006, 29.990 €, 12 m; prórroga 11354247, 14.995 €, 6 m); el menor cae al agotarse la prórroga y antes del nuevo contrato (lic. 13061131, 50.000 €, ago-2023): misma prestación cubierta con un menor al umbral. C4 no mira licitaciones"),
    "4467225": (S, "reparto_entre_empresas", "Indicio moderado. Dr. Peset: dos obras de climatización al umbral en 6 días a empresas distintas: Jahsclima 39.330,16 € (4462933, 29-11-2019, equipos de climatización H. Dr. Peset y CCEE) y COMSA 39.999,99 € (aire primario de centros de salud); antes Climaelectric 33.057,85 € (3233819, climatización centros de salud). Objetos distintos en palabras (Jaccard < 0,5), misma prestación"),
    "7889211": (L, "puntual", "Maquetación y acto de presentación del II Plan de Transición Agroecológica (adjudicataria persona física); el encargo análogo siguiente es de otro plan y 12 meses después (11086284, 14.790 €, otra empresa)"),
    "12629350": (L, "puntual", "Equipamiento de un baño nuevo en facturación (Aena Valencia); los demás contratos de aseos son pequeños y de otro objeto (perchas, vinilos); COPLASA solo reaparece en 2025 (9.876 €, repuestos)"),
    "11209946": (S, "reparto_programa", "Plan Corresponsables 2022 de Gandía repartido en menores al umbral a distintas empresas en 6 semanas: taller socioeducativo Plan Corresponsables (10342562, Docendo, 14.550 €), ludoteca (10342602, Didactic Esport, 14.830 €) y animaciones de fin de fiesta (este, persona física, 14.270 €): 43.650 €"),
    "11677135": (S, "reparto_entre_empresas", "Monóvar: arreglo de caminos rurales con obras al umbral cada año y a empresas distintas: Tizor 39.994,62 € (9359079, nov-2021, asfaltado de caminos rurales), este (oct-2022), Involucra 29.632,76 € (12077854) y 18.559,53 € (12246069), Asfaltos Amaro 39.958,38 € (14299683, feb-2024), Involucra 39.726,98 € (16428700); >140.000 € en ±12 meses sin licitar"),
    "7161793": (L, "servicio_12m_sin_renovar", "Servicio auxiliar de atención al público y control de accesos (12 meses) al abrir la oficina de atención ciudadana en 2021 (COVID); no hay renovación ni encargo análogo en 2020-2025 pese a buena cobertura del órgano"),
    "7639369": (L, "puntual", "Asesoramiento del proceso de estabilización de empleo (FUNDESTAP); un complemento 21 meses después (12101084, 12.000 €, nuevas plazas), fuera de cualquier ventana razonable"),
    "7754859": (L, "puntual", "Redacción de un proyecto de reurbanización de una plaza (persona física); los demás proyectos de reurbanización del Ayuntamiento se licitan (7675764, 10127127)"),
    "8462101": (L, "puntual", "Pasarelas de playa en Tabarca (Maderas Sido); el Patronato compra pasarelas para otra playa 13 meses después a otra empresa (11796260, 13.570 €, Postiguet): necesidad anual, pero ejercicios y bienes distintos; indicio débil"),
    "8753410": (L, "puntual", "Pintado de la pista de ciclismo del Velódromo; un mes después repintado de marcas de la pista de atletismo a Mondo (8927667, 7.840 €): prestación de especialista distinta"),
    "8901708": (S, "puente_contrato_licitado", "Indicio moderado. Transporte de la Escuela Deportiva 2021 a Hijos de Antonio Tomás Verdú, adjudicataria del abierto de transporte de Deportes (lic. 2988547, VE 145.455 €, 24 m desde may-2019); vencido este, el menor cubre la temporada hasta el nuevo abierto (lic. 8738301, feb-2022): prestación continua con un menor puente al umbral"),
    "9131677": (L, "puntual", "Plan Director de la Torre y Alquería (persona física); trabajo único; la obra posterior se licita (lic. 15095123)"),
    # --- periodo de estudio ---
    "14646460": (S, "apoyo_estructural_recurrente", "Indicio moderado. Consorci de Museus: «asistencia técnica para tareas de diseño gráfico» genérica (persona física, 14.700 €) dentro de una serie de apoyos estructurales por menores al umbral a personas distintas: apoyo a administración 14.770 € (13594209), apoyo a comunicación y prensa 14.900 € (16441744, jun-2024), gestión de contenidos 14.800 € (17704291), contenidos web 14.500 € (20511143); servicios análogos de apoyo a comunicación sí se licitan (lic. 11218627, 9951264)"),
    "17853314": (L, "puntual", "Estudios del proyecto europeo Horizon RAINS; solo hay otro menor ligado, la preparación de la propuesta (17745031, Eurizon, 2.035 €)"),
    "18848232": (L, "puntual_duplicado", "Sustitución de PEXA y pavimento en el CEE Carmen Picó: obra única; está publicada dos veces (18464375 en la Dirección Territorial, mismo importe y empresa), duplicado entre órganos que la deduplicación no ve"),
    "19817878": (L, "puntual", "Estudio de CO2 de difícil abatimiento (INERCO); sin otros contratos de la empresa ni de objeto parecido en la administración"),
    "16349783": (L, "puntual", "Compra única de 16 desfibriladores para la Comisaría Provincial; el órgano apenas publica menores (16 en ±24 m) y ninguno parecido"),
    "14097229": (S, "fiestas_troceadas_encadenadas", "Alcàntera de Xúquer: fiestas de agosto troceadas por proveedor (inflables y orquestas 14.250 €; escenario y discomóvil 8.000 €, 14097225; fuegos 6.000 €, 14097233) y La Bèstia Espectacles contratada cada año: 11.200 € (15587496, ago-2024, a 368 días: justo fuera de ±12 m), 6.250 € (16644597), 7.400 € (17853538), 4.650 € (19097463) y sillas/mesas 5.236 € y 8.835 € (suministros)"),
    "14533807": (S, "encadenamiento_anual", "Castellón: asistente virtual de la Magdalena a Woztell Sanuker cada año por menor: 14.550 € (2024) y 13.280 € (16930606, feb-2025, a 395 días); la misma empresa tiene un abierto de asistente virtual (lic. 12021347). En el mismo órgano, los Puntos Violeta de la Magdalena también van por menor al umbral cada año (11263514, 12401046, 14551407)"),
    "14667311": (S, "encadenamiento_anual", "Junta Central Fallera: sonorización de Fallas a Megafonía Torres por menor todos los años: 12.607 € (9629034, 2021), 14.935,50 € (9667346, 2022), 14.935,50 € (2024), 14.720,50 € (18901530, feb-2025, a 380 días) + 11.419,90 € (18900950, abr-2025), 14.865 € (20110253, 2026): prestación recurrente sin licitar"),
    "15453529": (L, "puntual", "Plan provincial de drogodependencias (Creas Id Social); la empresa tuvo antes una guía (10964827, 2022) y un plan estratégico licitado (lic. 10441326): objetos distintos y años distintos"),
    "15924190": (L, "puntual", "Feria medieval de Mascarell 2024 (14.895 €) con la instalación eléctrica aparte (16259987, 6.219,80 €, obra); desde 2025 se licita como concesión (lic. 17963425): se corrigió"),
    "15952071": (S, "reparto_entre_empresas", "Castellón: asistencias técnicas sobre infraestructura verde y salud urbana para captar fondos europeos repartidas en 4 meses: este (persona física, 14.500 €), Tecnalia 14.950 € (16038087, 13 días después, prescripciones de la infraestructura verde, EDIL), Healthy Cities 5.000 € (16189141), Singular Green 7.937,60 € (16683109) y SEO 3.404,98 € (16652961): 45.792 €; objetos largos con Jaccard < 0,5"),
    "16373076": (S, "reparto_entre_empresas", "Carcaixent: tras una «memoria de desperfectos viales» (16363163, 12.750 €, 3-12-2024) se encargan en noviembre-diciembre de 2024 reparaciones de viales a cuatro empresas: este (Dayra Plus, 39.995,90 €), Flimits 16.450 € y 33.000 € (16371828, 16372675), Mediterránea de Construcciones 30.362,49 € (16311900), Serovial 10.000 € (16639447): ~130.000 € en obras de un mismo plan de reparación"),
    "17091203": (S, "servicio_continuo_troceado", "Chiva: asesoría jurídica permanente por menores de 8-12 meses al umbral, repartida entre despachos y entre dos órganos del Ayuntamiento: Noguera Abogados 14.900 € (16147136, oct-2024, 12 m), este (persona física, 14.900 €, 10 m, Urbanismo), Noguera 14.000 € (18472761, oct-2025, Secretaría, en la Concejalía de Contratación), asistencia jurídica urbanística 14.950 € (20005852, 12 m); «jurídico/jurídica» no casan en Jaccard"),
    "17919268": (L, "puntual", "Reparación de pistas de pádel (Pan-Man Sports, 14.209,17 €) más redes y vinilos de 1.086,40 € a la misma empresa (18038379) y 1.115,50 € a otra: el conjunto supera el umbral por 296 €, pero el complemento es menor y es un suministro; caso límite"),
    "20101846": (S, "reparto_entre_empresas", "Llaurí: la homologación modificativa de las Normas Subsidiarias se reparte en tres menores al umbral: documentación ambiental (Urbambiente, 14.800 €), asistencia jurídica urbanística (Vercher & Gil, 14.850 €, 20148127, 6 días después) y documentación arquitectónica y urbanística (Taller de Paisaje y Territorio, 14.900 €, 20794264): 44.550 €. Igual patrón en feb-2026 con la evaluación ambiental del PMIT (19063435, 19082450, 19092641: 41.970 € en 4 días)"),
}


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def escribir(con, m: pd.DataFrame) -> None:
    m = m.copy()
    m["num"] = m.id.str.rsplit("/", n=1).str[1]
    faltan = set(m.num) - set(CLASIF)
    if faltan:
        sys.exit(f"faltan clasificaciones: {sorted(faltan)}")
    m[["clase", "subcausa", "nota"]] = [CLASIF[k] for k in m.num]
    m["fecha_ref"] = m.fecha_ref.dt.date
    cols = ["id", "link", "estrato", "ambito", "periodo", "fecha_ref", "organo_nombre", "objeto",
            "tipo_contrato", "importe", "umbral", "clase", "subcausa", "nota"]
    m[cols].to_csv(SALIDA, index=False)
    print(m.clase.value_counts().to_string())
    cl = m[m.clase != "indeterminado"]
    k, n = (cl.clase == "señal_plausible").sum(), len(cl)
    print(f"precisión C4 (30): {k}/{n} = %.3f IC95 [%.3f, %.3f]" % wilson(k, n))
    prev = pd.read_csv(R + "data/raw/revisiones/reevaluacion_contratos.csv")
    c4 = {r[0] for r in con.execute("SELECT contrato_id FROM matices_contratos WHERE regla = 'C4'").fetchall()}
    # Las 15 anteriores que hoy llevan el matiz C4 (14 «legítimas» por defecto + 1 señal).
    prev = prev[(prev.indicador == "menor_cerca_umbral") & prev.id.isin(c4)]
    k2 = k + (prev.clase == "señal_plausible").sum()
    n2 = n + len(prev)
    print(f"con las {len(prev)} anteriores: {k2}/{n2} = %.3f IC95 [%.3f, %.3f]" % wilson(k2, n2))


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "csv"
    con = conectar()
    m = muestra(con)
    if modo == "muestra":
        print(m[["estrato", "id", "fecha_ref", "organo_nombre", "tipo_contrato", "importe", "umbral", "objeto"]].to_string())
    elif modo == "contexto":
        sel = sys.argv[2:]
        for _, c in m.iterrows():
            if not sel or c.id.rsplit("/", 1)[1] in sel:
                contexto(con, c)
    else:
        escribir(con, m)
