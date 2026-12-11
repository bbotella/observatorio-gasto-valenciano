import numpy as np
import pandas as pd

from analysis import revision_sobre_presupuesto as r


def _entrada(pres, resultados, **kw):
    """Entrada PLACSP mínima con los campos que usa ``rasgos``."""
    e = {
        "id": "x/1",
        "updated": "2024-01-01T00:00:00+01:00",
        "objeto": kw.pop("objeto", "Obras de urbanización"),
        "presupuesto_sin_iva": pres,
        "presupuesto_con_iva": kw.pop("pci", pres * 1.21),
        "valor_estimado": kw.pop("ve", pres),
        "importe_adjudicacion_sin_iva": sum(x["importe_sin_iva"] for x in resultados),
        "tipo_contrato": kw.pop("tipo", "Obras"),
        "procedimiento": "Abierto",
        "tramitacion": kw.pop("tramitacion", "Ordinaria"),
        "tramitacion_code": "1",
        "sistema_contratacion_code": "0",
        "duracion": kw.pop("duracion", "6"),
        "duracion_unidad": "MON",
        "resultados": resultados,
        "lotes": [],
        "modificaciones": [],
    }
    e.update(kw)
    return [e]


def _res(imp, con=None, **kw):
    return {
        "importe_sin_iva": imp,
        "importe_con_iva": con if con is not None else round(imp * 1.21, 2),
        "lote": None,
        "contrato_id": None,
        "adjudicatarios": [{"nif": "B00000000", "nombre": "EMPRESA SL"}],
        "oferta_minima": kw.get("ofmin"),
        "oferta_maxima": kw.get("ofmax"),
    }


def test_resultado_duplicado():
    x = r.rasgos(_entrada(100.0, [_res(90.0), _res(90.0)]))
    assert x["ratio"] == 1.8
    assert r.causa_sugerida(x)[0] == "resultado_duplicado"
    assert "R1_resultados_repetidos" in r.reglas_que_descartan(x)


def test_iva_incluido_en_la_adjudicacion():
    # importe con IVA = sin IVA (115) y no supera el presupuesto con IVA (121)
    x = r.rasgos(_entrada(100.0, [_res(115.0, con=115.0)]))
    assert r.causa_sugerida(x)[0] == "iva"
    assert r.regla_iva(x)


def test_presupuesto_con_iva_aplicado_dos_veces():
    x = r.rasgos(_entrada(100.0, [_res(118.0)], pci=144.0))
    assert r.regla_iva(x)


def test_al_alza_por_tipo_y_por_objeto():
    x = r.rasgos(_entrada(100.0, [_res(300.0)], tipo="Patrimonial"))
    assert r.causa_sugerida(x)[0] == "licitacion_al_alza"
    y = r.rasgos(_entrada(100.0, [_res(300.0)], tipo="Privado", objeto="Explotación del bar"))
    assert r.regla_al_alza(y)
    z = r.rasgos(_entrada(100.0, [_res(300.0)], tipo="Privado", objeto="Concierto de verano"))
    assert not r.regla_al_alza(z)


def test_sin_explicacion_queda_para_revision():
    x = r.rasgos(_entrada(100.0, [_res(150.0, ofmin=140.0, ofmax=150.0)]))
    assert r.causa_sugerida(x)[0] == "indeterminado"
    assert r.reglas_que_descartan(x) == []


def test_plurianual_ratio_igual_a_anios():
    x = r.rasgos(_entrada(100.0, [_res(400.0)], tipo="Servicios", duracion="48"))
    assert r.causa_sugerida(x)[0] == "plurianual"


def test_tramos_y_organos():
    assert r.tramo_ratio(1.05) == "1,01–1,2"
    assert r.tramo_ratio(3.0) == "2–5"
    assert r.tipo_organo("Alcaldía del Ayuntamiento de X", "local", "46001", []) == "ayuntamiento"
    assert r.tipo_organo("Gerencia de FGV", "autonomica", "GVA", []) == "generalitat"
    assert r.tipo_organo("Presidencia de la Diputación", "autonomica", "DIP03", []) == "otros"


def test_muestra_reproducible_y_pesos():
    rng = np.random.default_rng(0)
    n = 300
    al = pd.DataFrame(
        {
            "id": [f"x/{i}" for i in range(n)],
            "ratio": rng.uniform(1.02, 9, n),
            "organo_nombre": rng.choice(["Ayuntamiento de A", "Conselleria B", "Diputación"], n),
            "ambito": "autonomica",
            "administracion": "GVA",
            "organo_jerarquia": [[] for _ in range(n)],
            "importe_adjudicacion_sin_iva": rng.lognormal(10, 2, n),
        }
    )
    m1, m2 = r.muestra(al, n=60), r.muestra(al, n=60)
    assert list(m1["id"]) == list(m2["id"])
    assert len(m1) == 60 and m1["id"].is_unique
    assert abs(m1["peso"].sum() - n) < 1e-6
    assert m1["top"].sum() == r.N_MAYORES


def test_wilson():
    lo, hi = r.wilson(0.5, 100)
    assert 0.39 < lo < 0.41 and 0.59 < hi < 0.61
