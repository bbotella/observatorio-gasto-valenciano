"""Diferencias en diferencias del análisis de cambio de gobierno (datos sintéticos)."""

import numpy as np
import pandas as pd

from analysis import politica


def test_did_recupera_efecto():
    rng = np.random.default_rng(0)
    filas = []
    grupos = ["a_pp"] * 60 + ["desde_pp"] * 30 + ["otro_cambio"] * 30 + ["sin_cambio"] * 200
    for i, g in enumerate(grupos):
        base = rng.uniform(0.1, 0.6)
        for a in range(2019, 2025):
            p = base + 0.02 * (a - 2019) + (0.3 if g == "a_pp" and a >= 2023 else 0)
            filas.append(
                {"codigo_ine": f"{i:05d}", "ejercicio": a, "grupo": g,
                 "tramo": "a" if i % 2 else "b", "dana": int(i % 7 == 0),
                 "aco": int(rng.uniform() < p), "ofp": 0}
            )  # fmt: skip
    df = pd.DataFrame(filas)
    r = politica._did(df, "aco", 2023).set_index("termino")
    assert 0.2 < r.loc["post_a_pp", "coef"] < 0.4
    assert r.loc["post_a_pp", "p_valor"] < 0.001
    assert abs(r.loc["post_otro_cambio", "coef"]) < 0.12
    ev = politica._eventos(df, "aco")
    assert ev["ee"].notna().all()
