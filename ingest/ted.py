"""Anuncios de contratación pública en el DOUE: TED (Tenders Electronic Daily), API v3.

API de búsqueda pública, sin clave, documentada en
https://docs.ted.europa.eu/api/latest/index.html

Endpoint usado: ``POST https://api.ted.europa.eu/v3/notices/search`` con cuerpo JSON::

    {"query": "<consulta experta>", "fields": [...], "limit": N,
     "paginationMode": "ITERATION", "iterationNextToken": "..."}

Notas de comportamiento observadas (dic-2026):

* ``scope`` por defecto es ``ALL`` (todos los anuncios, no sólo los vigentes).
* ``fields`` es obligatorio y el producto ``len(fields) * limit`` no puede superar
  10 000 (error ``SEARCH_FIELDS_PER_PAGE_EXCEEDS_MAX_LIMIT``); ``limit`` máx. 250.
* Un campo desconocido devuelve 400 con la lista completa de campos admitidos (~1 800).
* Paginación: el modo ``PAGE`` está limitado a 15 000 resultados; usamos
  ``ITERATION`` (token opaco ``iterationNextToken``) y, además, troceamos por mes.
* Los campos multilingües llegan como ``{"spa": [...], "eng": [...]}`` (o con valor
  escalar); los de lote como listas paralelas, una posición por lote/resultado.
* Los anuncios **eForms** (obligatorios desde 25-10-2023) traen adjudicatarios con
  NIF, ofertas recibidas por lote, nº de expediente nacional, etc. Los anuncios del
  **esquema antiguo** (TED R2.0.9, hasta ~2023-2024) sólo exponen en la búsqueda los
  metadatos (comprador, NIF del comprador, CPV, valor total, procedimiento): **sin
  adjudicatario ni nº de ofertas**. Ver ``docs/fuentes/ted.md``.

Filtro territorial: comprador en España y lugar de ejecución **o** NUTS del
comprador en la Comunitat Valenciana (ES52, ES521 Alicante, ES522 Castellón,
ES523 Valencia). El NUTS del comprador sólo existe en eForms.

Salida: un JSONL comprimido por mes de publicación en ``data/raw/ted/AAAAMM.jsonl.gz``
con los registros tal cual los devuelve la API. Es reanudable: los meses ya
descargados se saltan, salvo los dos últimos (pueden recibir anuncios nuevos).

Uso:
    uv run python -m ingest.ted --desde 2019-01
    uv run python -m ingest.ted --desde 2024-01 --hasta 2024-06 --forzar
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import sys
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from ingest import http
from ingest.placsp import normaliza_nif

URL = "https://api.ted.europa.eu/v3/notices/search"
OUT_DIR = http.RAW_DIR / "ted"
NUTS_CV = ("ES52", "ES521", "ES522", "ES523")
PAUSA = 0.5  # segundos entre peticiones
MAX_CAMPOS_PAGINA = 10_000
MESES_A_REFRESCAR = 2

# Campos pedidos a la API. Los marcados (L) también existen en anuncios del esquema
# antiguo; el resto sólo en eForms.
FIELDS = [
    # Identificación del anuncio
    "publication-number",  # (L) nº de publicación TED, p. ej. 324322-2024
    "notice-type",  # (L) cn-standard, can-standard, pin-only, can-modif...
    "form-type",  # (L) planning / competition / result / change / cont-modif...
    "publication-date",  # (L)
    "dispatch-date",  # (L) fecha de envío a la OP
    "ojs-number",  # (L) nº de DOUE S
    "notice-identifier",  # UUID del anuncio eForms
    "procedure-identifier",  # UUID del procedimiento (común a CN, CAN, modificaciones)
    "RN",  # (L) referencia a anuncio previo (p. ej. el CN de un CAN)
    "modification-previous-notice-identifier",
    "change-notice-version-identifier",
    "previous-planning-identifier-lot",
    "internal-identifier-proc",  # nº de expediente del poder adjudicador (≈ PLACSP)
    "internal-identifier-lot",
    # Comprador
    "buyer-name",  # (L)
    "buyer-identifier",  # (L) NIF (y a veces id. de plataforma)
    "buyer-country",  # (L)
    "buyer-country-sub",  # NUTS del comprador
    "buyer-city",  # (L)
    "buyer-legal-type",  # (L)
    "main-activity",  # (L)
    # Objeto
    "notice-title",  # (L) en antiguos: "España-Ciudad: descripción CPV"
    "title-proc",
    "place-of-performance",  # (L) NUTS de ejecución
    "procedure-type",  # (L) open, restricted, neg-wo-call...
    "contract-nature-main-proc",
    "NC",  # (L) naturaleza en esquema antiguo
    "main-classification-proc",
    "classification-cpv",  # (L)
    "contract-framework-agreement",  # (L)
    "framework-agreement-lot",
    "direct-award-justification-proc",
    "deadline-receipt-tender-date-lot",
    # Importes
    "estimated-value-proc",
    "estimated-value-cur-proc",
    "estimated-value-lot",
    "total-value",  # (L) CN: valor estimado; CAN: valor total adjudicado
    "total-value-cur",  # (L)
    "result-value-notice",
    "tender-value",  # importe de la oferta ganadora por lote
    "tender-value-lowest",
    "tender-value-highest",
    # Resultado
    "identifier-lot",
    "result-lot-identifier",
    "tender-lot-identifier",
    "winner-name",
    "winner-identifier",
    "winner-country",
    "winner-size",
    "winner-decision-date",
    "contract-conclusion-date",
    "BT-759-LotResult",  # nº de ofertas/solicitudes recibidas (lista paralela a BT-760)
    "BT-760-LotResult",  # tipo: tenders, t-sme, t-esubm, t-no-eea...
    "links",  # (L) URL de XML, PDF y HTML
]
LIMIT = min(250, MAX_CAMPOS_PAGINA // len(FIELDS))
IDIOMAS = ("spa", "eng")


class TEDError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Consulta
# --------------------------------------------------------------------------- #
def _fecha(d: dt.date | str) -> str:
    if isinstance(d, str):
        d = dt.date.fromisoformat(d)
    return d.strftime("%Y%m%d")


def construir_query(desde: dt.date | str, hasta: dt.date | str) -> str:
    """Consulta experta TED: comprador español con ejecución o sede en la CV,
    publicados entre ``desde`` y ``hasta`` (ambos inclusive)."""
    nuts = " ".join(NUTS_CV)
    return (
        f"buyer-country=ESP AND (place-of-performance IN ({nuts}) "
        f"OR buyer-country-sub IN ({nuts})) "
        f"AND publication-date>={_fecha(desde)} AND publication-date<={_fecha(hasta)}"
    )


def cuerpo(query: str, token: str | None = None, *, limit: int = LIMIT) -> dict:
    body: dict[str, Any] = {
        "query": query,
        "fields": FIELDS,
        "limit": limit,
        "scope": "ALL",
        "paginationMode": "ITERATION",
    }
    if token:
        body["iterationNextToken"] = token
    return body


@retry(
    retry=retry_if_exception_type((httpx.TransportError, httpx.HTTPStatusError, TEDError)),
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=2, max=60),
    reraise=True,
)
def _post(body: dict) -> dict:
    r = http.client().post(URL, json=body, timeout=httpx.Timeout(120.0, connect=20.0))
    if r.status_code >= 500 or r.status_code == 429:
        r.raise_for_status()
    if r.status_code >= 400:
        # 4xx no se reintenta: error de consulta o de campos.
        raise ValueError(f"TED {r.status_code}: {r.text[:500]}")
    data = r.json()
    if data.get("timedOut"):
        raise TEDError("La búsqueda TED ha excedido el tiempo (timedOut=true)")
    return data


def buscar(query: str, *, pausa: float = PAUSA) -> Iterator[dict]:
    """Itera todos los anuncios de ``query`` (paginación ITERATION)."""
    token: str | None = None
    total: int | None = None
    n = 0
    while True:
        data = _post(cuerpo(query, token))
        if total is None:
            total = data.get("totalNoticeCount")
        notices = data.get("notices") or []
        yield from notices
        n += len(notices)
        token = data.get("iterationNextToken")
        if not token or not notices:
            break
        time.sleep(pausa)
    if total is not None and n != total:
        raise TEDError(f"Recibidos {n} anuncios de {total} para {query!r}")


def contar(query: str) -> int:
    body = {"query": query, "fields": ["publication-number"], "limit": 1}
    return int(_post(body)["totalNoticeCount"])


# --------------------------------------------------------------------------- #
# Descarga por meses
# --------------------------------------------------------------------------- #
def _meses(desde: dt.date, hasta: dt.date) -> Iterator[tuple[int, int]]:
    y, m = desde.year, desde.month
    while (y, m) <= (hasta.year, hasta.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _fin_mes(y: int, m: int) -> dt.date:
    sig = dt.date(y + 1, 1, 1) if m == 12 else dt.date(y, m + 1, 1)
    return sig - dt.timedelta(days=1)


def ruta_mes(y: int, m: int, out_dir: Path = OUT_DIR) -> Path:
    return out_dir / f"{y:04d}{m:02d}.jsonl.gz"


def descargar_mes(y: int, m: int, *, out_dir: Path = OUT_DIR) -> tuple[Path, int]:
    """Descarga un mes completo a ``AAAAMM.jsonl.gz`` (escritura atómica)."""
    dest = ruta_mes(y, m, out_dir)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    q = construir_query(dt.date(y, m, 1), _fin_mes(y, m))
    n = 0
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        for rec in buscar(q):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    tmp.replace(dest)
    return dest, n


def descargar(
    desde: str = "2019-01",
    hasta: str | None = None,
    *,
    forzar: bool = False,
    out_dir: Path = OUT_DIR,
    hoy: dt.date | None = None,
) -> dict[str, int | None]:
    """Descarga los meses ``desde``..``hasta`` (formato ``AAAA-MM``). Salta los meses
    ya presentes salvo los ``MESES_A_REFRESCAR`` últimos respecto a hoy."""
    hoy = hoy or dt.date.today()
    d0 = dt.date.fromisoformat(desde + "-01")
    d1 = dt.date.fromisoformat(hasta + "-01") if hasta else hoy
    refrescar = set(list(_meses(dt.date(2000, 1, 1), hoy))[-MESES_A_REFRESCAR:])
    res: dict[str, int | None] = {}
    for y, m in _meses(d0, d1):
        clave = f"{y:04d}-{m:02d}"
        dest = ruta_mes(y, m, out_dir)
        if dest.exists() and not forzar and (y, m) not in refrescar:
            res[clave] = None
            continue
        _, n = descargar_mes(y, m, out_dir=out_dir)
        res[clave] = n
        print(f"TED {clave}: {n} anuncios", file=sys.stderr, flush=True)
        time.sleep(PAUSA)
    return res


def iter_registros(paths: Iterable[Path] | None = None) -> Iterator[dict]:
    """Lee los JSONL mensuales descargados (por defecto todos los de ``data/raw/ted``)."""
    for p in sorted(paths if paths is not None else OUT_DIR.glob("*.jsonl.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)


# --------------------------------------------------------------------------- #
# Normalización
# --------------------------------------------------------------------------- #
def _lista(v: Any) -> list:
    if v is None:
        return []
    return list(v) if isinstance(v, list) else [v]


def _unicos(xs: Iterable) -> list:
    out: list = []
    for x in xs:
        if x not in (None, "") and x not in out:
            out.append(x)
    return out


def texto(v: Any, *, sep: str = " | ") -> str | None:
    """Aplana un campo multilingüe: castellano, si no inglés, si no el primero.

    Acepta ``{"spa": "x"}``, ``{"spa": ["x", "y"]}``, listas o escalares. Los valores
    repetidos se eliminan y el resto se une con ``sep``.
    """
    if v is None:
        return None
    if isinstance(v, dict):
        if not v:
            return None
        lang = next((k for k in IDIOMAS if v.get(k)), None) or next(iter(v))
        v = v[lang]
    xs = [str(x).strip() for x in _unicos(_lista(v))]
    xs = [x for x in xs if x]
    return sep.join(xs) if xs else None


def _primero(v: Any) -> Any:
    xs = _lista(v)
    return xs[0] if xs else None


def _num(v: Any) -> float | None:
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _nums(v: Any) -> list[float]:
    return [x for x in (_num(y) for y in _lista(v)) if x is not None]


def _dia(v: Any) -> str | None:
    """'2024-06-03Z' / '2024-05-30+02:00' -> '2024-06-03'."""
    s = _primero(v)
    return str(s)[:10] if s else None


def _fechas(v: Any) -> list[str]:
    return sorted({str(x)[:10] for x in _lista(v) if x})


def _bool_any(v: Any) -> bool | None:
    xs = _lista(v)
    if not xs:
        return None
    return any(x is True or str(x).lower() == "true" for x in xs)


def ofertas_por_lote(rec: dict) -> list[int]:
    """Nº de ofertas recibidas (tipo ``tenders``) por resultado de lote (eForms).

    ``BT-759-LotResult`` (cantidad) y ``BT-760-LotResult`` (tipo) llegan como
    listas paralelas: ``[7, 16]`` / ``["t-sme", "tenders"]`` → 16 ofertas.
    """
    vals = _lista(rec.get("BT-759-LotResult"))
    tipos = _lista(rec.get("BT-760-LotResult"))
    if len(vals) != len(tipos):
        return []
    out = []
    for v, t in zip(vals, tipos, strict=True):
        if t == "tenders":
            try:
                out.append(int(float(v)))
            except (TypeError, ValueError):
                continue
    return out


def _nifs(v: Any) -> list[str]:
    return _unicos(normaliza_nif(str(x)) for x in _lista(v))


def _url(rec: dict, tipo: str, lang: str = "SPA") -> str | None:
    links = (rec.get("links") or {}).get(tipo) or {}
    return (
        links.get(lang) or links.get("MUL") or links.get("ENG") or next(iter(links.values()), None)
    )


def normalizar(rec: dict) -> dict:
    """Aplana un anuncio TED (tal como lo devuelve la API) en una fila plana."""
    pub = rec.get("publication-number")
    form = rec.get("form-type")
    eforms = bool(rec.get("notice-identifier") or rec.get("procedure-identifier"))
    es_resultado = form == "result"

    total = _num(rec.get("total-value"))
    est_proc = _num(rec.get("estimated-value-proc"))
    valor_estimado = est_proc if est_proc is not None else (None if es_resultado else total)
    res_notice = _num(rec.get("result-value-notice"))
    importe_adj = (res_notice if res_notice is not None else total) if es_resultado else None

    ofertas = ofertas_por_lote(rec)
    lotes = _unicos(_lista(rec.get("identifier-lot")) + _lista(rec.get("result-lot-identifier")))
    win_ids_raw = _unicos(str(x) for x in _lista(rec.get("winner-identifier")))
    win_nifs = _nifs(win_ids_raw)
    buyer_ids_raw = _unicos(str(x) for x in _lista(rec.get("buyer-identifier")))
    buyer_nifs = _nifs(buyer_ids_raw)
    tv = _nums(rec.get("tender-value"))
    low = _nums(rec.get("tender-value-lowest"))
    high = _nums(rec.get("tender-value-highest"))
    cpvs = _unicos(_lista(rec.get("classification-cpv")))
    expediente = rec.get("internal-identifier-proc") or _primero(rec.get("internal-identifier-lot"))
    titulo = texto(rec.get("title-proc")) or texto(rec.get("notice-title"))
    previos = _unicos(
        _lista(rec.get("RN"))
        + _lista(rec.get("modification-previous-notice-identifier"))
        + _lista(rec.get("change-notice-version-identifier"))
    )

    return {
        "publicacion": pub,
        "esquema": "eforms" if eforms else "antiguo",
        "tipo_anuncio": rec.get("notice-type"),
        "tipo_formulario": form,
        "fecha_publicacion": _dia(rec.get("publication-date")),
        "fecha_envio": _dia(rec.get("dispatch-date")),
        "doue_s": rec.get("ojs-number"),
        "id_anuncio": rec.get("notice-identifier"),
        "id_procedimiento": rec.get("procedure-identifier"),
        "anuncios_previos": " | ".join(map(str, previos)) or None,
        "expediente": str(expediente).strip() if expediente else None,
        "comprador_nombre": texto(rec.get("buyer-name")),
        "comprador_nif": buyer_nifs[0] if buyer_nifs else None,
        "comprador_ids": " | ".join(buyer_ids_raw) or None,
        "comprador_nuts": texto(rec.get("buyer-country-sub")),
        "comprador_ciudad": texto(rec.get("buyer-city")),
        "comprador_tipo": texto(rec.get("buyer-legal-type")),
        "actividad": texto(rec.get("main-activity")),
        "lugar_ejecucion": texto(rec.get("place-of-performance")),
        "titulo": titulo,
        "tipo_procedimiento": rec.get("procedure-type"),
        "naturaleza": rec.get("contract-nature-main-proc") or _primero(rec.get("NC")),
        "cpv_principal": _primero(rec.get("main-classification-proc")) or _primero(cpvs),
        "cpvs": " | ".join(cpvs) or None,
        "acuerdo_marco": _bool_any(rec.get("contract-framework-agreement")),
        "justificacion_directa": texto(rec.get("direct-award-justification-proc")),
        "fecha_limite_ofertas": (_fechas(rec.get("deadline-receipt-tender-date-lot")) or [None])[0],
        "moneda": _primero(rec.get("total-value-cur"))
        or _primero(rec.get("estimated-value-cur-proc")),
        "valor_total": total,
        "valor_estimado": valor_estimado,
        "importe_adjudicado": importe_adj,
        "importe_ofertas_ganadoras": sum(tv) if tv else None,
        "oferta_mas_baja": min(low) if low else None,
        "oferta_mas_alta": max(high) if high else None,
        "n_lotes": len(lotes) or None,
        "adjudicatarios_nombre": texto(rec.get("winner-name")),
        "adjudicatario_nif": win_nifs[0] if win_nifs else None,
        "adjudicatarios_nif": " | ".join(win_nifs) or None,
        "adjudicatarios_ids": " | ".join(win_ids_raw) or None,
        "n_adjudicatarios": len(win_ids_raw) or None,
        "adjudicatario_pais": texto(rec.get("winner-country")),
        "adjudicatario_tamano": texto(rec.get("winner-size")),
        "ofertas_min": min(ofertas) if ofertas else None,
        "ofertas_max": max(ofertas) if ofertas else None,
        "lotes_un_licitador": sum(1 for x in ofertas if x == 1) if ofertas else None,
        "fecha_adjudicacion": (_fechas(rec.get("winner-decision-date")) or [None])[0],
        "fecha_formalizacion": (_fechas(rec.get("contract-conclusion-date")) or [None])[0],
        "url_html": f"https://ted.europa.eu/es/notice/-/detail/{pub}" if pub else None,
        "url_pdf": _url(rec, "pdf"),
        "url_xml": _url(rec, "xml"),
    }


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Descarga anuncios TED de la Comunitat Valenciana")
    ap.add_argument("--desde", default="2019-01", help="mes inicial AAAA-MM (def. 2019-01)")
    ap.add_argument("--hasta", default=None, help="mes final AAAA-MM (def. mes actual)")
    ap.add_argument("--forzar", action="store_true", help="vuelve a descargar meses existentes")
    a = ap.parse_args(argv)
    res = descargar(a.desde, a.hasta, forzar=a.forzar)
    nuevos = {k: v for k, v in res.items() if v is not None}
    print(
        f"TED: {len(nuevos)} meses descargados ({sum(nuevos.values())} anuncios), "
        f"{len(res) - len(nuevos)} ya existentes",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
