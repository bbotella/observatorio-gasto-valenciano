"""Reparto por medio de la publicidad institucional de la Generalitat (2019–2024).

Parte de ``publicidad_institucional_medios`` (``ingest/publicidad_institucional.py``: los
informes anuales de la Ley 12/2018 con el importe sin IVA por conselleria o entidad, tipo
de medio y medio). Es el dinero que pagan las agencias de medios, desglosado: lo que no se
ve en los contratos.

1. Normaliza el nombre del medio (``LEVANTE``, ``LEVANTE.COM`` → Levante-EMV) y le asigna
   su grupo de comunicación y un tipo (prensa, radio, televisión, digital nativo,
   plataformas, exterior, otros). Las denominaciones que no están en la lista se quedan
   con su nombre y el grupo «Otros».
2. ``pi_grupos_anual``: importe y cuota por grupo y año.
3. ``pi_cabeceras_anual``: importe y cuota por cabecera o emisora y año.
4. ``pi_audiencia``: para las cabeceras y emisoras con audiencia pública en la CV
   (``medios_audiencia_anual``, EGM), su parte del dinero entre las de su mismo tipo
   frente a su parte de la audiencia, por año. Prensa: lectores del diario en papel frente
   al dinero de la cabecera en papel y web (el EGM no da la audiencia web por separado).

2023 es un año de transición: el Consell cambió en julio y el informe no separa por fechas.

Uso:  uv run python -m analysis.publicidad_institucional
"""

from __future__ import annotations

import re

import duckdb
import pandas as pd

from warehouse.build import connect

# (patrón sobre el nombre en mayúsculas sin tildes, cabecera, grupo, tipo)
CABECERAS: list[tuple[str, str, str, str]] = [
    (r"SUPER ?DEPORTE", "Superdeporte", "Prensa Ibérica", "prensa"),
    (
        r"^LEVANTE|LEVANTE[- ]EMV|LEVANTE\.COM|LEVANTE-EMV",
        "Levante-EMV",
        "Prensa Ibérica",
        "prensa",
    ),
    (r"^INFORMACION(\.COM|\.ES)?\b|DIARIO INFORMACION", "Información", "Prensa Ibérica", "prensa"),
    (
        r"^(EL )?PERIODICO MEDITERRANEO|^MEDITERRANEO(\.COM| DIGITAL)?$|ELPERIODICOMEDITERRANEO",
        "Mediterráneo",
        "Prensa Ibérica",
        "prensa",
    ),  # fmt: skip
    (r"^(LA )?(8 ?TV |8 )MEDITERRANEO", "8 Mediterráneo TV", "Otros", "television"),
    (
        r"PRENSA IBERICA|^EL PERIODICO\b|ELPERIODICO\.COM",
        "Otros Prensa Ibérica",
        "Prensa Ibérica",
        "prensa",
    ),  # fmt: skip
    (r"LAS ?PROVINCIAS|PROVINCIAS, LAS", "Las Provincias", "Vocento", "prensa"),
    (r"^ABC|VOCENTO", "ABC y otras de Vocento", "Vocento", "prensa"),
    (
        r"CADENA ?SER|^SER\b|REGIONAL SER|SER VALENCIANA|CADENASER|RADIO VALENCIA|"
        r"RADIO ALICANTE|RADIO CASTELLON",
        "Cadena SER",
        "PRISA",
        "radio",
    ),  # fmt: skip
    (r"LOS ?40|40 PRINCIPALES|CADENA 40|CADENA DIAL|^DIAL\b", "Los40 y Dial", "PRISA", "radio"),
    (r"^EL ?PAIS|ELPAIS", "El País", "PRISA", "prensa"),
    (
        r"CADENA 100|ROCK ?FM|MEGASTAR|TRECE ?TV|^TRECE\b",
        "Cadena 100, Rock FM y TRECE",
        "Ábside (COPE)",
        "radio",
    ),  # fmt: skip
    (r"\bCOPE\b", "COPE", "Ábside (COPE)", "radio"),
    (r"ONDA ?CERO", "Onda Cero", "Atresmedia", "radio"),
    (r"EUROPA ?FM|MELODIA", "Europa FM y Melodía", "Atresmedia", "radio"),
    (
        r"ANTENA ?3|LA ?SEXTA|^NEOX|^NOVA\b|ATRESMEDIA|^MEGA\b",
        "Antena 3, laSexta y canales",
        "Atresmedia",
        "television",
    ),  # fmt: skip
    (
        r"TELE ?CINCO|^CUATRO|MEDIASET|^FDF|ENERGY|DIVINITY|^BOING|^BE MAD",
        "Telecinco, Cuatro y canales",
        "Mediaset",
        "television",
    ),  # fmt: skip
    (
        r"^A ?PUNT|APUNT|^À ?PUNT|CORPORACIO VALENCIANA DE MITJANS",
        "À Punt",
        "À Punt (pública)",
        "television",
    ),  # fmt: skip
    (r"^RTVE|^TVE|^LA 1\b|^RNE|RADIO NACIONAL", "RTVE", "RTVE (pública)", "television"),
    (
        r"^EL ?MUNDO|ELMUNDO|^MARCA|RADIO MARCA|EXPANSION",
        "El Mundo, Marca y Expansión",
        "Unidad Editorial",
        "prensa",
    ),  # fmt: skip
    (r"PLAZA", "Grupo Plaza (Valencia Plaza…)", "Ediciones Plaza", "digital"),
    (r"EL ?ESPANOL", "El Español", "El Español", "digital"),
    (r"OK ?DIARIO", "OKDiario", "OKDiario", "digital"),
    (r"ES ?DIARIO", "ESdiario", "ESdiario", "digital"),
    (
        r"ELDIARIO\.ES|EL ?DIARIO\.ES|ELDIARIOES|^EL DIARIO CV",
        "elDiario.es",
        "elDiario.es",
        "digital",
    ),  # fmt: skip
    (r"LA ?RAZON", "La Razón", "Planeta", "prensa"),
    (r"LA ?VANGUARDIA", "La Vanguardia", "Godó", "prensa"),
    (r"20 ?MINUTOS", "20 Minutos", "Henneo", "prensa"),
    (r"EL ?CONFIDENCIAL", "El Confidencial", "El Confidencial", "digital"),
    (r"PERIODIC(O)? DE AQUI|^AQUI\b", "El Periódico de Aquí", "Otros", "prensa"),
    (r"ELPERIODIC|EL PERIODIC\b", "El Periòdic", "Otros", "digital"),
    (
        r"PREMSA COMARCAL|PRENSA COMARCAL|AMDCOMVAL",
        "Prensa comarcal (asociaciones)",
        "Otros",
        "prensa",
    ),  # fmt: skip
    (
        r"\bMETA\b|FACEBOOK|INSTAGRAM|GOOGLE|YOUTUBE|TIKTOK|TWITTER|SPOTIFY|LINKEDIN|PINTEREST|"
        r"PROGRAMATIC|ADFORM|DV360|TABOOLA|OUTBRAIN",
        "Plataformas y programática",
        "Plataformas",
        "plataformas",
    ),  # fmt: skip
    (
        r"MUPI|MOBILIARIO|\bLONAS?\b|VALLA|\bBUS(ES)?\b|AUTOBUS|\bMETRO\b|MARQUESINA|"
        r"CLEAR ?CHANNEL|JCDECAUX|EXTERION|"
        r"FGV|AEROPUERTO|ESTACION|PANTALLA",
        "Publicidad exterior",
        "Exterior",
        "exterior",
    ),  # fmt: skip
]
_COMP = [(re.compile(p), c, g, t) for p, c, g, t in CABECERAS]
# Cabecera → nombres de sus medios en ``medios_audiencia_anual`` (EGM y GfK DAM en la CV).
AUDIENCIA: dict[str, list[str]] = {
    "Levante-EMV": ["Levante-EMV"],
    "Las Provincias": ["Las Provincias"],
    "Información": ["Información"],
    "Mediterráneo": ["Mediterráneo"],
    "Superdeporte": ["Superdeporte"],
    "Cadena SER": ["Cadena SER"],
    "COPE": ["COPE"],
    "Onda Cero": ["Onda Cero"],
    "El Español": ["El Español"],
    "OKDiario": ["OKdiario"],
    "ESdiario": ["ESdiario"],
    "elDiario.es": ["elDiario.es"],
    "Grupo Plaza (Valencia Plaza…)": ["Valencia Plaza", "Alicante Plaza", "Castellón Plaza"],
    "El Mundo, Marca y Expansión": ["El Mundo"],
    "El País": ["El País"],
    "La Razón": ["La Razón"],
    "La Vanguardia": ["La Vanguardia"],
    "El Confidencial": ["El Confidencial"],
    "ABC y otras de Vocento": ["ABC"],
    "El Periódico de Aquí": ["El Periódico de Aquí"],
}
# Tipo de audiencia → tipo de medio del informe cuyo dinero se compara con ella.
DINERO_DE = {"prensa": "prensa", "digital": "prensa digital", "radio": "radio"}
TIPO_NORM = {
    "premsa escrita": "prensa", "prensa escrita": "prensa", "premsa digital": "prensa digital",
    "prensa digital": "prensa digital", "radio": "radio", "ràdio": "radio", "rádio": "radio",
    "televisió i cinema": "televisión", "televisión y cine": "televisión",
    "televisió": "televisión", "tellevisió i cinema": "televisión",
    "tv": "televisión", "publicitat exterior": "exterior", "publicidad exterior": "exterior",
    "exterior": "exterior", "xarxes socials": "redes sociales", "redes sociales": "redes sociales",
    "xarses socials": "redes sociales", "xarxes cocials": "redes sociales",
}  # fmt: skip


def _sin_tildes(s: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def cabecera(medio: str | None) -> tuple[str, str, str | None]:
    """(cabecera, grupo, tipo) de un nombre de medio del informe."""
    medio = medio if isinstance(medio, str) else ""
    n = _sin_tildes(medio).upper().strip()
    for r, c, g, t in _COMP:
        if r.search(n):
            return c, g, t
    return medio.strip().title(), "Otros", None


def tipo_informe(t: str | None) -> str | None:
    if not isinstance(t, str) or not t:
        return None
    k = re.sub(r"\s+", " ", t.strip().lower())
    return TIPO_NORM.get(k)


def preparar(m: pd.DataFrame) -> pd.DataFrame:
    m = m.copy()
    cg = m["medio"].map(cabecera)
    m["cabecera"] = cg.str[0]
    m["grupo"] = cg.str[1]
    m["tipo"] = m["tipo_medio"].map(tipo_informe)
    # tipo de la cabecera cuando el informe no lo da o no es reconocible
    fallback = cg.str[2].map(
        {"television": "televisión", "digital": "prensa digital", "plataformas": "redes sociales",
         "prensa": "prensa", "radio": "radio", "exterior": "exterior"}
    )  # fmt: skip
    m["tipo"] = m["tipo"].fillna(fallback).fillna("otros")
    return m


def por_anio(m: pd.DataFrame, col: str) -> pd.DataFrame:
    g = m.groupby(["anio", col], as_index=False)["importe"].sum()
    g["cuota"] = g["importe"] / g.groupby("anio")["importe"].transform("sum")
    return g.sort_values(["anio", "importe"], ascending=[True, False])


def audiencia(m: pd.DataFrame, aud: pd.DataFrame) -> pd.DataFrame:
    """Parte del dinero frente a parte de la audiencia, por año, entre las cabeceras con
    audiencia pública en la CV. Cada audiencia se compara con el dinero del mismo soporte
    según el informe: lectores en papel (EGM) con «premsa escrita», usuarios web (GfK DAM)
    con «premsa digital», oyentes (EGM) con «ràdio». La audiencia es la media de los años
    con dato (no siempre los mismos que los del dinero)."""
    nombre = {n: cab for cab, ns in AUDIENCIA.items() for n in ns}
    a = aud[aud["medio"].isin(nombre) & aud["tipo_medio"].isin(DINERO_DE)].copy()
    a["cabecera"] = a["medio"].map(nombre)
    # suma de los medios de una cabecera por año (los tres Plaza) y media de los años
    a = (
        a.groupby(["cabecera", "tipo_medio", "anio"], as_index=False)["audiencia"].sum()
        .groupby(["cabecera", "tipo_medio"], as_index=False)
        .agg(audiencia=("audiencia", "mean"),
             anios_audiencia=("anio", lambda s: ", ".join(str(int(y)) for y in sorted(s))))
        .rename(columns={"tipo_medio": "tipo"})
    )  # fmt: skip
    din = m.groupby(["anio", "cabecera", "tipo"], as_index=False)["importe"].sum()
    filas = []
    for anio in sorted(m["anio"].dropna().unique()):
        for tipo, g in a.groupby("tipo"):
            d = din[din["anio"].eq(anio) & din["tipo"].eq(DINERO_DE[tipo])]
            d = d.set_index("cabecera")["importe"]
            x = g.assign(anio=int(anio), importe=g["cabecera"].map(d).fillna(0.0))
            tot = x["importe"].sum()
            x["cuota_dinero"] = x["importe"] / tot if tot else float("nan")
            x["cuota_audiencia"] = x["audiencia"] / x["audiencia"].sum()
            x["ratio"] = x["cuota_dinero"] / x["cuota_audiencia"]
            x["euros_por_mil"] = x["importe"] / (x["audiencia"] / 1000)
            filas.append(x)
    return pd.concat(filas, ignore_index=True)


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    m = preparar(con.sql("SELECT * FROM publicidad_institucional_medios").df())
    out = {
        "pi_medios": m,
        "pi_grupos_anual": por_anio(m, "grupo"),
        "pi_cabeceras_anual": por_anio(m, "cabecera"),
        "pi_tipos_anual": por_anio(m, "tipo"),
    }
    t = {r[0] for r in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    if "medios_audiencia_anual" in t:
        out["pi_audiencia"] = audiencia(m, con.sql("SELECT * FROM medios_audiencia_anual").df())
    return out


def main() -> None:
    with connect(read_only=True) as con:
        t = {r[0] for r in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
        if "publicidad_institucional_medios" not in t:
            print("(sin publicidad_institucional_medios)")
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
