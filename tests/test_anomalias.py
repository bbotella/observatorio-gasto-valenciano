import numpy as np
import pandas as pd

from analysis import anomalias as a


def test_benford_conforme_y_no_conforme():
    rng = np.random.default_rng(1)
    # importes que siguen Benford: 10^U(1, 6)
    buenos = pd.Series(10 ** rng.uniform(1, 6, 3000))
    mad_b, _ = a.mad_benford(buenos)
    assert a.p_valor_mad(mad_b, len(buenos), 500) > 0.01
    # importes redondos concentrados en 30.000 y 40.000
    malos = pd.Series(rng.choice([30000, 40000, 12345], 3000))
    mad_m, dif = a.mad_benford(malos)
    assert a.p_valor_mad(mad_m, len(malos), 500) < 0.001
    assert dif.idxmax() in (30, 40)


def test_z_robusta_marca_extremos():
    z = a._z_robusta(pd.Series([1, 2, 2, 3, 2, 1, 100.0]))
    assert z.iloc[-1] > 3 and abs(z.iloc[0]) < 3
