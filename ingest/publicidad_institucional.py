"""Informes anuales de publicidad institucional de la Generalitat (Ley 12/2018, art. 14).

La Generalitat publica cada año, en GVA Oberta, cuatro PDF (descarga manual, ese dominio
no se consulta desde aquí; se dejan en ``data/raw/publicidad_institucional/``):

- «Desglose de los expedientes … por departamento, tipo de medio, medio de comunicación e
  importe sin IVA» y el mismo «por entidades del sector público instrumental»: cuánto se
  pagó a **cada medio** (cabecera, emisora, web), por conselleria o entidad y tipo de
  medio. Es el reparto que no se ve en los contratos de las agencias de medios.
- «Coste de las campañas … por departamentos» y «por entidades»: cada campaña o acción
  (título, tipo e importe).

Las tablas tienen celdas combinadas (conselleria y tipo de medio ocupan varias filas): se
leen con ``pdfplumber`` por coordenadas y cada fila hereda la etiqueta de la celda
combinada que la contiene; si una celda continúa en la página siguiente, la etiqueta se
arrastra.

Tablas:

- ``publicidad_institucional_medios``: anio, sector (departamentos o sector_publico),
  organismo, tipo_medio, medio, importe, fichero.
- ``publicidad_institucional_campanas``: anio, sector, organismo, campana, tipo, importe,
  fichero.

Uso:  uv run python -m ingest.publicidad_institucional
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd

from warehouse.build import connect

DIR = Path(__file__).resolve().parents[1] / "data/raw/publicidad_institucional"
RE_ANIO = re.compile(r"\b(20[12]\d)\b")
RE_IMPORTE = re.compile(r"^-?[\d.]+,\d{2}\s*€?$")


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def importe(texto: str | None) -> float | None:
    """«79.138,33 €» → 79138.33."""
    if not texto:
        return None
    t = texto.replace("€", "").replace(" ", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", t):
        return None
    return float(t.replace(".", "").replace(",", "."))


def _limpia(t: str | None) -> str | None:
    if t is None:
        return None
    t = re.sub(r"\s+", " ", t).strip()
    return t or None


def tipo_fichero(nombre: str) -> tuple[str, str] | None:
    """(clase, sector): clase «medios» o «campanas»; sector «departamentos» o
    «sector_publico»."""
    n = _nfc(nombre).lower()
    if n.startswith(("desglose", "desglossament")):
        clase = "medios"
    elif n.startswith(("coste", "cost ")):
        clase = "campanas"
    else:
        return None
    sector = "sector_publico" if re.search(r"sector p[uú]blic", n) else "departamentos"
    return clase, sector


RE_TITULO = re.compile(
    r"(?is)(?:TRAMITATS|TRAMITADOS)\s+PER\s+(?:LA\s+|EL\s+|L')?(.+?)\s*[-–]?\s*EXERCICI"
)
RE_CIFRA = re.compile(r"(-?\d{1,3}(?:\.\d{3})*,\d{2})\s*€?")


def organismo_titulo(texto: str) -> str | None:
    """«RELACIÓ … TRAMITATS PER PRESIDÈNCIA- EXERCICI 2019» → «PRESIDÈNCIA»."""
    m = RE_TITULO.search(texto or "")
    return _limpia(m.group(1)) if m else None


def _agrupa(xs: list[float], tol: float = 3) -> list[float]:
    out: list[float] = []
    for x in sorted(xs):
        if not out or x - out[-1] > tol:
            out.append(x)
    return out


def _columnas(page) -> list[float] | None:
    """Los cinco bordes verticales de la tabla (cuatro columnas)."""
    from collections import Counter

    cnt = Counter(round(e["x0"]) for e in page.vertical_edges)
    xs = _agrupa([x for x, n in cnt.items() if n >= 1])
    # fusiona bordes contiguos y se queda con los que más se repiten
    if len(xs) < 5:
        return None
    pesos = {x: sum(n for y, n in cnt.items() if abs(y - x) <= 3) for x in xs}
    top = sorted(sorted(xs, key=lambda x: -pesos[x])[:5])
    return top


def _bandas(page, x_ini: float, x_fin: float) -> list[tuple[float, float]]:
    ys = _agrupa(
        [e["top"] for e in page.horizontal_edges if e["x0"] <= x_ini + 3 and e["x1"] >= x_fin - 3],
        tol=1.5,
    )
    return [(a, b) for a, b in zip(ys, ys[1:], strict=False) if b - a > 4]


def _texto(page, x0: float, y0: float, x1: float, y1: float) -> str | None:
    return _limpia(page.crop((x0 + 0.5, y0 + 0.3, x1 - 0.5, y1 - 0.3)).extract_text())


def filas_pdf(ruta: Path, clase: str) -> list[list[str | None]]:
    """Filas [organismo, col1, col2, importe] de todo el PDF.

    Las columnas salen de los bordes verticales de cada página y las filas, de los bordes
    horizontales que cruzan la columna de medio (desgloses) o de tipo (campañas): así no
    importa que falte el borde entre dos celdas. El organismo es el del título de cada
    sección («… TRAMITATS PER X - EXERCICI …»). En los desgloses, el tipo de medio es una
    celda combinada: su etiqueta está en el tramo que delimitan los bordes de esa columna; un
    tramo sin etiqueta al principio de una página continúa el de la anterior, y al principio
    de una sección toma la del tramo siguiente."""
    import pdfplumber

    filas: list[list[str | None]] = []
    organismo: str | None = None
    tipo_prev: str | None = None
    with pdfplumber.open(ruta) as pdf:
        for page in pdf.pages:
            X = _columnas(page)
            if X is None:
                continue
            bandas = _bandas(page, X[2], X[3])
            # títulos: bandas cuyo texto a todo lo ancho contiene «TRAMITAT»
            eventos = []
            for y0, y1 in bandas:
                completo = _texto(page, X[0], y0, X[4], y1) or ""
                org = organismo_titulo(completo)
                if org:
                    eventos.append(("titulo", y0, y1, org))
                    continue
                imp = _texto(page, X[3], y0, X[4], y1)
                if importe(imp) is None:
                    continue
                c1 = _texto(page, X[1], y0, X[2], y1)
                c2 = _texto(page, X[2], y0, X[3], y1)
                eventos.append(("fila", y0, y1, [c1, c2, imp]))
            if clase == "campanas":
                for tipo, _, _, v in eventos:
                    if tipo == "titulo":
                        organismo = v
                    else:
                        filas.append([organismo, v[0], v[1], v[2]])
                continue
            palabras = [w for w in page.extract_words() if X[1] - 1 <= w["x0"] < X[2] - 1]
            bordes = [
                e["top"]
                for e in page.horizontal_edges
                if e["x0"] <= X[1] + 3 and e["x1"] >= X[2] - 3
            ]
            secciones: list[list] = [[]]
            for ev in eventos:
                if ev[0] == "titulo":
                    secciones.append([ev])
                else:
                    secciones[-1].append(ev)
            for sec in secciones:
                nueva = bool(sec) and sec[0][0] == "titulo"
                if nueva:
                    organismo = sec[0][3]
                filas_sec = [ev for ev in sec if ev[0] == "fila"]
                if not filas_sec:
                    continue
                ini, fin = filas_sec[0][1], filas_sec[-1][2]
                ys = sorted({round(y, 1) for y in bordes if ini - 1 <= y <= fin + 1} | {ini, fin})
                segs = [(a, b) for a, b in zip(ys, ys[1:], strict=False) if b - a > 2]
                etiquetas: list[str | None] = []
                for a, b in segs:
                    ws = [
                        w
                        for w in palabras
                        if a <= (w["top"] + w["bottom"]) / 2 <= b
                        and not re.match(r"(?i)^(tipus|tipo)$", w["text"])
                    ]
                    etiquetas.append(" ".join(w["text"] for w in ws) or None)
                for k in range(len(segs)):
                    if etiquetas[k] is None:
                        if k == 0 and not nueva:
                            etiquetas[k] = tipo_prev
                        else:
                            etiquetas[k] = next((e for e in etiquetas[k + 1 :] if e), None)
                for _, y0, y1, v in filas_sec:
                    y = (y0 + y1) / 2
                    k = next((i for i, (a, b) in enumerate(segs) if a - 0.5 <= y <= b + 0.5), None)
                    tipo = etiquetas[k] if k is not None else tipo_prev
                    if tipo:
                        tipo_prev = tipo
                    filas.append([organismo, tipo, v[1], v[2]])
    return filas


def leer(ruta: Path) -> pd.DataFrame | None:
    t = tipo_fichero(ruta.name)
    if t is None:
        return None
    clase, sector = t
    m = RE_ANIO.search(_nfc(ruta.name))
    anio = int(m.group(1)) if m else None
    out = []
    for org, tipo, texto, imp in filas_pdf(ruta, clase):
        valor = importe(imp)
        if valor is None or texto is None:
            continue  # cabeceras, títulos y totales sin importe
        if re.fullmatch(r"(?i)total.*", texto):
            continue
        if clase == "medios":
            out.append({"organismo": org, "tipo_medio": tipo, "medio": texto, "importe": valor})
        else:
            # columnas: organismo, campaña, tipo, coste: la campaña es la 2.ª columna
            out.append({"organismo": org, "campana": tipo, "tipo": texto, "importe": valor})
    if not out:
        return None
    df = pd.DataFrame(out)
    return df.assign(anio=anio, sector=sector, clase=clase, fichero=_nfc(ruta.name))


def cargar(dir_: Path = DIR) -> dict[str, pd.DataFrame]:
    medios, campanas = [], []
    for ruta in sorted(dir_.glob("*.pdf")):
        df = leer(ruta)
        if df is None:
            print(f"  (sin filas) {ruta.name}")
            continue
        (medios if df["clase"].iat[0] == "medios" else campanas).append(df.drop(columns="clase"))
    return {
        "publicidad_institucional_medios": pd.concat(medios, ignore_index=True),
        "publicidad_institucional_campanas": pd.concat(campanas, ignore_index=True),
    }


def main() -> None:
    if not any(DIR.glob("*.pdf")):
        print(f"(sin PDF en {DIR})")
        return
    res = cargar()
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
            print(f"{nombre}: {len(df)} filas, {df['importe'].sum() / 1e6:.1f} M€")


if __name__ == "__main__":
    main()
