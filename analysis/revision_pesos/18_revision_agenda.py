"""Revisión manual de ``agenda_no_competitivos`` (sección «Agenda de los altos cargos y empresas»).

``analysis/agenda.py`` busca la denominación de una empresa en el título de los actos de la
agenda de altos cargos y enlaza los contratos no competitivos (negociado, emergencia, directa,
menor) de la misma conselleria en los 365 días siguientes. Aquí se revisa fila a fila la tabla
publicada (site/src/data/agenda_no_competitivos.parquet) y se mide qué filtros quitarían los
falsos positivos sistemáticos.

- ``muestra``: exporta la tabla con su clave (fecha_acto, cargo, empresa, organo, unidad, objeto,
  fecha, importe y ``dup``, ordinal de filas idénticas) y columnas vacías para la revisión; no
  sobrescribe una revisión existente;
- ``resumen`` (por defecto): lee la revisión de
  data/raw/revisiones/revision_agenda_no_competitivos.csv, cuenta cada categoría y simula los
  filtros propuestos (filas que quita cada uno y cuántas de interés alto se pierden).

Columnas de la revisión: ``identificacion`` (correcta/dudosa/erronea), ``relacion``
(relacionada/no_relacionada/incierta), ``explicacion_alternativa`` (exclusividad, emergencia,
suministro_recurrente, acto_institucional, ninguna), ``interes`` (alto/medio/bajo) y ``nota``.

Uso:  uv run python analysis/revision_pesos/18_revision_agenda.py [muestra|resumen]
"""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R))

from analysis.agenda import nucleo  # noqa: E402

PARQUET = R / "site/src/data/agenda_no_competitivos.parquet"
SALIDA = R / "data/raw/revisiones/revision_agenda_no_competitivos.csv"
CLAVE = ["fecha_acto", "cargo", "empresa", "organo", "unidad", "objeto", "fecha", "importe"]
CONTEXTO = ["titulo", "procedimiento", "tipo_tramitacion", "tipo", "dias"]
REVISION = ["identificacion", "relacion", "explicacion_alternativa", "interes", "nota"]
INICIO_DANA = pd.Timestamp("2024-10-29")

# Filtros propuestos para analysis/agenda.py (se simulan sobre la revisión).
MIN_IMPORTE = 3_000
INSTITUCIONAL = re.compile(
    r"(?i)inaugura|visita|asiste|jornada|presentaci|desayuno|sesi[oó]n pr[aá]ctica|entrevista|"
    r"premio|c[aá]tedra"
)
FARMA = re.compile(r"(?i)medicament|vacuna|principios? activos?")
# Palabras que, delante de la denominación, designan otra sociedad del mismo grupo.
PREFIJOS_OTRA = {"VIAJES", "FUNDACION", "CATEDRA"}
CENTRAL = re.compile(r"(?i)central de compras|\(SSCC\)|subsecretar")


def _sin_tildes(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def muestra() -> None:
    if SALIDA.exists():
        print(f"ya existe {SALIDA}; no se sobrescribe")
        return
    d = pd.read_parquet(PARQUET)
    out = d[CLAVE + CONTEXTO].copy()
    out.insert(len(CLAVE), "dup", out.groupby(CLAVE, dropna=False).cumcount())
    for c in REVISION:
        out[c] = ""
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(SALIDA, index=False)
    print(f"{len(out)} filas → {SALIDA}")


def mencion_dudosa(titulo: str, empresa: str) -> bool:
    """La denominación aparece en minúsculas (sustantivo común) o tras un prefijo de otra
    sociedad del grupo («Viajes El Corte Inglés», «Cátedra Pfizer»)."""
    n = nucleo(empresa)
    if not n:
        return False
    t = _sin_tildes(titulo)
    patron = r"[^A-Za-z0-9]*".join(map(re.escape, n.split()))
    m = re.search(patron, t, flags=re.IGNORECASE)
    if not m:
        return False
    if m.group(0).islower():
        return True
    previa = re.findall(r"[A-Za-z]+", t[: m.start()])
    return bool(previa) and previa[-1].upper() in PREFIJOS_OTRA


def filtros(d: pd.DataFrame) -> dict[str, pd.Series]:
    emergencia = d["tipo_tramitacion"].fillna("").str.contains("(?i)emergencia")
    return {
        "F1 importe < 3.000 €": d["importe"] < MIN_IMPORTE,
        "F2 negociado de medicamentos/vacunas (exclusividad)": (
            d["procedimiento"].fillna("").str.contains("(?i)negociado")
            & d["objeto"].fillna("").str.contains(FARMA)
        ),
        "F3 ayudas (convocatorias regladas)": d["tipo"].eq("subvencion"),
        "F4 emergencia con acto anterior al 29-10-2024": emergencia
        & (pd.to_datetime(d["fecha_acto"]) < INICIO_DANA),
        "F5 acto institucional (título)": d["titulo"].str.contains(INSTITUCIONAL),
        "F6 mención en minúsculas o con prefijo de otra sociedad": pd.Series(
            [mencion_dudosa(t, e) for t, e in zip(d["titulo"], d["empresa"], strict=True)],
            index=d.index,
        ),
        "F7 Sanidad: solo compras centrales (no departamentos)": d["organo"].str.contains(
            "(?i)sanidad"
        )
        & ~d["unidad"].fillna("").str.contains(CENTRAL),
        "F8 ventana de 180 días": d["dias"] > 180,
    }


def resumen() -> None:
    d = pd.read_csv(SALIDA)
    falta = d[REVISION[:-1]].isna().any(axis=1) | d[REVISION[:-1]].eq("").any(axis=1)
    print(f"{len(d)} filas revisadas ({int(falta.sum())} sin completar)\n")
    for c in REVISION[:-1]:
        print(d[c].value_counts().rename_axis(c).to_frame("n").T.to_string(), "\n")
    print(pd.crosstab(d["explicacion_alternativa"], d["interes"]).to_string(), "\n")

    alto = d["interes"].eq("alto")
    malo = d["identificacion"].ne("correcta") | d["interes"].eq("bajo")
    f = filtros(d)
    filas = []
    for nombre, m in f.items():
        filas.append(
            {
                "filtro": nombre,
                "quita": int(m.sum()),
                "de_ellas_bajo_o_mal_identificadas": int((m & malo).sum()),
                "medio_perdidas": int((m & d["interes"].eq("medio")).sum()),
                "alto_perdidas": int((m & alto).sum()),
            }
        )
    base = [k for k in f if not k.startswith(("F7", "F8"))]
    comb = pd.concat([f[k] for k in base], axis=1).any(axis=1)
    filas.append(
        {
            "filtro": "F1–F6 combinados",
            "quita": int(comb.sum()),
            "de_ellas_bajo_o_mal_identificadas": int((comb & malo).sum()),
            "medio_perdidas": int((comb & d["interes"].eq("medio")).sum()),
            "alto_perdidas": int((comb & alto).sum()),
        }
    )
    print(pd.DataFrame(filas).to_string(index=False), "\n")
    quedan = d[~comb]
    print(f"Tras F1–F6 quedan {len(quedan)} filas:")
    print(quedan["interes"].value_counts().to_string(), "\n")

    print("Filas de interés alto:")
    cols = ["empresa", "importe", "dias", "objeto", "nota"]
    print(d.loc[alto, cols].sort_values("importe", ascending=False).to_string(index=False))


if __name__ == "__main__":
    {"muestra": muestra, "resumen": resumen}[sys.argv[1] if len(sys.argv) > 1 else "resumen"]()
