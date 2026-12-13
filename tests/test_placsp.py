"""Tests del parser PLACSP sobre un fixture de entries reales (nov-dic 2026)."""

import io
import zipfile
from pathlib import Path

import pytest

from ingest import placsp

FIXTURE = Path(__file__).parent / "fixtures" / "placsp" / "muestra.atom"


@pytest.fixture(scope="module")
def entries():
    return {e["id"].rsplit("/", 1)[1]: e for e in placsp.iter_entries(FIXTURE)}


def test_cuenta_entries_y_deleted():
    todos = list(placsp.iter_entries(FIXTURE, include_deleted=True))
    borrados = [e for e in todos if e.get("deleted")]
    assert len(todos) == 9
    assert len(borrados) == 2
    assert borrados[0]["motivo"] == "CERRADA"
    assert borrados[0]["id"].endswith("/7014950")


def test_licitacion_con_modificaciones(entries):
    e = entries["10186527"]
    assert e["expediente"] == "2022SE00004"
    assert e["estado_code"] == "RES" and e["estado"] == "Resuelta"
    o = e["organo"]
    assert o["nombre"] == "Rectorado de la Universitat de València"
    assert o["nif"] == "Q4618001D"
    assert o["dir3"] == "U01800001"
    assert o["codigo_postal"] == "46010" and o["municipio"] == "Valencia"
    assert "Comunidad Valenciana" in o["jerarquia"]
    assert e["tipo_contrato"] == "Servicios"
    assert e["procedimiento"] == "Abierto"
    assert e["tramitacion"] == "Ordinaria"
    assert e["cpv"] == ["90911200"]
    assert e["nuts_ejecucion"] == "ES523"
    assert e["presupuesto_sin_iva"] == pytest.approx(2555090.23)
    assert e["valor_estimado"] == pytest.approx(7665270.7)
    assert e["importe_adjudicacion_sin_iva"] == pytest.approx(2190192.48)
    assert e["n_ofertas_min"] == 14
    assert e["adjudicatarios"][0]["nif"] == "A83709873"
    assert e["fecha_publicacion"] == "2022-05-26"
    assert e["fecha_fin_ofertas"] == "2022-06-23T23:59:00"
    assert e["fecha_adjudicacion"] == "2022-09-06"
    assert e["fecha_formalizacion"] == "2022-09-30"
    assert len(e["modificaciones"]) == 3
    m = e["modificaciones"][0]
    assert m["importe_modificacion_sin_iva"] == pytest.approx(10226.88)
    assert m["nota"].startswith("Ampliar el servicio de limpieza")
    assert placsp.cv_motivo(e) == "jerarquia"


def test_emergencia_generalitat(entries):
    e = entries["20824276"]
    assert e["tramitacion_code"] == "3" and e["tramitacion"] == "Emergencia"
    assert e["procedimiento"] == "Negociado sin publicidad"
    assert e["n_ofertas_min"] == 1
    assert e["adjudicatarios"] == [
        {
            "nombre": "PAVASAL EMPRESA CONSTRUCTORA S.A.U",
            "nif": "A46015129",
            "id_scheme": "NIF",
            "nif_norm": "A46015129",
        }
    ]
    assert e["organo"]["dir3"] is None  # muchos órganos GVA no traen DIR3
    assert placsp.es_cv(e)


def test_lotes_y_resultados_por_lote(entries):
    e = entries["21076980"]
    assert [lot["id"] for lot in e["lotes"]] == ["1", "2", "3"]
    assert e["lotes"][0]["cpv"] == ["33190000"]
    assert [r["lote"] for r in e["resultados"]] == ["1", "2", "3"]
    assert [r["n_ofertas"] for r in e["resultados"]] == [1, 2, 0]
    assert e["resultados"][2]["resultado"] == "Desierto"
    assert e["resultados"][2]["adjudicatarios"] == []
    # el lote desierto no cuenta para el mínimo de ofertas
    assert e["n_ofertas_min"] == 1 and e["n_ofertas_max"] == 2
    assert {a["nif"] for a in e["adjudicatarios"]} == {"A80515422", "B54712153"}
    assert e["importe_adjudicacion_sin_iva"] == pytest.approx(358.0 + 1466.97)
    assert e["resultados"][1]["fecha_formalizacion"] == "2026-12-04"


def test_contrato_menor_nif_anonimizado(entries):
    e = entries["20820225"]
    assert e["procedimiento"] == "Contrato menor"
    a = e["adjudicatarios"][0]
    assert a["nif"] == "***1038**"
    assert a["nif_norm"] is None
    assert e["organo"]["jerarquia"][:4] == [
        "Agullent",
        "Ayuntamientos",
        "Valencia",
        "Comunidad Valenciana",
    ]
    assert placsp.cv_motivo(e) == "jerarquia"


def test_contrato_menor_generalitat_dir3(entries):
    e = entries["20823951"]
    assert e["organo"]["dir3"].startswith("A10")
    assert e["importe_adjudicacion_sin_iva"] == pytest.approx(13741.46)
    assert e["adjudicatarios"][0]["nif_norm"] == "B96358569"


def test_filtro_cv(entries):
    # órgano estatal con sede en Valencia: solo coincide por código postal
    estatal = entries["20767737"]
    assert placsp.cv_motivo(estatal) == "cp"
    assert placsp.es_cv(estatal)
    assert not placsp.es_cv(estatal, incluir_solo_cp=False)
    # plataforma agregada de Cataluña
    cat = entries["21025883"]
    assert cat["organo"]["plataforma_agregadora"] == "Generalitat de Catalunya"
    assert cat["organo"]["id_plataforma"] == "26169846"
    assert placsp.cv_motivo(cat) is None
    assert sum(placsp.es_cv(e) for e in entries.values()) == 6


def test_cv_motivo_dir3_sin_jerarquia():
    rec = {"organo": {"jerarquia": [], "dir3": "A10012345", "codigo_postal": None}}
    assert placsp.cv_motivo(rec) == "dir3"
    rec = {"organo": {"jerarquia": [], "dir3": "L02000046"}}
    assert placsp.cv_motivo(rec) == "dir3"
    # DIR3 de ayuntamiento no basta (hay códigos mal asignados en origen)
    rec = {"organo": {"jerarquia": [], "dir3": "L01121421", "codigo_postal": "22566"}}
    assert placsp.cv_motivo(rec) is None


@pytest.mark.parametrize(
    "raw,esperado",
    [
        ("b14597926", "B14597926"),
        ("ES-B14597926", "B14597926"),
        ("12345678Z", "12345678Z"),
        ("****1234*", None),
        ("FR123", None),
        (None, None),
    ],
)
def test_normaliza_nif(raw, esperado):
    assert placsp.normaliza_nif(raw) == esperado


def test_zip_y_bytes_y_latest_versions(tmp_path):
    data = FIXTURE.read_bytes()
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("a.atom", data)
        zf.writestr(
            "b.atom",
            data.replace(b"2026-12-07T13:28:18.221+01:00", b"2026-12-08T00:00:00.000+01:00"),
        )
    desde_zip = list(placsp.iter_entries(z))
    assert len(desde_zip) == 14
    assert len(list(placsp.iter_entries(io.BytesIO(data)))) == 7
    assert len(list(placsp.iter_entries(data))) == 7
    lat = placsp.latest_versions(desde_zip)
    assert len(lat) == 7
    assert lat[next(k for k in lat if k.endswith("21076980"))]["updated"].startswith("2026-12-08")


def test_urls():
    assert placsp.zip_url("licitaciones", 2026, 11) == (
        "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/"
        "licitacionesPerfilesContratanteCompleto3_202611.zip"
    )
    assert placsp.zip_url("menores", 2019).endswith(
        "sindicacion_1143/contratosMenoresPerfilesContratantes_2019.zip"
    )
    assert placsp.zip_url("agregadas", 2024, 1).endswith(
        "sindicacion_1044/PlataformasAgregadasSinMenores_202401.zip"
    )
    import datetime as dt

    files = placsp.list_files(["menores"], dt.date(2025, 11, 1), dt.date(2026, 2, 1), monthly=False)
    assert [(y, m) for _, y, m, _ in files] == [(2025, None), (2026, 1), (2026, 2)]
    files = placsp.list_files(["menores"], dt.date(2025, 11, 1), dt.date(2026, 2, 1))
    assert len(files) == 4


def test_criterios_de_adjudicacion(entries):
    c = entries["21076980"]["criterios"]
    assert {(x["tipo"], x["peso"]) for x in c} >= {("SUBJ", 30.0), ("OBJ", 60.0)}
    assert all(x["lote"] is None for x in c)
