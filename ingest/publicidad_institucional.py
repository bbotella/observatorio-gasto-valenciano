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

import hashlib
import json
import re
import subprocess
import unicodedata
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pandas as pd

from warehouse.build import connect

DIR = Path(__file__).resolve().parents[1] / "data/raw/publicidad_institucional"
SEMILLAS = DIR.parents[1] / "semillas/publicidad"
PORTAL = "https://gvaoberta.gva.es/es/publicidad-y-promocion-institucional"
RE_ANIO = re.compile(r"(?<!\d)(20\d{2})(?!\d)")
RE_IMPORTE = re.compile(r"^-?[\d.]+,\d{2}\s*€?$")
# Excepciones documentales de 2019, ancladas a la edición comprobada.
MEDIOS_IGUALDAD = "4bfa870ea9b54c0788a72fb52203962594203958a0977d1819766c4e107edce6"
MEDIOS_CIRCUIT = "221dbf1014bf0ed1763e7ea45f9bc60f1fd8dc8498dca36ddad170a3f5cb382c"

# La columna de medio contiene a veces un nombre de persona. La huella del
# literal permite sustituirlo también en la copia de trabajo que se versiona.
SOPORTES = {
    "4ad6f1f6175733b985e4e3af6ae5acc8113b1ba73dd52f1af85694e72e43f954": "[persona física]",
    "33e6622b89b6754131794ea1d0461c9e98a21f3c7a55632fca7e0a30ddcf462f": "Revista Beat",
    "50d292ddab30d9543b1b40d852feaa9ee0637ed3c5d6183305fabb1d145b77d3": "[persona física]",
    "db959a7d4fc57ccf8f7167f56492ad3a212444a07c9c1620729a39c17093e5e1": "[persona física]",
    "c978a7f7d15b24cf20c07a1f3798d0417e51c93e1e7e462d1bc217fb2ddcddc5": "Verlanga",
}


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
    if m := re.fullmatch(r"\d+_(mitjans|accions)_comunicacio_(spi|conselleries)_20\d\d\.pdf", n):
        return (
            "medios" if m[1] == "mitjans" else "campanas",
            "sector_publico" if m[2] == "spi" else "departamentos",
        )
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
    (r"TERRITORIA I DE LA RECUPERACIÓ", "TERRITORI I DE LA RECUPERACIÓ"),
    (r"SERVICIS", "SERVEIS"),
    (r"VICEPRESID[EÈ]NCIA PRIMERA I(?= CONSELLERIA D.IGUALTAT)", "VICEPRESIDÈNCIA I"),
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
    resto = texto[: m.start()].strip()
    # En cabeceras a dos líneas «IVA» invade la primera fila del desglose.
    return "" if resto == "IVA" else resto, m.group(0).strip()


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


def filas_pdf(ruta: Path, clase: str, *, con_pagina: bool = False) -> list[list]:
    """Filas [organismo, col1, col2, importe] de todo el PDF.

    Las columnas salen de los bordes verticales de cada página y las filas, de los bordes
    horizontales que cruzan la columna de medio (desgloses) o de tipo (campañas): así no
    importa que falte el borde entre dos celdas. El organismo es el del título de cada
    sección («… TRAMITATS PER X - EXERCICI …»). En los desgloses, el tipo de medio es una
    celda combinada: su etiqueta está en el tramo que delimitan los bordes de esa columna; un
    tramo sin etiqueta al principio de una página continúa el de la anterior, y al principio
    de una sección toma la del tramo siguiente."""
    import pdfplumber

    filas: list[list] = []
    organismo: str | None = None
    tipo_prev: str | None = None
    pendientes: list[int] = []  # filas cuya celda de tipo sigue en la página siguiente
    with pdfplumber.open(ruta) as pdf:
        for page in pdf.pages:
            localizador = [page.page_number] if con_pagina else []
            X = _columnas(page)
            if X is None:
                continue
            bandas = _bandas(page, X[2], X[3])
            # Al pasar de página puede faltar la raya horizontal de cierre.
            # Exigir los dos lados de la última celda y un importe en ella.
            if bandas:
                fin = bandas[-1][1]
                borde = min(
                    max(
                        (e["bottom"] for e in page.vertical_edges if abs(e["x0"] - x) <= 2),
                        default=fin,
                    )
                    for x in X[3:5]
                )
                if borde > fin + 4 and importe(_texto(page, X[3], fin, X[4], borde)) is not None:
                    bandas.append((fin, borde))
            bandas = _divide(page, bandas, X[3], X[4])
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
                        filas.append([organismo, v[0], v[1], v[2], *localizador])
                continue
            palabras = [w for w in page.extract_words() if X[1] - 1 <= w["x0"] < X[2] - 1]
            # Los fondos blancos de una celda combinada pueden ser una serie
            # de rectángulos independientes. No son separaciones del soporte.
            visibles = page.filter(
                lambda e: e.get("stroke") or e.get("non_stroking_color") not in (1, (1, 1, 1))
            )
            bordes = _bordes_y(visibles, X[1], X[2])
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
                    filas.append([organismo, tipo, v[1], v[2], *localizador])
    return filas


def leer(ruta: Path) -> pd.DataFrame | None:
    t = tipo_fichero(ruta.name)
    if t is None:
        return None
    clase, sector = t
    m = RE_ANIO.search(_nfc(ruta.name))
    anio = int(m.group(1)) if m else None
    huella = hashlib.sha256(ruta.read_bytes()).hexdigest()
    out = []
    for org, tipo, texto, imp, pagina in filas_pdf(ruta, clase, con_pagina=True):
        valor = importe(imp)
        if clase == "campanas" and tipo and not texto:
            texto = "Sin tipo indicado"
        if valor is None or texto is None:
            continue  # cabeceras, títulos y totales sin importe
        if re.fullmatch(r"(?i)total.*", texto):
            # Partidas sin cabecera de Igualtat. Las dos completan exactamente
            # el coste del organismo en el informe independiente de acciones.
            if (
                huella != MEDIOS_IGUALDAD
                or pagina != 2
                or texto not in {"total cinema", "total televisió"}
            ):
                continue
            texto = texto.removeprefix("total ").capitalize() + " sin medio identificado"
        if clase == "medios":
            texto = SOPORTES.get(hashlib.sha256(texto.encode()).hexdigest(), texto)
            out.append({"organismo": org, "tipo_medio": tipo, "medio": texto, "importe": valor})
        else:
            # columnas: organismo, campaña, tipo, coste: la campaña es la 2.ª columna
            out.append({"organismo": org, "campana": tipo, "tipo": texto, "importe": valor})
        out[-1]["pagina"] = pagina
    if not out:
        return None
    df = pd.DataFrame(out)
    df["organismo_informe"] = df["organismo"]
    df["organismo"] = df["organismo"].map(lambda o: organismo_canonico(o, sector))
    return df.assign(anio=anio, sector=sector, clase=clase, fichero=_nfc(ruta.name))


def contrastar(ruta: Path, df: pd.DataFrame) -> None:
    """Contraste independiente de todos los importes, incluyendo repeticiones y página."""
    texto = subprocess.check_output(["pdftotext", "-layout", str(ruta), "-"]).decode()
    fuente = Counter(
        (i, Decimal(x.replace(".", "").replace(" ", "").replace(",", ".")))
        for i, pagina in enumerate(texto.split("\f"), 1)
        for x in re.findall(r"(-?\d+(?:[. ]\d{3})*,\d\d)\b", pagina)
    )
    if hashlib.sha256(ruta.read_bytes()).hexdigest() == MEDIOS_CIRCUIT:
        # La página 8 también imprime el subtotal sin etiqueta. Solo se
        # descuenta una aparición si la suma de las filas lo reproduce.
        importe_circuit = sum(
            Decimal(str(r.importe))
            for r in df.itertuples()
            if r.pagina == 8 and r.organismo == "Circuit Ricardo Tormo"
        )
        if importe_circuit != Decimal("45554.26"):
            raise ValueError("No cuadra el subtotal del Circuit en la página 8")
        fuente[8, importe_circuit] -= 1
    leidos = Counter((r.pagina, Decimal(str(r.importe))) for r in df.itertuples())
    if not fuente or leidos != fuente or df.isna().any().any():
        raise ValueError(f"Revisar el desglose por página de {ruta.name}")
    anio = df.anio.iat[0]
    if not re.search(rf"EXERCICI\s+{anio}\b", texto, re.I):
        raise ValueError("El ejercicio del informe y el del nombre no coinciden")


def preparar_edicion(rutas: dict[Path, str], fecha: str, destino: Path = SEMILLAS):
    """Genera una copia tabular auditable de los cuatro informes descargados en el navegador."""
    documentos = []
    marcos = []
    for ruta, url in sorted(rutas.items()):
        if not url.startswith("https://gvaoberta.gva.es/documents/"):
            raise ValueError("Se necesita el enlace oficial al PDF")
        df = leer(ruta)
        if df is None:
            raise ValueError(f"Informe sin identificar: {ruta.name}")
        contrastar(ruta, df)
        documentos.append(
            {
                "fichero": _nfc(ruta.name),
                "url": url,
                "sha256": hashlib.sha256(ruta.read_bytes()).hexdigest(),
                "filas": len(df),
                "centimos": int((df.importe * 100).round().sum()),
            }
        )
        marcos.append(df.assign(url=url))
    df = pd.concat(marcos, ignore_index=True)
    comprobar_edicion(df, documentos)
    destino.mkdir(exist_ok=True, parents=True)
    ruta = destino / f"{df.anio.iat[0]}.parquet"
    df.to_parquet(ruta, index=False)
    info = {
        "fecha": fecha,
        "informes": documentos,
        "sha256": hashlib.sha256(ruta.read_bytes()).hexdigest(),
    }
    ruta.with_suffix(".json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n")
    return ruta


def comprobar_edicion(df, documentos):
    if (
        len(documentos) != 4
        or df.anio.nunique() != 1
        or len({d["url"] for d in documentos}) != 4
        or len({d["sha256"] for d in documentos}) != 4
    ):
        raise ValueError("Faltan informes de publicidad o están repetidos")
    esperados = {
        (c, s) for c in ("medios", "campanas") for s in ("departamentos", "sector_publico")
    }
    for d in documentos:
        m = df[df.fichero == d["fichero"]]
        if (
            len(m) != d["filas"]
            or m.empty
            or not m.url.eq(d["url"]).all()
            or int((m.importe * 100).round().sum()) != d["centimos"]
            or not m.pagina.ge(1).all()
            or m[["clase", "sector"]].drop_duplicates().shape[0] != 1
        ):
            raise ValueError("La copia tabular no coincide con su ficha")
        esperados.discard((m.clase.iat[0], m.sector.iat[0]))
    if esperados or sum(d["filas"] for d in documentos) != len(df):
        raise ValueError("Edición de publicidad incompleta")


def ediciones(base: Path):
    for ruta in sorted(base.glob("20??.parquet")):
        ficha = json.loads(ruta.with_suffix(".json").read_text())
        if hashlib.sha256(ruta.read_bytes()).hexdigest() != ficha["sha256"]:
            raise ValueError("Ha cambiado la copia tabular de publicidad")
        df = pd.read_parquet(ruta)
        comprobar_edicion(df, ficha["informes"])
        if not df.anio.eq(int(ruta.stem)).all():
            raise ValueError("Ejercicio incorrecto en la copia de publicidad")
        yield df


def cargar(dir_: Path = DIR, semillas: Path = SEMILLAS) -> dict[str, pd.DataFrame]:
    muestras = list(ediciones(semillas))
    cubiertos = {int(m.anio.iat[0]) for m in muestras}
    for ruta in sorted(dir_.glob("*.pdf")):
        if (m := RE_ANIO.search(ruta.name)) and int(m[1]) in cubiertos:
            continue  # una única edición por ejercicio, incluso con los PDF presentes
        df = leer(ruta)
        if df is not None:
            muestras.append(df.assign(url=PORTAL))
    if not muestras:
        return {}
    filas = pd.concat(muestras, ignore_index=True)
    return {
        "publicidad_institucional_" + clase: g.drop(columns=["clase"]).dropna(axis=1, how="all")
        for clase, g in filas.groupby("clase")
    }


def main() -> None:
    res = cargar()
    if not res:
        return
    with connect() as con:
        for nombre, df in res.items():
            con.register("_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {nombre} AS SELECT * FROM _df")
            con.unregister("_df")
            print(f"{nombre}: {len(df)} filas, {df['importe'].sum() / 1e6:.1f} M€")


if __name__ == "__main__":
    main()
