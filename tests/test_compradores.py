"""El perfil de contratación, la unidad DIR3 y la entidad jurídica son conceptos distintos."""

import duckdb
import polars as pl
import pytest

from analysis.portal import compradores as c
from pipeline.periodos import PRIMER_ANIO

NIF = "P0300000G"
DIR3 = "L02000003"
PERFIL = "12345678901234"
AUTONOMIA = "Comunidad Valenciana"


def perfil(numero=PERFIL, nombre="Pleno", comunidad=AUTONOMIA, nif=NIF, dir3=DIR3):
    return [
        numero,
        nombre,
        "ENTIDADES LOCALES",
        comunidad,
        "Diputación",
        nif,
        dir3,
        "",
        "No",
        "Activo",
    ]


def preparar(*filas):
    eell = pl.DataFrame(
        {
            "nif": [NIF],
            "nombre_dir3": ["Diputación de Alicante"],
            "dir3": [DIR3],
            "estado_dir3": ["V"],
        }
    )
    return c.preparar([["", "Fecha de generación:", "02/01/2030"], c.CABECERA, *filas], eell)


def test_no_ubicar_solo_por_dir3_ni_incluir_identificadores_personales():
    r = preparar(
        perfil(),
        perfil("22345678901234", comunidad="Otra", nif="P1200000F"),
        perfil("32345678901234", comunidad="Otra", dir3="L01030018"),
        perfil("42345678901234", nif="00000000T"),
        perfil("52345678901234", nif="B00000000"),
    )
    assert r["fila"].to_list() == [3, 5, 6, 7]
    assert r["nif"].to_list() == [NIF, NIF, None, None]
    assert r["adm"].to_list() == ["DIP03", "DIP03", None, None]
    assert r["contraste"][:2].to_list() == ["Coinciden NIF y DIR3", "DIR3 distinto"]
    assert r.item(1, "perimetro") == "Solo NIF de entidad local"
    assert r.item(0, "corte") == "2030-01-02"
    with pytest.raises(ValueError, match="claves repetidas"):
        preparar(perfil(), perfil())


def test_navegacion_por_dir3_y_entidad_completa_sin_reasignar_el_nif():
    r = preparar(
        perfil(nombre="Pleno de la Diputación de Alicante", nif="P0300000A"),
        perfil("33345678901234", nombre="Consejo de la Diputación de Alicante", nif="P0300000A"),
        perfil("43345678901234", nombre="Pleno de la Diputación de Alicante", nif=""),
        perfil(
            "53345678901234", nombre="Pleno de la Diputación de Alicante", nif="", comunidad="Otra"
        ),
    )
    assert r["adm"].to_list() == ["DIP03", None, "DIP03"]
    assert r["nif"].to_list() == ["P0300000A", "P0300000A", None]
    assert r["nif_oficial"].to_list() == [NIF, None, NIF]


def test_ediciones_con_cambios_y_reaparicion_sin_duplicar():
    igual = perfil("12345678901235", "Presidencia")
    a = preparar(perfil(), igual)
    b = preparar(perfil(nombre="Nueva denominación"), igual)
    h = c.historial(a)
    assert c.historial(a, h).equals(h)
    h = c.historial(b, h)
    assert c.historial(b, h).equals(h)
    assert h.filter(pl.col("plataforma") == PERFIL)["version"].to_list() == [1, 2]
    h = c.historial(preparar(igual).with_columns(corte=pl.lit("2031-02-01")), h)
    assert h.filter("vigente")["primera_vista"].to_list() == ["2030-01-02"]
    with pytest.raises(ValueError, match="retrocedido"):
        c.historial(a, h)
    actual = c.historial(b.with_columns(corte=pl.lit("2031-05-01")), h)
    assert actual.height == 4
    vigente = actual.filter("vigente")
    assert vigente["version"].to_list() == [3, 1]
    assert vigente["primera_vista"].to_list() == ["2031-05-01", "2030-01-02"]


def test_vinculo_explicito_o_par_univoco_nunca_con_nif_en_conflicto():
    with duckdb.connect() as con:
        con.sql(f"""CREATE TABLE contratos AS SELECT
            row_number() over () id, DATE '{PRIMER_ANIO}-01-01' fecha_ref,
            'menores' feed, * FROM (VALUES
            ('{PERFIL}',null,'Otro','{NIF}',100),
            (null,'{DIR3}','Pleno',null,20),
            (null,'{DIR3}','Pleno','P1200000F',40),
            ('{PERFIL}','{DIR3}','Pleno','P1200000F',80),
            ('12345678901231','{DIR3}','Pleno','{NIF}',70),
            (null,'{DIR3}','Otro','{NIF}',60)
            ) AS c(organo_id_plataforma,organo_dir3,organo_nombre,organo_nif,
                importe_adjudicacion_sin_iva)
        """)
        a = c.actividad(con, preparar(perfil()))
        b = c.actividad(con, preparar(perfil(), perfil("12345678901235")))
        cols = ["expedientes", "por_id", "por_dir3", "otro_nombre", "importe"]
        assert a.select(cols).row(0) == (2, 1, 1, 1, 120)
        assert b.select(cols).row(0) == (1, 1, 0, 1, 100)
