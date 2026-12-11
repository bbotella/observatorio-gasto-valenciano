from datetime import date

import pandas as pd

from analysis import revision_procedimientos as rp


def _entrada(**kw):
    """Entrada PLACSP mínima con los campos que usa ``rasgos``."""
    e = {
        "id": "x/1",
        "updated": "2024-01-01T00:00:00+01:00",
        "objeto": kw.pop("objeto", "Servicio de limpieza de edificios municipales"),
        "titulo": None,
        "organo": {"id_plataforma": "ORG1", "nombre": "Ayuntamiento"},
        "tipo_contrato": kw.pop("tipo", "Servicios"),
        "procedimiento": kw.pop("procedimiento", "Abierto"),
        "tramitacion_code": kw.pop("tram", "1"),
        "sistema_contratacion_code": kw.pop("sistema", "0"),
        "fecha_adjudicacion": kw.pop("fecha", "2024-03-01"),
        "cpv": kw.pop("cpv", ["90910000"]),
        "resultados": kw.pop(
            "resultados",
            [
                {
                    "resultado_code": "8",
                    "n_ofertas": 1,
                    "adjudicatarios": [{"nif_norm": "B00000000"}],
                    "motivo": kw.pop("motivo", None),
                }
            ],
        ),
    }
    e.update(kw)
    return e


def _alerta(e, previas=None, **campos):
    r = rp.rasgos(e, previas or {})
    base = {
        "feed": "licitaciones",
        "tipo_contrato": e["tipo_contrato"],
        "procedimiento": e["procedimiento"],
        "tramitacion_code": e["tramitacion_code"],
        "cpv_principal": e["cpv"][0],
        "objeto": e["objeto"],
        "n_ofertas_max": 1,
        "regcon_procedimiento": None,
        "regcon_dana": None,
        "municipio_dana": False,
    }
    return {**base, **r, **campos}


def test_basado_en_acuerdo_marco_pero_no_sda():
    am = _alerta(_entrada(objeto="Contrato basado en el Acuerdo Marco 3/23CC de papel"))
    assert "OU1_basado_acuerdo_marco" in rp.reglas_que_descartan(am, "oferta_unica")
    sda = _alerta(
        _entrada(objeto="Suministro basado en el SDA de la Central de Compras", sistema="4")
    )
    assert "OU1_basado_acuerdo_marco" not in rp.reglas_que_descartan(sda, "oferta_unica")


def test_negociado_de_emergencia_y_artistico():
    e = _entrada(procedimiento="Negociado sin publicidad", tram="3")
    assert "NSP1_emergencia" in rp.reglas_que_descartan(_alerta(e), "negociado_sin_publicidad")
    e = _entrada(procedimiento="Negociado sin publicidad", objeto="Actuación de la orquesta X")
    assert "NSP3_artistico" in rp.reglas_que_descartan(_alerta(e), "negociado_sin_publicidad")


def test_negociado_tras_licitacion_desierta():
    previas = {
        "ORG1": [
            {
                "id": "x/0",
                "fecha": date(2024, 1, 10),
                "palabras": rp._palabras("Servicio de limpieza de edificios municipales"),
                "desierta": True,
            }
        ]
    }
    e = _entrada(procedimiento="Negociado sin publicidad")
    a = _alerta(e, previas)
    assert a["licitacion_previa"] == "x/0" and a["licitacion_previa_desierta"]
    assert "NSP5_licitacion_desierta" in rp.reglas_que_descartan(a, "negociado_sin_publicidad")


def test_emergencia_dana_tardia_y_continuidad_no_se_descartan():
    dana = _entrada(tram="3", objeto="Obras de emergencia por la DANA", fecha="2024-12-01")
    assert "EM1_dana" in rp.reglas_que_descartan(_alerta(dana), "emergencia")
    tardia = _entrada(tram="3", objeto="Obras de emergencia por la DANA", fecha="2026-01-09")
    assert "EM1_dana" not in rp.reglas_que_descartan(_alerta(tardia), "emergencia")
    cont = _entrada(
        tram="3",
        objeto="Limpieza de centros sanitarios (COVID-19)",
        fecha="2020-04-01",
        motivo="Servicio esencial, estando en trámite la adjudicación del nuevo contrato",
    )
    a = _alerta(cont)
    assert a["emergencia_continuidad"]
    assert "EM2_covid" not in rp.reglas_que_descartan(a, "emergencia")


def test_oferta_incoherente():
    e = _entrada(
        resultados=[
            {
                "resultado_code": "8",
                "n_ofertas": 1,
                "oferta_minima": 90.0,
                "oferta_maxima": 120.0,
                "adjudicatarios": [{"nif_norm": "B1"}],
            }
        ]
    )
    assert rp.rasgos(e, {})["ofertas_incoherentes"]


def test_muestra_residual_estable():
    todos = pd.DataFrame({"id": [f"x/{i}" for i in range(50)], "reglas": [[]] * 50})
    a = rp.muestra_residual(todos, "emergencia", n=5)
    todos.loc[todos["id"] == a["id"].iloc[0], "reglas"] = todos.loc[
        todos["id"] == a["id"].iloc[0], "reglas"
    ].map(lambda _: ["EM1_dana"])
    b = rp.muestra_residual(todos, "emergencia", n=5)
    assert len(set(a["id"]) & set(b["id"])) == 4
