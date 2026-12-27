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


def test_banco_canonico():
    assert partidos._banco("BANCO DE SABADELL, S.A.") == "Sabadell"
    assert partidos._banco("CAIXABANK EQUIPMENT FINANCE SAU") is None
    assert partidos._banco("SEGURCAIXA ADESLAS SA") is None
    assert partidos._banco("Caixa Rural la Vall San Isidro") == "Caixalavall"


def test_transferencias_grupos():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE sind_grupos_parlamentarios_resumen AS SELECT * FROM (VALUES
             (2023, 'PSOE', 1000.0, '600'), (2023, 'PP', 1000.0, '"No consta"'))
           t(ejercicio, grupo, subvencion_total, aportacion_partido_cuentas)"""
    )
    c.execute(
        """CREATE TABLE fpp_grupos_parlamentarios AS SELECT * FROM (VALUES
             (2023, 'PSOE', 'total', 1000.0)) t(ejercicio, partido, concepto, importe_periodo)"""
    )
    d = partidos.transferencias_grupos(c).set_index("grupo")
    assert d.loc["PSOE", "cuota_al_partido"] == 0.6
    assert d.loc["PP", "estado"] == "no consta en las cuentas del grupo"


def test_proveedores_separan_vistas_registros_homonimos_y_ejercicios():
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE sind_electoral_entidades AS
            SELECT 2015 eleccion, 'Grupo' formacion, 'proveedor' tipo, 'Imprenta' nombre
            FROM range(2);
            CREATE TABLE tcu_electorales_entidades_133 AS
            SELECT 'generales_2011' proceso, 'Otro' formacion, 'proveedor' tipo,
                   'Empresa sin NIF válido' nombre;
            CREATE TABLE contratos AS SELECT * FROM (VALUES
                ('X', DATE '2022-01-03', 'local', 120),
                ('Y', DATE '2024-01-03', 'local', 180),
                ('Z', DATE '2015-01-03', 'local', 120),
                ('S', DATE '2023-01-03', 'local', 1)
            ) t(id,fecha_ref,ambito,importe_adjudicacion_sin_iva);
            CREATE TABLE adjudicaciones AS SELECT * FROM (VALUES
                ('X', 'A12345678', 'Imprenta, S.A.'),
                ('Y', 'A12345678', 'Imprenta, S.A.'),
                ('Y', 'B54321567', 'Otro participante'),
                ('Z', 'B54321567', 'Imprenta'),
                ('S', 'B00000000', 'Empresa sin NIF válido')
            ) t(contrato_id,adjudicatario_nif,adjudicatario_nombre);
            CREATE VIEW contratos_regcon AS SELECT 'X' id, DATE '2021-11-25' fecha_ref,
              'autonomica' ambito, 290 importe_adjudicacion_sin_iva;
            CREATE VIEW adjudicaciones_regcon AS SELECT 'X' contrato_id,
              'B87654321' adjudicatario_nif, 'IMPRENTA SL' adjudicatario_nombre,
              130 importe_atribuible;
        """)
        df = partidos.proveedores_contratistas(con).set_index("anio")
        assert sorted(df.index) == [2021, 2022, 2024]
        assert set(df["posibles"]) == {2}
        assert set(df["contratos"]) == {1}
        assert df.loc[2021, "registro"] == "REGCON"
        assert df.loc[2021, "nifs_adjudicatario"] == "B87654321"
        assert df.loc[2021, "importe"] == 130
        assert df.loc[2022, "importe"] == 120
        assert df.loc[2024, "sin_importe"] == 1
        assert df["importe"].isna().sum() == 1
        con.execute("DROP VIEW contratos_regcon")
        assert set(partidos.proveedores_contratistas(con)["posibles"]) == {1}
