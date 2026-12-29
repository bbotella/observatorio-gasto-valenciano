import duckdb

from analysis import agenda
from analysis.export_site import consulta_convenios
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


def test_desglose_convenio_omite_importes_ausentes_sin_duplicar_totales():
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE convenios_gva AS
            SELECT '34' AS id, '123' AS numero_registro, DATE '2030-12-01' AS fecha_firma,
                   NULL AS fin_vigencia, 'General' AS tipo, 'Sanidad' AS conselleria,
                   'Universidad' AS entidad_externa, 'Título' AS titulo, 'Objeto' AS objeto,
                   300.0 AS importe, 'Materia' AS materias
        """)
        con.execute("""
            CREATE TABLE convenios_gva_partes AS
            SELECT * FROM (VALUES
                ('34','gv',100.0), ('34','gv',NULL), ('34','externa',0.0),
                ('8','gv',40.0)
            ) p(id,tipo,importe)
        """)

        def datos(partes):
            return con.execute(
                "SELECT importe,partes,informadas,parte_gva,parte_externa FROM ("
                + consulta_convenios(partes)
                + ")"
            ).fetchall()

        assert datos(False) == [(300, None, None, None, None)]
        assert datos(True) == [(300, 3, 2, None, 0)]
        con.execute("UPDATE convenios_gva_partes SET importe=200 WHERE importe IS NULL")
        assert datos(True) == [(300, 3, 3, 300, 0)]
