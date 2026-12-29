"""Entidades de crédito citadas por los informes de cuentas y elecciones."""

import json
import re

from ingest.http import ROOT


def registro():
    d = json.loads((ROOT / "data/semillas/entidades_credito.json").read_bytes())
    documentos = {f["edicion"]: f["url"] for f in d["documentos"]}
    filas = d["entidades"]
    for k in ("banco", "registro", "nif"):
        if not filas or len({f[k] for f in filas}) != len(filas):
            raise ValueError(f"Revisar el registro de entidades de crédito · {k}")
    for f in filas:
        if (
            not re.fullmatch(r"[AFG][0-9]{8}", f["nif"])
            or not re.fullmatch(r"[0-9]{4}", f["registro"])
            or f["pagina"] <= 0
        ):
            raise ValueError("Identificación bancaria incompleta")
        f["url"] = documentos[f["edicion"]] + f"#page={f['pagina']}"
    return filas, d["documentos"]
