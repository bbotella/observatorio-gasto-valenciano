"""Casos de control reproducibles con datos ficticios y ejercicios futuros."""

import datetime as dt
import json

import duckdb
import polars as pl
import pytest

from analysis.portal import canales, compras, control, perfiles, planes, regimenes, valencia
from ingest import semilla_fiscalizacion


def test_la_413_retiene_liquidaciones_y_trimestres_al_avanzar_la_ventana(tmp_path):
    def saldos(serie):
        return pl.DataFrame(serie, schema=["anio", "trimestre", "euros"], orient="row")

    previa = saldos([(2030, 4, 1), (2030, 0, 2), (2031, 1, 3)])
    previa.write_parquet(tmp_path / "saldo.parquet")
    datos = {"saldo": saldos([(2030, 0, 4), (2031, 1, 3), (2031, 2, 5)])}
    estado = {"tablas": {"saldo": control.cobertura(previa)}}
    assert control.recuperar_saldos(tmp_path, datos, estado) == {"saldo": 1}
    assert datos["saldo"]["euros"].to_list() == [1, 4, 3, 5]
    for incompleta in [
        [(2030, 4, 1)],
        [(2030, 0, 2), (2031, 1, 3)],
        [(2032, 0, 4)],
    ]:
        with pytest.raises(control.PerdidaCobertura):
            control.recuperar_saldos(tmp_path, {"saldo": saldos(incompleta)}, estado)


def test_dos_zips_una_version_y_precedencia_de_la_baja():
    t = dt.datetime.fromisoformat("2030-01-01T10:00:00+01:00")
    otro = t + dt.timedelta(hours=1)
    antiguo = {"link": None, "euros": 0}
    actual = {"link": "url", "euros": 1}
    activos, bajas = canales.consolidar(
        [
            ("c/1", t, False, antiguo),
            ("c/1", t, False, actual),
            ("c/2", t, True, None),
            ("c/2", t, False, actual),
            ("c/3", t, True, None),
            ("c/3", otro, False, actual),
            ("c/4", otro, False, None),
            ("c/4", t, False, antiguo),
        ]
    )
    assert bajas == {2030: 1}
    assert activos.sort("id").select("id", "link", "versiones", "repuesto").rows() == [
        ("1", "url", 1, False),
        ("3", "url", 1, True),
    ]


def test_encargos_el_mismo_anuncio_puede_ser_candidato_en_dos_filas():
    df = pl.DataFrame(
        {
            "anio": [2030, 2030],
            "referencia": ["a", "b"],
            "euros": [15, 15],
            "fecha": ["2030-05-01"] * 2,
            "medio": ["MEDIO"] * 2,
        }
    )
    emp = df.head(1).with_columns(
        id=pl.lit("5"), organo_nif=pl.lit("P0300000G"), link=pl.lit("url")
    )
    assert canales.alicante(df, emp)["compartido"].all()
    varios = canales.alicante(df, pl.concat([emp, emp.with_columns(id=pl.lit("6"))]))
    assert varios["id"].null_count() == 2 and varios["candidatos"].to_list() == [2, 2]


def test_importes_en_centimos_no_convierten_celdas_ocultas_en_cero(tmp_path):
    archivo = tmp_path / "ejecucion.csv"
    cab = (
        "Fecha;Aplicación presupuestaria;Cred. iniciales;Modificaciones;Cred. definitivos;"
        "Gastos comprometidos;Ob. rec. netas;Pagos;Ob. pend. pago 31/12\n"
    )
    lineas = (
        "31/01/2030;AA 34 200;1.234,56;-34,56;####;640;50;####;20\n"
        "31/01/2030;AA 34 201;20;0;20;10;10;10;0\n"
        "28/02/2030;AA 34 200;1.234,56;-34,56;1200;650;55;40;15\n"
    )
    archivo.write_text(cab + lineas, encoding="cp1252")
    df = valencia.ejecucion(archivo).sort("mes")
    assert df.select("definitivo", "efectivo", "calculados", "incompletos").rows() == [
        (1220, None, 1, 1),
        (1200, 40, 0, 0),
    ]
    archivo.write_text(cab + lineas.replace("40;15", "40;16"), encoding="cp1252")
    with pytest.raises(ValueError, match="obligaciones"):
        valencia.ejecucion(archivo)


def test_no_comparar_si_cambia_el_iva_o_hay_varios_lotes():
    datos = pl.DataFrame(
        {
            "perfil": ["formalizados"] * 5,
            "referencia": ["1/2030", "2/2030", "2/2030", "3/2030", "4/2030"],
            "anio": [2030] * 5,
            "libro": ["a"] * 5,
            "fila": range(5),
            "euros": [10.0] * 5,
            "con_iva": [12.0] * 5,
            "base": ["Con IVA", "Sin IVA", "Sin IVA", None, "Sin IVA"],
        }
    )
    with duckdb.connect() as con:
        con.execute("""CREATE TABLE contratos AS SELECT 'P4624600E' organo_nif,
            NULL::VARCHAR organo_dir3, NULL::VARCHAR organo_nombre, 0 n_lotes, 1 n_adjudicatarios,
            'ADJ' estado_code,'general' feed, x::VARCHAR || '/2030' expediente, 'url' link,
            11 importe_adjudicacion_sin_iva,12 importe_adjudicacion_con_iva,1 n_ofertas_max
            FROM range(1,5) AS v(x)""")
        f = perfiles.cruzar(con, datos, datos.clear()).sort("fila")
    assert f.select("diferencia", "contraste").rows() == [
        (0, "Coincide"),
        (None, "Varias filas"),
        (None, "Varias filas"),
        (None, "Solo referencia"),
        (-1, "Distinto importe"),
    ]


def test_compras_el_indice_vivo_puede_cambiar_de_fase():
    def ficha(fase, dia):
        return pl.DataFrame(
            {"fase": [fase], "enlace": ["a"], "primera": [dia], "ultima": [dia], "actual": [True]}
        )

    a = ficha("Licitación", "2030-01-01")
    b = ficha("Ejecución", "2030-03-01")
    f = compras.historico(b, a)
    assert f.height == 2 and f["actual"].sum() == 1
    r = compras.historico(ficha("Licitación", "2030-06-02"), f)
    assert r.filter(pl.col("actual")).item(0, "primera") == "2030-01-01"
    with pytest.raises(control.PerdidaCobertura):
        control.comprobar(control.cobertura(f), control.cobertura(r), "compras_sanidad")


def test_regimenes_solo_publican_personas_juridicas_y_validan_paginacion(tmp_path):
    def fila(i, nombre):
        return dict(
            codConcesion=f"GE{i}",
            fechaConcesion="2030-01-01",
            beneficiario=nombre,
            numeroConvocatoria=1234,
            convocante="Ciudad",
            importe=204,
            ayudaEquivalente=15,
        )

    fs = [
        fila(1, "12345678X Particular"),
        fila(2, "A12345678 Empresa SA"),
        fila(3, "B00000000 Sin datos"),
    ]
    a = tmp_path / "reg-minimis-L01-000.json"
    res = dict(number=0, totalElements=3, numberOfElements=3, content=fs, last=True)
    a.write_text(json.dumps(res))
    d = regimenes.concesiones([a], "minimis")
    assert d["minimis"].select("nif", "nominal", "equivalente").rows() == [("A12345678", 204, 15)]
    assert d["minimis_resumen"].item(0, "apuntes") == 3
    a.write_text(json.dumps(dict(res, last=False, totalElements=4)))
    with pytest.raises(ValueError, match="incompleta"):
        regimenes.concesiones([a], "minimis")
    a.write_text(json.dumps(dict(res, content=[*fs[:2], fs[1]])))
    with pytest.raises(ValueError, match="identificador"):
        regimenes.concesiones([a], "minimis")


def test_regimen_marca_solo_con_cuatro_claves_exactas_y_sin_duplicados():
    datos = pl.DataFrame(
        {
            "nif": ["B12345678"] * 4,
            "anio": [2030] * 4,
            "bdns": ["1", "2", "3", "4"],
            "codigo": ["GE1", "GE2", "GE3", "GE4"],
            "fecha": ["2030-01-01"] * 4,
        }
    )
    with duckdb.connect() as con:
        con.execute("""CREATE TABLE _portal_regimenes(codigo VARCHAR PRIMARY KEY, marca VARCHAR);
           CREATE TABLE _portal_bdns AS SELECT 'B12345678' nif, identificador,
              referencia, fecha::DATE fecha
           FROM (VALUES ('GE1','1','2030-01-01'),('GE2','2','2030-01-02'),('GE3','0','2030-01-01'),
                   ('GE4','4','2030-01-01'),('GE4','4','2030-01-01'))
                v(identificador, referencia, fecha)
           """)
        f = regimenes.contrastar(con, {"minimis": datos, "ayudasestado": datos.clear()})
        assert con.sql("select * from _portal_regimenes").fetchall() == [("GE1", "De minimis")]
        assert f.sort("codigo")["publicaciones"].to_list() == [1, None, None, 2]


def test_infodana_exige_un_solo_corte_y_cuadre_de_todas_las_partidas(tmp_path):
    a = tmp_path / "infodana-total.json"
    p = tmp_path / "infodana-municipios.json"
    a.write_text('{"count":2}')
    r = dict(
        ine_txt="46001",
        fecha=1893456000000,
        inversion=7,
        n11=1,
        **{f"n{i}": 1 for i in range(1, 8)},
    )

    def leer(**cambios):
        p.write_text(
            json.dumps(
                {
                    "features": [
                        {"attributes": r},
                        {"attributes": dict(r, ine_txt="46000", municipio="Diputación", **cambios)},
                    ]
                }
            )
        )
        return planes.infodana([a, p], {"46001"})

    df = leer()
    assert df["adm"].to_list() == ["46001", "DIP46"]
    assert control.cobertura(df)["hasta"] == "2030-01-01"
    for cambio in [dict(fecha=1902456000000), dict(inversion=8), dict(n11=0)]:
        with pytest.raises(ValueError):
            leer(**cambio)
    a.write_text('{"count":3}')
    with pytest.raises(ValueError, match="parcial"):
        leer()


def test_fiscalizacion_no_reemplaza_informe_con_extraccion_incompleta():
    previo = [{"informe": "A"}] * 20 + [{"informe": "B"}]
    with pytest.raises(ValueError):
        semilla_fiscalizacion._cobertura(previo[:-1], previo)


def test_dir3_de_un_organismo_sin_nif_exige_nombre_y_correspondencia_univoca():
    datos = pl.DataFrame(
        {
            "perfil": "menores",
            "referencia": [str(i) for i in range(1, 9)],
            "anio": 2031,
            "libro": "f",
            "fila": range(1, 9),
            "euros": 10.0,
            "con_iva": 12.1,
            "base": "Sin IVA",
        }
    )
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE contratos AS SELECT 'menores' feed,'RES' estado_code,'url' link,
                 1 n_ofertas_max,1 n_adjudicatarios,12.1 importe_adjudicacion_con_iva,*
            FROM (VALUES
                ('1','P0300000G','L01','Presidencia',10.05,0),
                ('2',NULL,'L01','Presidencia',9.99,0),
                ('3',NULL,'L01','Instituto',11.00,0),
                ('4','P0000001A','L01','Presidencia',10.0,0),
                ('5','P0300000G','L02','Pleno',10.00,1),
                ('6',NULL,'L02','Pleno',10.00,0),
                ('7',NULL,'L02','Consejo',10.00,0),
                ('8','P0300000G','L02','Pleno',10.06,2)
            ) t(expediente,organo_nif,organo_dir3,organo_nombre,
                importe_adjudicacion_sin_iva,n_lotes)
        """)
        f = perfiles.cruzar(con, datos.clear(), datos).sort("fila")
    assert f["identificacion"].to_list() == [
        "NIF",
        None,
        None,
        None,
        "NIF",
        "DIR3 y órgano",
        None,
        "NIF",
    ]
    assert f["contraste"].to_list() == [
        "Hasta 5 céntimos",
        "Sin cruce exacto",
        "Sin cruce exacto",
        "Sin cruce exacto",
        "Coincide",
        "Coincide",
        "Sin cruce exacto",
        "Varios lotes o adjudicatarios",
    ]
    assert f.item(7, "diferencia") is None
