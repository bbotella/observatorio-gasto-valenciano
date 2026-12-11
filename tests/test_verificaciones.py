import datetime as dt

import pandas as pd

from analysis import pagos, politica
from analysis import verificaciones as v


def test_palabras_clave_descarta_vacias_y_numeros():
    ps = v.palabras_clave("Servicio de limpieza de las sedes judiciales de Valencia. Lote 6 2024")
    assert "servicio" not in ps and "2024" not in ps
    assert {"limpieza", "judiciales"} <= set(ps)


def test_acepta_por_comprador_o_por_region():
    n = {"buyer-name": {"spa": ["Conselleria de Justicia e Interior"]}}
    assert v.aceptar(n, "Subsecretaría - Conselleria de Justicia e Interior")[0]
    n = {"buyer-name": {"spa": ["Otro"]}, "place-of-performance": ["ES523"]}
    assert v.aceptar(n, "Ayuntamiento X")[0]
    n = {"buyer-name": {"spa": ["Junta de Andalucía"]}, "place-of-performance": ["ES617"]}
    assert not v.aceptar(n, "Ayuntamiento de Gandia")[0]


def test_verificar_ted_uno_para_en_el_primer_acierto():
    fila = {
        "id": "c1",
        "expediente": "CNMY24/ATV/03",
        "objeto": "Servicio de vigilancia de la sede tributaria",
        "organo_nombre": "Agencia Tributaria Valenciana",
        "fecha_publicacion": dt.date(2024, 4, 29),
    }
    llamadas = []

    def post(q):
        llamadas.append(q)
        if q.startswith("internal-identifier-proc"):
            return []
        return [{"publication-number": "1-2024", "buyer-name": "Agencia Tributaria Valenciana"}]

    v.PAUSA = 0
    r = v.verificar_ted_uno(fila, post=post)
    assert r["estado"] == "encontrado" and r["metodo"] == "expediente_texto"
    assert len(llamadas) == 2


def test_importes_del_decreto():
    t = (
        "La dotación de estas subvenciones asciende a 55.161.000 euros, fondos propios. "
        "El importe de la ayuda será de 3.000 euros por persona."
    )
    assert pagos.importes_decreto(t) == (55161000.0, 3000.0)


def test_seguimiento_marca_solo_efectos_persistentes():
    ev = pd.DataFrame(
        {
            "fuente": "placsp",
            "resultado": "fraccionamiento",
            "grupo": ["a_pp"] * 3 + ["otro"] * 3,
            "ejercicio": [2024, 2025, 2026] * 2,
            "coef": [0.01, 0.05, 0.04, 0.0, 0.06, -0.01],
            "p_valor": [0.5, 0.01, 0.02, 0.9, 0.01, 0.6],
        }
    )
    s = politica.seguimiento(ev).set_index("grupo")
    assert s.loc["a_pp", "persistente"] and not s.loc["otro", "persistente"]
    assert s.loc["otro", "anios_significativos"] == "2025"
