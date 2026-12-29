"""Comprobaciones sin red de los dos registros de convenios y la vista de encomiendas."""

import datetime as dt
import json

import polars as pl
import pytest
from lxml import html

from analysis.portal import convenios as portal
from analysis.portal.documentales import contrastar_encomiendas
from ingest import convenios as registro
from ingest import encomiendas
from ingest import gva_oberta as abiertos


def entrada(num, importe, entidad=""):
    return f"""
    <div><div>Convenio singular</div><a href="?verDetalle={num}">Educación</a>
    {entidad}<div>Fecha de la firma: 05/03/2030</div>
    <div>Importe total en €: {importe}</div></div>"""


def pagina(path, q, desde, hasta, n, fichas, encomienda=False):
    marca = '<input name="mostrarEncomiendas" type="checkbox" checked>' if encomienda else ""
    if hasta is not None:
        q += f"&importeHasta={hasta}"
    path.write_text(f"""<html><head><link hreflang="es-ES"
       href="{encomiendas.REGISTRO}?ejercicioDesde=2030&ejercicioHasta=2030&{q}"></head>
       <body><select name="ejercicioDesde"><option value="2030" selected></option></select>
       <select name="ejercicioHasta"><option value="2030" selected></option></select>
       {marca}<input name="importeDesde" value="{desde}">
       <input name="importeHasta" value="{hasta or ""}">
       Resultados de la búsqueda: del 1 al {len(fichas)} de un total de {n}
       {"".join(fichas)}</body></html>""")


def test_control_gva_no_suma_repetidas_ni_pierde_firmantes_opcionales(tmp_path):
    fecha = dt.date(2030, 4, 2)
    a = entrada("31D", "12,00")
    b = entrada("64", "1.034,12", "<div>Entidad externa: Universidad</div>")
    pagina(tmp_path / "2030-control.html", "importeDesde=1", 1, None, 3, [b])
    pagina(tmp_path / "2030-tramo-1.html", "importeDesde=1", 1, 100, 2, [a, a])
    pagina(tmp_path / "2030-tramo-100.html", "importeDesde=100", 100, None, 1, [b])
    d = registro.preparar(2030, fecha, tmp_path)
    assert d["control"]["resultados"] == 3
    assert [(r["id"], r["apariciones"], r["entidad"]) for r in d["fichas"]] == [
        ("31D", 2, None),
        ("64", 1, "Universidad"),
    ]
    assert sum(r["centimos"] for r in d["fichas"]) == 104612
    d["fichas"].pop()
    with pytest.raises(ValueError, match="total anual"):
        registro.comprobar(d)
    pagina(
        tmp_path / "2030-tramo-1.html", "importeDesde=1", 1, 100, 2, [a, entrada("31D", "30,00")]
    )
    with pytest.raises(ValueError, match="mismo identificador"):
        registro.preparar(2030, fecha, tmp_path)
    pagina(tmp_path / "2030-tramo-1.html", "importeDesde=1", 1, 100, 2, [a])
    with pytest.raises(ValueError, match="incompleta"):
        registro.preparar(2030, fecha, tmp_path)


def test_importes_en_euros_y_parametros_ajenos():
    e = html.fromstring(entrada("31D", "1.230,70")).xpath("//a")[0]
    assert encomiendas.entrada(e)["centimos"] == 123070
    with pytest.raises(ValueError):
        encomiendas.centimos("1.234.56")
    with pytest.raises(ValueError):
        registro.intervalo(
            encomiendas.REGISTRO + "?ejercicioDesde=2030&ejercicioHasta=2030"
            "&importeDesde=1&token=fuera",
            2030,
        )
    assert "[persona]" in registro.publico("Convenio con Doña Persona Inventada")
    assert "12345678X" not in registro.publico("Contacto 12345678X")


def test_ficha_con_firmantes_repetidos_vacios_y_anexos(tmp_path):
    p = tmp_path / "ficha-31D.html"
    enlace = "/auto/WSCONV/2030/Texto del acuerdo_31.odt"
    doc = f"""<html><head><link hreflang="es-ES"
       href="{encomiendas.REGISTRO}?verDetalle=31D"></head><body>
       <li><span>Fecha de la firma:</span> 05/03/2030</li>
       <li><span>amount-agreement:</span> 3,00 €</li>
       <li><span>GVA:</span> 3,00 €</li><a href="{enlace}">Documento</a>
       <table><tr><td>Entidad GV</td><td>1,00</td><td></td><td>Uno</td></tr>
       <tr><td>Entidad GV</td><td>2,00</td><td></td><td>Dos</td></tr>
       <tr><td>Entidad externa</td><td></td><td></td><td>Tres</td></tr>
       <tr><td>Entidad externa</td><td>0,00</td><td></td><td>Cuatro</td></tr></table>
       </body></html>"""
    p.write_text(doc)
    fila = dict(id="31D", fecha="2030-03-05", centimos=300)
    ficha = registro.detalle(p, fila)
    assert ficha["gva"] == 300 and "externa" not in ficha and "anexos" not in ficha
    carpeta = p.with_suffix("")
    carpeta.mkdir()
    (carpeta / "Texto del acuerdo_31.odt").write_bytes(b"contenido")
    assert registro.detalle(p, fila)["anexos"][0]["url"].endswith("Texto%20del%20acuerdo_31.odt")
    p.write_text(doc.replace("1,00", "0,00"))
    detalle = registro.detalle(p, fila)
    assert detalle["partes_distintas"] == {"gva": 200}
    resultado = portal.reparto(fila | {"detalle": detalle}, {})
    assert resultado["desglose"] == "Difieren resumen y firmantes"
    assert resultado["gva"] == 3 and resultado["firmantes_gva"] == 2
    p.write_text(doc.replace(enlace, "https://example.invalid" + enlace))
    with pytest.raises(ValueError, match="anexo|Anexo"):
        registro.detalle(p, fila)
    p.write_text(
        doc.split("<body>")[0] + '<body><p class="convenio-titulo">No encontrado</p></body></html>'
    )
    ausente = registro.detalle(p, fila)
    assert ausente["no_encontrado"] and "gva" not in ausente


def test_encomiendas_requieren_filtro_y_comparan_importe_y_fecha(tmp_path):
    p = tmp_path / "registro.html"
    linea = entrada(
        "41",
        "25,50",
        "<div>Conselleria/Organismo: Educación</div><div>Entidad externa: Universidad</div>",
    )
    pagina(p, "mostrarEncomiendas=true", None, None, 1, [linea])
    with pytest.raises(ValueError, match="filtro"):
        encomiendas.pagina(p)
    pagina(p, "mostrarEncomiendas=true", None, None, 1, [linea], True)
    d = dict(consulta="2030-07-01", paginas=[encomiendas.pagina(p)])
    c = pl.DataFrame(
        dict(
            id=["41"],
            fecha_firma=[dt.date(2030, 3, 5)],
            importe=[25.50],
            numero_registro=["001/2030"],
        )
    )
    assert contrastar_encomiendas(d, c)["contraste"][0] == "Misma fecha e importe"
    assert contrastar_encomiendas(d, c.with_columns(importe=25.51))["contraste"][0].startswith(
        "Revisar"
    )
    assert contrastar_encomiendas(d, c.with_columns(id=pl.lit("42")))["importe_convenio"][0] is None
    d["paginas"][0]["total"] = 2
    with pytest.raises(ValueError, match="Faltan páginas"):
        encomiendas.comprobar(d)


def test_importes_y_ausencias_no_se_convierten_en_pagos():
    fila = dict(centimos=66062000)
    assert portal.reparto(fila, {})["desglose"] == "Sin desglose"
    assert portal.reparto(fila, dict(parte_gva=0))["desglose"] == "Desglose parcial"
    assert portal.reparto(fila, dict(parte_gva=1, parte_externa=2))["desglose"] == "Revisar suma"
    doc = dict(gva=0, externa=66062000)
    reparto = portal.reparto(fila | dict(detalle=doc), dict(parte_gva=660620))
    assert (reparto["gva"], reparto["externa"], reparto["desglose"]) == (
        0,
        660620,
        "Desglose completo",
    )
    assert portal.son_redondeos(381892500, 381890000)
    assert not portal.son_redondeos(100000, 100001)
    assert not portal.son_redondeos(3000000, 0)


def test_archivo_historico_fecha_de_verano_y_separadores_sobrantes():
    cols = [f"c{k}" for k in range(67)]
    for k, n in [
        (0, "EJERCICIO_CONV"),
        (1, "COD_CONVENIO"),
        (11, "FECHA_FIRMA_CONV"),
        (22, "IMPORTE_CONV"),
    ]:
        cols[k] = n
    f = [None] * 67
    f[:2] = ["2018", "3892"]
    f[9:14] = ["ACUERDO", " CONTINÚA", "ACORD", " CONTINUA", "Wed Apr 04 00:00:00 CEST 2018"]
    f[24] = "0.0"
    f[42:45] = ["3", "Convenio singular", "Conveni singular"]
    f[48] = "13259"
    d = abiertos.reparar_convenios(
        pl.DataFrame([f], schema={k: pl.String for k in cols}, orient="row")
    )
    assert d["FECHA_FIRMA_CONV"][0] == "2018-04-04"
    assert d["IMPORTE_CONV"][0] == "0.0"
    assert d["c46"][0] == "13259"
    assert d["c64"][0] is None


def test_ediciones_y_suma_de_tramos_publicados():
    ediciones = [json.loads(p.read_bytes()) for p in registro.DESTINO.glob("????.json")]
    assert ediciones
    ids = set()
    for d in ediciones:
        registro.comprobar(d)
        for f in d["fichas"]:
            assert f["id"] not in ids
            ids.add(f["id"])
    encomiendas.comprobar(json.loads(encomiendas.DESTINO.read_bytes()))
