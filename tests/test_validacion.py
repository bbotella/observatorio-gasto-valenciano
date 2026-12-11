import numpy as np
import pandas as pd

from analysis import validacion as v


def _panel(n=400, senal=0.0, seed=1):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame(
        {
            "codigo_ine": [f"{i % 100:05d}" for i in range(n)],
            "ejercicio": rng.choice([2021, 2022, 2023, 2024], n),
            "poblacion": rng.lognormal(8, 1.5, n),
            "contratos": rng.integers(10, 500, n),
        }
    )
    for i in v.INDICADORES:
        d[i] = rng.uniform(0, 0.3, n)
    z = 0.8 * (np.log(d["poblacion"]) - 8) + senal * (d["fraccionamiento"] - 0.15) * 20
    p = 1 / (1 + np.exp(-z))
    d["ofp"] = (rng.uniform(size=n) < p).astype(int)
    d["aco"] = (rng.uniform(size=n) < 0.5).astype(int)
    return v._preparar(d)


def test_sin_senal_el_tamano_basta():
    r = v.prediccion(_panel()).set_index(["etiqueta", "modelo"])["auc_prueba"]
    assert r[("ofp", "solo_tamano")] > 0.7
    assert r[("ofp", "solo_indicadores")] < 0.65


def test_con_senal_los_indicadores_aportan():
    d = _panel(n=2000, senal=1.0)
    u = v.univariante(d).set_index(["etiqueta", "indicador"])["auc"]
    assert u[("ofp", "fraccionamiento")] > 0.6
    r = v.prediccion(d).set_index(["etiqueta", "modelo"])["auc_prueba"]
    assert r[("ofp", "tamano_e_indicadores")] > r[("ofp", "solo_tamano")]
