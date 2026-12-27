import pandas as pd

from analysis import validacion_contratos as v


def _datos():
    filas = []
    for i in range(40):
        frac = i < 10
        filas.append(
            {
                "incidencia": 1 if (i < 8 or i % 3 == 0) else 0,
                "categorias": ["fraccionamiento"] if i < 7 else ["plazos"] if i % 3 == 0 else [],
                "alertas": ["fraccionamiento"] if frac else ["oferta_unica"] if i % 5 == 0 else [],
                "puntuacion": 1.0 if frac else 0.0,
            }
        )
    return pd.DataFrame(filas)


def test_categoria_relacionada_con_su_alerta():
    c = v.por_categoria(_datos())
    f = c[(c["categoria_sindicatura"] == "fraccionamiento") & (c["alerta"] == "fraccionamiento")]
    assert len(f) == 1 and f["n_ambas"].iloc[0] == 7 and f["p_fisher"].iloc[0] < 0.01


def test_por_indicador_calcula_tasas():
    d = v.por_indicador(_datos()).set_index("indicador")
    assert d.loc["fraccionamiento", "n_con_alerta"] == 10
    assert (
        d.loc["fraccionamiento", "incidencia_con_alerta"]
        > d.loc["fraccionamiento", "incidencia_sin_alerta"]
    )


def test_intervalos_y_ajuste_multiple():
    resultado = v.por_indicador(_datos())
    assert (resultado.n_con_alerta + resultado.n_sin_alerta == len(_datos())).all()
    assert (resultado.inferior <= resultado.incidencia_con_alerta).all()
    assert (resultado.superior >= resultado.incidencia_con_alerta).all()
    assert (resultado.q_bh >= resultado.p_fisher).all()
    assert (resultado.q_bh <= 1).all()
