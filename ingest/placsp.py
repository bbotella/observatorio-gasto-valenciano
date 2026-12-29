"""Plataforma de Contratación del Sector Público (PLACSP): descarga y parseo.

Fuentes: ficheros ZIP de sindicación ATOM (formato CODICE) publicados en
https://contrataciondelsectorpublico.gob.es/sindicacion/ . Hay tres "tipos":

- ``licitaciones``: licitaciones de perfiles del contratante alojados en PLACSP
  (excluye contratos menores). Incluye Generalitat, diputaciones y la gran
  mayoría de ayuntamientos de la Comunitat Valenciana.
- ``agregadas``: licitaciones que otras plataformas autonómicas (Cataluña,
  País Vasco, Andalucía, Madrid, Galicia, Navarra, La Rioja) agregan a PLACSP.
  La CV no tiene plataforma agregada: publica directamente en PLACSP.
- ``menores``: contratos menores publicados en perfiles alojados en PLACSP.

Cada ZIP contiene varias páginas ``.atom`` encadenadas. Cada ``<entry>`` es una
*versión* de un expediente: el mismo expediente aparece de nuevo cada vez que
cambia (anuncio, adjudicación, formalización...). Use :func:`latest_versions`
para quedarse con la última versión por ``id``.

Ver docs/fuentes/placsp.md para el detalle de campos y rutas XML.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import unicodedata
import zipfile
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import IO, Any

from lxml import etree

from ingest.http import RAW_DIR, download

BASE_URL = "https://contrataciondelsectorpublico.gob.es/sindicacion"
DEST_DIR = RAW_DIR / "placsp"

# tipo -> (subdirectorio de sindicación, prefijo del fichero)
FEEDS: dict[str, tuple[str, str]] = {
    "licitaciones": ("sindicacion_643", "licitacionesPerfilesContratanteCompleto3"),
    "agregadas": ("sindicacion_1044", "PlataformasAgregadasSinMenores"),
    "menores": ("sindicacion_1143", "contratosMenoresPerfilesContratantes"),
}

# --- Espacios de nombres -------------------------------------------------------
ATOM = "http://www.w3.org/2005/Atom"
NS = {
    "a": ATOM,
    "cbc": "urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2",
    "cbc-place-ext": "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonBasicComponents-2",
    "cac-place-ext": "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonAggregateComponents-2",
    "at": "http://purl.org/atompub/tombstones/1.0",
}
_ENTRY = f"{{{ATOM}}}entry"
_DELETED = f"{{{NS['at']}}}deleted-entry"

# --- Listas de códigos CODICE (contrataciondelestado.es/codice/cl/...) --------
ESTADOS = {
    "PRE": "Anuncio previo",
    "PUB": "En plazo",
    "EV": "Pendiente de adjudicación",
    "ADJ": "Adjudicada",
    "RES": "Resuelta",
    "ANUL": "Anulada",
}
# A igualdad de instante manda el estado más avanzado. Una anulación
# prevalece sobre la adjudicación incluso si las dos llevan la misma hora.
ORDEN_ESTADOS = ("PRE", "PUB", "EV", "ADJ", "RES", "ANUL")
TIPOS_CONTRATO = {  # ContractCode-2.08
    "1": "Suministros",
    "2": "Servicios",
    "3": "Obras",
    "21": "Gestión de Servicios Públicos",
    "22": "Concesión de Servicios",
    "31": "Concesión de Obras Públicas",
    "32": "Concesión de Obras",
    "40": "Colaboración público-privada",
    "7": "Administrativo especial",
    "8": "Privado",
    "50": "Patrimonial",
    "999": "Otros",
}
PROCEDIMIENTOS = {  # SyndicationTenderingProcessCode-2.07
    "1": "Abierto",
    "2": "Restringido",
    "3": "Negociado sin publicidad",
    "4": "Negociado con publicidad",
    "5": "Diálogo competitivo",
    "6": "Contrato menor",
    "7": "Derivado de acuerdo marco",
    "8": "Concurso de proyectos",
    "9": "Abierto simplificado",
    "10": "Asociación para la innovación",
    "11": "Derivado de asociación para la innovación",
    "12": "Basado en un sistema dinámico de adquisición",
    "13": "Licitación con negociación",
    "100": "Normas internas",
    "999": "Otros",
}
TRAMITACION = {"1": "Ordinaria", "2": "Urgente", "3": "Emergencia"}  # DiligenceTypeCode-1.04
RESULTADOS = {  # TenderResultCode-2.09
    "1": "Adjudicado provisionalmente",
    "2": "Adjudicado definitivamente",
    "3": "Desierto",
    "4": "Desistimiento",
    "5": "Renuncia",
    "6": "Desierto provisionalmente",
    "7": "Desierto definitivamente",
    "8": "Adjudicado",
    "9": "Formalizado",
    "10": "Licitador mejor valorado",
    "11": "Encargo formalizado",
}


# =============================================================================
# Descarga
# =============================================================================
def zip_name(tipo: str, year: int, month: int | None = None) -> str:
    """Nombre del ZIP. Con ``month`` es mensual (``_YYYYMM``); sin él, anual (``_YYYY``)."""
    _, prefix = FEEDS[tipo]
    suffix = f"{year:04d}{month:02d}" if month else f"{year:04d}"
    return f"{prefix}_{suffix}.zip"


def zip_url(tipo: str, year: int, month: int | None = None) -> str:
    folder, _ = FEEDS[tipo]
    return f"{BASE_URL}/{folder}/{zip_name(tipo, year, month)}"


def current_atom_url(tipo: str) -> str:
    """Cabeza del feed ATOM vivo (última página; enlaza a las anteriores con rel=next)."""
    folder, prefix = FEEDS[tipo]
    return f"{BASE_URL}/{folder}/{prefix}.atom"


def list_files(
    tipos: Iterable[str] = FEEDS,
    start: dt.date = dt.date(2019, 1, 1),
    end: dt.date | None = None,
    *,
    monthly: bool = True,
) -> list[tuple[str, int, int | None, str]]:
    """Lista (tipo, año, mes, url) de los ZIP que cubren [start, end].

    Con ``monthly=True`` genera un ZIP por mes (disponibles también para años
    cerrados). Con ``monthly=False`` usa el ZIP anual para años cerrados y
    mensuales para el año en curso.
    """
    end = end or dt.date.today()
    out = []
    for tipo in tipos:
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            if not monthly and y < end.year:
                out.append((tipo, y, None, zip_url(tipo, y)))
                y, m = y + 1, 1
                continue
            out.append((tipo, y, m, zip_url(tipo, y, m)))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def download_zip(
    tipo: str,
    year: int,
    month: int | None = None,
    dest_dir: Path = DEST_DIR,
    *,
    overwrite: bool = False,
) -> Path:
    """Descarga un ZIP a ``data/raw/placsp/``.

    El servidor responde ``200`` con una página HTML de error cuando el fichero
    no existe, así que se valida que el resultado sea un ZIP.
    """
    dest = Path(dest_dir) / zip_name(tipo, year, month)
    download(zip_url(tipo, year, month), dest, overwrite=overwrite)
    if not zipfile.is_zipfile(dest):
        dest.unlink(missing_ok=True)
        raise FileNotFoundError(f"PLACSP no sirve {zip_url(tipo, year, month)} (respuesta no ZIP)")
    return dest


# =============================================================================
# Parseo
# =============================================================================
def _iter_sources(source: str | Path | IO[bytes]) -> Iterator[IO[bytes]]:
    if not isinstance(source, (str, Path)):
        yield source
        return
    path = Path(source)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for name in sorted(z.namelist()):
                if name.endswith(".atom"):
                    with z.open(name) as f:
                        yield f
    else:
        with path.open("rb") as f:
            yield f


def iter_entries(
    source: str | Path | IO[bytes] | bytes, *, include_deleted: bool = False
) -> Iterator[dict[str, Any]]:
    """Itera en streaming los ``<entry>`` de un ``.zip``, ``.atom`` o fichero/bytes.

    Con ``include_deleted`` también emite los ``at:deleted-entry`` como
    ``{"id", "deleted": True, "when", "motivo"}``.
    """
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    tags = (_ENTRY, _DELETED) if include_deleted else (_ENTRY,)
    for f in _iter_sources(source):
        for _, el in etree.iterparse(f, events=("end",), tag=tags, huge_tree=True):
            if el.tag == _ENTRY:
                yield parse_entry(el)
            else:
                c = el.find("at:comment", NS)
                yield {
                    "id": el.get("ref"),
                    "deleted": True,
                    "when": el.get("when"),
                    "motivo": c.get("type") if c is not None else None,
                }
            el.clear()
            while el.getprevious() is not None:
                del el.getparent()[0]


def _t(el, path: str) -> str | None:
    if el is None:
        return None
    x = el.find(path, NS)
    if x is None or x.text is None:
        return None
    s = x.text.strip()
    return s or None


def _f(el, path: str) -> float | None:
    s = _t(el, path)
    try:
        return float(s) if s is not None else None
    except ValueError:
        return None


def _i(el, path: str) -> int | None:
    v = _f(el, path)
    return int(v) if v is not None else None


_NIF_RE = re.compile(r"^(?:[A-HJNP-SUVW]\d{7}[0-9A-J]|\d{8}[A-Z]|[XYZ]\d{7}[A-Z])$")


def normaliza_nif(raw: str | None) -> str | None:
    """NIF/CIF/NIE en mayúsculas sin separadores (quita prefijo ES). ``None`` si
    está anonimizado (``****1234*``) o no tiene forma de NIF español."""
    if not raw or "*" in raw:
        return None
    s = re.sub(r"[^0-9A-Z]", "", raw.upper())
    if s.startswith("ES") and len(s) == 11:
        s = s[2:]
    return s if _NIF_RE.match(s) else None


def _ids(party) -> dict[str, str]:
    """PartyIdentification/ID agrupados por schemeName (NIF, DIR3, ID_PLATAFORMA...)."""
    out: dict[str, str] = {}
    if party is None:
        return out
    for x in party.findall("cac:PartyIdentification/cbc:ID", NS):
        if x.text and x.text.strip():
            out.setdefault(x.get("schemeName") or "ID", x.text.strip())
    return out


def _organo(cfs) -> dict[str, Any]:
    lcp = cfs.find("cac-place-ext:LocatedContractingParty", NS)
    party = lcp.find("cac:Party", NS) if lcp is not None else None
    ids = _ids(party)
    addr = party.find("cac:PostalAddress", NS) if party is not None else None
    jer = []
    p = lcp.find("cac-place-ext:ParentLocatedParty", NS) if lcp is not None else None
    while p is not None:
        n = _t(p, "cac:PartyName/cbc:Name")
        if n:
            jer.append(n)
        p = p.find("cac-place-ext:ParentLocatedParty", NS)
    return {
        "nombre": _t(party, "cac:PartyName/cbc:Name"),
        "nif": ids.get("NIF"),
        "dir3": ids.get("DIR3"),
        "id_plataforma": ids.get("ID_PLATAFORMA") or ids.get("ID_OC_PLAT"),
        "tipo_code": _t(lcp, "cbc:ContractingPartyTypeCode"),
        "actividad_code": _t(lcp, "cbc:ActivityCode"),
        "perfil_url": _t(lcp, "cbc:BuyerProfileURIID"),
        "web": _t(party, "cbc:WebsiteURI"),
        "municipio": _t(addr, "cbc:CityName"),
        "codigo_postal": _t(addr, "cbc:PostalZone"),
        "direccion": _t(addr, "cac:AddressLine/cbc:Line"),
        "pais": _t(addr, "cac:Country/cbc:IdentificationCode"),
        # Plataforma agregadora (solo en el feed "agregadas")
        "plataforma_agregadora": _t(party, "cac:AgentParty/cac:PartyName/cbc:Name"),
        # Jerarquía de ParentLocatedParty, de más cercano a más lejano
        "jerarquia": jer,
    }


def _proyecto(pp) -> dict[str, Any]:
    return {
        "objeto": _t(pp, "cbc:Name"),
        "tipo_code": _t(pp, "cbc:TypeCode"),
        "subtipo_code": _t(pp, "cbc:SubTypeCode"),
        "presupuesto_sin_iva": _f(pp, "cac:BudgetAmount/cbc:TaxExclusiveAmount"),
        "presupuesto_con_iva": _f(pp, "cac:BudgetAmount/cbc:TotalAmount"),
        "valor_estimado": _f(pp, "cac:BudgetAmount/cbc:EstimatedOverallContractAmount"),
        "cpv": [
            x.text.strip()
            for x in pp.findall(
                "cac:RequiredCommodityClassification/cbc:ItemClassificationCode", NS
            )
            if x.text
        ]
        if pp is not None
        else [],
        "nuts_ejecucion": _t(pp, "cac:RealizedLocation/cbc:CountrySubentityCode"),
        "lugar_ejecucion": _t(pp, "cac:RealizedLocation/cbc:CountrySubentity"),
        "municipio_ejecucion": _t(pp, "cac:RealizedLocation/cac:Address/cbc:CityName"),
        "cp_ejecucion": _t(pp, "cac:RealizedLocation/cac:Address/cbc:PostalZone"),
        "duracion": _t(pp, "cac:PlannedPeriod/cbc:DurationMeasure"),
        "duracion_unidad": (
            pp.find("cac:PlannedPeriod/cbc:DurationMeasure", NS).get("unitCode")
            if pp is not None and pp.find("cac:PlannedPeriod/cbc:DurationMeasure", NS) is not None
            else None
        ),
        "fecha_inicio": _t(pp, "cac:PlannedPeriod/cbc:StartDate"),
        "fecha_fin": _t(pp, "cac:PlannedPeriod/cbc:EndDate"),
    }


def _resultado(tr) -> dict[str, Any]:
    code = _t(tr, "cbc:ResultCode")
    adj = []
    for wp in tr.findall("cac:WinningParty", NS):
        ids = _ids(wp)
        nif_scheme = next(iter(ids), None)
        raw = ids.get("NIF") or (ids[nif_scheme] if nif_scheme else None)
        adj.append(
            {
                "nombre": _t(wp, "cac:PartyName/cbc:Name"),
                "nif": raw,
                "id_scheme": "NIF" if "NIF" in ids else nif_scheme,
                "nif_norm": normaliza_nif(raw),
            }
        )
    atp = tr.find("cac:AwardedTenderedProject", NS)
    return {
        "lote": _t(atp, "cbc:ProcurementProjectLotID"),
        "resultado_code": code,
        "resultado": RESULTADOS.get(code or ""),
        "motivo": _t(tr, "cbc:Description"),
        "fecha_adjudicacion": _t(tr, "cbc:AwardDate"),
        "n_ofertas": _i(tr, "cbc:ReceivedTenderQuantity"),
        "n_ofertas_pyme": _i(tr, "cbc:SMEsReceivedTenderQuantity"),
        "oferta_minima": _f(tr, "cbc:LowerTenderAmount"),
        "oferta_maxima": _f(tr, "cbc:HigherTenderAmount"),
        "adjudicatario_pyme": _t(tr, "cbc:SMEAwardedIndicator"),
        "ofertas_anormalmente_bajas": _t(tr, "cbc:AbnormallyLowTendersIndicator"),
        "adjudicatarios": adj,
        "importe_sin_iva": _f(atp, "cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount"),
        "importe_con_iva": _f(atp, "cac:LegalMonetaryTotal/cbc:PayableAmount"),
        "contrato_id": _t(tr, "cac:Contract/cbc:ID"),
        "fecha_formalizacion": _t(tr, "cac:Contract/cbc:IssueDate"),
        "fecha_inicio_contrato": _t(tr, "cbc:StartDate"),
    }


def _modificaciones(cfs) -> list[dict[str, Any]]:
    """``cac:ContractModification`` (hijo directo de ContractFolderStatus)."""
    out = []
    for m in cfs.findall("cac:ContractModification", NS):
        dur = m.find("cbc:ContractModificationDurationMeasure", NS)
        fdur = m.find("cbc:FinalDurationMeasure", NS)
        out.append(
            {
                "id": _t(m, "cbc:ID"),
                "contrato_id": _t(m, "cbc:ContractID"),
                "nota": _t(m, "cbc:Note"),
                "duracion_modificacion": _t(m, "cbc:ContractModificationDurationMeasure"),
                "duracion_final": _t(m, "cbc:FinalDurationMeasure"),
                "duracion_unidad": (dur if dur is not None else fdur).get("unitCode")
                if (dur is not None or fdur is not None)
                else None,
                "importe_modificacion_sin_iva": _f(
                    m, "cac:ContractModificationLegalMonetaryTotal/cbc:TaxExclusiveAmount"
                ),
                "importe_final_sin_iva": _f(
                    m, "cac:FinalLegalMonetaryTotal/cbc:TaxExclusiveAmount"
                ),
            }
        )
    return out


def _avisos(cfs) -> list[dict[str, Any]]:
    out = []
    for v in cfs.findall("cac-place-ext:ValidNoticeInfo", NS):
        tipo = _t(v, "cbc-place-ext:NoticeTypeCode")
        for st in v.findall("cac-place-ext:AdditionalPublicationStatus", NS):
            medio = _t(st, "cbc-place-ext:PublicationMediaName")
            fechas = [
                x.text.strip()
                for x in st.findall(
                    "cac-place-ext:AdditionalPublicationDocumentReference/cbc:IssueDate", NS
                )
                if x.text
            ]
            out.append({"tipo": tipo, "medio": medio, "fechas": fechas})
    return out


def _criterios(cfs) -> list[dict[str, Any]]:
    """Criterios de adjudicación (``cac:AwardingTerms/cac:AwardingCriteria``) del expediente y
    de cada lote. ``tipo``: OBJ (evaluable con fórmula) o SUBJ (juicio de valor); solo viene
    en los feeds recientes (≈ 2023 en adelante). ``peso``: puntos o porcentaje."""
    out = []
    bloques = [(None, cfs)] + [
        (_t(lot, "cbc:ID"), lot) for lot in cfs.findall("cac:ProcurementProjectLot", NS)
    ]
    for lote, el in bloques:
        for c in el.findall("cac:TenderingTerms/cac:AwardingTerms/cac:AwardingCriteria", NS):
            out.append(
                {
                    "lote": lote,
                    "tipo": _t(c, "cbc:AwardingCriteriaTypeCode"),
                    "subtipo": _t(c, "cbc:AwardingCriteriaSubTypeCode"),
                    "descripcion": _t(c, "cbc:Description"),
                    "peso": _f(c, "cbc:WeightNumeric"),
                }
            )
    return out


def _primera(avisos, tipos: tuple[str, ...]) -> str | None:
    fechas = [f for a in avisos if a["tipo"] in tipos for f in a["fechas"]]
    return min(fechas) if fechas else None


def parse_entry(entry) -> dict[str, Any]:
    """Convierte un ``<entry>`` (lxml Element) en un dict plano/anidado."""
    cfs = entry.find("cac-place-ext:ContractFolderStatus", NS)
    pp = cfs.find("cac:ProcurementProject", NS) if cfs is not None else None
    tp = cfs.find("cac:TenderingProcess", NS) if cfs is not None else None
    proyecto = _proyecto(pp)
    estado = _t(cfs, "cbc-place-ext:ContractFolderStatusCode")
    proc = _t(tp, "cbc:ProcedureCode")
    urg = _t(tp, "cbc:UrgencyCode")
    lotes = []
    for lot in cfs.findall("cac:ProcurementProjectLot", NS) if cfs is not None else []:
        lp = _proyecto(lot.find("cac:ProcurementProject", NS))
        lotes.append(
            {
                "id": _t(lot, "cbc:ID"),
                "objeto": lp["objeto"],
                "presupuesto_sin_iva": lp["presupuesto_sin_iva"],
                "presupuesto_con_iva": lp["presupuesto_con_iva"],
                "cpv": lp["cpv"],
                "nuts_ejecucion": lp["nuts_ejecucion"],
            }
        )
    resultados = (
        [_resultado(tr) for tr in cfs.findall("cac:TenderResult", NS)] if cfs is not None else []
    )
    avisos = _avisos(cfs) if cfs is not None else []

    importes = [r["importe_sin_iva"] for r in resultados if r["importe_sin_iva"] is not None]
    # nº de ofertas: solo resultados con adjudicatario (excluye lotes desiertos,
    # que suelen venir con 0 ofertas y falsearían el mínimo).
    ofertas = [
        r["n_ofertas"] for r in resultados if r["n_ofertas"] is not None and r["adjudicatarios"]
    ]
    adjudicatarios: list[dict] = []
    seen = set()
    for r in resultados:
        for a in r["adjudicatarios"]:
            k = (a["nif"], a["nombre"])
            if k not in seen:
                seen.add(k)
                adjudicatarios.append(a)
    fadj = [r["fecha_adjudicacion"] for r in resultados if r["fecha_adjudicacion"]]
    fform = [r["fecha_formalizacion"] for r in resultados if r["fecha_formalizacion"]]

    deadline = _t(tp, "cac:TenderSubmissionDeadlinePeriod/cbc:EndDate")
    deadline_time = _t(tp, "cac:TenderSubmissionDeadlinePeriod/cbc:EndTime")

    return {
        "id": _t(entry, "a:id"),
        "link": entry.find("a:link", NS).get("href")
        if entry.find("a:link", NS) is not None
        else None,
        "updated": _t(entry, "a:updated"),
        "titulo": _t(entry, "a:title"),
        "resumen": _t(entry, "a:summary"),
        "expediente": _t(cfs, "cbc:ContractFolderID"),
        "estado_code": estado,
        "estado": ESTADOS.get(estado or ""),
        "organo": _organo(cfs) if cfs is not None else {},
        **{k: v for k, v in proyecto.items() if k not in ("tipo_code",)},
        "tipo_contrato_code": proyecto["tipo_code"],
        "tipo_contrato": TIPOS_CONTRATO.get(proyecto["tipo_code"] or ""),
        "procedimiento_code": proc,
        "procedimiento": PROCEDIMIENTOS.get(proc or ""),
        "tramitacion_code": urg,
        "tramitacion": TRAMITACION.get(urg or ""),
        "sistema_contratacion_code": _t(tp, "cbc:ContractingSystemCode"),
        "sujeto_regulacion_armonizada": _t(tp, "cbc:OverThresholdIndicator"),
        "fecha_fin_ofertas": f"{deadline}T{deadline_time}"
        if deadline and deadline_time
        else deadline,
        "fecha_publicacion": _primera(avisos, ("DOC_CN", "DOC_PIN", "DOC_CD"))
        or _primera(avisos, tuple({a["tipo"] for a in avisos})),
        "fecha_publicacion_adjudicacion": _primera(avisos, ("DOC_CAN_ADJ",)),
        "fecha_publicacion_formalizacion": _primera(avisos, ("DOC_FORM",)),
        "fecha_adjudicacion": min(fadj) if fadj else None,
        "fecha_formalizacion": min(fform) if fform else None,
        "importe_adjudicacion_sin_iva": sum(importes) if importes else None,
        "n_ofertas_min": min(ofertas) if ofertas else None,
        "n_ofertas_max": max(ofertas) if ofertas else None,
        "adjudicatarios": adjudicatarios,
        "lotes": lotes,
        "resultados": resultados,
        "modificaciones": _modificaciones(cfs) if cfs is not None else [],
        "criterios": _criterios(cfs) if cfs is not None else [],
        "financiacion_ue": sorted(
            {x.text for x in cfs.iter(f"{{{NS['cbc']}}}FundingProgramCode") if x.text}
        )
        if cfs is not None
        else [],
        "avisos": avisos,
    }


def _orden_version(e: dict[str, Any]) -> tuple[dt.datetime, int]:
    instante = dt.datetime.fromisoformat(e["updated"]) if e.get("updated") else dt.datetime.min
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=dt.UTC)
    estado = e.get("estado_code")
    return instante, ORDEN_ESTADOS.index(estado) if estado in ORDEN_ESTADOS else -1


def latest_versions(entries: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Última versión por instante, estado y orden de entrada, como en el almacén."""
    out: dict[str, dict[str, Any]] = {}
    for e in entries:
        if e.get("deleted"):
            continue
        prev = out.get(e["id"])
        if prev is None or _orden_version(e) >= _orden_version(prev):
            out[e["id"]] = e
    return out


# =============================================================================
# Filtro Comunitat Valenciana
# =============================================================================
CV_PROVINCIAS_CP = ("03", "12", "46")  # Alicante, Castellón, Valencia


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", s).strip()


_CV_NAMES = {"COMUNIDAD VALENCIANA", "COMUNITAT VALENCIANA"}
# DIR3: A10 = Generalitat Valenciana (y su sector público); L02000PP = diputación.
# Los DIR3 de ayuntamientos (L01PPMMMx) NO se usan: en la muestra aparecen
# códigos mal asignados (p. ej. L01121421 = Ayto. de Lascuarre, Huesca).
_DIR3_CV_EXACT = {"L02000003", "L02000012", "L02000046"}


def cv_motivo(rec: dict[str, Any]) -> str | None:
    """Motivo por el que un registro se atribuye a la Comunitat Valenciana.

    Orden de prioridad:
      1. ``jerarquia``: algún ``ParentLocatedParty`` se llama "Comunidad
         Valenciana" (criterio principal: es la clasificación que PLACSP hace
         del órgano — Generalitat, sector público autonómico y entidades
         locales de las tres provincias).
      2. ``dir3``: DIR3 del órgano empieza por ``A10`` (Generalitat) o es una
         de las tres diputaciones (L02000003/12/46). En la práctica todos los
         casos ya los captura (1); es una red de seguridad.
      3. ``cp``: código postal del órgano en 03xxx/12xxx/46xxx. Captura además
         órganos estatales con sede en la CV (p. ej. Confederación Hidrográfica
         del Júcar, Autoridad Portuaria), que NO son administraciones valencianas.
    Devuelve ``None`` si no hay coincidencia. ``nuts_ejecucion`` (lugar de
    ejecución) no se usa: describe el contrato, no el órgano, y a menudo es "ES".
    """
    org = rec.get("organo") or {}
    if any(_norm(n) in _CV_NAMES for n in org.get("jerarquia") or []):
        return "jerarquia"
    d = (org.get("dir3") or "").upper()
    if d.startswith("A10") or d in _DIR3_CV_EXACT:
        return "dir3"
    if (org.get("codigo_postal") or "")[:2] in CV_PROVINCIAS_CP and (
        org.get("pais") in (None, "ES")
    ):
        return "cp"
    return None


def es_cv(rec: dict[str, Any], *, incluir_solo_cp: bool = True) -> bool:
    """True si el órgano es de la CV. Con ``incluir_solo_cp=False`` excluye los
    casos que solo coinciden por código postal (órganos estatales en la CV)."""
    m = cv_motivo(rec)
    return m is not None and (incluir_solo_cp or m != "cp")


def iter_cv(source, **kw) -> Iterator[dict[str, Any]]:
    """Atajo: entries de ``source`` filtradas a la Comunitat Valenciana."""
    for e in iter_entries(source):
        m = cv_motivo(e)
        if m is not None and (kw.get("incluir_solo_cp", True) or m != "cp"):
            e["cv_motivo"] = m
            yield e


if __name__ == "__main__":  # pragma: no cover
    import argparse
    import collections

    ap = argparse.ArgumentParser(description="Descarga/resume ficheros PLACSP")
    ap.add_argument("tipo", choices=list(FEEDS))
    ap.add_argument("year", type=int)
    ap.add_argument("month", type=int, nargs="?")
    args = ap.parse_args()
    path = download_zip(args.tipo, args.year, args.month)
    n = 0
    motivos: collections.Counter = collections.Counter()
    for e in iter_entries(path):
        n += 1
        motivos[cv_motivo(e)] += 1
    print(path, "entries:", n, "CV por motivo:", dict(motivos))
