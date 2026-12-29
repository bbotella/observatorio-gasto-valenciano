"""Evitar que una convocatoria compartida o un anexo modelo multipliquen los importes."""

import copy
import json
import unicodedata

import polars as pl
import pytest
from lxml import html

from analysis.portal import ambulatoria, control, convenios, convenios_bdns
from ingest import ambulatoria as sanidad
from ingest import convenios as entrada
from ingest import convenios_bdns as ayudas


def test_cotejar_ediciones_persistidas():
    anteriores = {}
    docs = []
    notas = control.leer(entrada.DESTINO / "contrastes.json")
    for p in entrada.DESTINO.glob("????.json"):
        for r in control.leer(p)["fichas"]:
            nota = notas.get(r["id"])
            if nota:
                assert nota["huella_ficha"] == convenios.identidad(r)
                assert nota["centimos"] == r["centimos"]
                convenios.transcripcion(r, {}, nota)
            anteriores[r["id"]] = r
            convenios.evidencia(r, nota or {}, docs)
    assert notas.keys() <= anteriores.keys()
    d = control.leer(ayudas.ARCHIVO)
    ayudas.comprobar(d)
    for r in d["enlaces"]:
        f = anteriores[r["id"]]
        assert convenios.identidad(f) == r["huella_ficha"]
        assert (r.get("firma", r["fecha"]), r["centimos"]) == (f["fecha"], f["centimos"])
    for doc in docs + list(d["documentos"].values()):
        control.comprobar_documento(doc)
    for path in sanidad.EDICIONES.glob("*.json"):
        modelo = control.leer(path)
        sanidad.comprobar(modelo)
        adjuntos = anteriores[modelo["ficha"]]["detalle"]["anexos"]
        assert any(a["sha256"] == modelo["sha256"] and a["url"] == modelo["url"] for a in adjuntos)
        for f in modelo["filas"] + modelo["adicionales"]:
            if f.get("id"):
                assert convenios.identidad(anteriores[f["id"]]) == f["huella_ficha"]
        alterado = copy.deepcopy(modelo)
        alterado["filas"][0]["centimos"] += 1
        with pytest.raises(ValueError, match="importes"):
            sanidad.comprobar(alterado)
        alterado["filas"][0]["centimos"] -= 1
        alterado["filas"][0]["id"] = alterado["filas"][1]["id"]
        with pytest.raises(ValueError, match="repite"):
            sanidad.comprobar(alterado)


def test_transcripcion_ajena_o_inconsistente_no_se_usa():
    revisiones = control.leer(entrada.DESTINO / "contrastes.json")
    k, nota = next((k, v) for k, v in revisiones.items() if v.get("transcripcion"))
    datos = nota["transcripcion"]
    path = entrada.DESTINO / (datos["firma_gva"][:4] + ".json")
    f = next(f for f in control.leer(path)["fichas"] if f["id"] == k)
    assert not convenios.revision_vigente(f | {"titulo": "Otra ficha"}, nota)
    assert not convenios.revision_vigente(f | {"centimos": 0}, nota)
    assert not convenios.transcripcion(f | {"detalle": {"gva": 1}}, {}, nota)
    assert convenios.transcripcion(f, {}, nota) == datos
    with pytest.raises(ValueError, match="transcripción"):
        convenios.transcripcion(f, {"numero_registro": "otro"}, nota)
    datos["gva"] += 1
    with pytest.raises(ValueError, match="transcripción"):
        convenios.transcripcion(f, {}, nota)


def test_fechas_distintas_requieren_justificacion_documental():
    d = control.leer(ayudas.ARCHIVO)
    r = next(r for r in d["enlaces"] if "firma" in r)
    original = r.copy()
    for cambio in [
        {"tipo": "Ficha presupuestaria"},
        {"linea": ""},
        {"nota": ""},
        {"firma": r["fecha"]},
        {"firma": "1900-01-01"},
    ]:
        r.update(original | cambio)
        with pytest.raises(ValueError, match="fechas distintas"):
            ayudas.comprobar(d)


@pytest.mark.parametrize("ext", ["doc", "docx", "pdf", "odt"])
def test_nombres_unicode_y_fuente_permitida(tmp_path, ext):
    nombre = "Conveni amb Xàbia." + ext
    path = tmp_path / unicodedata.normalize("NFD", nombre)
    path.write_bytes(b"test")
    enlace = "/auto/WSCONV/2031/" + nombre
    nodo = html.fromstring(f'<a href="{enlace}">Conveni</a>')
    (doc,) = entrada.anexos(nodo, tmp_path)
    assert doc["url"].endswith("Conveni%20amb%20X%C3%A0bia." + ext)
    with pytest.raises(ValueError, match="Anexo"):
        entrada.anexos(html.fromstring(f'<a href="{enlace}?token=prueba">Enlace</a>'), tmp_path)


def test_comparar_aportacion_solo_con_desglose_completo():
    f = {"importe": 20.02, "gva": 10.01, "desglose": "Desglose completo"}
    assert ambulatoria.comparar(None, f) == "Solo en el registro"
    assert ambulatoria.comparar(1001, {}) == "Sin ficha vinculada"
    assert ambulatoria.comparar(1001, f) == "Coincide la parte GVA"
    assert ambulatoria.comparar(2002, f) == "Mismo importe total"
    assert ambulatoria.comparar(1000, f) == "Importes distintos"
    assert ambulatoria.comparar(1001, f | {"desglose": "Desglose parcial"}) == "Importes distintos"


def test_referencia_cambiada_o_ambigua_no_conserva_el_pago():
    d = json.loads(ayudas.ARCHIVO.read_bytes())
    # Una convocatoria y un mismo código GVA pueden incluir a dos universidades.
    ref = next(
        x["convocatoria"]
        for x in d["enlaces"]
        if sum(
            y["convocatoria"] == x["convocatoria"] and y["id_gva"] == x["id_gva"]
            for y in d["enlaces"]
        )
        >= 2
    )
    d["enlaces"] = [r for r in d["enlaces"] if r["convocatoria"] == ref]
    claves = {k for r in d["enlaces"] for k, _, _ in ayudas.originales(r)}
    d["documentos"] = {k: d["documentos"][k] for k in claves}
    datos = {
        r["id"]: r for p in entrada.DESTINO.glob("????.json") for r in control.leer(p)["fichas"]
    }
    fichas = []
    pagos = []
    for i, r in enumerate(d["enlaces"], 1):
        fichas.append(
            datos[r["id"]]
            | dict(
                anio=int(r["fecha"][:4]),
                importe=r["centimos"] / 100,
                url="",
                url_listado="",
                lectura="",
            )
        )
        pagos.append(r | dict(importe=r["centimos"] / 100, pagado=i))
    registro = pl.DataFrame(fichas)
    uno, dos = pagos[:2]
    tabla = convenios_bdns.contraste(d, registro, pl.DataFrame(pagos))
    assert dict(tabla.select("nif", "pagado").rows()) == {r["nif"]: r["pagado"] for r in pagos}
    for copia in (
        pagos + [uno],
        [dos],
        [uno | {"importe": uno["importe"] + 0.01}, dos],
        [uno | {"fecha": "2033-12-01"}, dos],
    ):
        t = convenios_bdns.contraste(d, registro, pl.DataFrame(copia))
        assert t.filter(pl.col("nif") == uno["nif"])["pagado"].item() is None
        assert t.filter(pl.col("nif") == dos["nif"])["pagado"].item() == 2
    with pytest.raises(ValueError, match="Ha cambiado"):
        convenios_bdns.contraste(d, registro.with_columns(importe=1.0), pl.DataFrame(pagos))
    d["enlaces"].append(d["enlaces"][0])
    with pytest.raises(ValueError, match="repite"):
        ayudas.comprobar(d)


def test_nota_antigua_no_se_atribuye_a_otra_entidad():
    fila = dict(fecha="2031-01-01", entidad="Ejemplo", titulo="Conveni", centimos=25000)
    rev = dict(huella_ficha=convenios.identidad(fila), centimos=25000, nota="Cotejado.")
    assert convenios.evidencia(fila, rev, [])["nota"]
    assert convenios.evidencia(fila | dict(entidad="Otra"), rev, [])["nota"] is None
    assert convenios.evidencia(fila | dict(centimos=25001), rev, [])["nota"] is None
