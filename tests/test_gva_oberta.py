import datetime as dt
from pathlib import Path

import polars as pl
import pytest
from lxml import html

from ingest import gva_oberta as go

FIX = Path(__file__).parent / "fixtures" / "gva_oberta"


@pytest.fixture(scope="module")
def convenios_raw():
    return go.leer_csv_gva(FIX / "convenios_2022.csv")


def test_leer_csv_repara_entidades_html(convenios_raw):
    # El convenio 8911 trae 'O&#769;ptica' (un ';' de más) en el nombre de fichero.
    assert convenios_raw.width == 67
    fila = convenios_raw.filter(pl.col("COD_CONVENIO") == "8911")
    assert fila.height == 2
    assert "Óptica" in fila["DESC_NOMBRE_FICHERO_C_CONV"][0]
    assert fila["NUMERO_REGISTRO_CONV"][0] == "1305/2022"


def test_desescapar():
    assert go._desescapar("pra&#769;cticas &#x41;") == "prácticas A"


def test_normalizar_convenios(convenios_raw):
    conv = go.normalizar_convenios(convenios_raw)
    assert conv.columns == go.COLS_CONVENIOS
    assert conv["convenio_id"].is_unique().all()
    c = conv.filter(pl.col("cod_convenio") == "8030").row(0, named=True)
    assert c["convenio_id"] == "2022-8030"
    assert c["anio"] == 2022
    assert c["tipo_convenio"] == "Convenio singular"
    assert c["organo_nombre"].startswith("CONS. DE EDUCACIÓN")
    assert c["entidad_externa"] == "UNIVERSIDAD CAMILO JOSE CELA"
    assert c["fecha_firma"] == dt.date(2022, 1, 5)
    assert c["importe"] == 0
    assert c["numero_registro"] == "0044/2022"
    # Marcadores 'SIN DATOS' / '-1' -> null
    assert c["cod_adenda"] is None and c["materias"] is None
    f = conv.filter(pl.col("cod_convenio") == "8911").row(0, named=True)
    assert f["organo_tipo"] == "Fundación Generalitat"
    assert f["fecha_fin_vigencia"] == dt.date(2026, 9, 15)


def test_normalizar_partes(convenios_raw):
    partes = go.normalizar_partes(convenios_raw)
    assert partes.columns == go.COLS_PARTES
    p = partes.filter(pl.col("convenio_id") == "2022-8030")
    assert p["externa"].to_list().count(False) >= 1
    ext = p.filter(pl.col("externa"))
    assert ext.height >= 1
    assert ext["parte_tipo"][0].startswith("Externa")


def test_importes_coma_y_punto():
    df = pl.DataFrame({"x": ["1.234,5", "155721,3", "3370901.14", "SIN DATOS", None]})
    assert df.select(go._num("x"))["x"].to_list() == [1234.5, 155721.3, 3370901.14, None, None]


def test_fechas_varios_formatos():
    fechas = ["05/01/2022", "2024/03/07 00:00:00.000000000", "2022-06-03 12:00", ""]
    df = pl.DataFrame({"f": fechas})
    assert df.select(go._fecha("f"))["f"].to_list() == [
        dt.date(2022, 1, 5),
        dt.date(2024, 3, 7),
        dt.date(2022, 6, 3),
        None,
    ]


def test_normalizar_contratos():
    df = go.normalizar_contratos(go.leer_csv_gva(FIX / "regcon_2020.csv"))
    assert {"registro_id", "adjudicatario_nif", "url_placsp", "organo", "expediente"} <= set(
        df.columns
    )
    assert df["anio"].unique().to_list() == [2020]
    con_url = df.filter(pl.col("url_placsp").is_not_null())
    assert con_url.height == 2
    assert con_url["url_placsp"][0].startswith("https://contrataciondelestado.es")
    # 'No encontrada' no es una URL
    assert df.filter(pl.col("url_licitacion") == "No encontrada")["url_placsp"].is_null().all()
    r = df.filter(pl.col("registro_id") == "2020-28554").row(0, named=True)
    assert r["adjudicatario_nif"] == "B96242847"
    assert r["imp_total_adjud"] == 14067.0
    assert r["fecha_adjudicacion"] == dt.date(2020, 9, 30)
    # Persona física: NIF vacío y nombre anonimizado
    pf = df.filter(pl.col("registro_id") == "2020-28553").row(0, named=True)
    assert pf["adjudicatario_nif"] is None
    assert pf["adjudicatario_nombre"].startswith("PERSONA FÍSICA")
    # Varias filas por registro (lotes / adjudicatarios)
    assert df.filter(pl.col("registro_id") == "2020-25281").height == 4


@pytest.mark.parametrize(
    "nif,esperado",
    [(" b96242847 ", "B96242847"), ("B-9624284-7", "B96242847"), ("759", None), ("", None)],
)
def test_normalizar_nif(nif, esperado):
    df = pl.DataFrame({"n": [nif]})
    assert df.select(go.normalizar_nif("n"))["n"][0] == esperado


def test_normalizar_regia():
    leer = lambda s: go.leer_csv_gva(FIX / f"regia_{s}.csv")  # noqa: E731
    df = go.normalizar_regia(leer("actividades"), leer("altos_cargos"), leer("grupos"))
    assert df.height == 3
    r = df.filter(pl.col("id_reunion") == 21).row(0, named=True)
    assert r["cargos"] == ["DG DE TRIBUTOS Y JUEGO"]
    nifs = sorted(g["nif"] for g in r["grupos"])
    assert nifs == ["B96161369", "G46356614"]
    assert isinstance(r["fecha"], dt.date)


def test_datasets():
    assert go.dataset_convenios(2019) == "gob-convenios-2019"
    assert go.dataset_contratos(2026) == "eco-gvo-contratos-2026"
    with pytest.raises(ValueError):
        go.dataset_convenios(go.ANIO_MIN_CONVENIOS - 1)


def test_convenios_usa_ejercicios_publicados_aunque_haya_huecos():
    class Catalogo:
        hoy = dt.date(2035, 1, 1)

        def pagina(self, url):
            if url.endswith("page=2"):
                return html.fromstring('<a href="/es/dataset/gob-convenios-2029"></a>')
            return html.fromstring("""
                <a href="/es/dataset/gob-convenios-2036"></a>
                <a href="/es/dataset/gob-convenios-2035"></a>
                <a href="/es/dataset/gob-convenios-2035"></a>
                <a href="https://otro.test/es/dataset/gob-convenios-2034"></a>
                <a href="/es/dataset/otro-convenios-2031"></a>
                <ul class="pagination"><li><a href="?q=convenios&amp;page=2"></a></li></ul>
            """)

    assert go.ejercicios_convenios(Catalogo()) == [2029, 2035]
    assert go.dataset_convenios(2035) == "gob-convenios-2035"
    with pytest.raises(ValueError, match="disponibles"):
        go.archivos_convenios(Catalogo(), [2030])
