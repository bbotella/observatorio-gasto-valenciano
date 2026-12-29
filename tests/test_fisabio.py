"""El libro, el buscador y el CSV se cotejan por separado sin sumar sus importes."""

import datetime as dt

import polars as pl
import pytest
from lxml import html

from analysis.portal import control, convenios, fisabio
from ingest import fisabio as origen

URL = origen.ORIGEN + "convenios/2031/archivo.xlsx"


def test_descubre_otra_edicion_y_no_pierde_ejercicios():
    def indice(*anios):
        return html.fromstring(
            "<div>"
            + "".join(
                f'<a href="/media/upload/edicion-{a}.xlsx">Convenios suscritos en {a}</a>'
                for a in anios
            )
            + "</div>"
        )

    assert max(origen.enlaces(indice(*range(origen.INICIO, 2034)))) == 2033
    with pytest.raises(ValueError, match="Falta"):
        origen.enlaces(indice(origen.INICIO, origen.INICIO + 2))
    malo = indice(origen.INICIO)
    malo[0].set("href", "https://example.com/otro.xlsx")
    with pytest.raises(ValueError, match="ambiguo"):
        origen.enlaces(malo)
    with pytest.raises(control.PerdidaCobertura):
        control.comprobar({"filas": 20, "hasta": "2032"}, {"hasta": "2033"}, "fisabio")


def test_libros_con_margenes_ceros_y_fecha_incompleta():
    cab = [
        "",
        "Entidad",
        "Fecha de firma",
        "Duración",
        "Objeto",
        "Obligaciones económicas",
        "Inscripción Registro GVA",
        "Publicación Registro de Convenios GVA",
    ]
    linea = [
        "",
        "Entidad privada",
        dt.date(2030, 3, 5),
        "",
        "Objeto reservado",
        0,
        "Sí INF 0005/2031",
        "Convenio de carácter confidencial",
    ]
    otra = linea[:]
    otra[2], otra[5] = "05/03/230", " 27.122,00 €"
    datos = list(fisabio.leer([[], cab, linea, [], otra], 2031, URL))
    a, b = datos
    assert a["fila"] == 3 and a["registro"] == "5/2031" and a["importe"] == 0
    assert a["fecha"] == "2030-03-05" and a["acceso"] == "Confidencial según Fisabio"
    assert b["fila"] == 5 and b["fecha"] is None and b["importe"] == 27122
    assert "Entidad privada" not in str(a) and "reservado" not in str(a)
    for v in ("N/A", "Cláusula III", "a determinar", None):
        assert fisabio.cantidad(v) is None
    with pytest.raises(ValueError):
        fisabio.cantidad(12.345)
    assert fisabio.numero("3/2031 y 4/2031") is None
    assert fisabio.numero("154") is None


def test_una_inscripcion_y_una_fecha_no_bastan_sin_identificar_la_fundacion():
    fila = {"anio": 2031, "fila": 2, "registro": "5/2031", "fecha": "2031-02-01", "importe": 20}
    actual = {
        "numero_registro": "0005/2031",
        "fecha": fila["fecha"],
        "importe": 40,
        "organo": "FISABIO",
        "titulo": "Convenio",
        "id": "72",
    }
    csv = {**actual, "importe": 20, "convenio_id": "2031-84"}
    (r,) = fisabio.cruzar(*(pl.DataFrame([f]) for f in (fila, actual, csv))).to_dicts()
    assert r["id"] == "72" and r["contraste"] == "Importes distintos"
    assert r["id_csv"] == "2031-84" and r["archivo"] == "Mismo importe"
    for grupo in (
        [actual, actual],
        [dict(actual, organo="Turisme")],
        [dict(actual, fecha="2031-03-01")],
        [],
    ):
        assert fisabio.comparar(fila, 1, grupo)[1] is None
    assert fisabio.comparar(fila, 2, [actual])[1] is None
    assert fisabio.comparar(fila | {"fecha": None}, 1, [actual])[1] is None


def test_documento_publicado_por_fisabio_con_huella_de_la_ficha():
    f = {"fecha": "2031-02-01", "entidad": "Entidad", "titulo": "Título", "centimos": 4000}
    d = {"url": origen.ORIGEN + "prueba.pdf"}
    rev = {"huella_ficha": convenios.identidad(f), "centimos": 4000, "fisabio": d, "pagina": 7}
    docs = []
    r = convenios.evidencia(f, rev, docs)
    assert docs == [d] and r["documento"].endswith(".pdf#page=7")
    assert convenios.evidencia(f | {"centimos": 1}, rev, docs)["documento"] is None
    with pytest.raises(ValueError, match="externo"):
        convenios.evidencia(f, rev | {"fisabio": {"url": "https://example.com/a.pdf"}}, docs)


def test_nota_archivada_se_retira_si_cambia_cualquiera_de_las_fuentes():
    fila = {
        "anio": 2032,
        "fila": 7,
        "fecha": "2032-05-01",
        "registro": "17/2032",
        "url": URL,
        "acceso": "Consulta indicada",
        "importe": 30,
    }
    archivo = {"convenio_id": "2032-56", "importe": 0}
    notas = {
        "2032-56": {
            **fila,
            "centimos_libro": 3000,
            "centimos_csv": 0,
            "apartado": "cláusula quinta",
            "consulta": "2032-07-01",
            "sha256_adjunto": "a" * 64,
        }
    }
    nota, huella = fisabio.contraste_archivo(fila, archivo, notas)
    assert "cláusula quinta" in nota and "fila 7" in nota and huella == "a" * 64
    for cambios in (
        {"importe": 30.01},
        {"fecha": "2032-06-02"},
        {"url": "https://example.com/nuevo"},
        {"registro": "19/2032"},
        {"fila": 8},
        {"acceso": "Confidencial según Fisabio"},
    ):
        assert fisabio.contraste_archivo(fila | cambios, archivo, notas) == (None, None)
    for otro in (None, archivo | {"importe": 0.01}, archivo | {"importe": None}):
        assert fisabio.contraste_archivo(fila, otro, notas) == (None, None)
