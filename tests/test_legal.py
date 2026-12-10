import datetime as dt
import json
from pathlib import Path

import yaml

from legal import boe

FIX = Path(__file__).parent / "fixtures" / "legal"
ROOT = Path(__file__).resolve().parents[1]


def _lcsp(fecha=None):
    meta = json.loads((FIX / "BOE-A-2017-12902_metadatos.json").read_text(encoding="utf-8"))
    xml = (FIX / "BOE-A-2017-12902_texto.xml").read_bytes()
    return boe.parse_consolidado(
        xml,
        meta["identificador"],
        meta["titulo"],
        boe._iso(meta["fecha_actualizacion"]),
        fecha_referencia=fecha,
    )


def test_consolidado_trocea_preceptos():
    arts = _lcsp()
    assert [a["articulo"] for a in arts] == [
        "Artículo 1",
        "Artículo 4",
        "Artículo 118",
        "Disposición final decimosexta",
    ]
    a1 = arts[0]
    assert a1["id_norma"] == "BOE-A-2017-12902"
    assert a1["titulo_norma"].startswith("Ley 9/2017")
    assert a1["fecha_actualizacion"] and len(a1["fecha_actualizacion"]) == 10
    assert a1["rubrica"] == "Artículo 1. Objeto y finalidad."
    assert "contratación del sector público" in a1["texto"]
    assert a1["ruta"].startswith("TÍTULO PRELIMINAR")


def test_consolidado_usa_redaccion_vigente():
    a118 = next(a for a in _lcsp() if a["articulo"] == "Artículo 118")
    # Redacción dada por el RDL 3/2020 (BOE-A-2020-1651), vigente desde 2020-02-06.
    assert a118["norma_redaccion"] == "BOE-A-2020-1651"
    assert a118["fecha_vigencia_redaccion"] == "2020-02-06"
    assert "LIBRO SEGUNDO" in a118["ruta"]
    assert a118["notas"]  # nota de modificación separada del texto
    assert "Se modifica" not in a118["texto"]
    # Con fecha de referencia anterior, la redacción original.
    orig = next(a for a in _lcsp(dt.date(2019, 1, 1)) if a["articulo"] == "Artículo 118")
    assert orig["norma_redaccion"] == "BOE-A-2017-12902"
    assert orig["texto"] != a118["texto"]


def test_diario_ignora_articulos_citados():
    meta, arts = boe.parse_diario((FIX / "BOE-A-2024-2666_diario.xml").read_bytes())
    assert meta["id_norma"] == "BOE-A-2024-2666"
    assert [a["articulo"] for a in arts] == [
        "Artículo 1",
        "Artículo 2",
        "Artículo 3",
        "Disposición adicional primera",
        "Disposición final primera",
        "Disposición final segunda",
    ]
    # El texto modificativo («Artículo 1.4-3 ...») queda dentro del artículo 1.
    assert "«Artículo 1.4-3" in arts[0]["texto"]
    assert arts[0]["ruta"].startswith("TÍTULO I")


def test_ordinales():
    assert boe._ordinal("primera") == 1
    assert boe._ordinal("única") == 1
    assert boe._ordinal("decimotercera") == 13
    assert boe._ordinal("vigésima primera") == 21
    assert boe._ordinal("nueva") is None


def test_normas_yaml():
    normas = yaml.safe_load((ROOT / "config" / "normas.yaml").read_text(encoding="utf-8"))["normas"]
    ids = [n["id"] for n in normas]
    assert len(ids) == len(set(ids))
    for req in [
        "BOE-A-2017-12902",
        "BOE-A-2003-20977",
        "BOE-A-2006-13371",
        "BOE-A-2013-12887",
        "BOE-A-1985-5392",
        "BOE-A-2004-4214",
        "BOE-A-2012-5730",
        "BOE-A-2023-4513",
        "BOE-A-1995-25444",
        "BOE-A-2022-8187",
        "BOE-A-2016-12048",
        "BOE-A-2018-16342",
        "BOE-A-2015-1952",
        "BOE-A-2010-11729",
    ]:
        assert req in ids
    assert all(n["id"].startswith("BOE-A-") and isinstance(n["consolidada"], bool) for n in normas)
