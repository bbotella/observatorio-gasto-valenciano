import pandas as pd

from analysis import redes


def test_grupos_son_componentes_conexas():
    aristas = pd.DataFrame({"hoja_a": ["A", "B", "X"], "hoja_b": ["B", "C", "Y"]})
    g = redes.grupos(aristas).set_index("hoja")
    assert g.loc["A", "grupo_id"] == g.loc["C", "grupo_id"] != g.loc["X", "grupo_id"]
    assert g.loc["A", "tamano_grupo"] == 3 and g.loc["Y", "tamano_grupo"] == 2


def test_concentrado_vinculadas_v4():
    base = {"fuente": "placsp", "organo_id": "o", "grupo_id": 1, "tipo_contrato": "Servicios",
            "umbral": 15000.0}  # fmt: skip
    menores = pd.DataFrame(
        [
            # grupo 1: dos contratos en 20 días que suman el umbral -> concentrado
            {**base, "contrato_id": "a", "fecha": "2024-01-01", "importe": 8000.0,
             "objeto": "limpieza colegio"},
            {**base, "contrato_id": "b", "fecha": "2024-01-20", "importe": 8000.0,
             "objeto": "reparación tejado"},
            # grupo 2: compras dispersas de objetos distintos -> no concentrado
            {**base, "grupo_id": 2, "contrato_id": "c", "fecha": "2024-01-01", "importe": 6000.0,
             "objeto": "suministro papel oficina"},
            {**base, "grupo_id": 2, "contrato_id": "d", "fecha": "2024-06-01", "importe": 5000.0,
             "objeto": "mantenimiento ascensores"},
            {**base, "grupo_id": 2, "contrato_id": "e", "fecha": "2024-11-01", "importe": 5000.0,
             "objeto": "publicidad institucional radio"},
        ]
    )  # fmt: skip
    alertas = menores[menores["contrato_id"].isin(["b", "e"])]
    conc = redes.concentrado_vinculadas(alertas, menores)
    assert conc == {("placsp", "b")}
