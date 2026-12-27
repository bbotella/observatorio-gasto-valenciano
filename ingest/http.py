"""Cliente HTTP compartido: reintentos, caché en disco y User-Agent genérico."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "data" / "cache"
RAW_DIR = ROOT / "data" / "raw"
USER_AGENT = "transparencia-cv-opendata-client/0.1"

_client: httpx.Client | None = None


def client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(60.0, connect=20.0),
            follow_redirects=True,
        )
    return _client


@retry(
    retry=retry_if_exception_type((httpx.TransportError, httpx.HTTPStatusError)),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, max=30),
    reraise=True,
)
def _get(url: str, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
    r = client().get(url, params=params, headers=headers)
    if r.status_code >= 500 or r.status_code == 429:
        r.raise_for_status()
    return r


def get(
    url: str, params: dict | None = None, *, cache: bool = True, headers: dict | None = None
) -> bytes:
    """Descarga `url` y devuelve el cuerpo. Con `cache`, reutiliza la copia en disco.

    `headers` (opcional) se añaden a la petición (p. ej. ``Accept`` para la API del BOE)
    y forman parte de la clave de caché.
    """
    raw = url + repr(sorted((params or {}).items()))
    if headers:
        raw += repr(sorted(headers.items()))
    key = hashlib.sha256(raw.encode()).hexdigest()
    path = CACHE_DIR / key[:2] / key
    if cache and path.exists():
        return path.read_bytes()
    r = _get(url, params, headers)
    r.raise_for_status()
    if cache:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
    return r.content


def get_json(
    url: str, params: dict | None = None, *, cache: bool = True, headers: dict | None = None
):
    import json

    return json.loads(get(url, params, cache=cache, headers=headers))


def transitorio(error: BaseException) -> bool:
    return isinstance(error, httpx.TransportError) or (
        isinstance(error, httpx.HTTPStatusError)
        and (error.response.status_code >= 500 or error.response.status_code == 429)
    )


@retry(
    retry=retry_if_exception(transitorio),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, max=30),
    reraise=True,
)
def download(url: str, dest: Path, *, overwrite: bool = False, headers: dict | None = None) -> Path:
    """Descarga en streaming un fichero grande a `dest` (en data/raw)."""
    if dest.exists() and not overwrite:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with client().stream("GET", url, headers=headers) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
    tmp.rename(dest)
    return dest
