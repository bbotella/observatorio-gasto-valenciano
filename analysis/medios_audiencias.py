"""Dinero público frente a audiencia de los medios de comunicación.

Cruza lo que cada empresa editora recibe directamente en contratos de publicidad y difusión
(``medios_contratos``, sin suscripciones ni compra de ejemplares; sin ayudas, que no buscan
audiencia; sin los medios públicos À Punt y RTVE) con la audiencia pública de sus cabeceras
y emisoras en la Comunitat Valenciana (EGM, OJD/PGD, audiencias digitales), recogida a mano con su
fuente en ``data/raw/audiencias/`` (``audiencias.csv`` y ``empresas_medios.csv``; ver
``fuentes.md``).

Solo compara medios del **mismo tipo** (prensa, radio, televisión, digital): un oyente de
radio y un lector de prensa no valen lo mismo para un anunciante. Para cada empresa y periodo
(antes, 2020–2022, y después, 2024–2026, del cambio de gobierno de julio de 2023):

- ``euros_anual``: media anual de lo recibido (contratos de la Generalitat y contratos de las
  entidades locales, por separado). La comparación con la audiencia de toda la CV solo tiene
  sentido para la Generalitat: los ayuntamientos anuncian en los medios de su zona;
- ``audiencia``: audiencia en la CV de todas sus cabeceras del tipo (suma, sin descontar
  duplicados), media de los años con dato publicado (las series públicas son cortas: prensa
  2022–2023, radio 2023–2025, digital 2025–2026);
- ``euros_por_mil``: euros al año por cada 1.000 lectores, oyentes o espectadores;
- ``cuota_dinero`` y ``cuota_audiencia``: su parte del dinero y de la audiencia entre los
  medios medidos del mismo tipo; ``ratio`` = cuota de dinero / cuota de audiencia (1 =
  proporcional; 3 = recibe el triple de lo que le correspondería por audiencia).

Limitaciones: el dinero de las agencias de medios (la mayor parte de la publicidad de la
Generalitat) no está desglosado por medio y no entra; los medios pequeños no están medidos;
la audiencia regional del EGM tiene márgenes de error grandes. Es un indicio para revisar.

Uso:  uv run python -m analysis.medios_audiencias
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from analysis.medios import CAMBIO, nombre_normalizado
from warehouse.build import connect

DIR = Path(__file__).resolve().parents[1] / "data/raw/audiencias"
# Años completos a cada lado del cambio de gobierno (julio de 2023). 2023 queda fuera por
# mezclar los dos gobiernos y 2019 porque PLACSP no recoge aún todos los menores.
ANIO_CAMBIO = int(CAMBIO[:4])
PERIODOS = {
    "antes": (ANIO_CAMBIO - 3, ANIO_CAMBIO - 1),
    "despues": (ANIO_CAMBIO + 1, ANIO_CAMBIO + 3),
}
# Métrica principal por tipo de medio, por orden de preferencia.
METRICAS = {
    "prensa": ["lectores_dia", "difusion"],
    "radio": ["oyentes_dia"],
    "television": ["espectadores_dia", "cuota_pantalla"],
    "digital": ["usuarios_unicos", "navegadores_unicos"],
}
VIAS = {"gva": "contratos de la Generalitat", "local": "contratos locales"}
# Medios públicos: su financiación (contratos-programa, convenios, Benidorm Fest) no depende
# de la audiencia.
PUBLICOS = {"A98907975", "Q4601414H", "A84818558"}
# Compra de ejemplares y suscripciones: dinero a un medio, pero no publicidad.
RE_SUSCRIPCION = r"(?i)suscrip|subscrip|ejemplares|exemplars|adquisici[oó]n (?:de )?(?:la )?prensa"
RATIO_ALTO = 3.0


def cargar(dir_: Path = DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    aud = pd.read_csv(dir_ / "audiencias.csv", dtype={"nif": str})
    emp = pd.read_csv(dir_ / "empresas_medios.csv", dtype={"nif": str})
    aud["valor"] = pd.to_numeric(aud["valor"], errors="coerce")
    aud["anio"] = pd.to_numeric(aud["anio"], errors="coerce")
    return aud.dropna(subset=["valor", "anio"]), emp


def audiencia_anual(aud: pd.DataFrame) -> pd.DataFrame:
    """Audiencia anual en la CV de cada medio con su métrica principal. Si no hay dato de
    la CV pero sí de las tres provincias en el mismo periodo, se suman."""
    filas = []
    for (medio, tipo), g in aud.groupby(["medio", "tipo_medio"]):
        for metrica in METRICAS.get(tipo, []):
            m = g[g["metrica"].eq(metrica)]
            if m.empty:
                continue
            cv = m[m["ambito"].eq("CV")]
            prov = m[m["ambito"].isin(["Valencia", "Alicante", "Castellón"])]
            if not prov.empty:
                suma = prov.groupby(["periodo", "anio"]).filter(
                    lambda x: x["ambito"].nunique() == 3
                )
                suma = suma.groupby(["periodo", "anio"], as_index=False)["valor"].sum()
                ya = set(cv["periodo"])
                cv = pd.concat([cv, suma[~suma["periodo"].isin(ya)]], ignore_index=True)
            if cv.empty:
                continue
            for anio, v in cv.groupby("anio")["valor"].mean().items():
                filas.append(
                    {"medio": medio, "tipo_medio": tipo, "metrica": metrica,
                     "anio": int(anio), "audiencia": v}
                )  # fmt: skip
            break
    return pd.DataFrame(filas, columns=["medio", "tipo_medio", "metrica", "anio", "audiencia"])


def clave_empresa(emp: pd.DataFrame, receptores: pd.DataFrame) -> pd.Series:
    """Clave del receptor (NIF) de cada medio: el NIF de ``empresas_medios.csv`` o, si
    falta, el de la denominación normalizada entre los receptores."""
    rec = receptores.assign(n=receptores["receptor"].map(nombre_normalizado))
    por_nombre = rec.groupby("n")["clave"].agg(lambda s: s.mode().iat[0])
    nif = emp["nif"].str.upper().str.replace(r"[^A-Z0-9]", "", regex=True)
    nom = emp["empresa"].map(nombre_normalizado).map(por_nombre)
    return nif.where(nif.notna() & nif.str.len().eq(9), nom)


# Prioridad del tipo con que se compara cada empresa (una sola vez): una editora con diario
# y web se compara como prensa.
PRIORIDAD = ["prensa", "radio", "digital", "television"]
NO_MEDIOS = {"Total radio"}


def cruce(aud_anual: pd.DataFrame, emp: pd.DataFrame, rec: pd.DataFrame) -> pd.DataFrame:
    """Por empresa y periodo: dinero recibido frente a su audiencia, comparado con los demás
    medios medidos del mismo tipo. La audiencia es la media de los años con dato (las series
    públicas son cortas y la audiencia cambia despacio); el dinero, la media anual de cada
    periodo."""
    emp = emp.assign(clave=clave_empresa(emp, rec)).dropna(subset=["clave"])
    a = aud_anual[~aud_anual["medio"].isin(NO_MEDIOS)].merge(
        emp[["medio", "clave", "empresa", "grupo"]], on="medio"
    )
    a = a[~a["clave"].isin(PUBLICOS)]
    por_anio = a.groupby(["clave", "tipo_medio", "anio"]).agg(
        audiencia=("audiencia", "sum"), medios=("medio", lambda s: " · ".join(sorted(set(s))))
    )
    au = (
        por_anio.groupby(["clave", "tipo_medio"])
        .agg(
            audiencia=("audiencia", "mean"),
            medios=("medios", "last"),
            anios_audiencia=("audiencia", lambda s: ", ".join(
                str(y) for y in sorted(s.index.get_level_values("anio")))),
        )
        .reset_index()
    )  # fmt: skip
    au["orden"] = au["tipo_medio"].map(PRIORIDAD.index)
    au = au.sort_values("orden").drop_duplicates("clave").drop(columns="orden")
    r = rec.copy()
    r["via"] = r["ambito"].map({"autonomica": "gva", "local": "local"})
    din = []
    for periodo, (d, h) in PERIODOS.items():
        x = r[r["anio"].between(d, h)]
        anios = h - d + 1
        g = (
            pd.DataFrame(
                {
                    "gva": x[x["via"].eq("gva")].groupby("clave")["contratos"].sum(),
                    "local": x[x["via"].eq("local")].groupby("clave")["contratos"].sum(),
                }
            ).fillna(0)
            / anios
        )
        din.append(g.assign(periodo=periodo).reset_index(names="clave"))
    din = pd.concat(din, ignore_index=True)
    m = au.merge(din, on="clave", how="left").fillna({k: 0 for k in VIAS})
    m["periodo"] = m["periodo"].fillna("antes")
    # todas las combinaciones empresa × periodo (un medio sin dinero en un periodo cuenta 0)
    base = au.merge(pd.DataFrame({"periodo": list(PERIODOS)}), how="cross")
    m = base.merge(m[["clave", "periodo", *VIAS]], on=["clave", "periodo"], how="left")
    m = m.fillna({k: 0 for k in VIAS})
    info = emp.drop_duplicates("clave").set_index("clave")
    m["empresa"] = m["clave"].map(info["empresa"])
    m["grupo"] = m["clave"].map(info["grupo"])
    largo = m.melt(
        id_vars=["clave", "empresa", "grupo", "tipo_medio", "periodo", "medios", "audiencia",
                 "anios_audiencia"],
        value_vars=list(VIAS), var_name="via", value_name="euros_anual",
    )  # fmt: skip
    k = ["tipo_medio", "periodo", "via"]
    largo["euros_por_mil"] = largo["euros_anual"] / (largo["audiencia"] / 1000)
    tot = largo.groupby(k)["euros_anual"].transform("sum")
    largo["cuota_dinero"] = largo["euros_anual"] / tot.where(tot > 0)
    largo["cuota_audiencia"] = largo["audiencia"] / largo.groupby(k)["audiencia"].transform("sum")
    largo["ratio"] = largo["cuota_dinero"] / largo["cuota_audiencia"]
    largo["medios_comparados"] = largo.groupby(k)["clave"].transform("size")
    largo["alto"] = largo["ratio"].ge(RATIO_ALTO) & largo["medios_comparados"].ge(3)
    return largo.sort_values(["via", "tipo_medio", "periodo", "ratio"], ascending=False)


def dinero_publicidad(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Contratos con medios por receptor, ámbito y año, sin suscripciones ni compra de
    ejemplares."""
    c = con.sql(
        "SELECT clave, receptor, ambito, anio, objeto, importe FROM medios_contratos "
        "WHERE tipo_receptor = 'medio'"
    ).df()
    c = c[~c["objeto"].fillna("").str.contains(RE_SUSCRIPCION)]
    g = c.groupby(["clave", "ambito", "anio"], as_index=False).agg(
        contratos=("importe", "sum"), receptor=("receptor", "first")
    )
    return g


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    aud, emp = cargar()
    rec = dinero_publicidad(con)
    aa = audiencia_anual(aud)
    return {"medios_audiencia_anual": aa, "medios_dinero_audiencia": cruce(aa, emp, rec)}


def main() -> None:
    if not (DIR / "audiencias.csv").exists():
        print(f"(sin {DIR / 'audiencias.csv'})")
        return
    with connect(read_only=True) as con:
        res = calcular(con)
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
            print(f"{nombre}: {len(df)} filas")


if __name__ == "__main__":
    main()
