"""Correspondencia entre órganos de la Generalitat en la BDNS y en la contratación.

La BDNS identifica al concedente por ``nivel3`` (casi siempre una secretaría autonómica, una
dirección general o un organismo: «SECRETARÍA AUTONÓMICA DE CULTURA Y DEPORTE», «TURISME
COMUNITAT VALENCIANA»); PLACSP y REGCON, por el nombre del órgano de contratación («Gerencia
de Ferrocarrils de la Generalitat Valenciana», «Conselleria de Educación, Cultura y
Deporte») y, en PLACSP, su NIF. Para saber si una subvención y un contrato son «del mismo
organismo» se asigna a cada nombre un conjunto de **claves**:

- **Entidades con personalidad jurídica propia** (FGV, IVACE, Labora, Turisme, IVF, AVFGA,
  AVI, IVC, IVAJ, AVSRE...): una clave propia, por el NIF del órgano en PLACSP o por el
  nombre (en castellano o valenciano). En PLACSP, un órgano con NIF propio que no está en la
  lista recibe la clave ``NIF:<nif>``: es otra entidad (fundación, sociedad o consorcio) y
  nunca coincide con una consellería.
- **Administración de la Generalitat** (NIF S4611001A o sin NIF): una clave por **área** de
  gobierno según las palabras del nombre (educación, sanidad, agricultura, vivienda...). Las
  consellerias cambian de nombre y de reparto de competencias en cada legislatura
  («Conselleria de Educación, Cultura y Deporte», «Conselleria de Educación, Universidades y
  Empleo»): un nombre compuesto recibe varias áreas y dos nombres son del mismo organismo si
  comparten alguna. Es una aproximación: dos consellerias distintas de legislaturas distintas
  que compartan un área cuentan como el mismo organismo.

Los nombres se normalizan (minúsculas, sin tildes ni apóstrofos) y las reglas recogen las
formas castellana y valenciana. «Vicepresidencia primera y Conselleria de...» no cuenta como
Presidencia. Un nombre sin ninguna clave recibe ``GVA:sin_area``, que no coincide con nada.

Uso: ``build(con)`` crea la tabla ``organismos_gva`` (fuente, nombre, nif, clave), una fila
por nombre y clave, a partir de ``subvenciones``, ``contratos`` y ``contratos_regcon``.
"""

from __future__ import annotations

import re
import unicodedata

import duckdb

NIF_GENERALITAT = "S4611001A"
SIN_AREA = "GVA:sin_area"

# Entidades con personalidad propia: clave, NIF conocidos en PLACSP, patrón del nombre.
ENTIDADES: list[tuple[str, tuple[str, ...], str]] = [
    ("FGV", ("Q9650001B",), r"ferrocarrils de la generalitat|\bfgv\b"),
    ("IVACE", ("Q4640001F",), r"competitividad empresarial|competitivitat empresarial|\bivace\b"),
    (
        "LABORA",
        ("Q4601048D",),
        r"\blabora\b|servicio valenciano de empleo|servei valencia d.ocupacio"
        r"|^direccion general de (empleo y formacion|planificacion y servicios)$",
    ),
    ("TURISME", ("Q9655770G",), r"^turisme comunitat valenciana|presidencia de turisme"),
    ("IVF", ("Q9650010C",), r"institut valencia de finances|instituto valenciano de finanzas"),
    (
        "AVFGA",
        ("Q4601136G",),
        r"fomento y garantia agraria|foment i garantia agraria|\bavfga\b",
    ),
    ("AVI", ("Q0300865C",), r"agencia valenciana de la innovaci|agencia valenciana d.innovaci"),
    ("IVC", ("Q9655132J",), r"institut valencia de cultura|instituto valenciano de cultura"),
    (
        "IVAJ",
        ("Q9650007I",),
        r"institut valencia de la joventut|\bivaj\b|instituto valenciano de la juventud",
    ),  # noqa: E501
    (
        "AVSRE",
        ("Q4601436A",),
        r"seguridad y respuesta[s]? a las emergencias|seguretat i resposta|\bavsre\b",
    ),
    ("ATMV", ("Q4601440C",), r"autoridad de transporte metropolitano|autoritat de transport"),
    ("IVAM", ("Q9655140C", "Q9655740C"), r"art modern|\bivam\b"),
    ("EVHA", ("Q4601105B",), r"entidad valenciana de vivienda|entitat valenciana d.habitatge"),
    ("EPSAR", ("Q9650012I",), r"saneamiento de aguas residuales|\bepsar\b"),
    ("IVIA", ("Q9650009E",), r"investigaciones agrarias|investigacions agraries|\bivia\b"),
    ("IVASS", ("Q4601042G",), r"\bivass\b|atencion social.sanitaria"),
    (
        "INVASSAT",
        ("Q4601139A",),
        r"seguridad y salud en el trabajo|seguretat i salut en el treball|invassat",
    ),  # noqa: E501
    ("ICV", ("Q9650037F",), r"cartografic|cartografico valenciano"),
    ("CVC", ("S9600002A",), r"consell valencia de cultura"),
    ("CACV", ("Q1200471I",), r"consell de l.audiovisual|consell del audiovisual"),
    ("CONSORCI_HORTA", ("S4600328A",), r"consell de l.horta"),
    ("ATV", ("Q4601395I",), r"agencia tributaria valenciana|administracion tributaria|\bivat\b"),
    ("CVMC", ("Q4601414H", "A98907975"), r"mitjans de comunicacio"),
    ("IVCR", ("Q4601479A",), r"conservacio, restauracio|ivcr"),
]

# Áreas de gobierno de la administración de la Generalitat (consellerias y sus órganos).
AREAS: list[tuple[str, str]] = [
    ("PRESIDENCIA", r"\bpresiden(cia|t|te|tes)\b|gabinete del president|\bpresidencia\b"
     r"|relaciones institucionales|relacions institucionals|cohesion territorial"
     r"|politica institucional|promocion institucional|union europea|relaciones externas"
     r"|comunicacion\b|comisionado para la recuperacion|analisis, estudios"),
    ("HACIENDA", r"hacienda|hisenda|financiacion|finanzas|tributari|modelo economico"
     r"|tecnologias de la informacion|tributos|fondos europeos|intervencion general"),
    ("ECONOMIA", r"\beconomia\b|sectores productivos|sectors productius|recuperacion economica"),
    ("ADMIN_PUBLICA", r"administracion publica|administracio publica|funcion publica"
     r"|funcio publica|reformas democraticas"),
    ("JUSTICIA", r"justicia|victimas|autogobierno"),
    ("INTERIOR", r"\binterior\b|emergencias?\b(?! climatica)|seguridad y emergencias"),
    ("EDUCACION", r"educaci|formacion profesional(?! para el empleo)|infraestructuras educativas"),
    ("UNIVERSIDADES", r"universi"),
    ("CULTURA", r"cultur|patrimonio|libro, archivos|\blibro\b"),
    ("DEPORTE", r"deport|\besport"),
    ("SANIDAD", r"sanidad|sanitat|\bsalud\b|\bsalut\b|sanitari|hospital|transfusion"),
    ("SERVICIOS_SOCIALES", r"servicios sociales|serveis socials|politicas inclusivas"
     r"|politiques inclusives|igualdad|igualtat|familia|infancia|diversidad|inclusi"
     r"|sociosanitari|dependencia|\bmayores\b|bienestar social"),
    ("VIVIENDA", r"vivienda|habitatge|arquitectura bioclimatica"),
    ("TERRITORIO", r"obras publicas|obres publiques|infraestructura|infraestructures"
     r"|territori|urbanismo|paisaje|vertebracion|movilidad|mobilitat|transporte"),
    ("MEDIO_AMBIENTE", r"medio ambiente|medi ambient|medio natural|ambiental"
     r"|cambio climatico|emergencia climatica|emergencias climaticas|transicion ecologica"
     r"|\bagua\b|incendios forestales|sostenibilidad energetica"),
    ("AGRICULTURA", r"agricultur|ganader|\bpesca\b|desarrollo rural|agrari|agroalimentari"
     r"|politica agraria"),
    ("INDUSTRIA", r"industria|comercio|comerc\b|consumo|energ"),
    ("INNOVACION", r"innovaci|\bciencia|sociedad digital|investigacion|brecha digital"),
    ("TURISMO", r"turism"),
    ("EMPLEO", r"empleo|ocupacio|\btrabajo\b|\btreball\b"),
    ("PARTICIPACION", r"participaci|transparencia|cooperacion|calidad democratica"),
    ("JUVENTUD", r"juventud|joventut"),
]  # fmt: skip

# Otras entidades del sector público (fundaciones, sociedades, consorcios, agencias...) que no
# tienen regla propia: clave por su nombre. En PLACSP se usa el NIF.
RE_OTRA_ENTIDAD = re.compile(
    r"\bfundaci|\bsociedad\b|\bsocietat\b|\bs\.? ?a\.?u?\b|\bs\.?l\.?u?\b|consorci|patronat"
    r"|\bagencia\b|\binstitut|entidad publica|entidad urbanistica|\bentitat\b|sindicatura"
    r"|\bsindic\b|corporaci|centro de artesania|aeropuerto|ciutat de les arts|consell juridic"
    r"|comite economic|reciclatge|\bempresa\b"
)

_ENTIDADES = [(k, set(nifs), re.compile(p)) for k, nifs, p in ENTIDADES]
_AREAS = [(k, re.compile(p)) for k, p in AREAS]
_NIF_ENTIDAD = {n: k for k, nifs, _ in _ENTIDADES for n in nifs}


def normaliza(nombre: str | None) -> str:
    """Minúsculas, sin tildes, apóstrofos ni puntos volados; espacios simples."""
    if not nombre:
        return ""
    s = unicodedata.normalize("NFKD", nombre)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[’'`´·]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def claves(nombre: str | None, nif: str | None = None) -> list[str]:
    """Claves de organismo de un órgano de la Generalitat (ver el docstring del módulo)."""
    nif = (nif or "").strip().upper() or None
    if nif in _NIF_ENTIDAD:
        return [_NIF_ENTIDAD[nif]]
    # REGCON: «ÓRGANO — Unidad de contratación»; la unidad no identifica al organismo.
    n = normaliza((nombre or "").split(" — ")[0])
    for k, _, patron in _ENTIDADES:
        if patron.search(n):
            return [k]
    if nif and nif != NIF_GENERALITAT:
        return [f"NIF:{nif}"]
    if not nif and RE_OTRA_ENTIDAD.search(n):
        return ["NOM:" + n]
    # «Vicepresidencia segunda y Conselleria de...», «Vicepresidente tercero y Conseller...»
    n = re.sub(r"vicepresiden\w*( (primera|primero|segunda|segundo|tercera|tercero))?", " ", n)
    encontradas = [k for k, patron in _AREAS if patron.search(n)]
    return encontradas or [SIN_AREA]


def _tiene(con: duckdb.DuckDBPyConnection, tabla: str) -> bool:
    return bool(
        con.execute(
            """SELECT count(*) FROM (SELECT table_name AS t FROM duckdb_tables()
                                     UNION ALL SELECT view_name FROM duckdb_views())
               WHERE t = ?""",
            [tabla],
        ).fetchone()[0]
    )


def build(con: duckdb.DuckDBPyConnection) -> None:
    """Tabla ``organismos_gva``: (fuente, nombre, nif, clave), una fila por clave."""
    origenes = []
    if _tiene(con, "subvenciones"):
        origenes.append(
            """SELECT DISTINCT 'bdns' AS fuente, coalesce(nivel3, nivel2) AS nombre,
                      NULL::VARCHAR AS nif
               FROM subvenciones WHERE administracion = 'GVA'"""
        )
    if _tiene(con, "contratos"):
        origenes.append(
            """SELECT DISTINCT 'placsp', organo_nombre, organo_nif
               FROM contratos WHERE administracion = 'GVA'"""
        )
    if _tiene(con, "contratos_regcon"):
        origenes.append(
            """SELECT DISTINCT 'regcon', organo_nombre, NULL::VARCHAR
               FROM contratos_regcon WHERE administracion = 'GVA'"""
        )
    filas = []
    for fuente, nombre, nif in con.execute(" UNION ".join(origenes)).fetchall() if origenes else []:
        for k in claves(nombre, nif):
            filas.append((fuente, nombre, nif, k))
    con.execute(
        """CREATE OR REPLACE TABLE organismos_gva (
             fuente VARCHAR, nombre VARCHAR, nif VARCHAR, clave VARCHAR)"""
    )
    if filas:
        con.executemany("INSERT INTO organismos_gva VALUES (?, ?, ?, ?)", filas)
