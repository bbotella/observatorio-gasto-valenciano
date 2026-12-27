"""Copia y ordena una descarga manual de GVA Oberta dentro del proyecto.

La descarga (``docs/descarga_manual_gvaoberta.md``) llega con nombres largos, codificados
(«+» por espacios) y a veces sin extensión. Este script la copia a
``data/raw/manual/gvaoberta/`` con una estructura estable:

    agenda/                      agenda.jsonl y registro de la descarga
    convenios/                   listado.jsonl, detalle.jsonl, fallidos.txt
    convenios/documentos/        regc_doc_<id>.<ext> (el id es el de la URL del registro)
    compatibilidades/<año>/      T<trimestre>_<nombre>.<ext>
    retribuciones/<tipo>/        altos_cargos, sanidad, fons_europeus, personal_eventual
    encargos/<año>/              <nombre>.<ext>
    _descarga/                   índices y notas de la descarga original
    indice.csv                   un fichero por fila: sección, ruta, nombre original, tipo,
                                 bytes, sha256 y si es copia idéntica de otro

La extensión se deduce del contenido (PDF, DOC/XLS de Office antiguo, DOCX/XLSX/ODT/ODS,
RTF, HTML) cuando falta o no coincide. Es idempotente: no vuelve a copiar ficheros ya
presentes con el mismo tamaño.

Uso:  uv run python -m ingest.ordenar_manual ~/Downloads/gvaoberta_direct_links
"""

from __future__ import annotations

import csv
import hashlib
import re
import shutil
import sys
import unicodedata
import zipfile
from pathlib import Path
from urllib.parse import unquote_plus

from ingest.http import RAW_DIR

DESTINO = RAW_DIR / "manual" / "gvaoberta"
MAX_NOMBRE = 110


def tipo_por_contenido(path: Path) -> str | None:
    """Extensión según los primeros bytes del fichero."""
    with path.open("rb") as f:
        cab = f.read(8)
    if cab.startswith(b"%PDF"):
        return "pdf"
    if cab.startswith(b"{\\rtf"):
        return "rtf"
    if cab.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):  # OLE: .doc o .xls antiguos
        with path.open("rb") as f:
            cuerpo = f.read(1 << 20)
        if "WordDocument".encode("utf-16-le") in cuerpo:
            return "doc"
        if "Workbook".encode("utf-16-le") in cuerpo or "Book".encode("utf-16-le") in cuerpo:
            return "xls"
        return None
    if cab.startswith(b"PK"):
        try:
            with zipfile.ZipFile(path) as z:
                nombres = z.namelist()
                if "mimetype" in nombres:
                    mt = z.read("mimetype").decode(errors="ignore")
                    return {"spreadsheet": "ods", "text": "odt"}.get(
                        next((k for k in ("spreadsheet", "text") if k in mt), ""), "zip"
                    )
                if any(n.startswith("word/") for n in nombres):
                    return "docx"
                if any(n.startswith("xl/") for n in nombres):
                    return "xlsx"
        except zipfile.BadZipFile:
            return None
        return "zip"
    if cab.lstrip().lower().startswith((b"<!doc", b"<html")):
        return "html"
    return None


def limpio(nombre: str) -> str:
    """Nombre de fichero legible y seguro: sin «+», sin caracteres raros, acortado."""
    n = unquote_plus(nombre)
    n = unicodedata.normalize("NFC", n)
    n = re.sub(r"[\\/:*?\"<>|]+", " ", n)
    n = re.sub(r"[\s_]+", " ", n).strip(" ._-")
    return n[:MAX_NOMBRE].rstrip(" ._-")


CONOCIDAS = {"pdf", "doc", "docx", "xls", "xlsx", "odt", "ods", "rtf", "html", "jsonl",
             "json", "txt", "log", "md", "csv", "zip"}  # fmt: skip


def con_extension(origen: Path, base: str) -> str:
    """``base`` con la extensión real: la del contenido si se reconoce; si no, la que trae
    el nombre si es conocida."""
    ext_actual = origen.suffix.lower().lstrip(".")
    ext_actual = ext_actual if ext_actual in CONOCIDAS else ""
    ext = tipo_por_contenido(origen) or ext_actual or "bin"
    stem = (
        base[: -(len(ext_actual) + 1)]
        if ext_actual and base.lower().endswith("." + ext_actual)
        else base
    )
    return f"{stem}.{ext}"


_ORDINAL = {"PRIMER": "1", "SEGUNDO": "2", "TERCER": "3", "CUARTO": "4",
            "PRIMERO": "1", "TERCERO": "3"}  # fmt: skip
_TRIM = (
    re.compile(r"(?i)(?<![0-9])([1-4])\s*(?:er|r|º|ª|n|t|o|a|°)?\.?\s*(?:trim|trimestre)"),
    re.compile(r"(?i)trimestre\s*([1-4])(?![0-9])"),
    re.compile(r"(?i)(?<![0-9])([1-4])\s*T(?:RIM)?(?:[\s_-]|$)"),
)
_TRIM_TEXTO = re.compile(r"(?i)(primer|primero|segundo|tercer|tercero|cuarto)\s+trim")
_ANIO = re.compile(r"(?<![0-9])(20[1-9]\d)(?![0-9])")


def ruta_compatibilidades(nombre: str) -> tuple[str, str]:
    """(año, «T<n>_») a partir de nombres como «3.er_trimestre__…_Listado 4º Trim. 2023
    20240117…», «Compat CS Trimestre1 2022» o «LLISTAT … 4T-2024». El año es el primero
    de cuatro cifras aislado (no el de la marca de tiempo de la descarga)."""
    t = unquote_plus(nombre).replace("_", " ")
    trim = None
    for r in _TRIM:
        if m := r.search(t):
            trim = m.group(1)
            break
    if trim is None and (m := _TRIM_TEXTO.search(t)):
        trim = _ORDINAL[m.group(1).upper()]
    # se descarta el prefijo de la descarga («3.er_trimestre__<id>_»), que repite el
    # trimestre pero no el año
    cuerpo = re.sub(r"^.*?__\d+_", "", unquote_plus(nombre))
    anios = _ANIO.findall(cuerpo) or _ANIO.findall(t)
    if not anios and (m := re.search(r"(?<![0-9])(20[1-9]\d)[01]\d[0-3]\d(?![0-9])", t)):
        anios = [m.group(1)]  # solo hay marca de tiempo (AAAAMMDD): se usa su año
    anio = anios[0] if anios else "sin_fecha"
    return anio, f"T{trim}_" if trim else ""


def destino_de(rel: Path, origen: Path) -> Path | None:
    """Ruta relativa ordenada para un fichero de la descarga (``rel`` relativo a
    ``data/raw/manual/gvaoberta`` de la descarga)."""
    partes = rel.parts
    seccion = partes[0]
    nombre = partes[-1]
    if nombre == ".DS_Store":
        return None
    if seccion == "agenda":
        return Path("agenda") / nombre
    if seccion == "convenios":
        if len(partes) > 2 and partes[1] == "archivos":
            return Path("convenios/documentos") / con_extension(origen, Path(nombre).stem)
        return Path("convenios") / nombre
    if seccion == "declaraciones":
        anio, prefijo = ruta_compatibilidades(nombre)
        base = limpio(re.sub(r"^.*?__\d+_", "", nombre)) or limpio(nombre)
        return Path("compatibilidades") / anio / con_extension(origen, prefijo + base)
    if seccion == "retribuciones":
        sub = partes[1] if len(partes) > 2 else "otros"
        return Path("retribuciones") / sub / con_extension(origen, limpio(nombre))
    if seccion == "encargos":
        anio = partes[1] if len(partes) > 2 else "sin_fecha"
        base = limpio(re.sub(r"^\d+_", "", nombre))
        return Path("encargos") / anio / con_extension(origen, base)
    return Path("otros") / Path(*partes)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def ordenar(descarga: Path, destino: Path = DESTINO) -> list[dict]:
    raiz = descarga / "data" / "raw" / "manual" / "gvaoberta"
    if destino.is_symlink():
        destino.unlink()  # sustituye el enlace provisional por una copia real
    destino.mkdir(parents=True, exist_ok=True)
    filas: list[dict] = []
    usados: set[Path] = set()
    for origen in sorted(p for p in raiz.rglob("*") if p.is_file()):
        rel_dest = destino_de(origen.relative_to(raiz), origen)
        if rel_dest is None:
            continue
        # nombres repetidos tras limpiar: se numeran
        final, i = rel_dest, 2
        while final in usados:
            final = rel_dest.with_name(f"{rel_dest.stem} ({i}){rel_dest.suffix}")
            i += 1
        usados.add(final)
        dest = destino / final
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not (dest.exists() and dest.stat().st_size == origen.stat().st_size):
            shutil.copy2(origen, dest)
        filas.append(
            {
                "seccion": final.parts[0],
                "ruta": str(final),
                "nombre_original": str(origen.relative_to(raiz)),
                "tipo": final.suffix.lstrip("."),
                "bytes": origen.stat().st_size,
                "sha256": sha256(dest),
            }
        )
    # notas e índices de la descarga original
    extra = destino / "_descarga"
    extra.mkdir(exist_ok=True)
    for p in descarga.iterdir():
        if p.is_file() and p.name != ".DS_Store":
            shutil.copy2(p, extra / p.name)
    vistos: dict[str, str] = {}
    for f in filas:
        f["duplicado_de"] = vistos.get(f["sha256"], "")
        vistos.setdefault(f["sha256"], f["ruta"])
    with (destino / "indice.csv").open("w", newline="", encoding="utf-8") as out:
        w = csv.DictWriter(out, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    return filas


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    filas = ordenar(Path(sys.argv[1]).expanduser())
    from collections import Counter

    print(f"{len(filas)} ficheros -> {DESTINO}")
    for (s, t), n in sorted(Counter((f["seccion"], f["tipo"]) for f in filas).items()):
        print(f"  {s:18s} {t:6s} {n}")
    print("duplicados:", sum(1 for f in filas if f["duplicado_de"]))
