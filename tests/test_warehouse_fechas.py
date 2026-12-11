import datetime as dt

import duckdb

from warehouse.build import crear_macros


def test_fecha_ok_corrige_anios_de_dos_cifras_y_anula_el_resto():
    con = duckdb.connect()
    crear_macros(con)
    casos = {
        "2024-06-11": dt.date(2024, 6, 11),
        "0024-06-11": dt.date(2024, 6, 11),
        "0019-11-14": dt.date(2019, 11, 14),
        "0205-02-13": None,  # ¿2025? ¿2005?: ambiguo, se anula
        "0001-01-03": None,  # 2001: fuera del periodo plausible
        "1899-12-30": None,
        "1992-08-05": None,  # adjudicación 30 años anterior a la publicación
        "basura": None,
        None: None,
    }
    for entrada, esperado in casos.items():
        assert con.execute("SELECT fecha_ok(?)", [entrada]).fetchone()[0] == esperado, entrada
