import datetime as dt
import json
from pathlib import Path

import httpx
import yaml

from legal import dogv

FIX = Path(__file__).parent / "fixtures" / "legal" / "dogv"
ROOT = Path(__file__).resolve().parents[1]


def _json(nombre):
    return json.loads((FIX / nombre).read_text(encoding="utf-8"))


def test_identificadores():
    assert dogv.signatura_de("DOGV-2024-11884") == "2024/11884"
    assert dogv.signatura_de("2024/11884") == "2024/11884"
    assert (
        dogv.signatura_de("https://dogv.gva.es/es/resultat-dogv?signatura=2024/11884")
        == "2024/11884"
    )
    assert dogv.signatura_de("https://dogv.gva.es/es/disposicio?sig=002821/2016&url_lista=") is None
    assert (
        dogv.signatura_de("https://dogv.gva.es/datos/2024/11/12/pdf/2024_11884_es.pdf")
        == "2024/11884"
    )
    assert dogv.id_norma_de("2024/11884") == "DOGV-2024-11884"
    assert dogv.url_oficial("2024/11884").endswith("resultat-dogv?signatura=2024/11884")
    assert dogv.resolver(405922) == 405922


def test_resolver_eli_y_signatura(monkeypatch):
    llamadas = []

    def fake_api(path, params=None, **kw):
        llamadas.append((path, params))
        return 405922

    monkeypatch.setattr(dogv, "_api", fake_api)
    assert dogv.resolver("https://dogv.gva.es/es/eli/es-vc/dl/2024/11/12/11/dof/spa/html") == 405922
    assert llamadas[-1] == (
        "/disposicion/id",
        {"date": "2024-11-12", "type": "dl", "number": "11", "jurisdiction": "es-vc"},
    )
    assert dogv.resolver("DOGV-2024-11884") == 405922
    assert llamadas[-1][0] == "/dogv/obtenerIdDogv/2024-11884"


def test_consolidado_html_trocea_y_expande_disposiciones():
    meta = _json("DOGV-2024-11884_disposicion.json")
    vers = _json("DOGV-2024-11884_fechasVigencia.json")
    arts = dogv.articulos_de_meta(meta, vers=vers, fecha_referencia=dt.date(2025, 7, 1))
    assert [a["articulo"] for a in arts] == [
        "Artículo 1",
        "Artículo 2",
        "Disposición adicional primera",
        "Disposición adicional segunda",
        "Disposición final primera",
    ]
    a1 = arts[0]
    assert a1["id_norma"] == "DOGV-2024-11884"
    assert a1["titulo_norma"].startswith("DECRETO LEY 11/2024")
    assert a1["fuente"] == "consolidada"
    assert a1["fecha_vigencia_redaccion"] == "2025-06-01"
    assert a1["rubrica"].startswith("Artículo 1. Régimen aplicable a las donaciones")
    assert "PREÁMBULO" not in a1["texto"] and "DECRETO" not in a1["texto"].split("\n")[0]
    # Rúbrica abreviada bajo "DISPOSICIONES ADICIONALES" -> nombre completo.
    da2 = arts[3]
    assert da2["rubrica"] == "Disposición adicional segunda. Contratación de emergencia"
    assert da2["texto"].startswith("Disposición adicional segunda. Contratación de emergencia\n")
    assert "artículo 120 de la Ley 9/2017" in da2["texto"]
    assert da2["bloque_id"] == "da2"
    # El texto citado («Decimotercera. ...») no abre precepto; la firma no se arrastra.
    df1 = arts[-1]
    assert "«Decimotercera. Situaciones de emergencia social." in df1["texto"]
    assert all("Mazón" not in a["texto"] for a in arts)


def test_texto_plano_con_indice():
    meta = _json("DOGV-2024-2257_disposicion.json")
    arts = dogv.articulos_de_meta(meta)
    assert [a["articulo"] for a in arts] == [
        "Artículo 1",
        "Artículo 2",
        "Artículo 3",
        "Disposición adicional única",
        "Disposición derogatoria única",
        "Disposición final primera",
        "Disposición final segunda",
    ]
    a1 = arts[0]
    assert a1["fuente"] == "diario" and a1["fecha_vigencia_redaccion"] is None
    assert a1["fecha_actualizacion"] == "2024-03-13"
    # El índice (rúbricas seguidas) se salta: el artículo 1 lleva su texto.
    assert "Intervención General de la Generalitat de verificar materialmente" in a1["texto"]
    assert "Decreto 137/2012" in arts[4]["texto"]
    assert "València, 12 de marzo" not in arts[-1]["texto"]


HTML_SINTETICO = """
<div align="center">ÍNDICE</div>
<div align="justify">Artículo 1. Objeto</div>
<div align="justify">Artículo 2. Ámbito</div>
<div align="center">PREÁMBULO</div>
<div align="justify">El artículo 1 de la ley citada...</div>
<div align="center">DECRETO</div>
<div align="center"><b>TÍTULO I</b></div>
<div align="center"><b>Disposiciones generales</b></div>
<div align="justify"><a name="x"><i>Artículo 1. Objeto</i></a></div>
<div align="justify">Texto del artículo 1.</div>
<div align="justify">«Artículo 7. Artículo de otra norma que se modifica</div>
<div align="justify">Texto citado.»</div>
<div align="justify"><i>Artículo 2. Ámbito</i></div>
<div align="justify">Texto del artículo 2.</div>
<div align="center"><table><tbody><tr><td style="background-color:#FFFFF0">
  <blockquote><div align="left">El artículo 2 se modifica por la Ley 3/2026.</div></blockquote>
</td></tr></tbody></table></div>
<div align="center">DISPOSICIONES ADICIONALES</div>
<div align="justify"><i>Única</i>. <i>Incidencia</i><i> presupuestaria</i></div>
<div align="justify">Sin gasto.</div>
<div align="center">DISPOSICIONES FINALES</div>
<div align="justify"><i>P</i><i>rimera. Entrada en vigor</i></div>
<div align="justify">Mañana.</div>
<div align="left">València, 2 de agosto de 2024</div>
<div align="left">Nombre de quien firma</div>
<div align="center">ANEXO I</div>
<div align="justify"><i>Artículo 1. Primer artículo del reglamento</i></div>
<div align="justify">Texto del reglamento.</div>
<div align="justify"><table><tr><td>Concepto</td><td>Importe</td></tr></table></div>
"""


def test_html_sintetico_notas_rubricas_partidas_y_anexo():
    arts = dogv.parse_html(HTML_SINTETICO, "DOGV-2099-1", "Prueba")
    assert [(a["articulo"], a["bloque_id"]) for a in arts] == [
        ("Artículo 1", "a1"),
        ("Artículo 2", "a2"),
        ("Disposición adicional única", "da1"),
        ("Disposición final primera", "df1"),
        ("ANEXO I", "an"),
        ("Artículo 1", "an-a1"),
    ]
    a1, a2, da, df, _, an1 = arts
    assert a1["ruta"] == "TÍTULO I Disposiciones generales"
    assert "«Artículo 7." in a1["texto"]
    assert a2["notas"] == ["El artículo 2 se modifica por la Ley 3/2026."]
    assert "se modifica" not in a2["texto"]
    assert da["rubrica"] == "Disposición adicional única. Incidencia presupuestaria"
    assert df["texto"] == "Disposición final primera. Entrada en vigor\nMañana."
    assert "Concepto | Importe" in an1["texto"]


def test_resolucion_por_apartados():
    html = (
        '<div align="center">RESUELVO</div>'
        '<div align="justify"><i>Primero. Objeto</i></div><div align="justify">A.</div>'
        '<div align="justify"><i>Segundo. Efectos</i></div><div align="justify">B.</div>'
    )
    arts = dogv.parse_html(html, "DOGV-2099-2")
    assert [a["articulo"] for a in arts] == ["Apartado primero", "Apartado segundo"]
    assert dogv._ordinal_m("Decimotercero") == 13
    assert dogv._ordinal_m("Único") == 1


def test_buscar_construye_cuerpo_y_pagina(monkeypatch):
    cuerpo = _json("busqueda_decreto_ley_dana.json")
    peticiones = []

    def handler(request):
        peticiones.append(request)
        return httpx.Response(200, json=cuerpo)

    cliente = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(dogv.http, "client", lambda: cliente)
    res = dogv.buscar(dt.date(2024, 11, 1), "2024-11-30", ("decreto-ley",), "DANA")
    enviado = json.loads(peticiones[0].content)
    assert enviado["fechaInicioPublicacion"] == "01-11-2024"
    assert enviado["fechaFinPublicacion"] == "30-11-2024"
    assert enviado["tiposDocumentosId"] == [15]
    assert peticiones[0].url.params["page"] == "0"
    assert len(peticiones) == 1  # totalPages = 1
    dl11 = next(r for r in res if r["signatura"] == "2024/11884")
    assert dl11["id_norma"] == "DOGV-2024-11884"
    assert dl11["fecha_publicacion"] == "2024-11-12"
    assert dl11["consolidada"] is True
    assert dl11["url"] == "https://dogv.gva.es/es/resultat-dogv?signatura=2024/11884"


def test_normas_yaml_seccion_dogv():
    cfg = yaml.safe_load((ROOT / "config" / "normas.yaml").read_text(encoding="utf-8"))
    normas = cfg["dogv"]
    materias = {
        "contratacion",
        "subvenciones",
        "control",
        "transparencia",
        "dana",
        "simplificacion",
    }
    ids = [n["id"] for n in normas]
    assert len(ids) == len(set(ids)) and len(ids) >= 10
    for n in normas:
        sig = dogv.signatura_de(n["id"])
        assert sig and n["id"] == dogv.id_norma_de(sig)
        assert n["url"] == dogv.url_oficial(sig)
        assert set(n["materia"]) <= materias and n["materia"]
        assert dt.date.fromisoformat(str(n["fecha"]))
        assert n["titulo"] and n["cambio"]
    assert "DOGV-2024-11884" in ids  # DL 11/2024 (DANA)
