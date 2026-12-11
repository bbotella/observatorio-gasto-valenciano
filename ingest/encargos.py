"""Encargos a medios propios y encomiendas de gestión de la Generalitat (GVA Oberta).

Fuente: ``data/raw/manual/gvaoberta/encargos/<año>/*.pdf`` (descarga manual; ver
``docs/fuentes/gvaoberta_manual.md``). Son 26 PDF de 2019-2023 con resoluciones de
aprobación de encargos (a TRAGSA sobre todo), convenios de encomienda publicados en el DOGV
y algún pliego de prescripciones técnicas.

Los encargos a medios propios (LCSP arts. 32-33) y las encomiendas de gestión (Ley 40/2015
art. 11) son adjudicaciones directas sin licitación. Interesa saber cuánto, a qué medio
propio, para qué y quién lo encarga.

Extracción
----------
1. ``pdftotext -layout`` (poppler) por páginas.
2. Resoluciones de aprobación de encargos (``EXP.: EG18/15`` ... ``RESOLC``): se leen
   automáticamente (código, medio propio, importe, plazo, fecha de firma, objeto).
3. Textos publicados en el DOGV (cabecera ``Num. 9000 / 19.01.2021`` y código
   ``[2021/238]``): se detecta la referencia y la fecha automáticamente, y los campos
   de negocio (tipo, partes, objeto, importe) salen de ``CURADOS``, revisados a mano contra
   el PDF porque son textos bilingües a dos columnas.
4. PDF escaneados (sin capa de texto): ``CURADOS``, transcritos leyendo la imagen.

Los ficheros idénticos (mismo SHA-256, p. ej. el mismo convenio en dos carpetas de año)
dan una sola fila; el resto se anota en ``duplicados``.

Salida: ``data/raw/gvaoberta_proc/encargos.parquet``.

Uso:  uv run python -m ingest.encargos
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from datetime import date
from pathlib import Path

import polars as pl

from ingest.http import RAW_DIR

ORIGEN = RAW_DIR / "manual" / "gvaoberta" / "encargos"
SALIDA = RAW_DIR / "gvaoberta_proc" / "encargos.parquet"
PDFTOTEXT = "/opt/homebrew/bin/pdftotext"

AVSRE = "Agència Valenciana de Seguretat i Resposta a les Emergències (AVSRE)"
PRESIDENCIA = "Presidència de la Generalitat"

MESES = {
    "gener": 1, "enero": 1, "febrer": 2, "febrero": 2, "març": 3, "marzo": 3,
    "abril": 4, "maig": 5, "mayo": 5, "juny": 6, "junio": 6, "juliol": 7, "julio": 7,
    "agost": 8, "agosto": 8, "setembre": 9, "septiembre": 9, "octubre": 10,
    "novembre": 11, "noviembre": 11, "desembre": 12, "diciembre": 12,
}  # fmt: skip
_MES = "|".join(sorted(MESES, key=len, reverse=True))
# «9 de juliol de 2018», «2 d´octubre de 2018», «6 d'agost de 2018», «1 de junio 2020»
_FECHA_TXT = re.compile(rf"(\d{{1,2}})\s*(?:de|d[´'’])\s*({_MES})\s*(?:de\s*)?(\d{{4}})", re.I)
# «finalitza ... el 30 de setembre de 2018» (el PDF pierde a veces la «i»: «fnalitza»)
_FINALIZA = rf"f\w{{0,2}}nalitz\w*[^.]{{0,90}}?el\s+(\d{{1,2}}\s+de\s+(?:{_MES})\s+de\s+\d{{4}})"
_IMPORTE = r"(\d{1,3}(?:\.\d{3})*,\d{2})"

COLUMNAS = [
    "codigo", "anio", "fecha_resolucion", "fecha_fuente", "fecha_ultimo_tramite",
    "organo_encargante", "medio_propio", "nif_medio_propio", "objeto",
    "importe", "importe_base", "importe_sin_iva", "importe_total", "importe_nota",
    "plazo", "vigencia", "tipo", "es_emergencia", "dogv_ref", "dogv_fecha",
    "fichero", "carpeta_anio", "pagina", "duplicados", "metodo", "fiabilidad", "notas",
]  # fmt: skip

# ---------------------------------------------------------------------------------------
# Datos revisados a mano (textos DOGV bilingües y PDF escaneado). Clave: referencia DOGV
# ``[aaaa/nnnn]`` o, si no la hay, el comienzo del nombre del fichero.
# ---------------------------------------------------------------------------------------
_CARNES = (
    "Gestión de actividades relacionadas con la obtención de carnés profesionales de "
    "seguridad industrial y autorización para impartir los cursos adicionales en centros "
    "públicos de FP (Acuerdo de 2-7-2004)"
)
_ECONOMIA = "Conselleria de Economía Sostenible, Sectores Productivos, Comercio y Trabajo"
_JUSTICIA = "Conselleria de Justicia, Interior y Administración Pública"
_GUARDIA_CIVIL = "Ministerio del Interior (Dirección General de la Guardia Civil)"
_VIVIENDA = "Vicepresidencia Segunda y Conselleria de Vivienda y Arquitectura Bioclimática"

NOTAS_CODIGO = {
    "EG18_01": "plazo de ejecución tomado del pliego (finaliza el 30-11-2018)",
    "EG18_02": "servicio de bomberos forestales del 1-4 al 30-6-2018",
    "EG18_08": "anualidades: 2018 = 4.189.936,55 y 2019 = 1.268.804,81",
    "EG18_06": "encargo abierto para reparar daños de emergencias; sin obra concreta definida",
}

CURADOS: dict[str, dict] = {
    "2019/6633": dict(
        tipo="encomienda", organo_encargante=_ECONOMIA,
        medio_propio="Conselleria de Educación, Investigación, Cultura y Deporte (DG de FP)",
        objeto=_CARNES + ", curso 2018-2019", plazo="curso escolar 2018-2019",
        importe_nota="Sin importe global; derechos de examen de 31,40 € por aspirante",
        fecha=date(2019, 6, 27),
    ),
    "2020/5030": dict(
        tipo="encomienda", organo_encargante=_ECONOMIA,
        medio_propio="Conselleria de Educación, Cultura y Deporte (DG de FP)",
        objeto=_CARNES + ", curso 2019-2020", plazo="curso escolar 2019-2020",
        importe_nota="Sin importe global; derechos de examen de 31,40 € por aspirante",
        fecha=date(2020, 6, 25),
    ),
    "2019/11030": dict(
        tipo="encomienda",
        organo_encargante=(
            "Conselleria de Agricultura, Desarrollo Rural, Emergencia Climática y "
            "Transición Ecológica"
        ),
        medio_propio="EPSAR (Entitat Pública de Sanejament d'Aigües Residuals)",
        objeto="Gestión de la explotación del sistema de saneamiento y depuración de Pinedo "
        "(València), a través de los correspondientes expedientes de contratación de la EPSAR",
        importe_nota="La resolución no fija importe",
        fecha=date(2019, 11, 18),
    ),
    "2020/4729": dict(
        tipo="tarifas", organo_encargante=_VIVIENDA, medio_propio="Pla Cabanyal-Canyamelar, SA",
        objeto="Aprobación de las tarifas (IVE y convenios colectivos de ingeniería y de "
        "acción social; costes indirectos y gastos generales del 13 %) aplicables a los "
        "encargos de gestión a Pla Cabanyal-Canyamelar como medio propio personificado",
        importe_nota="Resolución de tarifas, sin importe", fecha=date(2020, 6, 16),
    ),
    "2021/238": dict(
        tipo="encomienda",
        organo_encargante=_JUSTICIA + " (DG de Modernización y Relaciones con la Administración"
        " de Justicia)",
        medio_propio=_GUARDIA_CIVIL,
        objeto="Vigilancia y protección de los edificios de la Administración de Justicia en "
        "la Comunitat Valenciana con personal de la Guardia Civil en situación de reserva",
        importe=3440712.78, importe_base="anualidad",
        importe_nota="Crédito consignado de la anualidad 2020 (07.02.01.141.10.2); el "
        "convenio no fija un total, las anualidades siguientes toman la dotación habitual",
        vigencia="4 años desde la firma (15-12-2020)", fecha=date(2020, 12, 15),
    ),
    "2022/348": dict(
        tipo="encomienda", organo_encargante=_ECONOMIA,
        medio_propio="Colegio de Registradores de la Propiedad y Mercantiles de España",
        objeto="Asistencia tecnológica y soporte jurídico al Registro de Cooperativas de la "
        "Comunitat Valenciana (aplicación MENET-COOP, calificación, archivo)",
        importe=954000.0, importe_base="sin_iva", importe_total=1154340.0,
        importe_nota="Dos ejercicios (anualidades 2021-2023 sin IVA: 137.833,33 + 446.166,67 "
        "+ 370.000,00; con IVA del 21 %: 1.154.340). Con un año de prórroga: 1.324.000 sin "
        "IVA / 1.602.040 con IVA",
        vigencia="2 años desde la firma, prorrogable 1 año", fecha=date(2021, 12, 14),
    ),
    "2022/5319": dict(
        tipo="prorroga", organo_encargante=_ECONOMIA,
        medio_propio="IVACE (Instituto Valenciano de Competitividad Empresarial)",
        objeto="Prórroga del acuerdo de encomienda de 13-6-2018 para actividades materiales y "
        "técnicas en materia de industria (DG de Industria y Energía)",
        importe_nota="El acuerdo de prórroga no fija importe",
        plazo="2 años desde el 13-6-2022", vigencia="2 años desde el 13-6-2022",
        fecha=date(2022, 6, 2),
    ),
    "2022/9597": dict(
        tipo="encomienda",
        organo_encargante="Conselleria de Participación, Transparencia, Cooperación y "
        "Calidad Democrática",
        medio_propio=_VIVIENDA,
        objeto="Oficina de supervisión de proyectos y seguimiento de la ejecución de la obra "
        "de rehabilitación energética del edificio de Sanidad Exterior (Alicante), sede del "
        "Instituto Valenciano de la Memoria Democrática (fondos del Plan de recuperación)",
        importe_nota="Sin contraprestación; dietas con cargo a caja fija estimadas en 1.000 € "
        "(2022) y 900 € (2023)",
        vigencia="Desde el día siguiente a su publicación en el DOGV hasta la devolución de la "
        "garantía definitiva de la obra", fecha=date(2022, 10, 14),
    ),
    "2023/2961": dict(
        tipo="encomienda",
        organo_encargante="Conselleria de Innovación, Universidades, Ciencia y Sociedad Digital",
        medio_propio=_VIVIENDA,
        objeto="Supervisión de proyectos de obras 2023-2025: naves de Amaro (Alicante), "
        "Escuela de Cerámica de Manises, Escuela de Diseño de Alicante, antiguo edificio de "
        "Correos de Castelló y puerto de Alicante (presupuestos de obra de 4,83; 2,50; 1,13; "
        "2,84 y 7,70 M€)",
        importe_nota="Sin contraprestación; dietas con cargo a caja fija de hasta 965 € (2023)",
        vigencia="Desde el día siguiente a su publicación en el DOGV hasta la liquidación de la "
        "obra", fecha=date(2023, 3, 10),
    ),
    "Adenda modificada": dict(
        tipo="modificacion", organo_encargante=_JUSTICIA, medio_propio=_GUARDIA_CIVIL,
        objeto="Adenda que cambia la forma de ingreso de la contraprestación (dos pagos "
        "semestrales, julio y diciembre) del convenio de encomienda de seguridad de los "
        "edificios judiciales de 15-12-2020",
        importe_nota="La adenda no fija importe", anio=2022,
        vigencia="Resto del convenio original (4 años desde 15-12-2020)",
        notas="Sin fecha de firma legible (firma electrónica); autorizada por Acuerdo del "
        "Consell de 15-7-2022, de modo que el año 2022 es una inferencia",
    ),
    "Resolución por la que se ordenan trabajos": dict(
        tipo="encargo", codigo="EXP 290/2021",
        organo_encargante="Conselleria de Sanidad Universal y Salud Pública (SG de Sistemas "
        "de Información para la Salud)",
        medio_propio="ISTEC (Infraestructures i Serveis de Telecomunicacions i Certificació, SAU)",
        nif_medio_propio="A40573396",
        objeto="Prestación de servicios de confianza de la Agencia de Tecnología y "
        "Certificación Electrónica (certificados, firma electrónica del personal, "
        "infraestructura para otros servicios)",
        importe=427989.0, importe_base="sin_iva", importe_sin_iva=427989.0,
        importe_total=427989.0,
        importe_nota="3 años a 142.663 € anuales, no sujeto a IVA (art. 7.8º C Ley 37/1992); "
        "64.734 € de soporte (partida 227.07) y 363.255 € de certificados (645.01, FEDER)",
        plazo="3 años: 15-4-2021 a 14-4-2024", fecha=date(2021, 4, 14), pagina=6,
        fuente_fecha="firma_electronica",
        notas="PDF escaneado sin capa de texto; transcrito leyendo la imagen",
    ),
}  # fmt: skip


# ---------------------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------------------
def euros(s: str | None) -> float | None:
    """«1.083.671,97» -> 1083671.97."""
    if not s:
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def fecha_de(m: re.Match) -> date | None:
    try:
        return date(int(m.group(3)), MESES[m.group(2).lower()], int(m.group(1)))
    except (KeyError, ValueError):
        return None


def texto_paginas(pdf: Path) -> list[str]:
    """Texto por páginas con ``pdftotext -layout``. Lista vacía si no hay capa de texto."""
    r = subprocess.run([PDFTOTEXT, "-layout", str(pdf), "-"], capture_output=True, check=False)
    paginas = r.stdout.decode("utf-8", "replace").split("\f")
    if paginas and not paginas[-1].strip():
        paginas.pop()
    return paginas if "".join(paginas).strip() else []


def _plano(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def objeto_de_titulo(titulo: str) -> str:
    """Quita el encabezado «RESOLUCIÓ D'APROVACIÓ DE L'ENCÀRREC ... TRAGSA PER A» y pasa a
    minúsculas (el título viene en mayúsculas), restituyendo algunos nombres propios."""
    t = _plano(titulo)
    t = re.sub(r"(?<=[A-ZÀ-Ú])-\s+(?=[A-ZÀ-Ú])", "", t)  # ACTUA- CIONS -> ACTUACIONS
    t = re.sub(r"^.*?\bTRAGSA\b\s*(?:PER\s+A\s+|PER\s+AL\s+)?", "", t, flags=re.I)
    t = t.strip(' .“”"')
    t = re.sub(r"^(?:L[´'’]\s*|LA\s+|EL\s+)", "", t)
    t = t.lower()
    t = t[:1].upper() + t[1:]
    for propio in (
        "Castelló", "Llutxent", "Montesol", "Las Cumbres", "Montepino", "Gandia", "l'Eliana",
        "CECOPI", "AVSRE", "Palau de la Generalitat", "Sala Nova", "Esperança Mediterrània",
        "Comunitat Valenciana", "Comandament i Control", "Comandament", "Control",
    ):  # fmt: skip
        t = re.sub(re.escape(propio), propio, t, flags=re.I)
    t = re.sub(r"\bt\.m\.", "T.M.", t)
    return t.rstrip(".") + "."


# ---------------------------------------------------------------------------------------
# Resoluciones de aprobación de encargos (EXP.: EG18/15 ... RESOLC)
# ---------------------------------------------------------------------------------------
def parse_resolucion(paginas: list[str]) -> dict | None:
    """Datos de la resolución de aprobación de un encargo, o None si el documento no la
    contiene (p. ej. un DOGV). Busca el último bloque ``EXP.: EGnn/nn`` y su ``RESOLC``."""
    completo = "\f".join(paginas)
    exps = list(re.finditer(r"EXP\.?:\s*(EG\d{2}/\d{2})", completo))
    if not exps:
        return None
    m_exp = exps[-1]
    seccion = completo[m_exp.start() :]
    m_res = re.search(r"\bRESOLC\b(.*)", seccion, re.S)
    if not m_res:
        return None
    resolc = m_res.group(1)
    codigo = m_exp.group(1).replace("/", "_")
    pagina = completo[: m_exp.start()].count("\f") + 1

    # Título: desde «RESOLUCIÓ D'APROVACIÓ» hasta «ANTECEDENTS».
    m_tit = re.search(r"(RESOLUCI[ÓO]\s+D.APROVACI[ÓO].*?)\s*ANTECEDENTS", seccion, re.S)
    titulo = m_tit.group(1) if m_tit else ""

    # Importe: primera cantidad tras RESOLC (euros o «(127.138,15 €)»).
    m_imp = re.search(_IMPORTE + r"\s*(?:euros|€|\.-€)", resolc)
    importe = euros(m_imp.group(1)) if m_imp else None
    exento = bool(re.search(r"IVA\s+(?:exempt|exclòs)|exempts?\s+d.IVA|0,00\s+\d", seccion))

    # Medio propio y órgano encargante.
    medio = "TRAGSA" if re.search(r"\bTRAGSA\b", seccion) else None
    if re.search(r"AVSRE|AG[ÈE]NCIA VALENCIANA DE SEGURETAT", seccion):
        organo = AVSRE
    elif re.search(r"EL PRESIDENT\b", seccion):
        organo = PRESIDENCIA
    else:
        organo = None

    # Fecha de firma electrónica («Firmat per X el 16/07/2018 13:58:41»).
    m_f = re.search(r"Firmat per.*?el\s+(\d{2})/(\d{2})/(\d{4})", seccion, re.S)
    fecha = date(int(m_f.group(3)), int(m_f.group(2)), int(m_f.group(1))) if m_f else None
    # Último trámite fechado (informe de la Advocacia, fiscalización de la Intervención).
    tramites = [
        d
        for m in re.finditer(
            rf"(?:en data|amb data)\s+(?:de\s+)?(\d{{1,2}})\s*(?:de|d[´'’])\s*({_MES})\s*"
            rf"(?:de\s*)?(\d{{4}})",
            seccion,
            re.I,
        )
        if (d := fecha_de(m))
    ]

    # Plazo.
    plazo = None
    if m := re.search(
        r"termini\s+d.execuci[óo][^.]{0,70}?\b(\d+|d.un|un|d.1)\s*(mesos|mes)\b", seccion, re.I
    ):
        n = re.sub(r"^d[´'’]", "", m.group(1))
        n = "1" if n == "un" else n
        plazo = f"{n} {'mes' if n == '1' else 'meses'}"
    elif m := re.search(r"en un termini de (\d+) mesos", seccion, re.I):
        plazo = f"{m.group(1)} meses"
    elif m := re.search(r"(\d{1,2}/\d{2}/\d{4})\s+a\s+(\d{1,2}/\d{2}/\d{4})", seccion):
        plazo = f"{m.group(1)} a {m.group(2)}"
    elif m := re.search(_FINALIZA, seccion, re.I):
        plazo = f"hasta el {_plano(m.group(1))}"
    if plazo is None and (
        m := re.search(r"plazo de ejecuci[óo]n finalizar[áa] el ([^\n.]+)", completo)
    ):
        plazo = f"hasta el {_plano(m.group(1))}"

    texto_nucleo = titulo + " " + resolc[:600]
    emergencia = bool(
        re.search(r"CONVALIDAR|article\s+120|encàrrec\s+d.emerg", seccion, re.I)
        or re.search(r"actuacions\s+d.emerg[èe]ncia", texto_nucleo, re.I)
    )

    return dict(
        codigo=codigo,
        organo_encargante=organo,
        medio_propio=medio,
        objeto=objeto_de_titulo(titulo) if titulo else None,
        importe=importe,
        importe_base="sin_iva" if exento else "no_consta",
        importe_sin_iva=importe if exento else None,
        importe_total=importe if exento else None,
        plazo=plazo,
        fecha=fecha,
        fuente_fecha="firma_electronica" if fecha else None,
        ultimo_tramite=max(tramites) if tramites else None,
        es_emergencia=emergencia,
        tipo="encargo",
        pagina=pagina,
    )


# ---------------------------------------------------------------------------------------
# DOGV
# ---------------------------------------------------------------------------------------
def parse_dogv(paginas: list[str]) -> dict:
    """Referencia y fecha de publicación de un texto del DOGV (vacío si no lo es)."""
    completo = "\n".join(paginas)
    m = re.search(r"Num\.\s*(\d+)\s*/\s*(\d{2})\.(\d{2})\.(\d{4})", completo)
    ref = re.search(r"\[(20\d{2}/\d+)\]", completo)
    if not m:
        return {}
    return dict(
        dogv_ref=ref.group(1) if ref else None,
        dogv_fecha=date(int(m.group(4)), int(m.group(3)), int(m.group(2))),
        dogv_num=int(m.group(1)),
    )


def _curado(nombre: str, dogv_ref: str | None) -> dict | None:
    if dogv_ref and dogv_ref in CURADOS:
        return CURADOS[dogv_ref]
    for clave, v in CURADOS.items():
        if not re.fullmatch(r"\d{4}/\d+", clave) and nombre.startswith(clave):
            return v
    return None


# ---------------------------------------------------------------------------------------
# Un documento -> una fila
# ---------------------------------------------------------------------------------------
def fila_documento(pdf: Path, paginas: list[str]) -> dict:
    carpeta = int(pdf.parent.name) if pdf.parent.name.isdigit() else None
    fila: dict = dict.fromkeys(COLUMNAS)
    fila.update(fichero=pdf.name, carpeta_anio=carpeta, es_emergencia=False)

    dogv = parse_dogv(paginas) if paginas else {}
    fila["dogv_ref"] = dogv.get("dogv_ref")
    fila["dogv_fecha"] = dogv.get("dogv_fecha")
    curado = _curado(pdf.name, fila["dogv_ref"])
    auto = parse_resolucion(paginas) if paginas else None

    if auto:
        fila.update({k: v for k, v in auto.items() if k in COLUMNAS})
        fila["fecha_resolucion"] = auto["fecha"]
        fila["fecha_fuente"] = auto["fuente_fecha"]
        fila["fecha_ultimo_tramite"] = auto["ultimo_tramite"]
        fila["metodo"] = "texto"
        # El importe y el medio propio están contrastados a mano en los 12 documentos.
        fila["fiabilidad"] = "alta" if auto["importe"] and auto["medio_propio"] else "media"
        notas = []
        if re.search(r"CONVALIDAR", "\n".join(paginas)):
            notas.append("convalidación a posteriori de un encargo de emergencia (art. 120 LCSP)")
        if extra := NOTAS_CODIGO.get(auto["codigo"]):
            notas.append(extra)
        if not auto["fecha"]:
            notas.append("firma electrónica sin fecha en el texto; ver fecha_ultimo_tramite")
        if auto["tipo"] == "encargo" and fila["medio_propio"] == "TRAGSA":
            notas.append("importe no sujeto a IVA (art. 7.8 C Ley 37/1992)")
        fila["notas"] = "; ".join(notas) or None
        fila["anio"] = auto["fecha"].year if auto["fecha"] else int("20" + auto["codigo"][2:4])
    elif curado:
        c = dict(curado)
        fila["fecha_resolucion"] = c.pop("fecha", None)
        fila["fecha_fuente"] = c.pop("fuente_fecha", "texto" if fila["dogv_ref"] else None)
        if fila["dogv_ref"] is None and fila["fecha_resolucion"] is None:
            fila["fecha_fuente"] = None
        fila.update({k: v for k, v in c.items() if k in COLUMNAS})
        fila["metodo"] = "curado_imagen" if not paginas else "curado_texto"
        fila["fiabilidad"] = "alta"
        fila["importe_base"] = c.get("importe_base") or "sin_importe"
        if fila["importe"] is not None and fila["importe_sin_iva"] is None:
            fila["importe_sin_iva"] = fila["importe"] if fila["importe_base"] == "sin_iva" else None
        fila["tipo"] = c.get("tipo")
        if not c.get("anio"):
            f = fila["fecha_resolucion"]
            fila["anio"] = (
                f.year if f else (fila["dogv_fecha"].year if fila["dogv_fecha"] else carpeta)
            )
        else:
            fila["anio"] = c["anio"]
        if fila["pagina"] is None:
            fila["pagina"] = 1
    else:
        fila["metodo"] = "sin_extraer"
        fila["fiabilidad"] = "baja"
        fila["anio"] = carpeta
        fila["notas"] = "documento no reconocido; revisar a mano"
    return fila


def procesar(origen: Path = ORIGEN) -> pl.DataFrame:
    pdfs = sorted(origen.glob("*/*.pdf"))
    vistos: dict[str, dict] = {}
    filas: list[dict] = []
    for pdf in pdfs:
        h = hashlib.sha256(pdf.read_bytes()).hexdigest()
        if h in vistos:
            previo = vistos[h]
            previo["duplicados"] = ";".join(
                filter(None, [previo["duplicados"], f"{pdf.parent.name}/{pdf.name}"])
            )
            continue
        fila = fila_documento(pdf, texto_paginas(pdf))
        vistos[h] = fila
        filas.append(fila)
    df = pl.DataFrame(filas, schema_overrides={"pagina": pl.Int64}, infer_schema_length=None)
    return df.select(COLUMNAS).sort(["fecha_resolucion", "codigo", "fichero"], nulls_last=True)


def main() -> None:
    df = procesar()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(SALIDA)
    print(f"{df.height} encargos -> {SALIDA}")
    resumen = (
        df.group_by("medio_propio", "anio")
        .agg(pl.len().alias("n"), pl.col("importe").sum().alias("importe"))
        .sort("medio_propio", "anio")
    )
    print(resumen)


if __name__ == "__main__":
    main()
