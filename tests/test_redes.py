import pandas as pd

from analysis import redes


def test_grupos_son_componentes_conexas():
    aristas = pd.DataFrame({"hoja_a": ["A", "B", "X"], "hoja_b": ["B", "C", "Y"]})
    g = redes.grupos(aristas).set_index("hoja")
    assert g.loc["A", "grupo_id"] == g.loc["C", "grupo_id"] != g.loc["X", "grupo_id"]
    assert g.loc["A", "tamano_grupo"] == 3 and g.loc["Y", "tamano_grupo"] == 2
