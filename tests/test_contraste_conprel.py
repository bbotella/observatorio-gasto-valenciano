"""Contraste de capítulos municipales sin adelantar la fecha de la descarga inicial."""

import hashlib

import polars as pl
import pytest

from analysis.portal import control
from ingest.hacienda_eell import url_access
from pipeline import verificar_conprel as ver


@pytest.fixture
def ejemplo(tmp_path):
    inv = pl.DataFrame(
        {
            "id": ["1", "1", "2", "3", "4"],
            "idente": ["1", "11", "2", "3", "4"],
            "codbdgel": ["03001AA000", "03001AA000", "12001AA000", "28001AA000", "46001MM000"],
        }
    )
    eco = pl.DataFrame(
        {
            "id": ["1", "1", "2", "2", "2", "3", "4"],
            "tipreig": ["G", "I", "G", "G", "G", "G", "G"],
            "cdcta": ["1", "1", "1", "11", "2", "1", "1"],
            "importe": ["11,10", "50", "75.22", "1", "0", "7", "6"],
            "imported": ["10.00", "12", "80.00", "8", "7.05", "6", "5"],
            "importer": ["10.00", "13", "72.05", "6", "0.00", "5", "4"],
        }
    )
    portal = pl.DataFrame(
        {
            "anio": [2030] * 3,
            "codigo_ine": ["12001", "03001", "12001"],
            "capitulo": ["2", "1", "1"],
            "inicial": [None, 11.10, 75.22],
            "definitivo": [7.05, 10.00, 80.00],
            "reconocido": [None, 10.00, 72.05],
        }
    )
    portal.write_parquet(tmp_path / "eell_capitulos.parquet")
    return inv, eco, portal


def test_releer_ediciones_y_retirar_solo_el_cotejo_afectado(ejemplo, tmp_path, monkeypatch):
    inv, eco, portal = ejemplo
    originales = {"Liquidaciones2030.zip": b"liquidacion", "Presupuestos2030.zip": b"presupuesto"}
    huella = hashlib.sha256(originales["Liquidaciones2030.zip"]).hexdigest()
    tipos = {"Presupuestos": None, "Liquidaciones": "2031-09-30"}
    ediciones = [
        dict(
            tipo=t,
            anio=2030,
            municipios=2,
            avance=corte,
            url=url_access(2030, t),
            sha256=huella if corte else None,
            fecha="2031-10-04" if corte else None,
        )
        for t, corte in tipos.items()
    ]
    fuente = next(
        f
        for f in control.basicas({"eell": {"ediciones": ediciones}}, {}, [], [])
        if f["id"] == "eell"
    )
    assert len(fuente["documentos"]) == 1
    monkeypatch.setattr(ver, "DATA", tmp_path)
    monkeypatch.setattr(control, "leer", lambda path: {"fuentes": [fuente]})
    indice = {(t, 2030): c for t, c in tipos.items()}
    monkeypatch.setattr(ver.hacienda, "publicaciones", lambda: indice)

    def obtener(anio, tipo, destino):
        assert anio == 2030
        nombre = f"{tipo}{anio}.zip"
        (destino / nombre).write_bytes(originales[nombre])
        return destino / "base.accdb"

    monkeypatch.setattr(ver.hacienda, "descargar_conprel", obtener)
    monkeypatch.setattr(
        ver.hacienda,
        "leer_tabla_accdb",
        lambda path, tabla: {"tb_inventario": inv, "tb_economica_cons": eco}[tabla],
    )
    registro = ver.revisar()
    vigente = control.comprobar_copia(fuente, registro, tmp_path)
    assert vigente["cotejo_capitulos"]["importes"] == 7
    assert vigente["cotejo_capitulos"]["ediciones"] == 2
    assert vigente["documentos"][0]["fecha"] == "2031-10-04"
    assert vigente["documentos"][1]["solo_contraste"]
    assert vigente["ediciones"][0]["sha256"] is None
    assert control.comprobar_copia(vigente, registro, tmp_path) == vigente
    assert control.comprobar_copia(vigente, None, tmp_path) == fuente

    # Cambia un céntimo sin cambiar la suma del año ni el número de entes.
    portal.with_columns(inicial=pl.Series([None, 11.11, 75.21])).write_parquet(
        tmp_path / "eell_capitulos.parquet"
    )
    parcial = control.comprobar_copia(vigente, registro, tmp_path)
    assert parcial["cotejo_capitulos"]["importes"] == 5
    assert parcial["documentos"] == fuente["documentos"]
    with pytest.raises(ValueError, match="Presupuestos"):
        ver.revisar()
    indice["Presupuestos", 2031] = None
    with pytest.raises(ValueError, match="índice de Hacienda"):
        ver.revisar()


def test_no_certifica_cambio_de_zip_o_repeticion_de_capitulos(ejemplo):
    inv, eco, portal = ejemplo
    datos = ver.municipal(inv, eco, "Presupuestos")
    ed = dict(
        tipo="Presupuestos",
        anio=2030,
        municipios=2,
        avance=None,
        sha256="a" * 64,
        url=url_access(2030, "Presupuestos"),
    )
    with pytest.raises(ValueError, match="No coincide"):
        ver.contrastar(ed, datos, portal, "b" * 64)
    with pytest.raises(ValueError, match="repetidas"):
        ver.contrastar(ed, pl.concat([datos, datos]), portal, "a" * 64)
