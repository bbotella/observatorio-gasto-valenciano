import json
from pathlib import Path

from ingest import borme

FIX = Path(__file__).parent / "fixtures" / "borme"


def test_parse_sumario_filtra_cv():
    data = json.loads((FIX / "sumario_20241010.json").read_text(encoding="utf-8"))
    docs = borme.parse_sumario(data)
    assert [d["provincia_cod"] for d in docs] == ["03", "12", "46"]
    d = docs[-1]
    assert d["identificador"] == "BORME-A-2024-196-46"
    assert d["fecha"] == "2024-10-10"
    assert d["url_xml"].endswith("id=BORME-A-2024-196-46")
    assert d["url_pdf"].endswith(".pdf")
    assert len(borme.parse_sumario(data, None)) == 4  # incluye Albacete (02)


def _doc():
    return borme.parse_documento((FIX / "BORME-A-2024-196-46.xml").read_bytes())


def test_parse_documento_metadatos_e_inscripciones():
    meta, ins = _doc()
    assert meta["identificador"] == "BORME-A-2024-196-46"
    assert meta["fecha"] == "2024-10-10"
    assert len(ins) == 8
    assert all(i["empresa"] and i["num_anuncio"] for i in ins)
    assert all(i["hoja_registral"] and i["hoja_registral"].startswith("V ") for i in ins)


def test_constitucion():
    _, ins = _doc()
    c = next(i for i in ins if "Constitución" in i["tipos_acto"])
    assert c["empresa"] == "V & F INV. ESPAÑA SOCIEDAD LIMITADA"
    assert c["constitucion"]["capital"] == "3.000,00 Euros"
    assert "VALENCIA" in c["constitucion"]["domicilio"]
    assert c["fecha_inscripcion"] == "2024-10-02"
    assert {"cargo": "Adm. Unico", "nombre": "VASQUEZ FERNANDEZ JUAN MANUEL"} in c["nombramientos"]


def test_nombramientos_y_ceses():
    _, ins = _doc()
    a = next(i for i in ins if i["empresa"].startswith("AUTOVIA DEL TURIA"))
    assert {"Nombramientos", "Revocaciones"} <= set(a["tipos_acto"])
    assert {"cargo": "Apo.Sol.", "nombre": "PINACHO LASTRES PABLO"} in a["nombramientos"]
    assert {"cargo": "Apo.Manc.", "nombre": "DIEZ GARCIA AZUCENA"} in a["ceses"]
    con_ceses = [i for i in ins if "Ceses/Dimisiones" in i["tipos_acto"]]
    assert con_ceses and all(i["ceses"] for i in con_ceses)


def test_parse_actos_texto():
    t = (
        "Ceses/Dimisiones. Adm. Unico: VICENTE GOMEZ LAURA CARMEN. Nombramientos. "
        "Adm. Solid.: VERDU LIDON RAUL;GESTOMAN SL. "
        "Datos registrales. S 8 , H A 185749, I/A 4 ( 3.10.24)."
    )
    actos = borme.parse_actos_texto(t)
    assert [a["tipo"] for a in actos] == ["Ceses/Dimisiones", "Nombramientos", "Datos registrales"]
    assert actos[0]["cargos"] == [{"cargo": "Adm. Unico", "nombre": "VICENTE GOMEZ LAURA CARMEN"}]
    assert actos[1]["cargos"] == [
        {"cargo": "Adm. Solid.", "nombre": "VERDU LIDON RAUL"},
        {"cargo": "Adm. Solid.", "nombre": "GESTOMAN SL"},
    ]


def test_sumario_dia_sin_boletin(monkeypatch):
    import httpx

    def fake_get(url, params=None, *, cache=True, headers=None):
        req = httpx.Request("GET", url)
        raise httpx.HTTPStatusError("404", request=req, response=httpx.Response(404, request=req))

    monkeypatch.setattr(borme.http, "get", fake_get)
    assert borme.sumario("2024-10-12") is None
    assert borme.documentos_dia("2024-10-12") == []


def test_el_sumario_no_acepta_html_ni_cambia_de_dia(monkeypatch):
    import pytest

    for body in [
        b"<html>Servicio no disponible</html>",
        (FIX / "sumario_20241010.json").read_bytes(),
    ]:
        monkeypatch.setattr(borme.http, "get", lambda *a, respuesta=body, **kw: respuesta)
        with pytest.raises(ValueError):
            borme.sumario("2024-10-11")
    monkeypatch.setattr(
        borme.http,
        "get",
        lambda *a, **kw: b"<response><status><code>404</code></status></response>",
    )
    assert borme.sumario("2024-10-11") is None


def test_comprobar_ultimo_sumario_en_cambio_de_anio(monkeypatch):
    import datetime as dt

    import pytest

    from pipeline import verificar_indices as vi

    dia = dt.date(2030, 12, 31)
    cierre = dt.date(2031, 1, 1)
    monkeypatch.setattr(vi.time, "sleep", lambda _: None)
    monkeypatch.setattr(borme, "documentos_dia", lambda fecha: [1] if fecha == dia else [])
    assert vi.comprobar_corte(dia.isoformat(), cierre) == {
        "ultimo": "2030-12-31",
        "consultado_hasta": "2031-01-01",
    }
    for resultado in ([], [1]):
        monkeypatch.setattr(borme, "documentos_dia", lambda _, res=resultado: res)
        with pytest.raises(ValueError):
            vi.comprobar_corte(dia.isoformat(), cierre)
