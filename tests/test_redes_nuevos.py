import duckdb
import pandas as pd

from analysis import redes


def _con() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("CREATE TABLE cruce_empresas (clave VARCHAR, hoja VARCHAR)")
    con.execute("""INSERT INTO cruce_empresas VALUES
        ('ALFA', 'H1'), ('BETA', 'H2'), ('GAMMA', 'H3')""")
    con.execute("CREATE TABLE redes_grupos (grupo_id INT, tamano_grupo INT, hoja VARCHAR, "
                "empresa VARCHAR)")  # fmt: skip
    con.execute("INSERT INTO redes_grupos VALUES (1, 2, 'H1', 'ALFA SL'), (1, 2, 'H2', 'BETA SL')")
    con.execute("CREATE TABLE adjudicaciones (contrato_id VARCHAR, adjudicatario_nif VARCHAR, "
                "adjudicatario_nombre VARCHAR)")  # fmt: skip
    con.execute("""INSERT INTO adjudicaciones VALUES
        ('c1', 'B1', 'ALFA'), ('c1', 'B2', 'BETA'), ('c2', 'B1', 'ALFA'), ('c2', 'B3', 'GAMMA')""")
    con.execute("CREATE TABLE resultados (contrato_id VARCHAR, lote VARCHAR, "
                "importe_sin_iva DOUBLE, adjudicatario_nif VARCHAR)")  # fmt: skip
    con.execute("""INSERT INTO resultados VALUES
        ('c1', '1', 100, 'B1'), ('c1', '2', 200, 'B2'),
        ('c2', '1', 100, 'B1'), ('c2', '2', 100, 'B3')""")
    con.execute("""CREATE TABLE contratos AS SELECT * FROM (VALUES
        ('c1', 'Órgano', 'Obras', DATE '2025-01-01', 'Obras', 'Abierto', 2, 2, 'http://x'),
        ('c2', 'Órgano', 'Obras', DATE '2025-01-01', 'Obras', 'Abierto', 2, 5, 'http://y'))
        t(id, organo_nombre, objeto, fecha_ref, tipo_contrato, procedimiento, n_lotes,
          n_ofertas_max, link)""")
    return con


def test_lotes_vinculadas(monkeypatch):
    con = _con()
    # clave_empresa: la denominación tal cual
    con.create_function("clave_empresa", lambda s: s, ["VARCHAR"], "VARCHAR")
    monkeypatch.setattr(redes.empresas, "registrar_udf", lambda c: None)
    redes.lotes_vinculadas(con)
    df = con.sql("SELECT * FROM lotes_vinculadas").df()
    # solo c1: dos empresas del grupo; c2 tiene una del grupo y otra ajena
    assert df["licitacion"].tolist() == ["c1"]
    r = df.iloc[0]
    assert r["empresas_del_grupo"] == 2 and r["lotes_del_grupo"] == 2 and r["importe"] == 300
    # dos ofertas como máximo por lote y dos empresas del grupo: competencia aparente
    assert bool(r["solo_ofertas_del_grupo"])


def test_grupos_vacios():
    g = redes.grupos(pd.DataFrame({"hoja_a": [], "hoja_b": []}))
    assert g.empty and list(g.columns) == ["grupo_id", "hoja", "tamano_grupo"]
