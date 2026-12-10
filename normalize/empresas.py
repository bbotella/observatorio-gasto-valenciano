"""Normalización de denominaciones sociales para casar BORME (sin NIF) con PLACSP/BDNS.

El BORME no publica el NIF, así que el cruce es por denominación normalizada. Toda
coincidencia es "a revisar": puede haber homónimos o errores de transcripción.
"""

from __future__ import annotations

import re
import unicodedata

# Formas jurídicas -> abreviatura canónica. Orden: las más largas primero.
_FORMAS = [
    (r"SOCIEDAD LIMITADA (UNIPERSONAL|LABORAL|PROFESIONAL|NUEVA EMPRESA)", None),
    (r"SOCIEDAD LIMITADA", "SL"),
    (r"SOCIEDAD ANONIMA (UNIPERSONAL|LABORAL|DEPORTIVA)", None),
    (r"SOCIEDAD ANONIMA", "SA"),
    (r"SOCIEDAD COOPERATIVA( VALENCIANA)?", "COOP"),
    (r"SOCIEDAD CIVIL", "SC"),
    (r"COMUNIDAD DE BIENES", "CB"),
]
_SUFIJOS = {
    "SLU": "SL",
    "SLL": "SL",
    "SLP": "SL",
    "SLNE": "SL",
    "SRL": "SL",
    "SL": "SL",
    "SAU": "SA",
    "SAL": "SA",
    "SAD": "SA",
    "SA": "SA",
    "COOP": "COOP",
    "COOPV": "COOP",
    "SCOOP": "COOP",
    "SCOOPV": "COOP",
    "SCV": "COOP",
    "CB": "CB",
    "SC": "SC",
}
_EN_LIQUIDACION = re.compile(r"\b(EN LIQUIDACION|EXTINGUIDA)\b")


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()


def forma_juridica(nombre: str | None) -> str | None:
    if not nombre:
        return None
    return _partir(nombre)[1]


def _partir(nombre: str) -> tuple[str, str | None]:
    s = _ascii(nombre)
    s = _EN_LIQUIDACION.sub(" ", s)
    for pat, abrev in _FORMAS:
        m = re.search(rf"\b{pat}\b", s)
        if m:
            forma = abrev or ("SL" if "LIMITADA" in m.group(0) else "SA")
            return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s[: m.start()])).strip(), forma
    # Abreviaturas con o sin puntos: "S.L.U.", "S. L.", "SL", "S.COOP.V."...
    compacto = re.sub(r"[^A-Z0-9 ]", "", s.replace(".", ""))
    toks = compacto.split()
    forma = None
    # La forma puede venir partida en tokens: "S L U" -> "SLU".
    for k in range(min(4, len(toks)), 0, -1):
        cola = "".join(toks[-k:])
        if cola in _SUFIJOS and (k == 1 or all(len(t) <= 4 for t in toks[-k:])):
            forma = _SUFIJOS[cola]
            toks = toks[:-k]
            break
    return " ".join(toks), forma


def clave_empresa(nombre: str | None) -> str | None:
    """Clave de cruce: denominación sin tildes, puntuación ni forma jurídica, + forma.

    >>> clave_empresa("Construcciones Pérez, S.L.U.")
    'CONSTRUCCIONES PEREZ|SL'
    """
    if not nombre or not nombre.strip():
        return None
    base, forma = _partir(nombre)
    if not base:
        return None
    return f"{base}|{forma or ''}"
