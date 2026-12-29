"""Cambio de ejercicio y conservación de documentos de financiación de grupos."""

import datetime as dt

import duckdb
import polars as pl
import pytest
from lxml import html

from analysis import partidos
from analysis.portal import control
from ingest import dotaciones as g
from ingest import financiacion_publica_partidos as f
from ingest.publicos import escribir_json
from warehouse.build import build_partidos


@pytest.mark.parametrize(
    "codigo,path,nombre",
    [
        (g.ALC, "/es/documentos/grupos", "Subvención a grupos políticos municipales en el año"),
        (g.DIPA, "/uploads/dotaciones.xlsx", "Año"),
        (g.VLC, "/documents/acuerdo", "Informe de la Intervención Municipal"),
        (g.CORTS, "/sites/media/bases.pdf", "Subvenciones recibidas por los grupos parlamentarios"),
    ],
)
def test_indice_lee_el_ejercicio_de_la_etiqueta(codigo, path, nombre):
    pagina = html.fromstring(
        f'<a href="https://otro.example{path}">{nombre} 2036</a>'
        f'<a href="{path}">{nombre} 2036</a>'
        f'<a href="{path}">{nombre} 2037</a>'
        f'<a href="{path}">{nombre} 2036</a>'
    )
    [(anio, url, titulo)] = g.publicaciones(pagina, codigo, 2035, 2036)
    assert anio == 2036 and titulo.endswith("2036")
    assert url.startswith("https://") and "otro.example" not in url
    with pytest.raises(ValueError):
        g.publicaciones(pagina, codigo, 2038, 2038)


def test_dos_publicaciones_del_mismo_certificado():
    pagina = html.fromstring(
        '<a href="/documentos/titulo/cert.pdf">Certificado Junta de Gobierno Local</a>'
        '<a href="/documentos/203401/cert.pdf">Certificado Junta de Gobierno Local</a>'
    )
    assert g.certificado(pagina, g.INDICES[g.ALC]).endswith("203401/cert.pdf")
    with pytest.raises(ValueError):
        g.certificado(html.fromstring("<p>Sin documento</p>"), g.INDICES[g.ALC])


def texto(anio):
    a = f"""
    GRUPO PARLAMENTARIO POPULAR                 {anio}    {anio}
    CIF: G-00000001                            Mensual  Anual
    SUBVENCIÓN FIJA                             10,00 €   120,00 €
    SUBVENCIÓN VARIABLE:
    Por número de diputados (2 dip. X 4 €/mes/dip.)    8,00 €   96,00 €
                 TOTAL                          18,00 €   216,00 €
    """
    return a + a.replace("POPULAR", "SOCIALISTA").replace("G-00000001", "G-00000002")


def anterior():
    return f._df(f.parse_subvenciones_grupos(texto(2032)), f.COLS_GRUPOS)


def test_lectura_de_les_corts_abre_un_ejercicio_y_conserva_el_anterior(tmp_path, monkeypatch):
    class Fuente:
        hoy = dt.date(2033, 1, 16)

        def pagina(self, url):
            return html.fromstring(
                '<a href="/sites/files/anexo.pdf">Subvenciones recibidas por los grupos '
                "parlamentarios 2033</a>"
            )

        def archivo(self, nombre, url, dias):
            fichero = tmp_path / nombre
            escribir_json(
                tmp_path / (nombre + ".meta"), {"url": url, "fecha": self.hoy.isoformat()}
            )
            return fichero

    ruta = g.semilla(g.CORTS, tmp_path)
    viejo = anterior()
    viejo.write_parquet(ruta)
    monkeypatch.setattr(f, "texto_pdf", lambda p: texto(2033))
    for _ in range(2):
        nuevo = g.renovar(Fuente(), g.CORTS, tmp_path)
        assert nuevo["estado"] == "ok" and nuevo["documentos"][0]["ejercicio"] == 2033
        t = pl.read_parquet(ruta)
        assert t.height == 2 * viejo.height
        assert t.head(viejo.height).equals(viejo)
        assert g.principal(g.CORTS, t)["importe_periodo"].sum() == 864

    class SinTexto(Fuente):
        def pagina(self, url):
            if url != g.PRESUPUESTOS_CORTS:
                return super().pagina(url)
            return html.fromstring(
                '<a href="/sites/previo.pdf">Presupuesto de las Corts Valencianes 2032</a>'
                '<a href="/sites/bases.pdf">Presupuesto de las Corts Valencianes 2033</a>'
            )

    monkeypatch.setattr(
        f,
        "texto_pdf",
        lambda p: "\f\f" if g.recibo(p)["url"].endswith("anexo.pdf") else texto(2033),
    )
    doc = g.renovar(SinTexto(), g.CORTS, tmp_path)["documentos"]
    assert len(doc) == 1 and doc[0]["url"].endswith("/sites/bases.pdf")
    assert pl.read_parquet(ruta).equals(t)
    with pytest.raises(ValueError, match="único presupuesto"):
        g.bases_corts(SinTexto().pagina(g.PRESUPUESTOS_CORTS), 2035)

    monkeypatch.setattr(f, "texto_pdf", lambda p: texto(2034))
    with pytest.raises(ValueError, match="ejercicio"):
        g.renovar(Fuente(), g.CORTS, tmp_path)
    assert pl.read_parquet(ruta).equals(t)


def test_un_cambio_o_un_documento_incompleto_no_se_confunde_con_un_alta():
    anterior_ = anterior()
    revisado = f.parse_subvenciones_grupos(
        texto(2032).replace("120,00", "121,00").replace("216,00", "217,00")
    )
    with pytest.raises(ValueError, match="revisado"):
        g.incorporar(g.CORTS, anterior_, revisado)
    filas = f.parse_subvenciones_grupos(texto(2033))
    with pytest.raises(ValueError, match="duplicados"):
        g.incorporar(g.CORTS, anterior_, filas * 2)
    with pytest.raises(ValueError, match="parcial"):
        g.incorporar(g.CORTS, anterior_, [r | {"periodo": "hasta 30/06/2033"} for r in filas])
    filas[0]["importe_periodo"] += 1
    with pytest.raises(ValueError, match="suman"):
        g.incorporar(g.CORTS, anterior_, filas)


def test_una_tabla_atrasada_no_pasa_el_control(tmp_path):
    pl.DataFrame(
        {"administracion": ["CORTS"], "ejercicio": [2035], "importe": [200.0]}
    ).write_parquet(tmp_path / "partidos_dotaciones.parquet")
    serie = {"id": "dotaciones_CORTS", "hasta": "2035", "importe_ultimo": 200.0}
    control.comprobar_dotaciones(tmp_path, [serie])
    for cambio in ({"hasta": "2036"}, {"importe_ultimo": 300.0}):
        with pytest.raises(control.PerdidaCobertura, match="reparto"):
            control.comprobar_dotaciones(tmp_path, [serie | cambio])


@pytest.mark.parametrize(
    "tramos,completo",
    [
        (["anual"], True),
        (["01/01/2036-31/12/2036"], True),
        (["17 de junio-31 de diciembre", "1 de enero-16 de junio"], True),
        (["01/01/2036-29/02/2036", "01/03/2036-31/12/2036"], True),
        (["01/01/2036-28/02/2036", "01/03/2036-31/12/2036"], False),
        (["01/01/2036-30/06/2036", "30/06/2036-31/12/2036"], False),
        (["01/01/2035-31/12/2036"], False),
        (["anual", "1 de enero-30 de junio"], False),
        (["hasta fin de mandato"], False),
    ],
)
def test_tramos_cubren_el_anio_sin_saltos(tramos, completo):
    assert g.ejercicio_completo(2036, tramos) == completo


def test_reintegro_de_un_grupo_del_mandato_anterior():
    def fila(partido, periodo, concepto="asignado"):
        return dict(partido=partido, ejercicio=2040, periodo=periodo, concepto=concepto, importe=10)

    etapas = ["1 de enero-10 de junio", "11 de junio-31 de diciembre"]
    datos = [fila(p, t) for t in etapas for p in ("A", "B")]
    datos += [fila("C", etapas[0]), fila("C", etapas[1], "reintegro")]
    g.validar(g.VLC, datos)
    with pytest.raises(ValueError, match="sin total"):
        g.validar(g.VLC, datos + [fila("D", etapas[1], "reintegro")])


def test_periodos_reproducen_el_historico_y_sus_fuentes(tmp_path):
    with duckdb.connect() as con:
        build_partidos(con)
        detalle = pl.from_pandas(partidos.dotaciones_detalle(con))
        anuales = pl.from_pandas(partidos.dotaciones(con))
    anuales.write_parquet(tmp_path / "partidos_dotaciones.parquet")
    archivo = tmp_path / "partidos_dotaciones_detalle.parquet"
    detalle.write_parquet(archivo)
    fuentes = list(control.series_dotaciones())
    control.comprobar_dotaciones(tmp_path, fuentes)
    control.comprobar_periodos(tmp_path, fuentes)
    valencia = pl.col("administracion") == g.VLC
    assert detalle.filter(valencia & (pl.col("ejercicio") == 2012)).height == 4  # OCR
    pp = valencia & (pl.col("ejercicio") == 2023) & (pl.col("partido") == "PP")
    assert set(detalle.filter(pp)["representantes"]) == {8, 13}
    assert anuales.filter(pp)["importe_por_cargo"].item() is None
    devuelto = detalle.filter(
        valencia
        & (pl.col("ejercicio") == 2023)
        & (pl.col("partido") == "Cs")
        & pl.col("importe").is_null()
    )
    assert devuelto["reintegrado"].item() == 267.69
    assert devuelto["por_cargo"].item() is None
    for cambio, razon in (
        (pl.concat([detalle, detalle.head(1)]), "duplicado"),
        (detalle.with_columns(pl.col("importe") + 0.01), "totales"),
        (detalle.slice(1), "cobertura"),
        (detalle.with_columns(pl.lit("https://otra.invalid/").alias("url")), "origen"),
        (detalle.with_columns((pl.col("url") + "?token=abc").alias("url")), "origen"),
    ):
        cambio.write_parquet(archivo)
        with pytest.raises(control.PerdidaCobertura, match=razon):
            control.comprobar_periodos(tmp_path, fuentes)


def test_el_cotejo_de_un_boletin_solo_ampara_su_ejercicio_y_sus_grupos():
    datos = pl.DataFrame(
        {
            "ejercicio": [2030, 2030, 2031],
            "partido": ["A", "B", "A"],
            "importe": [51.0, 49.0, 52.0],
        }
    )
    boletin = {
        "ejercicio": 2030,
        "funcionamiento": {"A": 51, "B": 49},
        "url": "https://www.cortsvalencianes.es/sites/boletin.pdf",
    }
    control.comprobar_boletines(datos, [boletin])
    for cambio in [
        {"ejercicio": 2031},
        {"url": "https://example.org/boletin.pdf"},
        {"funcionamiento": {"A": 50, "B": 50}},
    ]:
        with pytest.raises(control.PerdidaCobertura, match="boletín"):
            control.comprobar_boletines(datos, [boletin | cambio])
