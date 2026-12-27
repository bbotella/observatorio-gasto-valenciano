"""Comprueba la compilación local con los mismos ficheros que se enviarán a Pages."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from analysis.portal import control
from ingest.http import ROOT

ADJUNTO = re.compile(r"""FileAttachment\(\s*["']((?:\.\./|\./)?data/[^"']+)["']\s*\)""")


def adjuntos(src: Path) -> set[str]:
    nombres = set()
    for archivo in [*src.glob("*.md"), *src.glob("components/**/*.js")]:
        for ruta in ADJUNTO.findall(archivo.read_text(encoding="utf-8")):
            path = (archivo.parent / ruta).resolve()
            if path.parent != (src / "data").resolve() or not path.is_file():
                raise ValueError(
                    f"Adjunto ausente o fuera del directorio de datos en {archivo.name}"
                )
            nombres.add(path.name)
    if not nombres:
        raise ValueError("No se han encontrado referencias a datos")
    return nombres


def _sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def cotejar(site: Path) -> tuple[int, int]:
    origen = site / "src/data"
    salida = site / "dist/_file/data"
    esperados = {}
    for nombre in sorted(adjuntos(site / "src")):
        path = origen / nombre
        huella = _sha(path)
        # Framework publica el nombre original con los ocho primeros dígitos de SHA-256.
        esperados[f"{path.stem}.{huella[:8]}{path.suffix}"] = huella
    if not salida.is_dir() or {p.name for p in salida.iterdir()} != set(esperados):
        raise ValueError("Faltan adjuntos de datos o quedan ficheros de otra compilación")
    total = 0
    for nombre, huella in esperados.items():
        p = salida / nombre
        if p.is_symlink() or not p.is_file() or _sha(p) != huella:
            raise ValueError(f"El adjunto de Pages difiere de la exportación · {nombre}")
        total += p.stat().st_size
    return len(esperados), total


def main():
    site = ROOT / "site"
    control.comprobar_manifiesto(site / "src/data")
    control.comprobar_publicacion(site / "src/data")
    n, total = cotejar(site)
    print(f"{n} ficheros de datos comprobados · {total:,} bytes")


if __name__ == "__main__":
    main()
