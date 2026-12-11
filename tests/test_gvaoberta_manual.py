from analysis import agenda
from ingest import gvaoberta_manual as g

TEXTO = (
    "Detalle del convenio: CONVENIO X Conselleria/Organismo: VICEPRESIDENCIA SEGUNDA "
    "Tipo de convenio: Convenio singular Fecha de la firma: 13/04/2021 Fecha de inicio de "
    "vigencia: 13/04/2021 Fecha de finalización de vigencia: 31/12/2021 Objeto: Hacer efectiva "
    "una subvención nominativa. amount-agreement: 200.000,00€ Materias: VIVIENDA Documentos: "
    "Convenio Entidades: Tipo Importe en € Fecha de la firma Entidad Entidad GV VICEPRESIDENCIA "
    "SEGUNDA Entidad externa 200.000,00 13/04/2021 AYUNTAMIENTO DE TEULADA Número de registro: "
    "0889/2021 "
)


def test_convenio_extrae_campos_y_partes():
    c = g.convenio({"id": "1", "detalle_texto": TEXTO, "titulo": "CONVENIO X"})
    assert c["fecha_firma"] == "13/04/2021" and c["fin_vigencia"] == "31/12/2021"
    assert c["importe"] == 200000.0 and c["materias"] == "VIVIENDA"
    assert c["numero_registro"] == "0889/2021"
    assert c["objeto"].startswith("Hacer efectiva")
    p = g.partes(TEXTO)
    assert [x["tipo"] for x in p] == ["gv", "externa"]
    assert p[1] == {"tipo": "externa", "importe": 200000.0, "fecha_firma": "13/04/2021",
                    "entidad": "AYUNTAMIENTO DE TEULADA"}  # fmt: skip


def test_nucleo_de_empresa():
    assert agenda.nucleo("MERCADONA, S.A.") == "MERCADONA"
    assert agenda.nucleo("SERVICIOS VALENCIANOS SL") is None  # solo palabras comunes
    assert agenda.nucleo("GARCIA SL", {"GARCIA"}) is None  # apellido frecuente
    assert "REUNION CON MERCADONA" in agenda.ngramas("Reunión con Mercadona")
