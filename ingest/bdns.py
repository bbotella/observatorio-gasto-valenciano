"""Subvenciones: BDNS / Sistema Nacional de Publicidad de Subvenciones (infosubvenciones.es).

API REST pública (sin autenticación), documentada en OpenAPI:
    https://www.infosubvenciones.es/bdnstrans/estaticos/doc/snpsap-api.json

Endpoints usados (base ``https://www.infosubvenciones.es/bdnstrans/api``):

* ``/organos?vpd=GE&idAdmon={C|A|L|O}``  árbol de órganos convocantes.
* ``/convocatorias/busqueda``             búsqueda paginada de convocatorias.
* ``/convocatorias?numConv=N``            detalle de una convocatoria (tipo de
  convocatoria: concurrencia competitiva / concesión directa nominativa, etc.).
* ``/concesiones/busqueda``               búsqueda paginada de concesiones.

Filtro territorial: el parámetro ``organos`` sólo acepta identificadores *hoja*
(nivel 2 en autonómica, nivel 3 —el ayuntamiento/diputación concreto— en local);
pasar el id de la CA o de la provincia devuelve 0 resultados. Además, una URL con
cientos de ids la rechaza el WAF de la IGAE (devuelve 200 con HTML "Página
Rechazada"), por eso se trocea en lotes de ``ORGANOS_POR_PETICION``.

Fechas en formato ``dd/mm/aaaa``. Paginación Spring (``page`` desde 0,
``pageSize``; se han probado 5000 sin problema, usamos 2000).

Uso:
    uv run python -m ingest.bdns concesiones 2024-01-01 2024-01-31
    uv run python -m ingest.bdns convocatorias 2024-01-01 2024-12-31
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from ingest import http

BASE = "https://www.infosubvenciones.es/bdnstrans/api"
VPD = "GE"
PAGE_SIZE = 2000
ORGANOS_POR_PETICION = 80

# Órganos 'O' (otros) con sede en la Comunitat Valenciana: universidades públicas,
# cámaras de comercio, consorcios... Se seleccionan por nombre.
OTROS_CV_PATRONES = (
    "UNIVERSITAT DE VALÈNCIA",
    "UNIVERSITAT POLITÈCNICA DE VALÈNCIA",
    "UNIVERSIDAD DE ALICANTE",
    "UNIVERSIDAD JAUME I",
    "UNIVERSIDAD MIGUEL HERNÁNDEZ",
    "CÁMARA DE COMERCIO DE ALICANTE",
    "CÁMARA DE COMERCIO DE CASTELLÓN",
    "CÁMARA DE COMERCIO DE VALENCIA",
    "CÁMARA DE COMERCIO DE ALCOY",
    "CÁMARA DE COMERCIO DE ORIHUELA",
    "CONSORCIO PROVINCIAL DE BOMBEROS DE ALICANTE",
)
PROVINCIAS_CV = ("ALICANTE", "CASTELL", "VALENCIA")

_NIF_RE = re.compile(r"^(?P<nif>[A-Z0-9*]{8,10})\s+(?P<nombre>.+)$")
_RECHAZO = b"Rechazada"


class BDNSError(RuntimeError):
    pass


@dataclass(frozen=True)
class Organo:
    id: int
    nombre: str
    tipo: str  # A (autonómica), L (local), O (otros)
    grupo: str  # CA / provincia / "OTROS"
    municipio: str | None = None


# --------------------------------------------------------------------------- #
# Peticiones
# --------------------------------------------------------------------------- #
def _fecha(d: dt.date | str) -> str:
    if isinstance(d, str):
        d = dt.date.fromisoformat(d)
    return d.strftime("%d/%m/%Y")


def _get_json(path: str, params: dict, *, cache: bool = True):
    body = http.get(f"{BASE}/{path}", params, cache=cache)
    if _RECHAZO in body[:2000] or body.lstrip()[:1] not in (b"{", b"["):
        raise BDNSError(f"Respuesta no JSON (¿WAF?) para {path} {params}: {body[:200]!r}")
    return json.loads(body)


def _paginar(
    path: str, params: dict, *, page_size: int = PAGE_SIZE, cache: bool = True
) -> Iterator[dict]:
    page = 0
    while True:
        p = {**params, "vpd": VPD, "page": page, "pageSize": page_size}
        data = _get_json(path, p, cache=cache)
        yield from data.get("content", [])
        if data.get("last", True) or not data.get("content"):
            return
        page += 1


def _lotes(xs: list, n: int) -> Iterator[list]:
    for i in range(0, len(xs), n):
        yield xs[i : i + n]


# --------------------------------------------------------------------------- #
# Órganos de la Comunitat Valenciana
# --------------------------------------------------------------------------- #
def parse_organos_cv(arbol_a: list, arbol_l: list, arbol_o: list | None = None) -> list[Organo]:
    """Extrae del árbol de órganos los de la CV: Generalitat (nivel 2), entidades
    locales de Alicante/Castellón/Valencia (nivel 3) y, opcionalmente, 'otros'."""
    out: list[Organo] = []
    for ca in arbol_a:
        if ca["descripcion"].upper() == "COMUNITAT VALENCIANA":
            out += [
                Organo(c["id"], c["descripcion"], "A", ca["descripcion"])
                for c in ca.get("children", [])
            ]
    for prov in arbol_l:
        if not any(k in prov["descripcion"].upper() for k in PROVINCIAS_CV):
            continue
        for muni in prov.get("children", []):
            for ent in muni.get("children", []):
                out.append(
                    Organo(
                        ent["id"], ent["descripcion"], "L", prov["descripcion"], muni["descripcion"]
                    )
                )
    for o in arbol_o or []:
        if any(o["descripcion"].upper().startswith(p) for p in OTROS_CV_PATRONES):
            out.append(Organo(o["id"], o["descripcion"], "O", "OTROS"))
    return out


def organos_cv(*, incluir_otros: bool = True) -> list[Organo]:
    a = _get_json("organos", {"vpd": VPD, "idAdmon": "A"})
    l_ = _get_json("organos", {"vpd": VPD, "idAdmon": "L"})
    o = _get_json("organos", {"vpd": VPD, "idAdmon": "O"}) if incluir_otros else None
    return parse_organos_cv(a, l_, o)


# --------------------------------------------------------------------------- #
# Normalización
# --------------------------------------------------------------------------- #
def split_beneficiario(s: str | None) -> tuple[str | None, str | None]:
    """'B12345678 EMPRESA SL' -> ('B12345678', 'EMPRESA SL').

    Para personas físicas la BDNS publica el NIF seudonimizado (p. ej. '***1234**').
    """
    if not s:
        return None, None
    s = s.strip()
    m = _NIF_RE.match(s)
    if m and any(ch.isdigit() or ch == "*" for ch in m["nif"]):
        return m["nif"], m["nombre"].strip()
    return None, s


def normaliza_concesion(c: dict) -> dict:
    nif, nombre = split_beneficiario(c.get("beneficiario"))
    return {
        "id": c.get("id"),
        "cod_concesion": c.get("codConcesion"),
        "fecha_concesion": c.get("fechaConcesion"),
        "fecha_alta": c.get("fechaAlta"),
        "beneficiario_nif": nif,
        "beneficiario_nombre": nombre,
        "beneficiario_id_persona": c.get("idPersona"),
        "persona_fisica": bool(nif and "*" in nif),
        "importe": c.get("importe"),
        "ayuda_equivalente": c.get("ayudaEquivalente"),
        "instrumento": (c.get("instrumento") or "").strip() or None,
        "num_convocatoria": c.get("numeroConvocatoria"),
        "id_convocatoria": c.get("idConvocatoria"),
        "convocatoria": c.get("convocatoria"),
        "nivel1": c.get("nivel1"),
        "nivel2": c.get("nivel2"),
        "nivel3": c.get("nivel3"),
        "codigo_invente": c.get("codigoInvente"),
        "url_bases": c.get("urlBR"),
    }


def _sin_tildes(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    ).lower()


def es_nominativa(*textos: str | None) -> bool:
    """Heurística de subvención nominativa sobre el tipo, la descripción y las bases
    reguladoras, sin tildes («NÓMINATIVA») y con variantes («nominal», «nominada»). El almacén
    la completa con las bases que son la ley de presupuestos o las bases de ejecución del
    presupuesto local (``warehouse.build``, docs/analisis/revision_subvenciones.md)."""
    t = _sin_tildes(" ".join(x for x in textos if x))
    return bool(re.search(r"nominativ|nominal|nominad", t))


def normaliza_convocatoria_detalle(d: dict) -> dict:
    tipo = d.get("tipoConvocatoria") or ""
    t = tipo.lower()
    org = d.get("organo") or {}
    return {
        "id": d.get("id"),
        "num_convocatoria": d.get("codigoBDNS"),
        "descripcion": d.get("descripcion"),
        "fecha_recepcion": d.get("fechaRecepcion"),
        "tipo_convocatoria": tipo or None,
        # Valores observados: "Concurrencia competitiva - canónica",
        # "Concesión directa - canónica", "Concesión directa - instrumental".
        # 'instrumental' = concesión directa sin convocatoria (art. 22.2 LGS:
        # nominativas, impuestas por ley o excepcionales). La BDNS no distingue
        # explícitamente la nominativa: se marca por heurística sobre el título.
        "concesion_directa": "directa" in t,
        "instrumental": "instrumental" in t,
        "nominativa": es_nominativa(
            tipo, d.get("descripcion"), d.get("descripcionBasesReguladoras")
        ),
        "presupuesto_total": d.get("presupuestoTotal"),
        "instrumentos": [i.get("descripcion", "").strip() for i in d.get("instrumentos") or []],
        "finalidad": d.get("descripcionFinalidad"),
        "tipos_beneficiario": [i.get("descripcion") for i in d.get("tiposBeneficiarios") or []],
        "regiones": [i.get("descripcion") for i in d.get("regiones") or []],
        "nivel1": org.get("nivel1"),
        "nivel2": org.get("nivel2"),
        "nivel3": org.get("nivel3"),
        "bases_reguladoras": d.get("descripcionBasesReguladoras"),
        "url_bases": d.get("urlBasesReguladoras"),
        "mrr": d.get("mrr"),
        "ayuda_estado": d.get("ayudaEstado"),
        "fecha_inicio_solicitud": d.get("fechaInicioSolicitud"),
        "fecha_fin_solicitud": d.get("fechaFinSolicitud"),
    }


# --------------------------------------------------------------------------- #
# Búsquedas
# --------------------------------------------------------------------------- #
def _ids(organos: Iterable[Organo | int | str]) -> list[str]:
    return [str(o.id if isinstance(o, Organo) else o) for o in organos]


def concesiones(
    desde: dt.date | str,
    hasta: dt.date | str,
    organos: Iterable[Organo | int | str] | None = None,
    *,
    cache: bool = True,
    **filtros,
) -> Iterator[dict]:
    """Concesiones con fecha de concesión en [desde, hasta] de los órganos dados
    (por defecto, todos los de la CV). Devuelve registros normalizados."""
    ids = _ids(organos if organos is not None else organos_cv())
    base = {"fechaDesde": _fecha(desde), "fechaHasta": _fecha(hasta), **filtros}
    for lote in _lotes(ids, ORGANOS_POR_PETICION):
        for c in _paginar("concesiones/busqueda", {**base, "organos": ",".join(lote)}, cache=cache):
            yield normaliza_concesion(c)


def convocatorias(
    desde: dt.date | str,
    hasta: dt.date | str,
    organos: Iterable[Organo | int | str] | None = None,
    *,
    cache: bool = True,
    **filtros,
) -> Iterator[dict]:
    """Convocatorias registradas (fecha de recepción) en [desde, hasta]. Registro resumido;
    usar :func:`convocatoria_detalle` para tipo (directa/nominativa), presupuesto, etc."""
    ids = _ids(organos if organos is not None else organos_cv())
    base = {"fechaDesde": _fecha(desde), "fechaHasta": _fecha(hasta), **filtros}
    for lote in _lotes(ids, ORGANOS_POR_PETICION):
        yield from _paginar(
            "convocatorias/busqueda", {**base, "organos": ",".join(lote)}, cache=cache
        )


def convocatoria_detalle(num_convocatoria: str | int, *, normalizar: bool = True) -> dict:
    d = _get_json("convocatorias", {"vpd": VPD, "numConv": str(num_convocatoria)})
    return normaliza_convocatoria_detalle(d) if normalizar else d


def meses(desde: dt.date, hasta: dt.date) -> Iterator[tuple[dt.date, dt.date]]:
    """Trocea [desde, hasta] en meses naturales (las búsquedas grandes son lentas)."""
    d = desde
    while d <= hasta:
        nxt = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        yield d, min(nxt - dt.timedelta(days=1), hasta)
        d = nxt


RAW = http.RAW_DIR / "bdns"
DETALLES = RAW / "convocatorias_detalle.jsonl"


def descargar(tipo: str, desde: dt.date, hasta: dt.date, *, rehacer_desde: dt.date | None = None):
    """Vuelca a data/raw/bdns/{tipo}_{AAAAMM}.jsonl, un fichero por mes.

    Reanudable: se saltan los meses ya descargados, salvo los posteriores a
    ``rehacer_desde`` (por defecto, los dos últimos meses, que la BDNS sigue completando).
    """
    hoy = dt.date.today()
    rehacer_desde = rehacer_desde or (hoy.replace(day=1) - dt.timedelta(days=40)).replace(day=1)
    orgs = organos_cv()
    fn = concesiones if tipo == "concesiones" else convocatorias
    out = []
    for a, b in meses(desde, hasta):
        dest = RAW / f"{tipo}_{a:%Y%m}.jsonl"
        out.append(dest)
        if dest.exists() and a < rehacer_desde:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        n = 0
        with tmp.open("w", encoding="utf-8") as f:
            for r in fn(a, b, orgs, cache=False):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
        tmp.rename(dest)
        print(f"{dest.name}: {n}", file=sys.stderr, flush=True)
    return out


def descargar_detalles(workers: int = 4) -> int:
    """Descarga el detalle (tipo de convocatoria, presupuesto…) de cada convocatoria
    citada en las concesiones/convocatorias descargadas. Reanudable (añade a DETALLES)."""
    from concurrent.futures import ThreadPoolExecutor

    hechos = set()
    if DETALLES.exists():
        hechos = {json.loads(line)["num_convocatoria"] for line in DETALLES.open()}
    pendientes: set[str] = set()
    for p in RAW.glob("*_*.jsonl"):
        if p == DETALLES:
            continue
        for line in p.open():
            r = json.loads(line)
            num = r.get("num_convocatoria") or r.get("numeroConvocatoria")
            if num and str(num) not in hechos:
                pendientes.add(str(num))

    def uno(num: str) -> dict | None:
        try:
            d = convocatoria_detalle(num)
            d["num_convocatoria"] = d.get("num_convocatoria") or num
            return d
        except Exception as e:  # noqa: BLE001
            print(f"detalle {num}: {type(e).__name__}: {e}", file=sys.stderr)
            return None

    n = 0
    with DETALLES.open("a", encoding="utf-8") as f, ThreadPoolExecutor(workers) as ex:
        for d in ex.map(uno, sorted(pendientes)):
            if d:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
                n += 1
                if n % 500 == 0:
                    f.flush()
                    print(f"detalles: {n}/{len(pendientes)}", file=sys.stderr, flush=True)
    return n


if __name__ == "__main__":
    if sys.argv[1:2] == ["detalles"]:
        print(descargar_detalles(), "detalles nuevos")
        sys.exit()
    tipo, d1, d2 = (
        sys.argv[1],
        dt.date.fromisoformat(sys.argv[2]),
        dt.date.fromisoformat(sys.argv[3]),
    )
    if tipo not in ("concesiones", "convocatorias"):
        sys.exit("uso: python -m ingest.bdns {concesiones|convocatorias} AAAA-MM-DD AAAA-MM-DD")
    descargar(tipo, d1, d2)
