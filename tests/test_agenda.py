import pandas as pd

from analysis.agenda import contexto, mencion_dudosa


def test_mencion_dudosa():
    assert mencion_dudosa("Visita obras dragados del Puerto de Dénia", "DRAGADOS")
    assert mencion_dudosa("Reunión con Viajes El Corte Inglés", "EL CORTE INGLES")
    assert mencion_dudosa("Acto de la Cátedra Pfizer", "PFIZER")
    assert not mencion_dudosa("Reunión con DRAGADOS", "DRAGADOS")
    assert not mencion_dudosa("Reunión con El Corte Inglés", "EL CORTE INGLES")


def test_contexto():
    m = pd.DataFrame(
        {
            "procedimiento": ["Negociado sin publicidad", "Emergencia", "Menor", "Menor"],
            "tipo_tramitacion": [None, None, None, None],
            "objeto": ["Suministro de medicamentos", "Obras", "Servicio", "Servicio"],
            "fecha_acto": pd.to_datetime(["2025-01-01", "2024-05-01", "2025-01-01", "2025-01-01"]),
            "titulo": ["Reunión", "Reunión", "Visita a la planta", "Reunión con X"],
        }
    )
    c = contexto(m)
    assert c[0].startswith("Medicamento")
    assert c[1].startswith("Emergencia")
    assert c[2].startswith("Acto institucional")
    assert pd.isna(c[3])
