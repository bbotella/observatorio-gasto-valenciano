import duckdb

from analysis.export_site import _sin_personas


def _limpia(texto: str) -> str:
    return duckdb.sql(
        f"SELECT {_sin_personas('x')} FROM (SELECT $t AS x)", params={"t": texto}
    ).fetchall()[0][0]


def test_enmascara_nombres_y_dni():
    assert _limpia("proyecto redactado por D. Juan Pérez García en nombre") == (
        "proyecto redactado por [persona] en nombre"
    )
    assert _limpia("fotos de don antonio pérez ruiz") == "fotos de [persona]"
    assert _limpia("titular 12345678Z") == "titular [DNI]"
    assert _limpia("Iglesia de Ntra. Sra. de la Salud") == "Iglesia de Ntra. Sra. de la Salud"
    assert _limpia("Servicio de limpieza") == "Servicio de limpieza"

def test_quita_correos_de_campos_libres():
    assert _limpia("Pedido a contacto+test@example.org de hoy") == "Pedido a [correo] de hoy"
