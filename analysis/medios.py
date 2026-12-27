"""Financiación pública de los medios de comunicación.

La administración paga a los medios por dos vías:

1. **Publicidad institucional** mediante contratos (PLACSP): servicios de publicidad, inserción
   de anuncios, cuñas, campañas y patrocinios. La Generalitat, las diputaciones y los grandes
   ayuntamientos compran el espacio a una **agencia de medios** (Zenith, Havas…): el contrato
   no dice qué medio recibe el dinero. Ese reparto está en el informe anual de publicidad
   institucional (Ley 12/2018 de la Generalitat), que no es un dato abierto. Los ayuntamientos
   pequeños contratan directamente con los medios locales, casi siempre con menores.
2. **Ayudas** (BDNS, desde 2022): la línea de ayudas a medios en valenciano, convenios y
   subvenciones directas.

Tablas:

- ``medios_contratos``: contratos de publicidad y difusión (CPV o objeto) y contratos con
  medios o agencias, con el tipo de receptor (``agencia``, ``medio`` u ``otro``) y las alertas
  de los indicadores de contratos (fraccionamiento, menores cerca del umbral…).
- ``medios_ayudas``: ayudas a medios y convocatorias dirigidas a medios.
- ``medios_receptores_anual``: por receptor, ámbito y año, importe de contratos y ayudas.
- ``medios_cambio_gobierno``: Generalitat, publicidad por receptor antes (jul-2019 a jun-2023)
  y después (desde jul-2023) del cambio de gobierno, en media anual y en cuota.
- ``medios_ayudas_convocatorias``: ayudas a medios en valenciano por convocatoria y medio.
- ``medios_mensual``: publicidad por ámbito y mes (para ver las elecciones).
- ``medios_periodo_electoral``: contratos de publicidad fechados entre la convocatoria y el
  día de una elección (LOREG art. 50.2 prohíbe las campañas institucionales en ese periodo,
  salvo excepciones). La fecha es la de adjudicación o formalización, no la de emisión.
- ``medios_concentracion``: por ámbito y año, cuota del primer receptor y del primer grupo
  de comunicación (empresas vinculadas en el BORME) e índice de Herfindahl.

Uso:  uv run python -m analysis.medios
"""

from __future__ import annotations

import re

import duckdb
import pandas as pd

from analysis import redes
from analysis.indicadores import empresas
from warehouse.build import connect

INICIO = "2019-01-01"
CAMBIO = "2023-07-01"  # investidura del Consell tras el 28-5-2023
BASE_DESDE = "2019-07-01"

# CPV de publicidad y radio-televisión. Se dejan fuera diseño gráfico (79822500), estudios de
# mercado (7931), consultoría (7941) y atención al cliente (7934230x), que no pagan espacio
# en medios.
CPV_PUBLICIDAD = ("79340", "79341", "793422", "9221", "9222")
RE_OBJETO = (
    r"(?i)publicidad institucional|publicitat institucional|"
    r"\binserci[oó]n (de )?(anuncios|publicidad|publicitaria|en (prensa|medios|radio|diarios))|"
    r"\banuncios? (en|de) (prensa|radio|televisi|medios|peri[oó]dic|diarios)|\bcu[ñn]as\b|"
    r"campa[ñn]a (de |institucional )?(publici|comunicaci[oó]n|difusi)|"
    r"difusi[oó]n (en|a trav[eé]s de) (los )?medios|espacios publicitarios|"
    r"planificaci[oó]n (estrat[eé]gica )?(y compra )?de (los )?medios|compra de (espacios|medios)|"
    r"plan de medios|agencia de medios|publicitat\b|servicios? de publicidad|"
    r"publicidad (en|de la|del|para|y difusi|y promo|institucional|exterior|en medios|"
    r"municipal|turística|de campa)|"
    r"patrocinio (informativo|en radio|en televisi)|suscripci[oó]n.{0,30}(prensa|diarios?\b)"
)
# Excluye objetos que contienen las palabras de RE_OBJETO sin ser publicidad.
RE_OBJETO_NO = (
    r"(?i)\bvacun|empresas? de inserci|inserci[oó]n (laboral|social|sociolaboral)|"
    r"reinserci|mobiliario urbano|marquesinas|soportes publicitarios en"
)
# Objeto de los contratos de agencia de medios (compra de espacio).
RE_OBJETO_AGENCIA = (
    r"(?i)agencia de medios|planificaci[oó]n (estrat[eé]gica )?(y compra )?de (los )?medios|"
    r"compra de (espacios|medios)|contrat(aci[oó]n|ar|en) (de )?espacios publicitarios|"
    r"plan de medios"
)
# Objeto de los contratos con medios sin CPV de publicidad que sí son difusión pagada.
RE_OBJETO_MEDIO = (
    r"(?i)publici|anunci|difusi|cobertura|patrocin|suscripci|espacio|retransmisi|emisi|"
    r"campa[ñn]a|especial|reportaje|promoci|programa (de radio|de televisi|radiof|televis)|"
    r"comunicaci[oó]n|informaci[oó]n municipal|bolet[ií]n|revista"
)

RE_AGENCIA = (
    r"(?i)ZENITH|HAVAS MEDIA|ZOSMA|EQUMEDIA|MEDIA DIAMOND|IRISMEDIA|ARENA MEDIA|PHD MEDIA|"
    r"\bOMD\b|INITIATIVE MEDIA|WAVEMAKER|MINDSHARE|\bCARAT\b|DENTSU|UNIVERSAL MCCANN|MEDIAPLUS|"
    r"PUBLICIS|STARCOM|SPARK FOUNDRY|AGENCIA DE MEDIOS|CENTRAL DE MEDIOS|MEDIA PLANNING|"
    r"MEDIA CA[ÑN]A|ADSPLANNING|T2O ADMEDIA|INFINITY MEDIA|WESTERN DYNAMICS|MDOSB"
)
RE_EXTERIOR = (
    r"(?i)CLEAR CHANNEL|EXTERION|JCDECAUX|JC DECAUX|IBERIAN PIC|MEDITERR[AÁ]NEA DE MEDIOS|"
    r"CEMUSA|BILLBOARD|VALLAS PUBLICITARIAS"
)
RE_MEDIO = (
    r"(?i)PRENSA|PREMSA|PERI[OÓ]DIC|\bDIARIO\b|\bDIARI\b|RADIO|R[AÀ]DIO|RADIODIFUS|TELEVISI|"
    r"\bTV\b|\bT\.V\.|UNIPREX|ATRESMEDIA|MEDIASET|CADENA SER|PRISA|VOCENTO|"
    r"NOTICIAS|NOTICIES|INTERVALENCIA|PRIME TV|MITJANS DE COMUNICACI|MEDIOS DE COMUNICACI|"
    r"COMUNICACIONS DELS PORTS|VALENCIA EXTRA|PROMOCIONES Y EDICIONES CULTURALES|"
    r"FEDERICO DOMENECH|EDITORIAL PRENSA|PUBLICACIONES|REVISTA|GACETA|CR[OÓ]NICA|MAGAZINE|"
    r"HERALDO|ONDA (CERO|MEDITERR|REGIONAL|VALENCIANA|LOCAL|MUNICIPAL)|EMISORA|"
    r"EDICIONES DIGITALES|DIGITAL MEDIA|MEDIA GROUP|GRUPO DE COMUNICACI|COMUNICACI[OÓ] LOCAL"
)
RE_NO_MEDIO = (
    r"(?i)RADIOL[OÓ]G|RADIOMET|RADIO ?TAXI|RADIOTERAP|RADIOFARM|RADIOFREC|RADIOCOMUNICAC|"
    r"RADIOPROTEC|RADIODIAGN|RADIOF[IÍ]SIC|TELECOMUNICAC|TELEF[OÓ]NICA|TELEVIGIL|TELEASIST|"
    r"TELEMATIC|TELECONTROL|TELEGEST|TELECOM|TELEGRAF|TELEDETEC|TELEDOCUM|HAVAS MEDIA"
)


def tipo_receptor(nombre: str | None) -> str:
    """``agencia`` (agencia de medios), ``exterior`` (vallas, mobiliario urbano), ``medio``
    (prensa, radio, televisión, digitales) u ``otro`` (creatividad, eventos, aerolíneas…).
    ``contratos`` marca además como ``patrocinio`` los «otros» cuyo objeto es un patrocinio."""
    if not nombre:
        return "otro"
    if re.search(RE_AGENCIA, nombre):
        return "agencia"
    if re.search(RE_EXTERIOR, nombre):
        return "exterior"
    if re.search(RE_MEDIO, nombre) and not re.search(RE_NO_MEDIO, nombre):
        return "medio"
    return "otro"


def _sin_duplicados(p: pd.DataFrame, r: pd.DataFrame) -> pd.DataFrame:
    """Quita de PLACSP los contratos autonómicos que también están en el REGCON: mismo NIF
    de adjudicatario, mismo importe redondeado y fechas a menos de ``DIAS_DUPLICADO``."""
    a = p[p["ambito"].eq("autonomica")].reset_index()
    a = a.assign(k=a["nif"].astype(str) + "|" + a["importe"].round(0).astype(str))
    b = r.assign(k=r["nif"].astype(str) + "|" + r["importe"].round(0).astype(str))[["k", "fecha"]]
    m = a[["index", "k", "fecha"]].merge(b, on="k", suffixes=("", "_r"))
    dias = (pd.to_datetime(m["fecha"]) - pd.to_datetime(m["fecha_r"])).dt.days.abs()
    dup = set(m.loc[dias <= DIAS_DUPLICADO, "index"])
    return p[~p.index.isin(dup)]


def _contiene(serie: pd.Series, patron: str) -> pd.Series:
    r = re.compile(patron)
    return serie.fillna("").map(lambda x: bool(r.search(x)))


def _sql_lista(xs) -> str:
    return " OR ".join(f"starts_with(coalesce(c.cpv_principal, ''), '{p}')" for p in xs)


DIAS_DUPLICADO = 90  # mismo contrato en PLACSP y REGCON: fechas distintas hasta 3 meses


def _regcon(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Contratos del Registro de Contratos de la Generalitat (REGCON), una fila por lote."""
    cpv = " OR ".join(f"starts_with(coalesce(codigo_cpv, ''), '{p}')" for p in CPV_PUBLICIDAD)
    return con.execute(
        f"""SELECT 'regcon:' || registro_id || ':' || row_number() OVER
                     (PARTITION BY registro_id ORDER BY concepto) AS contrato_id,
                   coalesce(fecha_adjudicacion, fecha_formalizacion)::DATE AS fecha,
                   year(coalesce(fecha_adjudicacion, fecha_formalizacion)) AS anio,
                   'autonomica' AS ambito, 'GVA' AS administracion, organo, NULL AS organo_nif,
                   coalesce(objeto || CASE WHEN numero_de_lotes > 1 THEN ' — ' || concepto
                                           ELSE '' END, concepto) AS objeto,
                   CASE WHEN clase_de_contrato LIKE 'Menor%' THEN 'menores'
                        ELSE 'licitaciones' END AS feed,
                   procedimiento, codigo_cpv AS cpv_principal, adjudicatario_nif AS nif,
                   adjudicatario_nombre AS receptor,
                   -- imp_adjud_sin_iva es el total del contrato, repetido en cada lote
                   coalesce(importe_lote_sin_iva, imp_adjud_sin_iva) AS importe,
                   coalesce(url_licitacion, url_placsp) AS link,
                   ({cpv}) AS cpv_publicidad,
                   regexp_matches(regexp_replace(coalesce(objeto, '') || ' ' ||
                                                 coalesce(concepto, ''),
                                                 '(?i)sin publicidad', ''), '{RE_OBJETO}')
                     AS objeto_publicidad
            FROM regcon
            WHERE coalesce(fecha_adjudicacion, fecha_formalizacion)
                  BETWEEN DATE '{INICIO}' AND current_date
              AND adjudicatario_nombre IS NOT NULL"""
    ).df()


def contratos(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Contratos de publicidad, una fila por contrato (o lote) y adjudicatario. Fuentes: PLACSP
    para todas las administraciones y el REGCON para la Generalitat; de PLACSP se quitan los
    contratos autonómicos que ya están en el REGCON (mismo adjudicatario e importe en 90
    días)."""
    d = con.execute(
        f"""
        WITH r AS (SELECT contrato_id, adjudicatario_nif AS nif, sum(importe_sin_iva) AS imp
                   FROM resultados WHERE adjudicatario_nif IS NOT NULL GROUP BY 1, 2),
        a AS (SELECT contrato_id, adjudicatario_nif AS nif,
                     any_value(adjudicatario_nombre) AS receptor
              FROM adjudicaciones GROUP BY 1, 2),
        n AS (SELECT contrato_id, count(*) AS n_adj FROM a GROUP BY 1)
        SELECT c.id AS contrato_id, c.fecha_ref::DATE AS fecha, year(c.fecha_ref) AS anio,
               c.ambito, c.administracion, c.organo_nombre AS organo, c.organo_nif,
               c.objeto, c.feed, c.procedimiento, c.cpv_principal, a.nif, a.receptor,
               coalesce(r.imp, c.importe_adjudicacion_sin_iva / n.n_adj) AS importe,
               c.link,
               ({_sql_lista(CPV_PUBLICIDAD)}) AS cpv_publicidad,
               -- «negociado sin publicidad» no es publicidad
               regexp_matches(regexp_replace(coalesce(c.objeto, ''), '(?i)sin publicidad', ''),
                              '{RE_OBJETO}')
                 AND NOT regexp_matches(coalesce(c.objeto, ''), '{RE_OBJETO_NO}')
                 AS objeto_publicidad
        FROM contratos c JOIN a ON a.contrato_id = c.id JOIN n ON n.contrato_id = c.id
        LEFT JOIN r ON r.contrato_id = c.id AND r.nif = a.nif
        WHERE c.fecha_ref BETWEEN DATE '{INICIO}' AND current_date
        """
    ).df()
    d["fuente"] = "placsp"
    if _existe(con, "regcon"):
        r = _regcon(con).assign(fuente="regcon")
        d = pd.concat([_sin_duplicados(d, r), r], ignore_index=True)
    anon = _contiene(d["receptor"], RE_PERSONA_ANONIMA)
    d.loc[anon, "receptor"] = "Persona física (anonimizada en el registro)"
    d.loc[anon, "nif"] = None
    d["tipo_receptor"] = d["receptor"].map(tipo_receptor)
    obj = d["objeto"].fillna("")
    no = _contiene(obj, RE_OBJETO_NO)
    publi = (d["cpv_publicidad"] | d["objeto_publicidad"]) & ~no
    # La agencia de medios que no está en la lista se reconoce por el objeto.
    agencia = publi & d["tipo_receptor"].eq("otro") & _contiene(obj, RE_OBJETO_AGENCIA)
    d.loc[agencia, "tipo_receptor"] = "agencia"
    # A los medios también se les cuentan los contratos sin CPV de publicidad cuyo objeto es
    # difusión pagada (suscripciones, patrocinios, coberturas, espacios).
    medio_extra = d["tipo_receptor"].eq("medio") & ~no & _contiene(obj, RE_OBJETO_MEDIO)
    d = d[publi | medio_extra].copy()
    d["publicidad"] = publi[d.index]
    # Patrocinios (eventos, clubes, festivales): otra forma de pagar visibilidad.
    patro = d["tipo_receptor"].eq("otro") & _contiene(d["objeto"], r"(?i)patrocin")
    d.loc[patro, "tipo_receptor"] = "patrocinio"
    return d.drop(columns=["cpv_publicidad", "objeto_publicidad"]).reset_index(drop=True)


# Elecciones con convocatoria en el BOE o el DOGV: (nombre, convocatoria, votación). La LOREG
# (art. 50.2) prohíbe desde la convocatoria hasta la votación los actos financiados por los
# poderes públicos que aludan a sus logros; la Ley 29/2005 (art. 10) y la Ley 12/2018 de la
# Generalitat extienden la prohibición a las campañas de publicidad institucional.
ELECCIONES = [
    ("Generales y autonómicas 28-4-2019", "2019-03-05", "2019-04-28"),
    ("Locales y europeas 26-5-2019", "2019-04-02", "2019-05-26"),
    ("Generales 10-11-2019", "2019-09-24", "2019-11-10"),
    ("Autonómicas y locales 28-5-2023", "2023-04-04", "2023-05-28"),
    ("Generales 23-7-2023", "2023-05-30", "2023-07-23"),
    ("Europeas 9-6-2024", "2024-04-16", "2024-06-09"),
]
RE_CONV_MEDIOS = r"(?i)(medios|mitjans) de comunicaci"


def ayudas(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Ayudas (BDNS) a medios o de convocatorias dirigidas a medios de comunicación."""
    d = con.execute(
        """SELECT id, fecha_concesion AS fecha, year(fecha_concesion) AS anio,
                  num_convocatoria, convocatoria, nivel1, nivel3 AS concedente,
                  codigo_ine, beneficiario_nif AS nif, beneficiario_nombre AS receptor,
                  coalesce(persona_fisica, FALSE) AS persona_fisica,
                  coalesce(beneficiario_publico, FALSE) AS beneficiario_publico,
                  concesion_directa, nominativa, importe
           FROM subvenciones WHERE importe > 0"""
    ).df()
    # Personas físicas: sin nombre (y el apellido «Prensas» no hace a nadie medio).
    pf = d["persona_fisica"] | _contiene(d["nif"], r"^\*")
    d.loc[pf, "receptor"] = "[persona física]"
    d.loc[pf, "nif"] = None
    d["persona_fisica"] = pf
    d["tipo_receptor"] = d["receptor"].map(tipo_receptor)
    conv = _contiene(d["convocatoria"], RE_CONV_MEDIOS)
    d = d[conv | d["tipo_receptor"].eq("medio")].copy()
    d["convocatoria_medios"] = conv[d.index]
    d["ambito"] = (
        d["nivel1"].map({"AUTONOMICA": "autonomica", "LOCAL": "local"}).fillna("estatal_en_cv")
    )
    return d.reset_index(drop=True)


RE_PERSONA_ANONIMA = r"(?i)^PERSONA F[IÍ]SICA"
_FORMAS = (
    r"\b(S ?A ?U|S ?L ?U|S ?A|S ?L|S ?L ?L|S ?C|SOCIEDAD (ANONIMA|LIMITADA)( UNIPERSONAL)?|"
    r"UNIPERSONAL|SME)\b"
)


def nombre_normalizado(nombre: str | None) -> str:
    """Denominación sin tildes, puntuación ni forma social, para juntar variantes."""
    import unicodedata

    n = (
        unicodedata.normalize("NFKD", nombre if isinstance(nombre, str) else "")
        .encode("ascii", "ignore")
        .decode()
        .upper()
    )
    n = re.sub(r"[^A-Z0-9 ]", " ", n)
    n = re.sub(_FORMAS, " ", n)
    return re.sub(r"\s+", " ", n).strip()


def _clave_receptor(df: pd.DataFrame) -> pd.Series:
    """Clave del receptor: el NIF; sin NIF, el NIF más frecuente de la misma denominación
    normalizada; si no hay ninguno, la denominación normalizada."""
    norm = df["receptor"].map(nombre_normalizado)
    # NIF con la letra mal puesta (B96974340 por A96974340): el más frecuente con las mismas
    # ocho últimas cifras.
    nif = df["nif"].where(df["nif"].notna() & ~_contiene(df["nif"], r"^[0-9XYZKLM]"))
    cola = nif.str[1:]
    canon = pd.DataFrame({"c": cola, "nif": nif}).dropna().groupby("c")["nif"]
    canon = canon.agg(lambda s: s.mode().iat[0])
    df = df.assign(nif=df["nif"].where(nif.isna(), cola.map(canon)))
    con_nif = pd.DataFrame({"n": norm, "nif": df["nif"]}).dropna()
    nif_de = con_nif.groupby("n")["nif"].agg(lambda s: s.mode().iat[0])
    return df["nif"].where(df["nif"].notna(), norm.map(nif_de)).fillna(norm)


def receptores_anual(c: pd.DataFrame, a: pd.DataFrame) -> pd.DataFrame:
    c = c.assign(via="contrato")
    a = a.assign(via="ayuda")
    cols = ["clave", "receptor", "tipo_receptor", "ambito", "anio", "via", "importe"]
    x = pd.concat([c[cols], a[cols]])
    nombre = x.groupby("clave")["receptor"].agg(lambda s: s.mode().iat[0])
    tipo = x.groupby("clave")["tipo_receptor"].agg(lambda s: s.mode().iat[0])
    p = x.pivot_table(
        index=["clave", "ambito", "anio"], columns="via", values="importe", aggfunc="sum"
    ).fillna(0)
    p = p.reindex(columns=["contrato", "ayuda"], fill_value=0).reset_index()
    p.columns.name = None
    p = p.rename(columns={"contrato": "contratos", "ayuda": "ayudas"})
    p["receptor"] = p["clave"].map(nombre)
    p["tipo_receptor"] = p["clave"].map(tipo)
    p["total"] = p["contratos"] + p["ayudas"]
    return p


def cambio_gobierno(c: pd.DataFrame, hasta: pd.Timestamp) -> pd.DataFrame:
    """Publicidad de la Generalitat por receptor: media anual y cuota antes y después de
    julio de 2023."""
    g = c[c["ambito"].eq("autonomica")]
    f = pd.to_datetime(g["fecha"])
    base = g[(f >= BASE_DESDE) & (f < CAMBIO)]
    est = g[f >= CAMBIO]
    anios_base = (pd.Timestamp(CAMBIO) - pd.Timestamp(BASE_DESDE)).days / 365.25
    anios_est = max((hasta - pd.Timestamp(CAMBIO)).days / 365.25, 0.5)
    r = pd.DataFrame(
        {
            "base_anual": base.groupby("clave")["importe"].sum() / anios_base,
            "estudio_anual": est.groupby("clave")["importe"].sum() / anios_est,
        }
    ).fillna(0)
    r["cuota_base"] = r["base_anual"] / r["base_anual"].sum()
    r["cuota_estudio"] = r["estudio_anual"] / r["estudio_anual"].sum()
    r["dif_cuota"] = r["cuota_estudio"] - r["cuota_base"]
    r["cambio"] = "sigue"
    r.loc[r["base_anual"].eq(0), "cambio"] = "nuevo"
    r.loc[r["estudio_anual"].eq(0), "cambio"] = "desaparece"
    r["receptor"] = g.groupby("clave")["receptor"].agg(lambda s: s.mode().iat[0])
    r["tipo_receptor"] = g.groupby("clave")["tipo_receptor"].agg(lambda s: s.mode().iat[0])
    r["contratos_base"] = base.groupby("clave").size()
    r["contratos_estudio"] = est.groupby("clave").size()
    r = r.fillna({"contratos_base": 0, "contratos_estudio": 0})
    return r.reset_index().sort_values("estudio_anual", ascending=False)


def ayudas_convocatorias(a: pd.DataFrame) -> pd.DataFrame:
    """Convocatorias dirigidas a medios: por convocatoria y beneficiario, con su cuota."""
    x = a[a["convocatoria_medios"]].copy()
    g = (
        x.groupby(["num_convocatoria", "clave"])
        .agg(
            anio=("anio", "min"),
            convocatoria=("convocatoria", "first"),
            concedente=("concedente", "first"),
            receptor=("receptor", "first"),
            persona_fisica=("persona_fisica", "max"),
            beneficiario_publico=("beneficiario_publico", "max"),
            importe=("importe", "sum"),
        )
        .reset_index()
    )
    tot = g.groupby("num_convocatoria")["importe"].transform("sum")
    g["cuota"] = g["importe"] / tot
    g["beneficiarios_convocatoria"] = g.groupby("num_convocatoria")["clave"].transform("size")
    return g.sort_values(["anio", "num_convocatoria", "importe"], ascending=[True, True, False])


def mensual(c: pd.DataFrame) -> pd.DataFrame:
    x = c.assign(mes=pd.to_datetime(c["fecha"]).dt.to_period("M").dt.to_timestamp())
    return (
        x.groupby(["ambito", "mes", "tipo_receptor"])
        .agg(contratos=("contrato_id", "nunique"), importe=("importe", "sum"))
        .reset_index()
    )


def periodo_electoral(c: pd.DataFrame) -> pd.DataFrame:
    f = pd.to_datetime(c["fecha"])
    partes = []
    for nombre, ini, fin in ELECCIONES:
        m = (f >= ini) & (f <= fin) & c["publicidad"]
        partes.append(c[m].assign(eleccion=nombre))
    return pd.concat(partes, ignore_index=True)


def _hhi(s: pd.Series) -> float:
    q = s / s.sum()
    return float((q**2).sum())


def concentracion(c: pd.DataFrame, grupo: dict[str, int]) -> pd.DataFrame:
    """Por ámbito, año y tipo (agencias, medios): cuota del primero y del primer grupo."""
    x = c[c["tipo_receptor"].isin(["agencia", "medio"])].copy()
    x["grupo"] = x["receptor"].map(grupo).fillna(-1).astype(int)
    x["grupo_clave"] = x["clave"].where(x["grupo"].lt(0), "g" + x["grupo"].astype(str))
    filas = []
    for (amb, anio, tipo), g in x.groupby(["ambito", "anio", "tipo_receptor"]):
        por = g.groupby("clave")["importe"].sum().sort_values(ascending=False)
        porg = g.groupby("grupo_clave")["importe"].sum().sort_values(ascending=False)
        if por.sum() <= 0:
            continue
        primero = g.loc[g["clave"].eq(por.index[0]), "receptor"].mode().iat[0]
        filas.append(
            {
                "ambito": amb,
                "anio": anio,
                "tipo_receptor": tipo,
                "receptores": len(por),
                "importe": por.sum(),
                "primero": primero,
                "cuota_primero": por.iat[0] / por.sum(),
                "cuota_primer_grupo": porg.iat[0] / porg.sum(),
                "hhi": _hhi(por),
                "hhi_grupos": _hhi(porg),
            }
        )
    return pd.DataFrame(filas)


def grupos_medios(con: duckdb.DuckDBPyConnection, nombres: list[str]) -> dict[str, int]:
    """Grupo de comunicación (empresas vinculadas en el BORME) de cada denominación."""
    empresas.registrar_udf(con)
    con.register("_nm", pd.DataFrame({"nombre": sorted(set(nombres))}))
    m = con.execute(
        """SELECT n.nombre, x.hoja FROM _nm n
           JOIN cruce_empresas x ON x.clave = clave_empresa(n.nombre)"""
    ).df()
    con.unregister("_nm")
    if m.empty:
        return {}
    g = redes.grupos(redes.vinculos(con, set(m["hoja"])))
    g = g[g["tamano_grupo"] <= redes.MAX_TAMANO_GRUPO]
    hg = dict(zip(g["hoja"], g["grupo_id"], strict=True))
    return {n: hg[h] for n, h in zip(m["nombre"], m["hoja"], strict=True) if h in hg}


def _alertas(con: duckdb.DuckDBPyConnection, ids: list[str]) -> pd.Series:
    con.register("_ids", pd.DataFrame({"contrato_id": ids}))
    a = con.execute(
        """SELECT contrato_id, string_agg(DISTINCT indicador, ', ') AS alertas
           FROM alertas_contratos JOIN _ids USING (contrato_id) GROUP BY 1"""
    ).df()
    con.unregister("_ids")
    return a.set_index("contrato_id")["alertas"]


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    c = contratos(con)
    if _existe(con, "alertas_contratos"):
        c["alertas"] = c["contrato_id"].map(_alertas(con, c["contrato_id"].unique().tolist()))
    else:
        c["alertas"] = None
    a = ayudas(con) if _existe(con, "subvenciones") else c.iloc[0:0]
    c["clave"] = _clave_receptor(c)
    a["clave"] = _clave_receptor(a)
    hasta = pd.to_datetime(c["fecha"]).max()
    grupo = (
        grupos_medios(con, c.loc[c["tipo_receptor"].eq("medio"), "receptor"].tolist())
        if _existe(con, "borme_cargos")
        else {}
    )
    c["grupo_comunicacion"] = c["receptor"].map(grupo)
    return {
        "medios_contratos": c,
        "medios_ayudas": a,
        "medios_receptores_anual": receptores_anual(c, a),
        "medios_cambio_gobierno": cambio_gobierno(c, hasta),
        "medios_ayudas_convocatorias": ayudas_convocatorias(a),
        "medios_mensual": mensual(c),
        "medios_periodo_electoral": periodo_electoral(c),
        "medios_concentracion": concentracion(c, grupo),
    }


def _existe(con: duckdb.DuckDBPyConnection, t: str) -> bool:
    return bool(
        con.execute("SELECT count(*) FROM duckdb_tables() WHERE table_name = ?", [t]).fetchall()[0][
            0
        ]
    )


def main() -> None:
    with connect(read_only=True) as con:
        if not _existe(con, "contratos"):
            print("(sin contratos)")
            return
        res = calcular(con)
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
            print(f"{nombre}: {len(df)} filas")


if __name__ == "__main__":
    main()
