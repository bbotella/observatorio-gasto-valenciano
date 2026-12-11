import datetime as dt

from analysis import revision_ejecucion as r


def test_dias_habiles_sin_fines_de_semana_ni_festivos():
    # Viernes 1-3-2024 -> viernes 8-3: lunes a viernes = 5 hábiles
    assert r.dias_habiles(dt.date(2024, 3, 1), dt.date(2024, 3, 8)) == 5
    # 29-3-2024 es Viernes Santo: del jueves 28 al martes 2-4 solo hay lunes 1 y martes 2
    assert r.dias_habiles(dt.date(2024, 3, 28), dt.date(2024, 4, 2)) == 2
    assert r.dias_habiles(dt.date(2024, 3, 8), dt.date(2024, 3, 8)) == 0


def test_minimo_legal():
    base = {"procedimiento": "Abierto simplificado", "urgente": False, "sara": False}
    assert r.minimo_legal({**base, "tipo_contrato": "Suministros", "valor_ref": 30_000})[:2] == (
        5,
        "hábiles",
    )
    assert r.minimo_legal({**base, "tipo_contrato": "Servicios", "valor_ref": 30_000})[:2] == (
        10,
        "hábiles",
    )
    assert r.minimo_legal({**base, "tipo_contrato": "Obras", "valor_ref": 120_000})[0] == 20
    abierto = {**base, "procedimiento": "Abierto", "valor_ref": 1e6}
    assert r.minimo_legal({**abierto, "tipo_contrato": "Obras"})[0] == 26
    assert r.minimo_legal({**abierto, "tipo_contrato": "Obras", "urgente": True})[0] == 13
    assert r.minimo_legal({**abierto, "tipo_contrato": "Servicios", "sara": True})[0] == 30
    sara_pin = {**abierto, "tipo_contrato": "Servicios", "sara": True, "anuncio_previo": True}
    assert r.minimo_legal(sara_pin)[0] == 15


def _mod(imp, fin, nota=None, dur=None, contrato="1"):
    return {
        "contrato_id": contrato,
        "importe_modificacion_sin_iva": imp,
        "importe_final_sin_iva": fin,
        "nota": nota,
        "duracion_modificacion": dur,
    }


def test_es_prorroga():
    assert r.es_prorroga(_mod(10, 20, "PRÓRROGA DE DOS AÑOS"))
    assert r.es_prorroga(_mod(10, 20, "MODIFICACION - PRORROGA", "1"))
    assert r.es_prorroga(_mod(10, 20, None, "12"))
    assert not r.es_prorroga(_mod(10, 20, "modificaciones no previstas", "8"))
    assert not r.es_prorroga(_mod(10, 20, None, "0"))


def test_unicas_quita_registros_repetidos():
    mods = [_mod(5, 15), _mod(5, 15), _mod(5, 20)]
    assert len(r._unicas(mods)) == 2


def test_cadenas_por_lote_en_cualquier_orden():
    # adjudicado 100; modificaciones +20 (final 120) y +40 (final 160), en orden inverso
    cad = r.cadenas_por_lote([_mod(40, 160), _mod(20, 120)], [100.0])
    assert len(cad) == 1
    assert cad[0]["inicial"] == 100.0 and cad[0]["total"] == 60.0
    # dos lotes de 100 y 50 con modificaciones del 30 % y del 60 %
    cad = r.cadenas_por_lote([_mod(30, 130), _mod(30, 80)], [50.0, 100.0])
    assert sorted(100 * c["total"] / c["inicial"] for c in cad) == [30.0, 60.0]


def _oferta(**kw):
    base = {
        "oferta_min_ratio": None,
        "oferta_max_ratio": None,
        "iva_presupuesto": 1.21,
        "sistema": "0",
        "precios_unitarios": False,
        "excluido": None,
        "motivo_mejoras": False,
        "motivo_baja": False,
        "motivo_unica": False,
        "n_ofertas": 3,
    }
    return {**base, **kw}


def test_sugerir_oferta():
    assert r.sugerir_oferta(_oferta(oferta_min_ratio=1.0, oferta_max_ratio=1.0))[1] == (
        "precio_fijado"
    )
    # ofertas registradas con IVA, todas iguales al presupuesto con IVA
    assert r.sugerir_oferta(_oferta(oferta_min_ratio=1.21, oferta_max_ratio=1.21))[1] == (
        "precio_fijado"
    )
    assert r.sugerir_oferta(_oferta(oferta_min_ratio=0.8, oferta_max_ratio=0.9))[0] == (
        "artefacto_datos"
    )
    assert r.sugerir_oferta(_oferta(oferta_min_ratio=1.0, oferta_max_ratio=1.1))[1] == (
        "resto_por_encima"
    )
    assert r.sugerir_oferta(_oferta(motivo_unica=True))[1] == "unica_oferta_admitida"
    # única admitida pero por debajo del presupuesto: el importe registrado no es la oferta
    assert r.sugerir_oferta(_oferta(motivo_unica=True, oferta_max_ratio=0.75))[0] == (
        "artefacto_datos"
    )
    assert r.sugerir_oferta(_oferta())[0] == "indeterminado"


def test_excluido_lcsp():
    assert r._excluido_lcsp("Privado", "Concertación de una operación de préstamo") == (
        "financiero_art10"
    )
    assert r._excluido_lcsp("Suministros", "Compra de un inmueble para servicios sociales") == (
        "inmueble_art9"
    )
    assert r._excluido_lcsp("Concesión de Servicios", "bar", al_alza=False) is None
    assert r._excluido_lcsp("Servicios", "Servicio de limpieza") is None
