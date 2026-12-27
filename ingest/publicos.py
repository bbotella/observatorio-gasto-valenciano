"""Recursos públicos con índice HTML, recibos de descarga y sustitución atómica."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import time
import zipfile
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
from lxml import html

from ingest.http import RAW_DIR, USER_AGENT

RAW = RAW_DIR / "ampliacion"
GVA = "https://dadesobertes.gva.es/es/dataset/"


def recursos_gva(pagina) -> dict[str, str]:
    """Enlaces publicados, sin depender de un identificador anual ni del API de CKAN."""
    recursos = {}
    for li in pagina.xpath('//li[contains(@class,"resource-item")]'):
        titulos = li.xpath(".//a[@title]/@title")
        for href in li.xpath('.//a[contains(@href,"/download/")]/@href'):
            if titulos and urlsplit(href).hostname == "dadesobertes.gva.es":
                recursos[href] = titulos[0].strip()
    return recursos


def enlaces(pagina, base: str, patron: str) -> list[str]:
    return list(
        dict.fromkeys(
            urljoin(base, u).replace(" ", "%20")
            for u in pagina.xpath("//a/@href")
            if re.search(patron, u, re.I)
            and urlsplit(urljoin(base, u)).netloc == urlsplit(base).netloc
        )
    )


def escribir_json(path: Path, obj) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def recibo(path: Path) -> dict:
    meta = path.with_name(path.name + ".meta")
    return json.loads(meta.read_text()) if meta.exists() else {}


def coincide(path: Path, info: dict) -> bool:
    """Rechazar también contenidos del mismo tamaño que la última entrega verificada."""
    if not path.is_file() or path.stat().st_size != info.get("bytes"):
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == info.get("sha256")


def comprobar(path: Path, tipo: str) -> None:
    with path.open("rb") as f:
        cab = f.read(2048).lstrip()
    if not cab or (tipo != "html" and re.match(rb"(?is)^(?:<!doctype html|<html)", cab)):
        raise ValueError(f"{tipo} vacío o sustituido por HTML")
    if tipo in ("zip", "xlsx", "ods"):
        with zipfile.ZipFile(path) as z:
            if not z.namelist() or (tipo == "xlsx" and "xl/workbook.xml" not in z.namelist()):
                raise ValueError("Archivo comprimido no válido")
    if tipo == "pdf" and not cab.startswith(b"%PDF"):
        raise ValueError("Documento distinto de PDF")
    if tipo == "csv" and not (b"," in cab or b";" in cab):
        raise ValueError("No se reconoce la cabecera del CSV")
    if tipo == "json" and not json.loads(path.read_bytes()):
        raise ValueError("Documento JSON vacío")


class Descargas:
    """Una sesión para los formularios ASP.NET. Solo se persisten datos y metadatos públicos."""

    def __init__(self, base: Path = RAW, hoy: dt.date | None = None, forzar=False):
        self.base = base
        self.hoy = hoy or dt.date.today()
        self.forzar = forzar
        self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.sesion = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(120, connect=12),
            follow_redirects=True,
        )
        self.ultimas = {}

    def _pedir(self, url, datos=None, *, headers=None):
        host = urlsplit(url).hostname
        if not host or urlsplit(url).scheme != "https":
            raise ValueError("Se requiere HTTPS")
        for intento in range(3):
            pausa = 10.1 if host == "www.alicante.es" else 1.1
            time.sleep(max(0, self.ultimas.get(host, 0) + pausa - time.monotonic()))
            self.ultimas[host] = time.monotonic()
            try:
                r = self.sesion.request(
                    "POST" if datos else "GET", url, data=datos, headers=headers
                )
                if r.status_code not in (429, 500, 502, 503, 504) or intento == 2:
                    return r
            except httpx.TransportError:
                if intento == 2:
                    raise
            time.sleep(3 * (intento + 1))
        raise RuntimeError("Sin respuesta")

    def pagina(self, url, datos=None, opcional=False):
        r = self._pedir(url, datos)
        if opcional and r.status_code == 404:
            return None
        r.raise_for_status()
        return html.fromstring(r.content, parser=html.HTMLParser(encoding="UTF-8"))

    def archivo(self, nombre, url, *, datos=None, dias=1, validar=None, obtener=None) -> Path:
        path = self.base / nombre
        if not self.forzar and path.exists():
            try:
                info = recibo(path)
                edad = (self.hoy - dt.date.fromisoformat(info["fecha"])).days
                if 0 <= edad < dias and info.get("url") == url and coincide(path, info):
                    return path
            except (KeyError, TypeError, ValueError):
                # Metadatos incompletos o interrumpidos entre dos escrituras. Reintentar.
                pass
        r = obtener() if obtener else self._pedir(url, datos)
        r.raise_for_status()
        tmp = path.with_suffix(path.suffix + ".part")
        try:
            tmp.write_bytes(r.content)
            comprobar(tmp, path.suffix[1:])
            if validar:
                validar(tmp)
            huella = hashlib.sha256(r.content).hexdigest()
            tmp.replace(path)
            escribir_json(
                path.with_name(path.name + ".meta"),
                {
                    "url": url,
                    "fecha": self.hoy.isoformat(),
                    "sha256": huella,
                    "bytes": len(r.content),
                },
            )
        finally:
            tmp.unlink(missing_ok=True)
        print(f"  {nombre} · {len(r.content):,} bytes", flush=True)
        return path
