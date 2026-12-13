"""Reparación de textos con la codificación rota que llegan así de las fuentes.

Tres casos:
1. UTF-8 leído como Latin-1/cp1252 («reparaciÃ³n» → «reparación»): se recupera entero;
2. variantes del mismo error con bytes perdidos («VIÃ¿OLES» → «VIÑOLES», «INGENIER�?A» →
   «INGENIERÍA»);
3. letras sustituidas por «�» (convenios de GVA Oberta): se reconstruyen las terminaciones y
   palabras frecuentes; el resto se deja como está.
"""

from __future__ import annotations

import re

_FIJOS = (
    ("Ã¿", "Ñ"),
    ("�?", "Í"),
    ("Ã\u008d", "Í"),
    ("Ã\u0081", "Á"),
    ("Ã\u0091", "Ñ"),
    ("Ã\u0093", "Ó"),
    ("Ã\u0089", "É"),
    ("Ã\u009a", "Ú"),
)
# Letras perdidas («�»): (patrón con la «�», letra que falta). Insensible a mayúsculas: la letra
# toma la caja de la letra anterior.
_PERDIDOS = (
    (r"(?<=[CSXGT]I)�N\b", "Ó"),
    (r"ER�A\b", "Í"),
    (r"\bTRAV�S\b", "É"),
    (r"\bVAL�NCIA\b", "È"),
    (r"\bVALENCI�", "À"),
    (r"\bCASTELL�N\b", "Ó"),
    (r"\bCASTELL�", "Ó"),
    (r"\bHERN�NDEZ\b", "Á"),
    (r"\bC�TEDRA", "Á"),
    (r"\bPOL�TIC", "Í"),
    (r"\bPOLIT�CNIC", "É"),
    (r"\bP�BLIC", "Ú"),
    (r"\bECON�MIC", "Ó"),
    (r"\bTUR�STIC", "Í"),
    (r"\bART�CUL", "Í"),
    (r"\bAS�\b", "Í"),
    (r"\b�MBIT", "Á"),
    (r"(?<=[A-Z])�TICA\b", "Á"),
    (r"(?<=[A-Z])�GICA\b", "Ó"),
    (r"\bEDUCACI�\b", "Ó"),
    (r"\bA�O", "Ñ"),
    (r"\bESPA�", "Ñ"),
)
_MARCAS = re.compile(r"[ÃÂ�]")


def arregla(s: str | None) -> str | None:
    if s is None or not _MARCAS.search(s):
        return s
    for mal, bien in _FIJOS:
        s = s.replace(mal, bien)
    if "Ã" in s or "Â" in s:
        for cod in ("cp1252", "latin-1"):
            try:
                s = s.encode(cod).decode("utf-8")
                break
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
        else:
            # Mezcla de partes bien y mal codificadas: por trozos.
            s = re.sub(
                r"[ÃÂ][\u0080-ÿ‘-›€Œ-Ÿ]",
                lambda m: _trozo(m.group(0)),
                s,
            )
    if "�" in s:
        s = re.sub(r"\b([LDldl])�(?=[A-Za-zÀ-ÿ])", r"\1'", s)  # l'objecte, d'aquest
        s = re.sub(r"(?<=[Cc]ol)�(?=labora)", "·", s)
        for rx, letra in _PERDIDOS:
            s = re.sub(rx, lambda m, letra=letra: _con_caja(m, letra), s, flags=re.I)
        # Comillas perdidas al principio y al final de una palabra o cifra.
        s = re.sub(r"(?:(?<=\s)|^)�(?=\w)", "«", s)
        s = re.sub(r"(?<=[\w.])�(?=[\s,.;:)]|$)", "»", s)
    return s


def _con_caja(m: re.Match, letra: str) -> str:
    t = m.group(0)
    i = t.index("�")
    vecina = t[i - 1] if i > 0 else (t[i + 1] if i + 1 < len(t) else "A")
    return t.replace("�", letra if vecina.isupper() else letra.lower())


def _trozo(t: str) -> str:
    for cod in ("cp1252", "latin-1"):
        try:
            return t.encode(cod).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return t
