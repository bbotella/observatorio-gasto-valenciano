import datetime as dt
import gzip
import json
from pathlib import Path

import pytest

from ingest import ted

FIX = Path(__file__).parent / "fixtures" / "ted"


@pytest.fixture(scope="module")
def notices():
    data = json.loads((FIX / "search.json").read_text(encoding="utf-8"))
    return {n["publication-number"]: n for n in data["notices"]}


def test_construir_query():
    q = ted.construir_query(dt.date(2024, 2, 1), "2024-02-29")
    assert q == (
        "buyer-country=ESP AND (place-of-performance IN (ES52 ES521 ES522 ES523) "
        "OR buyer-country-sub IN (ES52 ES521 ES522 ES523)) "
        "AND publication-date>=20240201 AND publication-date<=20240229"
    )


def test_cuerpo_respeta_limite_de_campos():
    b = ted.cuerpo("q", "TOKEN")
    assert b["paginationMode"] == "ITERATION" and b["iterationNextToken"] == "TOKEN"
    assert b["scope"] == "ALL"
    assert len(b["fields"]) * b["limit"] <= ted.MAX_CAMPOS_PAGINA
    assert "iterationNextToken" not in ted.cuerpo("q")


def test_meses_y_fin_de_mes():
    assert list(ted._meses(dt.date(2023, 11, 1), dt.date(2024, 2, 10))) == [
        (2023, 11),
        (2023, 12),
        (2024, 1),
        (2024, 2),
    ]
    assert ted._fin_mes(2024, 2) == dt.date(2024, 2, 29)
    assert ted._fin_mes(2023, 12) == dt.date(2023, 12, 31)


@pytest.mark.parametrize(
    "v,esperado",
    [
        ({"eng": "x", "spa": "y"}, "y"),
        ({"eng": ["a"], "fra": ["b"]}, "a"),
        ({"fra": ["b", "b", "c"]}, "b | c"),
        (["ES523", "ESP"], "ES523 | ESP"),
        ("solo", "solo"),
        ({}, None),
        (None, None),
    ],
)
def test_texto_multilingue(v, esperado):
    assert ted.texto(v) == esperado


def test_normalizar_eforms_adjudicacion(notices):
    r = ted.normalizar(notices["324322-2024"])
    assert r["esquema"] == "eforms"
    assert r["tipo_formulario"] == "result" and r["tipo_anuncio"] == "can-standard"
    assert r["fecha_publicacion"] == "2024-06-03"
    assert r["expediente"] == "04101/2023/180-O"
    assert r["comprador_nif"] == "P4625200C"
    assert r["comprador_nuts"] == "ES523"
    assert r["comprador_nombre"] == "Junta de Gobierno del Ajuntament de València"
    assert r["titulo"].startswith("Obras para la ejecución del Proyecto básico")
    assert r["importe_adjudicado"] == pytest.approx(5488765.87)
    assert r["valor_estimado"] is None
    assert r["adjudicatario_nif"] == "B98982333"
    assert r["adjudicatarios_nombre"] == "ECSA OBRA PÚBLICA Y CIVIL S.L."
    # BT-759 = [7, 16] con BT-760 = [t-sme, tenders] → 16 ofertas
    assert r["ofertas_min"] == r["ofertas_max"] == 16
    assert r["lotes_un_licitador"] == 0
    assert r["fecha_adjudicacion"] == "2024-04-26"
    assert r["fecha_formalizacion"] == "2024-05-30"
    assert r["url_html"] == "https://ted.europa.eu/es/notice/-/detail/324322-2024"
    assert r["url_pdf"].endswith("/es/notice/324322-2024/pdf")


def test_normalizar_eforms_varios_lotes(notices):
    rec = notices["331544-2024"]
    assert ted.ofertas_por_lote(rec) == [4, 2, 1]
    r = ted.normalizar(rec)
    assert r["n_lotes"] == 3
    assert r["n_adjudicatarios"] == 3
    assert r["adjudicatarios_nif"] == "B87324844 | Q2866001G | B97338552"
    assert (r["ofertas_min"], r["ofertas_max"], r["lotes_un_licitador"]) == (1, 4, 1)


def test_normalizar_eforms_licitacion(notices):
    r = ted.normalizar(notices["324301-2024"])
    assert r["tipo_formulario"] == "competition"
    assert r["valor_estimado"] == 1200000
    assert r["importe_adjudicado"] is None
    assert r["fecha_limite_ofertas"] == "2024-07-16"
    # La EUIPO no tiene NIF español: se conserva el id. bruto.
    assert r["comprador_nif"] is None and r["comprador_ids"] == "OAMI"
    assert r["adjudicatario_nif"] is None and r["ofertas_min"] is None


def test_normalizar_antiguo(notices):
    can = ted.normalizar(notices["319-2019"])
    assert can["esquema"] == "antiguo"
    assert can["comprador_nif"] == "P1204000B"
    assert can["importe_adjudicado"] == pytest.approx(368853.75)
    assert can["naturaleza"] == "supplies"
    assert can["lugar_ejecucion"] == "ES522"
    # El esquema antiguo no expone adjudicatario ni ofertas en la búsqueda.
    assert can["adjudicatario_nif"] is None and can["ofertas_min"] is None
    assert can["expediente"] is None
    cn = ted.normalizar(notices["238-2019"])
    assert cn["valor_estimado"] == 225900 and cn["importe_adjudicado"] is None
    assert cn["titulo"].startswith("España-")


def test_normalizar_todas_las_claves_iguales(notices):
    claves = {tuple(ted.normalizar(n)) for n in notices.values()}
    assert len(claves) == 1


def test_iter_registros_y_descargar_salta_meses(tmp_path, notices, monkeypatch):
    p = ted.ruta_mes(2019, 1, tmp_path)
    with gzip.open(p, "wt", encoding="utf-8") as f:
        for n in notices.values():
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    assert len(list(ted.iter_registros([p]))) == len(notices)

    llamados = []
    monkeypatch.setattr(
        ted, "descargar_mes", lambda y, m, out_dir: (llamados.append((y, m)), (None, 0))[1]
    )
    monkeypatch.setattr(ted, "PAUSA", 0)
    for y, m in [(2019, 2), (2019, 3)]:
        ted.ruta_mes(y, m, tmp_path).write_bytes(b"")
    res = ted.descargar("2019-01", "2019-03", out_dir=tmp_path, hoy=dt.date(2019, 3, 15))
    # 2019-01 existe y no es reciente → se salta; 2019-02 y 2019-03 se refrescan.
    assert llamados == [(2019, 2), (2019, 3)]
    assert res == {"2019-01": None, "2019-02": 0, "2019-03": 0}
