"""Validación de los indicadores a nivel de contrato con los informes de la Sindicatura.

Etiquetas: contratos concretos revisados en los informes de fiscalización de la Sindicatura
de Comptes (``ingest.sindicatura_contratacion``), con o sin incidencias y con la categoría
de cada incidencia. Se emparejan con los contratos de PLACSP por expediente normalizado
(sin sufijos de lote) y ejercicio (±1 año). Se exige
un órgano compatible en la tabla de equivalencias y relación uno a uno entre cuadro y anuncio.

Pruebas:

- ``validacion_contratos_indicadores``: para cada alerta del observatorio, proporción de
  contratos con incidencia entre los que tienen la alerta y los que no; odds ratio y prueba
  exacta de Fisher.
- ``validacion_contratos_categorias``: para cada pareja (categoría de incidencia de la
  Sindicatura, alerta relacionada del observatorio), AUC y Fisher. Es la prueba más
  específica: ¿la alerta de fraccionamiento señala los contratos en que la Sindicatura vio
  fraccionamiento?

Cautelas: la muestra de la Sindicatura no es aleatoria (selecciona contratos por riesgo e
importe), «sin incidencia» solo quiere decir que no se le asoció ningún párrafo, y las
muestras son pequeñas.

Uso:  uv run python -m analysis.validacion_contratos
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact
from sklearn.metrics import roc_auc_score
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

from ingest.http import RAW_DIR
from ingest.semilla_fiscalizacion import ORGANOS
from warehouse.build import connect

FUENTE = RAW_DIR / "sindicatura" / "contratacion" / "incidencias.jsonl"
SEMILLA = RAW_DIR.parent / "semillas" / "sindicatura" / "incidencias_contratacion.jsonl"
SUFIJO = r"(?i)\s*\(.*$|[\s/_-]+(LOTES?|L)\s*\.?\s*[0-9].*$"
PAREJAS = {
    "fraccionamiento": ["fraccionamiento", "menor_cerca_umbral", "menor_supera_umbral"],
    "procedimiento_inadecuado": ["negociado_sin_publicidad", "emergencia", "fraccionamiento"],
    "emergencia_injustificada": ["emergencia"],
    "concurrencia": ["oferta_unica", "negociado_sin_publicidad"],
    "modificaciones_prorrogas": ["modificacion_excesiva", "prorroga_excesiva"],
    "plazos": ["plazo_corto"],
    "criterios_adjudicacion": ["oferta_unica"],
}


def _norm_sql(col: str) -> str:
    return f"regexp_replace(upper(regexp_replace({col}, '{SUFIJO}', '')), '[^A-Z0-9]', '', 'g')"


def emparejar(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Una relación 1:1, independiente tanto de la puntuación como del resultado.

    La misma referencia aparece en contratos de administraciones distintas. Los
    informes también pueden revisar un mismo expediente en varias ocasiones.
    Conservar los descartes para medir la cobertura y explicar cada caso.
    """
    path = SEMILLA if SEMILLA.is_file() else FUENTE
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _sind AS
            SELECT row_number() OVER () AS iid, *
            FROM read_json(?, format='newline_delimited', union_by_name=true, sample_size=-1)""",
        [str(path)],
    )
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _sind_pares AS
           SELECT DISTINCT fiscalizado, organo_placsp FROM read_csv(?, delim=';', header=true)""",
        [str(ORGANOS)],
    )
    # Si faltan los campos de identificación en una copia histórica, no
    # asignar la referencia a un órgano a partir del código por sí solo.
    for nombre, tipo in (("fiscalizado", "VARCHAR"), ("en_muestra", "BOOLEAN")):
        con.execute(f"ALTER TABLE _sind ADD COLUMN IF NOT EXISTS {nombre} {tipo}")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _sind_cruce AS
        WITH s AS (
            SELECT iid, ejercicio, fiscalizado, en_muestra, expediente,
                   {_norm_sql("expediente")} AS e FROM _sind
        ), candidatos AS (
            SELECT s.iid, c.id AS contrato_id, c.organo_nombre, c.link,
                 p.organo_placsp IS NOT NULL AS mismo_organo
            FROM s JOIN (SELECT * FROM contratos SEMI JOIN riesgo_contratos r
                         ON r.contrato_id=contratos.id) c
              ON regexp_replace(upper(c.expediente), '[^A-Z0-9]', '', 'g') = s.e
             AND length(s.e) >= 5 AND abs(year(c.fecha_ref) - s.ejercicio)<=1
            LEFT JOIN _sind_pares p
              ON s.fiscalizado=p.fiscalizado AND c.organo_nombre=p.organo_placsp
        ), posibles AS (
            SELECT iid, count(*) AS referencias,
                   count(DISTINCT organo_nombre) AS organos,
                   count(*) FILTER(WHERE mismo_organo) AS coinciden,
                   CASE WHEN coinciden=1 THEN max(contrato_id) FILTER(WHERE mismo_organo)
                   END AS contrato_id,
                   CASE WHEN coinciden=1 THEN max(organo_nombre) FILTER(WHERE mismo_organo)
                   END AS organo,
                   CASE WHEN coinciden=1 THEN max(link) FILTER(WHERE mismo_organo)
                   END AS link
            FROM candidatos GROUP BY iid
        ), cotejo AS (
            SELECT s.iid, s.en_muestra,s.expediente,s.fiscalizado,
                   coalesce(p.referencias,0) AS referencias,coalesce(p.organos,0) AS organos,
                   coalesce(p.coinciden,0) AS coinciden,p.contrato_id,p.organo,p.link,
                   count(*) FILTER(WHERE en_muestra) OVER(PARTITION BY contrato_id) AS veces
            FROM s LEFT JOIN posibles p USING(iid)
        )
        SELECT *, CASE WHEN expediente IS NULL THEN 'Sin expediente'
          WHEN referencias=0 THEN 'Sin referencia en PLACSP'
          WHEN NOT coalesce(en_muestra,false) THEN 'Solo texto, fuera del cuadro'
          WHEN fiscalizado IS NULL THEN 'Órgano por verificar'
          WHEN coinciden=0 THEN 'No coincide el órgano'
          WHEN coinciden>1 THEN 'Varios candidatos del órgano'
          WHEN veces>1 THEN 'Contrato revisado varias veces'
          ELSE 'Cruce único' END AS cruce
        FROM cotejo
    """)
    return con.execute("""
        SELECT s.iid, s.informe, s.tipo_informe, s.ejercicio, s.con_incidencia::INT AS incidencia,
               coalesce(s.tipo_incidencia,[]) AS categorias,[m.contrato_id] AS contratos,
               coalesce(r.puntuacion,0) AS puntuacion,
               coalesce(list(DISTINCT a.indicador ORDER BY a.indicador)
                 FILTER(WHERE a.indicador IS NOT NULL),[]) AS alertas
        FROM _sind s JOIN _sind_cruce m USING(iid)
        LEFT JOIN riesgo_contratos r ON r.contrato_id=m.contrato_id
        LEFT JOIN alertas_contratos a ON a.contrato_id=m.contrato_id
        WHERE m.cruce='Cruce único'
        GROUP BY ALL ORDER BY s.iid
    """).df()


def _conjunto(v) -> set:
    return set(v) if isinstance(v, list | np.ndarray) else set()


def por_indicador(d: pd.DataFrame) -> pd.DataFrame:
    alertas = d["alertas"].apply(_conjunto)
    filas = []
    for ind in sorted(set().union(*alertas)):
        x = alertas.apply(lambda s, i=ind: i in s)
        a, b = int(d.loc[x, "incidencia"].sum()), int((~d.loc[x, "incidencia"].astype(bool)).sum())
        c_, e = (
            int(d.loc[~x, "incidencia"].sum()),
            int((~d.loc[~x, "incidencia"].astype(bool)).sum()),
        )
        odds, p = fisher_exact([[a, b], [c_, e]])
        inferior, superior = proportion_confint(a, a + b, method="wilson")
        filas.append(
            {
                "n_sin_alerta": c_ + e,
                "inferior": float(inferior),
                "superior": float(superior),
                "indicador": ind,
                "n_con_alerta": int(x.sum()),
                "incidencia_con_alerta": a / max(a + b, 1),
                "incidencia_sin_alerta": c_ / max(c_ + e, 1),
                "odds_ratio": odds,
                "p_fisher": p,
            }
        )
    resultado = pd.DataFrame(filas)
    if filas:
        # Una única familia con todos los indicadores contrastados en la muestra.
        resultado["q_bh"] = multipletests(resultado.p_fisher, method="fdr_bh")[1]
    return resultado


def por_categoria(d: pd.DataFrame) -> pd.DataFrame:
    cats = d["categorias"].apply(_conjunto)
    alertas = d["alertas"].apply(_conjunto)
    filas = []
    for cat, inds in PAREJAS.items():
        y = cats.apply(lambda s, c=cat: c in s).astype(int)
        for ind in inds:
            x = alertas.apply(lambda s, i=ind: i in s).astype(int)
            if y.sum() == 0 or x.sum() == 0 or y.sum() == len(y):
                continue
            tabla = [
                [int(((x == 1) & (y == 1)).sum()), int(((x == 1) & (y == 0)).sum())],
                [int(((x == 0) & (y == 1)).sum()), int(((x == 0) & (y == 0)).sum())],
            ]
            odds, p = fisher_exact(tabla)
            filas.append(
                {
                    "categoria_sindicatura": cat,
                    "alerta": ind,
                    "n_categoria": int(y.sum()),
                    "n_alerta": int(x.sum()),
                    "n_ambas": tabla[0][0],
                    "auc": roc_auc_score(y, x),
                    "odds_ratio": odds,
                    "p_fisher": p,
                }
            )
    resultado = pd.DataFrame(filas)
    if filas:
        resultado["q_bh"] = multipletests(resultado.p_fisher, method="fdr_bh")[1]
    return resultado


def calcular(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    d = emparejar(con)
    resumen = pd.DataFrame(
        [
            {
                "contratos_sindicatura_emparejados": len(d),
                "desde": int(d["ejercicio"].min()) if len(d) else None,
                "hasta": int(d["ejercicio"].max()) if len(d) else None,
                "con_incidencia": int(d["incidencia"].sum()),
                "auc_puntuacion": roc_auc_score(d["incidencia"], d["puntuacion"])
                if d["incidencia"].nunique() == 2
                else None,
            }
        ]
    )
    # Exportar la referencia documental y el tamaño de la muestra emparejada.
    # Se excluyen textos libres, proveedores y personas de los párrafos originales.
    # Las extracciones antiguas solo guardaban las variables del contraste.
    for campo, tipo in {
        "titulo_informe": "VARCHAR",
        "url": "VARCHAR",
        "num": "VARCHAR",
        "pagina_tabla": "INTEGER",
        "pagina": "INTEGER",
        "pagina_codigo": "INTEGER",
    }.items():
        con.execute(f"ALTER TABLE _sind ADD COLUMN IF NOT EXISTS {campo} {tipo}")
    con.register("_vinculados", d[["iid"]])
    try:
        muestra = con.sql("""
           SELECT s.titulo_informe AS informe, s.tipo_informe, s.ejercicio, s.url,
                  s.num, s.expediente, s.pagina_tabla, s.pagina, s.pagina_codigo,
                  s.en_muestra, s.con_incidencia, s.fiscalizado,
                  c.cruce, c.referencias, c.organos, c.coinciden,
                  CASE WHEN e.iid IS NOT NULL THEN c.organo END AS organo,
                  CASE WHEN e.iid IS NOT NULL AND starts_with(
                      c.link,'https://contrataciondelestado.es/') THEN c.link END AS link,
                  array_to_string(s.tipo_incidencia, ' · ') AS categorias,
                  e.iid IS NOT NULL AS emparejado
           FROM _sind s JOIN _sind_cruce c USING (iid) LEFT JOIN _vinculados e ON e.iid=s.iid
           ORDER BY ejercicio DESC, informe, pagina_tabla, num, expediente
        """).df()
    finally:
        con.unregister("_vinculados")
    return {
        "validacion_contratos_resumen": resumen,
        "validacion_contratos_muestra": muestra,
        "validacion_contratos_indicadores": por_indicador(d),
        "validacion_contratos_categorias": por_categoria(d),
    }


def main() -> None:
    with connect(read_only=True) as con:
        res = calcular(con)
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
    pd.set_option("display.width", 200)
    for nombre, df in res.items():
        print(f"\n{nombre}")
        print(df.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
