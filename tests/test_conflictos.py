import duckdb

from analysis import conflictos


def test_clave_persona_ignora_orden_tildes_y_particulas():
    con = duckdb.connect()
    a, b = con.execute(
        f"""SELECT {conflictos._clave_persona("'José Antonio Moreno de la Gómez'")},
                   {conflictos._clave_persona("'MORENO GOMEZ JOSE ANTONIO'")}"""
    ).fetchone()
    assert a == b == "ANTONIO GOMEZ JOSE MORENO"
