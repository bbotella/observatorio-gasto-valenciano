import pandas as pd

from analysis import ciclo_electoral as ce


def test_cuotas_por_anio_electoral():
    df = pd.DataFrame(
        {
            "codigo_ine": ["46001"] * 4,
            # 2022-07 y 2023-01 son del año electoral 2023; 2023-04-10 cae en campaña.
            "f": pd.to_datetime(["2022-07-01", "2023-01-15", "2023-04-10", "2023-06-02"]),
            "importe": [100.0, 200.0, 100.0, 50.0],
            "categoria": ["obras_visibles"] * 4,
        }
    )
    g = ce.cuotas(df)
    r = g[(g.categoria == "obras_visibles") & (g.anio == 2023)].iloc[0]
    assert r.importe == 400 and r.pre == 300 and r.campana == 100
    assert r.cuota_pre == 0.75
    assert set(g[g.anio == 2024].categoria) == {"obras_visibles", "total"}
