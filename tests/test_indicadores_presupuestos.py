"""Indicadores presupuestarios: un ayuntamiento atípico entre 25 pares."""

import duckdb

from analysis.indicadores import presupuestos as ip


def test_crecimiento_atipico_y_modificaciones():
    c = duckdb.connect()
    c.execute("CREATE TABLE entidades (codigo_ine VARCHAR, poblacion BIGINT)")
    c.execute(
        """CREATE TABLE presupuestos_eell (entidad_codigo VARCHAR, entidad_nombre VARCHAR,
           provincia VARCHAR, codigo_ine VARCHAR, poblacion BIGINT, anio INT, fase VARCHAR,
           tipo VARCHAR, clasificacion VARCHAR, nivel INT, codigo VARCHAR, importe DOUBLE)"""
    )
    filas = []
    for i in range(25):
        ent = f"46{i:03d}AA000"
        atipico = i == 0
        for anio in (2023, 2024):
            cap2 = 1_000_000 * (3 if atipico and anio == 2024 else 1 + 0.01 * i)
            inicial = 2_000_000
            definitivo = inicial * (2.5 if atipico else 1.1 + 0.005 * i)
            for fase, cod, imp in [
                ("reconocido", "2", cap2),
                ("definitivo", "2", definitivo),
                ("inicial", "2", inicial),
            ]:
                filas.append(
                    (
                        ent,
                        f"M{i}",
                        "46",
                        f"46{i:03d}",
                        3000,
                        anio,
                        fase,
                        "gasto",
                        "economica",
                        1,
                        cod,
                        imp,
                    )
                )
    c.executemany("INSERT INTO presupuestos_eell VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", filas)
    ip.build(c)
    flag = {
        (e, a, i)
        for e, a, i in c.execute(
            "SELECT entidad_codigo, anio, indicador FROM alertas_presupuesto"
        ).fetchall()
    }
    assert ("46000AA000", 2024, "crecimiento_atipico_cap2") in flag
    assert ("46000AA000", 2024, "modificaciones_credito_elevadas") in flag
    # Ningún otro municipio supera el p95 en crecimiento (todos crecen ~0 %).
    assert {e for e, a, i in flag if i == "crecimiento_atipico_cap2"} == {"46000AA000"}
    periodo = c.execute(
        "SELECT DISTINCT periodo FROM metricas_presupuesto WHERE anio = 2024"
    ).fetchone()[0]
    assert periodo == "estudio"
