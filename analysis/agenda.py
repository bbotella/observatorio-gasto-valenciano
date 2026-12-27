"""Agenda de altos cargos (GVA Oberta) ↔ empresas ↔ contratos y subvenciones.

1. ``agenda_empresas``: actos de la agenda pública de los altos cargos cuyo título menciona
   a una empresa que ha contratado o recibido ayudas de la Generalitat (por su denominación
   sin forma jurídica, p. ej. «Reunión con Mercadona» → MERCADONA SA). Solo empresas con NIF
   de sociedad (A, B…) y nombres distintivos: se descartan denominaciones formadas solo por
   palabras comunes («SERVICIOS», «VALENCIA»…).
2. ``agenda_contratos``: contratos (REGCON) y ayudas (GVA Oberta) a esa empresa de un
   órgano de la **misma conselleria** en los 365 días siguientes a la reunión. Complementa al
   registro de grupos de interés (REGIA): muchas reuniones de la agenda no figuran en él.

Una reunión previa no implica ninguna irregularidad: reunirse con empresas es parte de la
gestión. La utilidad es reconstruir la secuencia reunión → adjudicación para revisarla,
sobre todo en contratos no competitivos (negociados, emergencias, menores).

Uso:  uv run python -m analysis.agenda
"""

from __future__ import annotations

import re
import unicodedata

import duckdb
import pandas as pd
from rapidfuzz import fuzz

from warehouse.build import connect

VENTANA_DIAS = 365
# Filtros tras la revisión fila a fila (docs/analisis/agenda_revision.md):
MIN_IMPORTE_NC = 3_000  # por debajo: líneas de pedido de catálogo (farmacia hospitalaria)
INICIO_DANA = "2024-10-29"
# Palabras que, delante de la denominación, designan otra sociedad del grupo o una entidad
# sin ánimo de lucro («Viajes El Corte Inglés», «Fundación…», «Cátedra Pfizer»).
PREFIJOS_OTRA = {"VIAJES", "FUNDACION", "CATEDRA"}
INSTITUCIONAL = (
    r"(?i)inaugura|visita|asiste|jornada|presentaci|desayuno|sesi[oó]n pr[aá]ctica|"
    r"entrevista|premio|c[aá]tedra"
)
FARMA = r"(?i)medicament|vacuna|principios? activos?"
MIN_IMPORTE_EMPRESA = 50_000
MAX_NGRAMA = 6
# Sociedades públicas o participadas por denominación (no son «empresas» a efectos de esto).
PUBLICAS = (
    "GENERALITAT|INSTITUTO VALENCIANO|INSTITUT VALENCIA|SOCIETAT VALENCIANA|"
    "SOCIEDAD VALENCIANA|AEROPUERTO|FIRA |FERIA |FERIA VALENCIA|MUNICIPAL|PROVINCIAL|"
    "CIUDAD DE LAS ARTES|CIRCUIT|CIRCUITO|VAERSA|ESTRATEGIES|RADIOTELEVISIO|"
    "MEDIA DE LA COMUNITAT|PARQUE TEMATICO|PROYECTOS TEMATICOS|PLAN CABANYAL|CIEGSA|EMPRESA MIXTA"
)
FREC_TITULOS = 0.002  # palabras en más del 0,2 % de los títulos: comunes
MIN_PERSONAS_APELLIDO = 150  # apellidos frecuentes en el BORME
FORMAS = re.compile(
    r"\b(S\s?L\s?U|S\s?A\s?U|S\s?L\s?P|S\s?L|S\s?A|S\s?COOP(\s?V)?|SOCIEDAD (LIMITADA|ANONIMA)"
    r"( UNIPERSONAL| LABORAL| PROFESIONAL)?|UNIPERSONAL|SOCIEDAD COOPERATIVA( VALENCIANA)?|"
    r"COOPERATIVA V|S\s?COOP\s?V|EN LIQUIDACION|SME|MP|UTE|LEY \d+ \d+)\b"
)
COMUNES = set(
    """SERVICIOS SERVICIO GRUPO VALENCIA VALENCIANA VALENCIANO VALENCIANAS VALENCIANOS ALICANTE
    CASTELLON
    ESPANA ESPANOLA IBERICA MEDITERRANEO MEDITERRANEA LEVANTE COMUNIDAD COMUNITAT CONSTRUCCIONES
    OBRAS PROYECTOS INGENIERIA SOLUCIONES SISTEMAS GESTION TECNOLOGIA TECNOLOGIAS INSTALACIONES
    MANTENIMIENTO LIMPIEZA SEGURIDAD CONSULTORIA ASOCIADOS INTEGRAL INTEGRALES GENERAL GENERALES
    DESARROLLO TRANSPORTES TRANSPORTE SALUD SOCIAL SOCIALES MEDIO AMBIENTE AMBIENTAL ENERGIA
    INNOVACION EDUCACION FORMACION CULTURA DEPORTE TURISMO COMUNICACION DE DEL LA LAS LOS EL Y
    I E EN PARA AL CENTRO EMPRESA EMPRESAS NUEVA NUEVO GLOBAL INTERNACIONAL NACIONAL""".split()
)


def norm(s: str | None) -> str:
    s = s if isinstance(s, str) else ""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def nucleo(nombre: str, comunes: set[str] = COMUNES) -> str | None:
    """Denominación sin forma jurídica; None si no tiene ninguna palabra distintiva."""
    n = norm(FORMAS.sub(" ", norm(nombre)))
    n = re.sub(r"\s+", " ", n).strip()
    palabras = n.split()
    distintivas = [p for p in palabras if p not in comunes and not p.isdigit() and len(p) > 2]
    if not distintivas:
        return None
    if len(palabras) == 1 and len(palabras[0]) < 6:
        return None
    return n


def palabras_comunes(con: duckdb.DuckDBPyConnection) -> set[str]:
    """Palabras frecuentes en los títulos de la agenda, apellidos frecuentes en el BORME y
    nombres de municipios: no sirven para identificar una empresa."""
    comunes = set(COMUNES)
    titulos = [r[0] for r in con.execute("SELECT titulo FROM agenda_altos_cargos").fetchall()]
    df: dict[str, int] = {}
    for t in titulos:
        for w in set(norm(t).split()):
            df[w] = df.get(w, 0) + 1
    comunes |= {w for w, n in df.items() if n > FREC_TITULOS * len(titulos)}
    for (w,) in con.execute(
        f"""SELECT w FROM (
              SELECT unnest(string_split(regexp_replace(upper(strip_accents(nombre)),
                                                        '[^A-Z ]', '', 'g'), ' ')) AS w,
                     nombre
              FROM (SELECT DISTINCT nombre FROM borme_cargos))
            WHERE length(w) > 2 GROUP BY w
            HAVING count(DISTINCT nombre) >= {MIN_PERSONAS_APELLIDO}"""
    ).fetchall():
        comunes.add(w)
    for (m,) in con.execute("SELECT nombre FROM entidades").fetchall():
        comunes |= set(norm(m).split())
    return comunes


def ngramas(texto: str) -> set[str]:
    p = norm(texto).split()
    return {" ".join(p[i : i + k]) for k in range(1, MAX_NGRAMA + 1) for i in range(len(p) - k + 1)}


def mencion_dudosa(titulo: str, mencion: str) -> bool:
    """La denominación aparece en minúsculas (sustantivo común: «visita obras dragados») o
    tras un prefijo que designa otra entidad («Viajes El Corte Inglés»)."""
    t = unicodedata.normalize("NFKD", titulo or "").encode("ascii", "ignore").decode()
    patron = r"[^A-Za-z0-9]*".join(map(re.escape, mencion.split()))
    m = re.search(patron, t, flags=re.IGNORECASE)
    if not m:
        return False
    if m.group(0).islower():
        return True
    previa = re.findall(r"[A-Za-z]+", t[: m.start()])
    return bool(previa) and previa[-1].upper() in PREFIJOS_OTRA


def empresas(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    df = con.execute(
        f"""
        WITH g AS (
            SELECT adjudicatario_nif AS nif, adjudicatario_nombre AS nombre,
                   importe_atribuible AS importe
            FROM regcon_por_proveedor WHERE adjudicatario_nif IS NOT NULL
            UNION ALL
            SELECT beneficiario_nif, beneficiario_nombre, importe FROM subvenciones_gva
            WHERE NOT coalesce(persona_fisica, FALSE) AND beneficiario_nif IS NOT NULL)
        SELECT nif, mode(nombre) AS nombre, sum(importe) AS importe
        FROM g WHERE regexp_matches(nif, '^[AB][0-9]{{8}}$')
          AND NOT regexp_matches(upper(strip_accents(nombre)), '{PUBLICAS}')
        GROUP BY nif HAVING sum(importe) >= {MIN_IMPORTE_EMPRESA}"""
    ).df()
    comunes = palabras_comunes(con)
    df["nucleo"] = df["nombre"].map(lambda n: nucleo(n, comunes))
    df = df.dropna(subset=["nucleo"])
    # un núcleo compartido por varias empresas es ambiguo: fuera
    rep = df["nucleo"].value_counts()
    return df[df["nucleo"].map(rep) == 1]


def build(con: duckdb.DuckDBPyConnection) -> None:
    emp = empresas(con)
    por_nucleo = dict(zip(emp["nucleo"], emp["nif"], strict=True))
    nombre = dict(zip(emp["nif"], emp["nombre"], strict=True))
    ag = con.execute(
        "SELECT id, fecha, titular, cargo, conselleria_entidad, titulo FROM agenda_altos_cargos"
    ).df()
    filas = []
    for r in ag.itertuples():
        for g in ngramas(r.titulo) & por_nucleo.keys():
            if mencion_dudosa(r.titulo, g):
                continue
            nif = por_nucleo[g]
            filas.append(
                {
                    "acto_id": r.id,
                    "fecha": r.fecha,
                    "titular": r.titular,
                    "cargo": r.cargo,
                    "conselleria": r.conselleria_entidad,
                    "titulo": r.titulo,
                    "nif": nif,
                    "empresa": nombre[nif],
                    "mencion": g,
                }
            )
    ae = pd.DataFrame(filas)
    # si un título menciona un núcleo contenido en otro más largo, se queda el largo
    if len(ae):
        ae["_l"] = ae["mencion"].str.len()
        ae = ae.sort_values("_l", ascending=False).drop_duplicates(["acto_id", "nif"])
        ae = ae.drop(columns="_l")
    con.register("_ae", ae)
    con.execute("CREATE OR REPLACE TABLE agenda_empresas AS SELECT * FROM _ae")
    con.unregister("_ae")

    # Gasto posterior de la misma conselleria (nombre parecido, sin tildes).
    gasto = con.execute(
        """
        SELECT 'contrato' AS tipo, r.registro_id AS id, r.adjudicatario_nif AS nif, r.organo,
               r.unidad, r.fecha_adjudicacion::DATE AS fecha, r.importe_atribuible AS importe,
               r.procedimiento, r.tipo_tramitacion, r.objeto
        FROM regcon_por_proveedor r
        WHERE r.adjudicatario_nif IN (SELECT DISTINCT nif FROM agenda_empresas)
        UNION ALL
        SELECT 'subvencion', NULL, s.beneficiario_nif, s.conselleria, s.concedente,
               s.fecha_concesion, s.importe, s.tipo_concesion, NULL, s.convocatoria
        FROM subvenciones_gva s
        WHERE s.beneficiario_nif IN (SELECT DISTINCT nif FROM agenda_empresas)"""
    ).df()
    if gasto.empty or ae.empty:
        con.execute("CREATE OR REPLACE TABLE agenda_contratos AS SELECT * FROM agenda_empresas")
        return
    m = ae.merge(gasto, on="nif", suffixes=("_acto", ""))
    m = m[(m["fecha"] >= m["fecha_acto"])
          & ((m["fecha"] - m["fecha_acto"]).dt.days <= VENTANA_DIAS)]  # fmt: skip
    m = m[[
        fuzz.token_set_ratio(norm(a), norm(b)) >= 80
        for a, b in zip(m["conselleria"], m["organo"], strict=True)
    ]]  # fmt: skip
    m["dias"] = (m["fecha"] - m["fecha_acto"]).dt.days
    m["no_competitivo"] = m["procedimiento"].fillna("").str.contains(
        "(?i)negociado|directa|emergencia|menor"
    ) | m["tipo_tramitacion"].fillna("").str.contains("(?i)emergencia")
    m["contexto"] = contexto(m)
    con.register("_m", m)
    con.execute("CREATE OR REPLACE TABLE agenda_contratos AS SELECT * FROM _m")
    con.unregister("_m")


def contexto(m: pd.DataFrame) -> pd.Series:
    """Explicación alternativa probable de la secuencia acto → contrato (no la descarta)."""
    proc = m["procedimiento"].fillna("")
    emerg = proc.str.contains("(?i)emergencia") | m["tipo_tramitacion"].fillna("").str.contains(
        "(?i)emergencia"
    )
    reglas = [
        (proc.str.contains("(?i)negociado") & m["objeto"].fillna("").str.contains(FARMA),
         "Medicamento o vacuna con un solo proveedor"),
        (emerg & (m["fecha_acto"] < pd.Timestamp(INICIO_DANA)),
         "Emergencia; el acto es anterior a la DANA"),
        (m["titulo"].fillna("").str.contains(INSTITUCIONAL),
         "Acto institucional (visita, inauguración, jornada…)"),
    ]  # fmt: skip
    out = pd.Series([None] * len(m), index=m.index, dtype=object)
    for cond, texto in reversed(reglas):
        out = out.mask(cond, texto)
    return out


def main() -> None:
    with connect() as con:
        hay = con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'agenda_altos_cargos'"
        ).fetchone()[0]
        if not hay:
            # datos de la descarga manual de GVA Oberta: no están en GitHub Actions; se
            # conservan los resultados ya publicados
            print("  (sin agenda_altos_cargos: descarga manual de GVA Oberta no disponible)")
            return
        build(con)
        print(
            con.sql(
                """SELECT count(*) actos_con_empresa, count(DISTINCT nif) empresas
                   FROM agenda_empresas"""
            )
        )
        print(
            con.sql(
                """SELECT tipo, no_competitivo, count(DISTINCT acto_id) reuniones,
                          count(DISTINCT nif) empresas, count(*) n,
                          round(sum(importe)/1e6, 1) meur
                   FROM agenda_contratos GROUP BY ALL ORDER BY ALL"""
            )
        )


if __name__ == "__main__":
    main()
