import pytest

from warehouse.texto import arregla


@pytest.mark.parametrize(
    "mal,bien",
    [
        ("servicio reparaciÃ³n baÃ±os epa", "servicio reparación baños epa"),
        ("MARIA DOLORES GUARINOS VIÃ¿OLES", "MARIA DOLORES GUARINOS VIÑOLES"),
        ("VALNU SERVICIOS DE INGENIER�?A S.L.", "VALNU SERVICIOS DE INGENIERÍA S.L."),
        ("ORQUESTA SINFÃ“NICA VILLENA", "ORQUESTA SINFÓNICA VILLENA"),
        ("FRANCISCO RODRÃ\x8dGUEZ CÃ\x81RCEL", "FRANCISCO RODRÍGUEZ CÁRCEL"),
        (
            "CONVENIO DE COLABORACI�N ENTRE LA CONSELLER�A",
            "CONVENIO DE COLABORACIÓN ENTRE LA CONSELLERÍA",
        ),
        ("L�AUTORITAT DE TRANSPORT DE VAL�NCIA", "L'AUTORITAT DE TRANSPORT DE VALÈNCIA"),
        ("texto correcto: acción", "texto correcto: acción"),
        (None, None),
    ],
)
def test_arregla(mal, bien):
    assert arregla(mal) == bien


def test_perdidas_y_comillas():
    assert arregla("L'objecte d�aquest conveni és regular l�aportació") == (
        "L'objecte d'aquest conveni és regular l'aportació"
    )
    assert arregla("gesti�n p�blica de la C�TEDRA") == "gestión pública de la CÁTEDRA"
    assert arregla("PROGRAMA �DESAFÍO 2018�") == "PROGRAMA «DESAFÍO 2018»"
    assert arregla("JOÃO FRANCISCO") == "JOÃO FRANCISCO"  # portugués correcto: no se toca
