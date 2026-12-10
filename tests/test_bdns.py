import json
from pathlib import Path

import pytest

from ingest import bdns

FIX = Path(__file__).parent / "fixtures" / "bdns"


def _load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def test_parse_organos_cv_filtra_generalitat_y_locales():
    arb = _load("organos.json")
    orgs = bdns.parse_organos_cv(arb["A"], arb["L"], arb["O"])
    tipos = {o.tipo for o in orgs}
    assert tipos == {"A", "L", "O"}
    # Sólo Generalitat (no Andalucía) y sólo provincias de la CV (no A Coruña).
    assert all(o.grupo == "COMUNITAT VALENCIANA" for o in orgs if o.tipo == "A")
    assert not any("CORUÑA" in o.grupo for o in orgs)
    dip = [o for o in orgs if o.nombre.startswith("DIPUTACIÓN PROVINCIAL DE ALACANT")]
    assert dip and dip[0].id == 23 and dip[0].tipo == "L"
    otros = [o.nombre for o in orgs if o.tipo == "O"]
    assert otros == ["UNIVERSIDAD DE ALICANTE"]


@pytest.mark.parametrize(
    "s,esperado",
    [
        ("B40590325 MADAME DYNAMITE, S.L.", ("B40590325", "MADAME DYNAMITE, S.L.")),
        ("***1234** GARCIA PEREZ JUAN", ("***1234**", "GARCIA PEREZ JUAN")),
        ("ADEMA - ASOCIACIÓN PARA EL DESARROLLO", (None, "ADEMA - ASOCIACIÓN PARA EL DESARROLLO")),
        (None, (None, None)),
    ],
)
def test_split_beneficiario(s, esperado):
    assert bdns.split_beneficiario(s) == esperado


def test_normaliza_concesion():
    page = _load("concesiones_busqueda.json")
    regs = [bdns.normaliza_concesion(c) for c in page["content"]]
    r = regs[0]
    assert r["beneficiario_nif"] == "B40590325"
    assert r["beneficiario_nombre"] == "MADAME DYNAMITE, S.L."
    assert r["importe"] == 92 and r["instrumento"] == "GARANTÍA"
    assert r["nivel2"] == "COMUNITAT VALENCIANA"
    assert r["fecha_concesion"] == "2024-01-31"
    assert all(x["cod_concesion"] and x["num_convocatoria"] for x in regs)
    assert not any(x["persona_fisica"] for x in regs)


def test_normaliza_convocatoria_detalle_directa():
    d = bdns.normaliza_convocatoria_detalle(_load("convocatoria_detalle.json"))
    assert d["tipo_convocatoria"] == "Concesión directa - instrumental"
    assert d["concesion_directa"] and d["instrumental"]
    assert d["num_convocatoria"] == "695309"
    assert d["nivel3"] == "AYUNTAMIENTO DE ALCALÀ DE XIVERT"


def test_nominativa_por_titulo():
    d = bdns.normaliza_convocatoria_detalle(
        {
            "tipoConvocatoria": "Concesión directa - instrumental",
            "descripcion": "SUBVENCION NOMINATIVA AYTO X",
        }
    )
    assert d["nominativa"] and d["concesion_directa"]
    d = bdns.normaliza_convocatoria_detalle(
        {"tipoConvocatoria": "Concurrencia competitiva - canónica"}
    )
    assert not d["nominativa"] and not d["concesion_directa"]


def test_concesiones_trocea_organos_y_pagina(monkeypatch):
    page = _load("concesiones_busqueda.json")
    llamadas = []

    def fake_get(url, params=None, *, cache=True, headers=None):
        llamadas.append(params)
        body = dict(page)
        body["last"] = params["page"] >= 1  # dos páginas por lote
        return json.dumps(body).encode()

    monkeypatch.setattr(bdns.http, "get", fake_get)
    ids = list(range(1, bdns.ORGANOS_POR_PETICION + 11))  # -> 2 lotes
    regs = list(bdns.concesiones("2024-01-01", "2024-01-31", ids))
    assert len(llamadas) == 4
    assert {p["fechaDesde"] for p in llamadas} == {"01/01/2024"}
    assert len(llamadas[0]["organos"].split(",")) == bdns.ORGANOS_POR_PETICION
    assert len(regs) == 4 * len(page["content"])


def test_waf_rechazo(monkeypatch):
    monkeypatch.setattr(
        bdns.http, "get", lambda *a, **k: b"<html><title>P&aacute;gina Rechazada</title></html>"
    )
    with pytest.raises(bdns.BDNSError):
        list(bdns.concesiones("2024-01-01", "2024-01-31", [1]))


def test_meses():
    import datetime as dt

    m = list(bdns.meses(dt.date(2024, 1, 15), dt.date(2024, 3, 2)))
    assert m == [
        (dt.date(2024, 1, 15), dt.date(2024, 1, 31)),
        (dt.date(2024, 2, 1), dt.date(2024, 2, 29)),
        (dt.date(2024, 3, 1), dt.date(2024, 3, 2)),
    ]
