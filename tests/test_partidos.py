import duckdb

from analysis import partidos


def _con():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE sind_electoral_formaciones AS SELECT * FROM (VALUES
             (2023, 'PP', 100, 2, 1000.0, 800.0, 300.0, 900.0, FALSE),
             (2023, 'CS', 10, 0, 0.0, 0.0, 150.0, 170.0, NULL))
           t(eleccion, formacion, votos, escanos, subvencion_maxima_eur,
             importe_subvencionable_eur, anticipo_eur, gastos_declarados_eur,
             propuesta_reduccion)"""
    )
    c.execute(
        """CREATE TABLE subvenciones AS SELECT * FROM (VALUES
             (DATE '2023-05-01', 'PARTIDO POPULAR', 'G28570927', 'SUBVENCION GASTOS ELECTORALES',
              300.0, NULL, 'SUBSECRETARÍA - CONSELLERIA DE JUSTICIA', 'GVA'),
             (DATE '2024-03-01', 'PARTIDO POPULAR', 'G28570927',
              'LIQUIDACIÓN SUBVENCION GASTOS ELECTORALES', 500.0, NULL,
              'SUBSECRETARÍA - CONSELLERIA DE JUSTICIA', 'GVA'),
             (DATE '2023-05-01', 'CIUDADANOS-PARTIDO DE LA CIUDADANIA', 'G64283310',
              'SUBVENCION GASTOS ELECTORALES', 150.0, NULL,
              'SUBSECRETARÍA - CONSELLERIA DE JUSTICIA', 'GVA'),
             (DATE '2022-02-01', 'GRUPO MUNICIPAL POPULAR', 'G28570927', 'DOTACION GRUPOS',
              1000.0, NULL, 'AYUNTAMIENTO DE X', '03079'))
           t(fecha_concesion, beneficiario_nombre, beneficiario_nif, convocatoria, importe,
             nivel3, nivel2, administracion)"""
    )
    c.execute(
        """CREATE TABLE partidos_registro_partidos AS
           SELECT * FROM (VALUES ('PP', 'G28570927'), ('Cs', 'G64283310')) t(siglas, nif)"""
    )
    return c


def test_anticipo_sin_derecho_y_liquidacion():
    d = partidos.subvencion_electoral(_con()).set_index("formacion")
    assert d.loc["PP", "concedido_bdns"] == 800 and d.loc["PP", "anticipo_a_devolver"] == 0
    assert d.loc["CS", "anticipo_a_devolver"] == 150


def test_dotacion_al_nif_del_partido():
    d = partidos.grupos_nif_partido(_con())
    assert d[["administracion", "partido", "importe"]].values.tolist() == [["03079", "PP", 1000.0]]
