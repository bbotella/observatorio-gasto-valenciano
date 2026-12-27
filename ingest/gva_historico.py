"""Ejecución presupuestaria histórica (2019-) de la Generalitat Valenciana y sus OO.AA.

En dadesobertes.gva.es la ejecución (NEFIS) solo existe desde 2024 (ver ``gva_ckan``). Para
la línea base 2019-2023 (y como contraste desde 2024) se usan tres fuentes, todas
normalizadas al formato largo de ``gva_ckan.COLUMNAS`` (concatenable con NEFIS):

1. **Sindicatura de Comptes, "Dades individuals i agregats"**
   (``fuente="sindicatura_cuenta_general"``):
   estados de liquidación de la Cuenta General rendida, un XLS(X) por entidad y ejercicio.
   - Administración de la Generalitat (``V_11100_X120``): gastos e ingresos por capítulo,
     fases inicial/definitivo/comprometido/reconocido/pagado. ``entidad_codigo='G001'``.
   - Secciones presupuestarias (consellerias, ``V_119SS_X192``): gastos por capítulo y fase,
     ``clasificacion='organica'``, ``codigo`` = sección ('10' Sanidad…), ``capitulo`` = capítulo.
   - Organismos autónomos (``V_21xxx_X12x``): como la Administración, con el código de ente
     NEFIS cuando se puede casar por nombre (``CODIGOS_NEFIS``).
   Ejercicios: 1983-2025 (OO.AA. 2025 aún sin XLS a 2026-12).
2. **Ministerio de Hacienda, Liquidación de presupuestos de las CC.AA.** (SGCIEF,
   ``fuente='hacienda_ccaa_liquidacion'``): consolidado de la CA (Generalitat + OO.AA. +
   entes con presupuesto limitativo), capítulos x fases (inicial, definitivo, reconocido,
   pagado) y áreas/políticas de gasto x capítulo (reconocido). 2002-2024.
3. **Ministerio de Hacienda, Ejecución presupuestaria mensual de las CC.AA.** (CIMCANET,
   ``fuente='hacienda_ccaa_mensual'``): consolidado, datos acumulados al mes, capítulos x
   fases (incluye comprometido y pagos de cerrados). 2010-hoy. Única fuente con 2025 completo
   en ejecución consolidada antes de la liquidación definitiva.

Importes en euros (Hacienda publica en miles: se multiplican por 1.000).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path

import httpx
import lxml.html
import polars as pl

from ingest.gva_ckan import COLUMNAS
from ingest.http import RAW_DIR, client, download, get
from pipeline.periodos import ejercicios_cerrados

RAW = RAW_DIR / "gva_historico"

SINDICATURA = "https://www.sindicom.gva.es"
SINDICATURA_LISTADO = f"{SINDICATURA}/va/badespav1"
CATEGORIAS_SINDICATURA = ("Administración de la Generalitat", "Organismos autónomos")

SGCIEF = "https://serviciostelematicosext.hacienda.gob.es/SGCIEF"
LIQ_CCAA = f"{SGCIEF}/PublicacionLiquidaciones/aspx"
CIMCANET = f"{SGCIEF}/Cimcanet/aspx/consulta"
CCAA_CV = "17"  # código de la Comunitat Valenciana en SGCIEF/CIMCANET
ENTIDAD_CONSOLIDADO = ("CA17", "Comunitat Valenciana (consolidado Hacienda)")
ENTIDAD_GENERALITAT = ("G001", "Generalitat Valenciana")

MESES = (
    "Enero Febrero Marzo Abril Mayo Junio Julio Agosto Septiembre Octubre Noviembre Diciembre"
).split()

# Código de ente NEFIS (cd_org_ent) de los OO.AA., casado por fragmentos del nombre
# (en valenciano, como los publica la Sindicatura, o castellano).
CODIGOS_NEFIS = {
    "joventut": "0020",
    "joventud": "0020",
    "juventud": "0020",
    "investigacions agr": "0023",
    "investigaciones agr": "0023",
    "cartogr": "0043",
    "labora": "0053",
    "salut en el treball": "0072",
    "salud en el trabajo": "0072",
    "tributari": "0101",
    "tributaria": "0101",
    "transport metropolit": "0105",
    "transporte metropolit": "0105",
    "emergenc": "0107",
    "seguritat i resposta": "0107",
    "proteccio del territori": "0119",
    "proteccion del territorio": "0119",
    "seguretat ferrov": "0120",
    "seguridad ferrov": "0120",
    "estadistic": "0121",
}

# Cabeceras -> fase (Sindicatura, modelo único de liquidación)
FASES_SIND_GASTO = {
    "INICIAL": "inicial",
    "DEFINITIVA": "definitivo",
    "COMPROMETID.": "comprometido",
    "RECON. NETAS": "reconocido",
    "PAGOS": "pagado",
}
FASES_SIND_INGRESO = {
    "INICIAL": "inicial",
    "DEFINITIVA": "definitivo",
    "RECON. NETOS": "reconocido",
    "NETA": "pagado",  # recaudación neta
}
# Hacienda liquidación (DescargaEconomicaDC): columnas 1-4
FASES_LIQ = ("inicial", "definitivo", "reconocido", "pagado")
# CIMCANET: cabecera normalizada -> fase
FASES_MENSUAL_GASTO = {
    "creditos iniciales": "inicial",
    "creditos totales": "definitivo",
    "compromisos de gasto": "comprometido",
    "obligaciones reconocidas": "reconocido",
    "pagos ejercicio corriente": "pagado",
    "pagos ejercicios cerrados": "pagado_cerrados",
}
FASES_MENSUAL_INGRESO = {
    "prevision inicial": "inicial",
    "previsiones definitivas": "definitivo",
    "derechos reconocidos": "reconocido",
    "recaudacion ejercicio corriente": "pagado",
    "recaudacion ejercicios cerrados": "pagado_cerrados",
}

_RE_CAP = re.compile(r"^\s*(\d)\.\s*(.*?)\s*$")


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _norm(s) -> str:
    """Minúsculas, sin tildes y con espacios colapsados."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().lower()


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, int | float):
        return float(v)
    s = str(v).strip()
    if not s or s in {"-", "--"}:
        return None
    if "," in s:  # formato español 1.234,56
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def leer_hojas(path: Path) -> dict[str, list[list]]:
    """Lee todas las hojas de un .xls (xlrd) o .xlsx (openpyxl) como listas de filas."""
    path = Path(path)
    with path.open("rb") as f:
        cabecera = f.read(8)
    if cabecera.startswith(b"\xd0\xcf\x11\xe0"):  # OLE2 = .xls
        import xlrd

        wb = xlrd.open_workbook(path)
        return {s.name: [s.row_values(i) for i in range(s.nrows)] for s in wb.sheets()}
    if cabecera.startswith(b"PK"):
        import openpyxl

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        hojas = {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb}
        wb.close()
        return hojas
    raise ValueError(f"{path} no es un Excel (¿página de error HTML?)")


def _filas(df_rows: list[dict]) -> pl.DataFrame:
    """Construye el DataFrame largo con el esquema de COLUMNAS."""
    esquema = {
        "entidad_codigo": pl.Utf8,
        "entidad_nombre": pl.Utf8,
        "provincia": pl.Utf8,
        "anio": pl.Int32,
        "fase": pl.Utf8,
        "tipo": pl.Utf8,
        "clasificacion": pl.Utf8,
        "codigo": pl.Utf8,
        "descripcion": pl.Utf8,
        "importe": pl.Float64,
        "nivel": pl.Int8,
        "capitulo": pl.Utf8,
        "mes": pl.Int32,
        "fuente": pl.Utf8,
    }
    if not df_rows:
        return pl.DataFrame(schema=esquema).select(COLUMNAS)
    return pl.DataFrame(df_rows, schema=esquema).select(COLUMNAS)


def _fila(**kw) -> dict:
    base = dict.fromkeys(COLUMNAS)
    base.update(kw)
    return base


# ---------------------------------------------------------------------------
# 1. Sindicatura de Comptes: liquidación de la Cuenta General por entidad/sección
# ---------------------------------------------------------------------------


def parsear_listado_sindicatura(html: bytes | str) -> list[dict]:
    """Filas (ejercicio, entidad, URL del XLS/XLSX) de una página ``badespav1``."""
    if isinstance(html, bytes):  # el portal sirve UTF-8
        html = html.decode("utf-8", errors="replace")
    doc = lxml.html.fromstring(html)
    salida = []
    for tr in doc.xpath("//tr[td]"):
        tds = tr.xpath("./td")
        if len(tds) < 2:
            continue
        hrefs = [a.get("href", "") for a in tr.xpath(".//a")]
        xls = [h for h in hrefs if h.lower().endswith((".xls", ".xlsx"))]
        if not xls:
            continue
        url = xls[0] if xls[0].startswith("http") else SINDICATURA + xls[0]
        fichero = url.rsplit("/", 1)[1]
        m = re.match(r"v_(\d+)_(x\d+)_(\d{4})", fichero, re.I)
        salida.append(
            {
                "anio": int(tds[0].text_content().strip()),
                "entidad": re.sub(r"\s+", " ", tds[1].text_content()).strip(),
                "url": url,
                "fichero": fichero,
                "codigo_sindicatura": m.group(1) if m else None,
                "modelo": m.group(2).lower() if m else None,
            }
        )
    return salida


def listar_sindicatura(anio: int, categoria: str = CATEGORIAS_SINDICATURA[0]) -> list[dict]:
    html = get(
        SINDICATURA_LISTADO,
        {"name": "", "category": categoria, "year": str(anio)},
        cache=anio < ejercicios_cerrados().stop - 2,
    )
    filas = [f for f in parsear_listado_sindicatura(html) if f["anio"] == anio]
    for f in filas:
        f["categoria"] = categoria
    return filas


def descargar_sindicatura(item: dict) -> Path:
    return download(item["url"], RAW / "sindicatura" / item["fichero"])


def leer_liquidacion_sindicatura(path: Path) -> dict:
    """Extrae del modelo único de liquidación las tablas de gastos e ingresos por capítulo.

    Devuelve ``{'titulo': str, 'gasto': [(cap, desc, {fase: importe})], 'ingreso': [...]}``.
    Las columnas se localizan por la cabecera (el orden difiere entre modelos X120 y X192).
    """
    hojas = leer_hojas(path)
    nombre = next((n for n in hojas if _norm(n).startswith("liquidacion del presupuesto")), None)
    if nombre is None:
        raise ValueError(f"{path}: sin hoja 'Liquidación del presupuesto'")
    filas = hojas[nombre]
    res: dict = {"titulo": None, "gasto": [], "ingreso": []}
    for f in filas[:8]:
        celdas = [str(c).strip() for c in f if c not in (None, "")]
        if (
            celdas
            and res["titulo"] is None
            and celdas[0]
            and _norm(celdas[0]).startswith("seccion")
        ):
            res["titulo"] = celdas[0]
    if res["titulo"] is None and len(filas) > 3:
        celdas = [str(c).strip() for c in filas[3] if c not in (None, "")]
        res["titulo"] = celdas[0] if celdas else None

    actual, cols = None, {}
    for f in filas:
        f = list(f)
        textos = [str(c).strip() if c is not None else "" for c in f]
        if textos and textos[0] == "CAPÍTULOS":
            if "RECON. NETAS" in textos:
                actual, mapa = "gasto", FASES_SIND_GASTO
            elif "RECON. NETOS" in textos:
                actual, mapa = "ingreso", FASES_SIND_INGRESO
            else:
                actual = None
                continue
            cols = {fase: textos.index(cab) for cab, fase in mapa.items() if cab in textos}
            continue
        if actual is None:
            continue
        if textos and textos[0].upper().startswith("TOTAL"):
            actual = None
            continue
        m = re.match(r"^(\d)\.$", textos[0]) if textos else None
        if not m:
            continue
        importes = {fase: _num(f[i]) if i < len(f) else None for fase, i in cols.items()}
        res[actual].append((m.group(1), textos[1] if len(textos) > 1 else "", importes))
    return res


def _seccion_de_titulo(titulo: str | None) -> tuple[str | None, str | None]:
    m = re.match(r"\s*Secci[oó]n\s+(\d+)\s+(.*)", titulo or "")
    return (m.group(1).zfill(2), m.group(2).strip()) if m else (None, None)


def codigo_nefis(nombre: str) -> str | None:
    n = _norm(nombre)
    return next((c for k, c in CODIGOS_NEFIS.items() if k in n), None)


def normalizar_sindicatura(
    item: dict, tablas: dict, *, incluir_ceros: bool = False
) -> pl.DataFrame:
    """Formato largo de una liquidación de la Sindicatura.

    - Sección (modelo X192): ``clasificacion='organica'``, ``codigo``=sección, ``capitulo``.
    - Administración/OO.AA.: ``clasificacion='economica'``, ``codigo``=capítulo, ``nivel=1``.
    """
    anio, fuente = int(item["anio"]), "sindicatura_cuenta_general"
    modelo, cod_sind = item.get("modelo"), item.get("codigo_sindicatura") or ""
    filas = []
    if modelo == "x192" or cod_sind.startswith("119"):
        seccion, desc = _seccion_de_titulo(tablas.get("titulo"))
        seccion = seccion or cod_sind[-2:]
        desc = desc or item.get("entidad")
        for cap, _d, imp in tablas["gasto"]:
            for fase, v in imp.items():
                filas.append(
                    _fila(
                        entidad_codigo=ENTIDAD_GENERALITAT[0],
                        entidad_nombre=ENTIDAD_GENERALITAT[1],
                        anio=anio,
                        fase=fase,
                        tipo="gasto",
                        clasificacion="organica",
                        codigo=seccion,
                        descripcion=desc,
                        importe=v,
                        nivel=1,
                        capitulo=cap,
                        mes=12,
                        fuente=fuente,
                    )
                )
    else:
        if cod_sind == "11100":
            ent_cod, ent_nom = ENTIDAD_GENERALITAT
        else:
            ent_nom = item.get("entidad")
            ent_cod = codigo_nefis(ent_nom or "") or f"SC{cod_sind}"
        for tipo in ("gasto", "ingreso"):
            for cap, desc, imp in tablas[tipo]:
                for fase, v in imp.items():
                    filas.append(
                        _fila(
                            entidad_codigo=ent_cod,
                            entidad_nombre=ent_nom,
                            anio=anio,
                            fase=fase,
                            tipo=tipo,
                            clasificacion="economica",
                            codigo=cap,
                            descripcion=desc,
                            importe=v,
                            nivel=1,
                            capitulo=None,
                            mes=12,
                            fuente=fuente,
                        )
                    )
    df = _filas(filas)
    if not incluir_ceros:
        df = df.filter(pl.col("importe").fill_null(0) != 0)
    return df


def cargar_sindicatura(
    anios: Iterable[int] | None = None, categorias: Iterable[str] = CATEGORIAS_SINDICATURA
) -> pl.DataFrame:
    """Descarga y normaliza Administración + secciones + OO.AA. de la Sindicatura."""
    partes = []
    for anio in ejercicios_cerrados() if anios is None else anios:
        for cat in categorias:
            for item in listar_sindicatura(anio, cat):
                tablas = leer_liquidacion_sindicatura(descargar_sindicatura(item))
                partes.append(normalizar_sindicatura(item, tablas))
    if not partes:
        return _filas([])
    df = pl.concat(partes)
    # Un mismo ente cambia de denominación (o de errata) entre años: se usa la más reciente.
    nombres = (
        df.sort("anio")
        .group_by("entidad_codigo")
        .agg(pl.col("entidad_nombre").last().alias("_nombre"))
    )
    return (
        df.join(nombres, on="entidad_codigo", how="left")
        .with_columns(pl.col("_nombre").alias("entidad_nombre"))
        .select(COLUMNAS)
    )


# ---------------------------------------------------------------------------
# 2. Hacienda: liquidación de presupuestos de las CC.AA. (consolidado)
# ---------------------------------------------------------------------------

INFORMES_LIQ = {
    "capitulos": "DescargaEconomicaDC",
    "funcional_capitulos": "DescargaFuncionalCapDC",
    "desglose_gastos": "DescargaGastosDC",
    "organismos": "DescargaOrganismosDC",
}


def descargar_liquidacion_ccaa(anio: int, informe: str = "capitulos", ccaa: str = CCAA_CV) -> Path:
    """XLSX de la liquidación consolidada. Requiere cookie de sesión (se obtiene en el menú)."""
    pagina = INFORMES_LIQ.get(informe, informe)
    dest = RAW / "hacienda_liquidacion" / f"{pagina}_{ccaa}_{anio}.xlsx"
    if dest.exists():
        return dest
    c = client()
    c.get(f"{LIQ_CCAA}/menuInicio.aspx")
    r = c.get(f"{LIQ_CCAA}/{pagina}.aspx", params={"cdcdad": ccaa, "ano": str(anio)})
    r.raise_for_status()
    if not r.content.startswith(b"PK"):
        raise RuntimeError(f"Hacienda no devolvió un XLSX para {pagina} {anio} ({r.url})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.content)
    return dest


def leer_liquidacion_ccaa_capitulos(path: Path) -> dict:
    """``{'gasto'|'ingreso': [(cap, desc, {fase: euros})]}`` de DescargaEconomicaDC/DF."""
    filas = next(iter(leer_hojas(path).values()))
    res: dict = {"gasto": [], "ingreso": []}
    actual = None
    for f in filas:
        t0 = _norm(f[0] if f else "")
        if t0.startswith("capitulos de gastos"):
            actual = "gasto"
            continue
        if t0.startswith("capitulos de ingresos"):
            actual = "ingreso"
            continue
        if actual is None or not f or f[0] is None:
            continue
        m = _RE_CAP.match(str(f[0]))
        if not m:
            continue
        importes = {
            fase: (
                None if (v := _num(f[i] if i < len(f) else None)) is None else round(v * 1000, 2)
            )
            for i, fase in enumerate(FASES_LIQ, start=1)
        }
        res[actual].append((m.group(1), m.group(2), importes))
    return res


def leer_liquidacion_ccaa_funcional(path: Path) -> list[tuple[str, str, str, float]]:
    """(código área/política, descripción, capítulo, obligaciones reconocidas en euros)."""
    filas = next(iter(leer_hojas(path).values()))
    salida, cab = [], None
    for f in filas:
        if not f or f[0] is None:
            continue
        if _norm(f[0]).startswith("areas y politicas de gasto"):
            # columnas 1..9 = capítulos 1..9; la 10 es el total
            cab = {i: str(i) for i in range(1, 10)}
            continue
        if cab is None:
            continue
        m = re.match(r"^\s*(\d{1,2})\.\s*(.*?)\s*$", str(f[0]))
        if not m:
            continue
        for i, cap in cab.items():
            v = _num(f[i] if i < len(f) else None)
            if v:
                salida.append((m.group(1), m.group(2), cap, round(v * 1000, 2)))
    return salida


def normalizar_liquidacion_ccaa(
    anio: int, capitulos: dict, funcional: list | None = None
) -> pl.DataFrame:
    fuente = "hacienda_ccaa_liquidacion"
    ent = dict(entidad_codigo=ENTIDAD_CONSOLIDADO[0], entidad_nombre=ENTIDAD_CONSOLIDADO[1])
    filas = []
    for tipo in ("gasto", "ingreso"):
        for cap, desc, imp in capitulos[tipo]:
            for fase, v in imp.items():
                filas.append(
                    _fila(
                        **ent,
                        anio=anio,
                        fase=fase,
                        tipo=tipo,
                        clasificacion="economica",
                        codigo=cap,
                        descripcion=desc,
                        importe=v,
                        nivel=1,
                        mes=12,
                        fuente=fuente,
                    )
                )
    for cod, desc, cap, v in funcional or []:
        filas.append(
            _fila(
                **ent,
                anio=anio,
                fase="reconocido",
                tipo="gasto",
                clasificacion="programa",
                codigo=cod,
                descripcion=desc,
                importe=v,
                nivel=len(cod),
                capitulo=cap,
                mes=12,
                fuente=fuente,
            )
        )
    return _filas(filas).filter(pl.col("importe").fill_null(0) != 0)


def cargar_liquidacion_ccaa(anios: Iterable[int] | None = None) -> pl.DataFrame:
    partes = []
    # Hacienda suele publicar la liquidación con dos ejercicios de desfase.
    for anio in ejercicios_cerrados()[:-1] if anios is None else anios:
        cap = leer_liquidacion_ccaa_capitulos(descargar_liquidacion_ccaa(anio, "capitulos"))
        fun = leer_liquidacion_ccaa_funcional(
            descargar_liquidacion_ccaa(anio, "funcional_capitulos")
        )
        partes.append(normalizar_liquidacion_ccaa(anio, cap, fun))
    return pl.concat(partes) if partes else _filas([])


# ---------------------------------------------------------------------------
# 3. Hacienda: ejecución presupuestaria mensual de las CC.AA. (CIMCANET)
# ---------------------------------------------------------------------------


def _formulario(html: str) -> dict:
    doc = lxml.html.fromstring(html)
    return {
        i.get("name"): i.get("value", "")
        for i in doc.xpath('//input[@type="hidden"]')
        if i.get("name")
    }


def _opciones(html: str, select: str) -> list[str]:
    trozo = html.split(select, 1)[1].split("</select>", 1)[0]
    return re.findall(r'<option[^>]*value="([^"]+)"', trozo)


def elegir_periodo(periodos: list[str], mes: int) -> str:
    """Periodo CIMCANET para ``mes``. En diciembre hay '(P)' provisional y '(A)' (avance
    posterior, más completo): se prefiere '(A)', luego 'Diciembre', luego '(P)'."""
    nombre = MESES[mes - 1]
    candidatos = [p for p in periodos if _norm(p).replace(" ", "").startswith(_norm(nombre))]
    if not candidatos:
        raise ValueError(f"Mes {nombre} no publicado (disponibles: {periodos})")
    for suf in ("(a)", "", "(p)"):
        for p in candidatos:
            if _norm(p).replace(" ", "") == _norm(nombre) + suf:
                return p
    return candidatos[0]


def enlaces_cimcanet(anio: int, mes: int = 12) -> tuple[str, list[str]]:
    """(periodo, hrefs de descarga) tras seleccionar ejercicio y periodo en el formulario."""
    url = f"{CIMCANET}/consulta.aspx"
    c = client()
    r = c.get(url)
    f = _formulario(r.text)
    f.update(
        {
            "__EVENTTARGET": "ctl00$MainContentPlaceHolder$lista_ejercicios",
            "ctl00$MainContentPlaceHolder$lista_ejercicios": str(anio),
        }
    )
    r = c.post(url, data=f)
    periodo = elegir_periodo(_opciones(r.text, "lista_periodos"), mes)
    f = _formulario(r.text)
    f.update(
        {
            "ctl00$MainContentPlaceHolder$lista_ejercicios": str(anio),
            "ctl00$MainContentPlaceHolder$lista_periodos": periodo,
            "ctl00$MainContentPlaceHolder$boton_consultar": "Consultar",
        }
    )
    r = c.post(url, data=f)
    doc = lxml.html.fromstring(r.text)
    hrefs = [a.get("href") for a in doc.iter("a") if "descarga.aspx" in (a.get("href") or "")]
    return periodo, hrefs


def descargar_ejecucion_mensual(anio: int, mes: int = 12, ccaa: str = CCAA_CV) -> Path:
    destino = RAW / "hacienda_mensual"
    previos = sorted(destino.glob(f"{anio}_M{mes:02d}_{ccaa}.*"))
    if previos:
        return previos[0]
    periodo, hrefs = enlaces_cimcanet(anio, mes)
    excel = [h for h in hrefs if f"comunidad={ccaa}" in h and h.lower().endswith((".xls", ".xlsx"))]
    if not excel:
        raise RuntimeError(f"CIMCANET: sin Excel de la CA {ccaa} para {anio} {periodo}")
    ext = excel[0].rsplit(".", 1)[1].lower()
    dest = destino / f"{anio}_M{mes:02d}_{ccaa}.{ext}"
    return download(f"{CIMCANET}/{excel[0]}", dest)


def leer_ejecucion_mensual(path: Path) -> dict:
    """``{'gasto'|'ingreso': [(cap, desc, {fase: euros})], 'titulo': str}`` (solo capítulos)."""
    hojas = leer_hojas(path)
    res: dict = {"gasto": [], "ingreso": [], "titulo": None}
    for nombre, filas in hojas.items():
        n = _norm(nombre)
        if n.startswith("ejecucion gastos"):
            tipo, mapa = "gasto", FASES_MENSUAL_GASTO
        elif n.startswith("ejecucion ingresos"):
            tipo, mapa = "ingreso", FASES_MENSUAL_INGRESO
        else:
            continue
        cols = None
        for f in filas:
            if not f:
                continue
            if res["titulo"] is None and f[0] and _norm(f[0]).startswith("ejercicio"):
                res["titulo"] = str(f[0]).strip()
            normas = [_norm(c) for c in f]
            if cols is None:
                hallados: dict[str, int] = {}
                for i, t in enumerate(normas):  # primera aparición (luego vienen las tasas)
                    if t in mapa:
                        hallados.setdefault(mapa[t], i)
                if len(hallados) >= 3:
                    cols = hallados
                continue
            m = _RE_CAP.match(str(f[0] or ""))
            if not m:
                continue
            importes = {
                fase: (None if (v := _num(f[i])) is None else round(v * 1000, 2))
                for fase, i in cols.items()
            }
            res[tipo].append((m.group(1), m.group(2), importes))
    return res


def normalizar_ejecucion_mensual(anio: int, mes: int, tablas: dict) -> pl.DataFrame:
    ent = dict(entidad_codigo=ENTIDAD_CONSOLIDADO[0], entidad_nombre=ENTIDAD_CONSOLIDADO[1])
    filas = [
        _fila(
            **ent,
            anio=anio,
            fase=fase,
            tipo=tipo,
            clasificacion="economica",
            codigo=cap,
            descripcion=desc,
            importe=v,
            nivel=1,
            mes=mes,
            fuente="hacienda_ccaa_mensual",
        )
        for tipo in ("gasto", "ingreso")
        for cap, desc, imp in tablas[tipo]
        for fase, v in imp.items()
    ]
    return _filas(filas).filter(pl.col("importe").fill_null(0) != 0)


def cargar_ejecucion_mensual(
    anios: Iterable[int] | None = None, mes: int = 12
) -> pl.DataFrame:
    partes = [
        normalizar_ejecucion_mensual(
            a, mes, leer_ejecucion_mensual(descargar_ejecucion_mensual(a, mes))
        )
        for a in (ejercicios_cerrados() if anios is None else anios)
    ]
    return pl.concat(partes) if partes else _filas([])


# Las webs de la Sindicatura y de Hacienda (liquidaciones de las CCAA) cortan las conexiones
# desde GitHub Actions: copia versionada de cada fuente ya normalizada (son cuentas cerradas o
# casi), que se usa cuando la descarga falla y se renueva cada vez que funciona.
SEMILLAS = Path(__file__).resolve().parent.parent / "data" / "semillas" / "gva_historico"


def _o_semilla(nombre: str, cargar, anios: list[int]) -> pl.DataFrame:
    semilla = SEMILLAS / f"{nombre}.parquet"
    previa = pl.read_parquet(semilla) if semilla.exists() else _filas([])
    # Un cierre pendiente no debe descartar los ejercicios ya publicados. Separa los
    # años nuevos de los cubiertos por la semilla sin repetir el histórico si falla la red.
    conocidos = set(previa["anio"])
    grupos = [[a for a in anios if a in conocidos], *([a] for a in anios if a not in conocidos)]
    nuevas = []
    for grupo in grupos:
        if not grupo:
            continue
        try:
            df = cargar(grupo)
        except Exception as e:
            if not semilla.exists() and not nuevas:
                raise
            print(f"  ({nombre} {grupo} no disponible: {type(e).__name__}; se conserva lo previo)")
            # Un error de formato en un fichero antiguo no impide leer años nuevos.
            if isinstance(e, httpx.TransportError) or (
                isinstance(e, httpx.HTTPStatusError)
                and (e.response.status_code >= 500 or e.response.status_code == 429)
            ):
                break  # no insistir ante una caída o un límite de peticiones
            continue
        if df.height:
            nuevas.append(df)
    if nuevas:
        df = pl.concat(nuevas)
        renovados = df["anio"].unique().to_list()
        previa = pl.concat([previa.filter(~pl.col("anio").is_in(renovados)), df])
        semilla.parent.mkdir(parents=True, exist_ok=True)
        previa.sort("anio", "entidad_codigo").write_parquet(semilla, compression="zstd")
    return previa.filter(pl.col("anio").is_in(anios))


def cargar_sindicatura_o_semilla(anios: Iterable[int]) -> pl.DataFrame:
    return _o_semilla("sindicatura_cuenta_general", cargar_sindicatura, list(anios))


# ---------------------------------------------------------------------------
# Conjunto y cuadre con NEFIS
# ---------------------------------------------------------------------------


def cargar_historico(anios: Iterable[int] | None = None) -> pl.DataFrame:
    """Las tres fuentes concatenadas (filtrar por ``fuente`` antes de sumar: se solapan)."""
    anios = list(ejercicios_cerrados() if anios is None else anios)
    return pl.concat(
        [
            cargar_sindicatura_o_semilla(anios),
            _o_semilla(
                "hacienda_ccaa_liquidacion",
                cargar_liquidacion_ccaa,
                anios,
            ),
            _o_semilla("hacienda_ccaa_mensual", cargar_ejecucion_mensual, anios),
        ]
    )


def nefis_por_capitulo(nefis: pl.DataFrame) -> pl.DataFrame:
    """Agrega la vista económica NEFIS (``gva_ckan.normalizar_ejecucion``) a capítulo (nivel 1)."""
    claves = ["entidad_codigo", "entidad_nombre", "provincia", "anio", "fase", "tipo", "mes"]
    return (
        nefis.filter(pl.col("clasificacion") == "economica")
        .with_columns(pl.col("codigo").str.slice(0, 1).alias("codigo"))
        .group_by([*claves, "codigo"])
        .agg(pl.col("importe").sum(), pl.col("fuente").first())
        .with_columns(
            pl.lit("economica").alias("clasificacion"),
            pl.lit(None, pl.Utf8).alias("descripcion"),
            pl.lit(1, pl.Int8).alias("nivel"),
            pl.lit(None, pl.Utf8).alias("capitulo"),
        )
        .select(COLUMNAS)
    )


def nefis_por_seccion(csv_nefis: pl.DataFrame, mes: int | None = None) -> pl.DataFrame:
    """Vista orgánica (sección x capítulo) de la Generalitat (G001) desde el CSV bruto NEFIS.

    ``gva_ckan.normalizar_ejecucion`` no conserva la orgánica; esta función la reconstruye
    con el mismo esquema que las secciones de la Sindicatura (``clasificacion='organica'``).
    ``cd_org_sec`` = 'G01' + sección (2), p. ej. 'G0110' = Sanidad.
    """
    from ingest.gva_ckan import FASES_GASTO

    df = csv_nefis.with_columns(pl.col("ac_mes").cast(pl.Int32))
    mes = mes or df["ac_mes"].max()
    df = df.filter((pl.col("ac_mes") == mes) & (pl.col("cd_org_ent") == "G001"))
    fases = {k: v for k, v in FASES_GASTO.items() if k in df.columns}
    df = df.with_columns(
        [pl.col(c).str.replace(",", ".", literal=True).cast(pl.Float64) for c in fases]
    )
    claves = ["anio", "mes", "codigo", "capitulo"]
    return (
        df.select(
            pl.col("ejercicio").cast(pl.Int32).alias("anio"),
            pl.col("ac_mes").alias("mes"),
            pl.col("cd_org_sec").str.slice(-2).alias("codigo"),
            pl.col("ds_org_sec_c").str.replace(r"^[0-9A-Z]+-", "").alias("descripcion"),
            pl.col("cd_cap").str.replace(r"^[GI]", "").alias("capitulo"),
            *[pl.col(c) for c in fases],
        )
        .group_by(claves)
        .agg(pl.col("descripcion").first(), *[pl.col(c).sum() for c in fases])
        .unpivot(
            index=[*claves, "descripcion"],
            on=list(fases),
            variable_name="col",
            value_name="importe",
        )
        .with_columns(
            pl.col("col").replace_strict(fases).alias("fase"),
            pl.lit(ENTIDAD_GENERALITAT[0]).alias("entidad_codigo"),
            pl.lit(ENTIDAD_GENERALITAT[1]).alias("entidad_nombre"),
            pl.lit(None, pl.Utf8).alias("provincia"),
            pl.lit("gasto").alias("tipo"),
            pl.lit("organica").alias("clasificacion"),
            pl.lit(1, pl.Int8).alias("nivel"),
            pl.lit("gva_nefis_gastos").alias("fuente"),
        )
        .filter(pl.col("importe") != 0)
        .select(COLUMNAS)
    )


def cuadre(df: pl.DataFrame, *, fase: str = "reconocido", tipo: str = "gasto") -> pl.DataFrame:
    """Totales por fuente, entidad y año de las filas económicas de capítulo (nivel 1).

    Sirve para comparar perímetros: NEFIS (agregado con ``nefis_por_capitulo``) vs
    Sindicatura (G001 y OO.AA.) vs Hacienda (consolidado CA17).
    """
    return (
        df.filter(
            (pl.col("clasificacion") == "economica")
            & (pl.col("nivel") == 1)
            & (pl.col("fase") == fase)
            & (pl.col("tipo") == tipo)
        )
        .group_by("fuente", "anio", "entidad_codigo")
        .agg(pl.col("importe").sum())
        .sort("fuente", "anio", "entidad_codigo")
    )
