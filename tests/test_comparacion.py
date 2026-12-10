"""Comparación línea base vs. estudio sobre datos sintéticos."""

import duckdb
import pytest

from analysis import comparacion as cmp


def test_benjamini_hochberg():
    q = cmp.benjamini_hochberg([0.01, 0.04, None, 0.03])
    assert q[2] is None
    assert q[0] == pytest.approx(0.03)
    assert q[1] == pytest.approx(0.04) and q[3] == pytest.approx(0.04)


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE contratos (id VARCHAR, feed VARCHAR, organo_id VARCHAR,
           organo_nombre VARCHAR, administracion VARCHAR, ambito VARCHAR, provincia VARCHAR,
           procedimiento VARCHAR, tramitacion_code VARCHAR, n_ofertas_max INT,
           importe_adjudicacion_sin_iva DOUBLE, fecha_ref DATE)"""
    )
    c.execute(
        """CREATE TABLE adjudicaciones (contrato_id VARCHAR, adjudicatario_nombre VARCHAR,
           adjudicatario_nif VARCHAR)"""
    )
    filas, adj = [], []
    for org, unicas_base, unicas_est in (("A", 2, 15), ("B", 5, 5)):
        for periodo, fecha, unicas in (
            ("b", "2021-03-01", unicas_base),
            ("e", "2024-03-01", unicas_est),
        ):
            for i in range(20):
                cid = f"{org}{periodo}{i}"
                filas.append(
                    (
                        cid,
                        "licitaciones",
                        org,
                        f"Órgano {org}",
                        "GVA",
                        "autonomica",
                        "Valencia",
                        "Abierto",
                        "1",
                        1 if i < unicas else 3,
                        10000.0,
                        fecha,
                    )
                )
                # En A, el proveedor X gana la mitad del importe solo en el estudio.
                nif = "X" if (org == "A" and periodo == "e" and i < 10) else f"N{org}{periodo}{i}"
                adj.append((cid, nif, nif))
    c.executemany("INSERT INTO contratos VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", filas)
    c.executemany("INSERT INTO adjudicaciones VALUES (?,?,?)", adj)
    cmp.build(c)
    return c


def test_cambio_significativo_solo_en_A(con):
    r = dict(
        con.execute(
            """SELECT organo_id, q_valor FROM cambios_organos
               WHERE metrica = 'oferta_unica'"""
        ).fetchall()
    )
    assert r["A"] < 0.001
    assert r["B"] == pytest.approx(1.0)


def test_proveedor_emergente(con):
    r = con.execute(
        "SELECT organo_id, nif, cuota_base, cuota_estudio FROM proveedores_emergentes"
    ).fetchall()
    assert r == [("A", "X", 0.0, 0.5)]


def test_serie_mensual(con):
    r = con.execute(
        "SELECT mes::VARCHAR, round(tasa_oferta_unica, 3) FROM serie_mensual ORDER BY 1"
    ).fetchall()
    assert r == [("2021-03-01", round(7 / 40, 3)), ("2024-03-01", round(20 / 40, 3))]
