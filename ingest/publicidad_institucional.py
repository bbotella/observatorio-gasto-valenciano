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


# Título de sección: «RELACIÓ … DELS EXPEDIENTS DE PUBLICITAT TRAMITATS PER X - EXERCICI».
# La redacción varía entre años y entidades: «TRAMITAT», «TRAMITAS», «PEL», «PERL», «DEL
# PALAU DE LES ARTS TRAMITATS PER LA CONSELLERIA …», «TRAMITATS» sin preposición.
RE_TITULO = re.compile(
    r"(?is)(?:EXPEDIENTS|EXPEDIENTES)\s+DE\s+PUBLICI(?:TAT|DAD)\s+(.+?)\s*[-–]?\s*(?:EXERCICI|\Z)"
)
RE_TITULO_PREFIJO = re.compile(
    r"(?i)^(?:(?:TRAMITA\w*|TRAMITADOS)\s+)?(?:(?:PERL?|PEL|POR|DEL|DE)\s+)?"
    r"(?:(?:LA|EL)\s+|L\s*['’´]\s*)?"
)
RE_TITULO_TRAMITADO = re.compile(r"(?i)\s+TRAMITA\w*\s+(?:PERL?|PEL|POR)\s+.*$")


def organismo_titulo(texto: str) -> str | None:
    """«RELACIÓ … TRAMITATS PER PRESIDÈNCIA- EXERCICI 2019» → «PRESIDÈNCIA»; «… DEL PALAU
    DE LES ARTS TRAMITATS PER LA CONSELLERIA … – EXERCICI» → «PALAU DE LES ARTS»."""
    m = RE_TITULO.search(texto or "")
    if not m:
        return None
    org = RE_TITULO_PREFIJO.sub("", _limpia(m.group(1)) or "")
    org = RE_TITULO_TRAMITADO.sub("", org)
    return _limpia(org.strip(" -–"))


# Nombre único de cada entidad del sector público: los informes escriben el mismo organismo de
# muchas formas («IVC», «L’IVC», «INSTITUT VALENCIÀ DE CULTURA -(IVC)»…).
ENTIDADES = [
    (r"TURISME", "Turisme Comunitat Valenciana"),
    (r"CIUTAT DE LES ARTS|CACSA", "Ciutat de les Arts i les Ciències (CACSA)"),
    (
        r"PROJECTES TEM|TRAN\w*FORMACI|SPTCV",
        "Societat de Projectes Temàtics / Transformació Digital (SPTCV)",
    ),
    (r"PALAU DE LES ARTS", "Palau de les Arts"),
    (r"RICARDO TORMO|CIRCUIT DEL MOTOR", "Circuit Ricardo Tormo"),
    (r"CONSORCI DE MUSEUS", "Consorci de Museus (CMCV)"),
    (r"HABITATGE I S[OÒ]L|EVHA", "Entitat Valenciana d'Habitatge i Sòl (EVHA)"),
    (r"FERROCARRILS|\bFGV\b", "Ferrocarrils de la Generalitat Valenciana (FGV)"),
    (r"ART MODERN|\bIVAM\b", "Institut Valencià d'Art Modern (IVAM)"),
    (r"COMPETI|\bIVACE\b", "Institut Valencià de Competitivitat i Innovació (IVACE)"),
    (r"INSTITUT VALENCI[AÀ] DE CULTURA|\bIVC\b", "Institut Valencià de Cultura (IVC)"),
    (r"FINANCES|\bIVF\b", "Institut Valencià de Finances (IVF)"),
    (r"LABORA|OCUPACI[OÓ] I FORMACI", "Labora"),
    (r"AG[EÈ]NCIA VALENCIANA DE LA INNOVACI|\bAVI\b", "Agència Valenciana de la Innovació (AVI)"),
    (r"AEROCAS|AEROPORT DE CASTELL", "Aeroport de Castelló (AEROCAS)"),
    (r"MISTERI D.ELX", "Patronat del Misteri d'Elx"),
    (r"VAERSA|APROVECHAMIENTO ENERG", "VAERSA"),
]
# Departamentos: solo se corrigen variantes de escritura; los cambios de nombre reales (cada
# gobierno reorganiza las consellerias) se mantienen.
CORRECCIONES = [
    (r"\s*\(COFINAN[^)]*\)", ""),
    (r"\s+,", ","),
    (r"\bY\b", "I"),
    (r"^CONSELLERIA (?!D[E'])", "CONSELLERIA DE "),
    (r"^CONSELLERIA DE (?=[AEIOUÀÈÉÍÒÓÚ])", "CONSELLERIA D'"),
    (r"HISENDA ECONOM[IÍ]A", "HISENDA, ECONOMIA"),
    (r"SERVICIS", "SERVEIS"),
    (r"VICEPRESID[EÈ]NCIA PRIMERA I", "VICEPRESIDÈNCIA I"),
    (r"UNIVERSITATS I ESPORT", "UNIVERSITATS I OCUPACIÓ"),
    (r"^CONSELLERIA D'IGUALTAT I POL[IÍ]TIQUES INCLUSIVES.*",
     "VICEPRESIDÈNCIA I CONSELLERIA D'IGUALTAT I POLÍTIQUES INCLUSIVES"),
    (r"ADMINISTRACIONS P[UÚ]BLIQUES", "ADMINISTRACIÓ PÚBLICA"),
]  # fmt: skip


def organismo_canonico(nombre: str | None, sector: str) -> str | None:
    """Nombre único del organismo: entidades del sector público por su nombre común;
    consellerias con la escritura corregida (comillas, espacios, «Y» por «I»…)."""
    if not nombre:
        return None
    n = re.sub(r"[´’`]", "'", _nfc(nombre)).upper()
    n = re.sub(r"\s+", " ", n).strip()
    if sector == "sector_publico":
        for patron, canonico in ENTIDADES:
            if re.search(patron, n):
                return canonico
        return n
    for patron, sust in CORRECCIONES:
        n = re.sub(patron, sust, n)
    return n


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


def _cubre(tramos: list[tuple[float, float]], ini: float, fin: float) -> bool:
    """¿Cubren los tramos [x0, x1] (unidos) todo el intervalo [ini, fin]?"""
    x = ini
    for a, b in sorted(tramos):
        if a > x + 1:
            return False
        x = max(x, b)
        if x >= fin:
            return True
    return x >= fin


def _bordes_y(page, x_ini: float, x_fin: float) -> list[float]:
    """Alturas de los bordes horizontales que cruzan [x_ini, x_fin]. Algunos PDF dibujan
    cada borde en varios trozos: se unen los que están a la misma altura."""
    claves = _agrupa([e["top"] for e in page.horizontal_edges], tol=1.5)
    if not claves:
        return []
    por_y: dict[float, list[tuple[float, float]]] = {y: [] for y in claves}
    for e in page.horizontal_edges:
        y = min(claves, key=lambda k: abs(k - e["top"]))
        por_y[y].append((e["x0"], e["x1"]))
    return [y for y in claves if _cubre(por_y[y], x_ini + 3, x_fin - 3)]


def _bandas(page, x_ini: float, x_fin: float) -> list[tuple[float, float]]:
    """Filas delimitadas por los bordes horizontales que cruzan [x_ini, x_fin]."""
    ys = _bordes_y(page, x_ini, x_fin)
    return [(a, b) for a, b in zip(ys, ys[1:], strict=False) if b - a > 4]


RE_FIN_IMPORTE = re.compile(r"(-?\d[\d. ]*,\s?\d{2})\s*€?\s*$")


def _parte_importe(texto: str | None) -> tuple[str, str | None]:
    """«N 81.799,84 €» → («N», «81.799,84 €»): a veces el nombre del medio invade la
    columna del importe."""
    if not texto:
        return "", None
    m = RE_FIN_IMPORTE.search(texto)
    if not m:
        return texto, None
    return texto[: m.start()].strip(), m.group(0).strip()


def _divide(page, bandas, x_imp0: float, x_imp1: float) -> list[tuple[float, float]]:
    """Si a una banda le falta un borde interior y contiene varios importes, la divide a
    medio camino entre las líneas de cada importe."""
    finales = [
        w
        for w in page.extract_words()
        if x_imp0 < (w["x0"] + w["x1"]) / 2 < x_imp1 and re.search(r",\d{2}$", w["text"])
    ]
    out = []
    for a, b in bandas:
        ys = sorted(
            {round((w["top"] + w["bottom"]) / 2, 1) for w in finales
             if a < (w["top"] + w["bottom"]) / 2 < b}
        )  # fmt: skip
        if len(ys) < 2:
            out.append((a, b))
            continue
        cortes = [a] + [(y0 + y1) / 2 for y0, y1 in zip(ys, ys[1:], strict=False)] + [b]
        out.extend(zip(cortes, cortes[1:], strict=False))
    return out


def _texto(page, x0: float, y0: float, x1: float, y1: float) -> str | None:
    """Texto de la celda: los caracteres cuyo centro cae dentro. Un recorte normal se
    quedaría también con los que solo la rozan (en algunos PDF las letras sobresalen un
    punto de su fila y se mezclarían con las de la fila vecina)."""

    def dentro(o) -> bool:
        if o.get("object_type") != "char":
            return False
        cx, cy = (o["x0"] + o["x1"]) / 2, (o["top"] + o["bottom"]) / 2
        return x0 < cx < x1 and y0 < cy < y1

    return _limpia(page.filter(dentro).extract_text())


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
    pendientes: list[int] = []  # filas cuya celda de tipo sigue en la página siguiente
    with pdfplumber.open(ruta) as pdf:
        for page in pdf.pages:
            X = _columnas(page)
            if X is None:
                continue
            bandas = _divide(page, _bandas(page, X[2], X[3]), X[3], X[4])
            # títulos: bandas cuyo texto a todo lo ancho contiene «TRAMITAT»
            eventos = []
            for y0, y1 in bandas:
                completo = _texto(page, X[0], y0, X[4], y1) or ""
                org = organismo_titulo(completo)
                if org:
                    eventos.append(("titulo", y0, y1, org))
                    continue
                resto, imp = _parte_importe(_texto(page, X[3], y0, X[4], y1))
                if importe(imp) is None:
                    continue
                c1 = _texto(page, X[1], y0, X[2], y1)
                c2 = _texto(page, X[2], y0, X[3], y1)
                if resto:  # final del nombre que invade la columna del importe
                    c2 = f"{c2 or ''}{resto}"
                eventos.append(("fila", y0, y1, [c1, c2, imp]))
            if clase == "campanas":
                for tipo, _, _, v in eventos:
                    if tipo == "titulo":
                        organismo = v
                    else:
                        filas.append([organismo, v[0], v[1], v[2]])
                continue
            palabras = [w for w in page.extract_words() if X[1] - 1 <= w["x0"] < X[2] - 1]
            bordes = _bordes_y(page, X[1], X[2])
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
                continua = not nueva  # la sección viene de la página anterior
                if nueva:
                    pendientes = []  # la celda combinada anterior acabó sin etiqueta
                elif pendientes and etiquetas and etiquetas[0]:
                    # la etiqueta de la celda que empezó en la página anterior está aquí
                    for i in pendientes:
                        filas[i][1] = etiquetas[0]
                    pendientes = []
                sigue_pendiente = continua and bool(pendientes) and not etiquetas[0]
                for k in range(len(segs)):
                    if etiquetas[k] is None:
                        if k == 0 and continua and not pendientes:
                            etiquetas[k] = tipo_prev
                        elif not (k == 0 and sigue_pendiente):
                            etiquetas[k] = next((e for e in etiquetas[k + 1 :] if e), None)
                for _, y0, y1, v in filas_sec:
                    y = (y0 + y1) / 2
                    k = next((i for i, (a, b) in enumerate(segs) if a - 0.5 <= y <= b + 0.5), None)
                    tipo = etiquetas[k] if k is not None else tipo_prev
                    if tipo:
                        tipo_prev = tipo
                    elif k is not None and (k == len(segs) - 1 or (k == 0 and sigue_pendiente)):
                        # celda combinada sin etiqueta en esta página: puede tenerla en la
                        # siguiente
                        pendientes.append(len(filas))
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
    df["organismo_informe"] = df["organismo"]
    df["organismo"] = df["organismo"].map(lambda o: organismo_canonico(o, sector))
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
