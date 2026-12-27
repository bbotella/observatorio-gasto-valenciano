"""Tests de ingest.hacienda_eell e ingest.gva_ckan sobre fixtures (sin red)."""

from pathlib import Path

import polars as pl
import pytest

from ingest import gva_ckan
from ingest import hacienda_eell as he

FIX = Path(__file__).parent / "fixtures" / "presupuestos"
CHELLA, MORELLA = "46107AA000", "12080AA000"


@pytest.fixture(scope="module")
def liq_tablas():
    return he.cargar_tablas(FIX / "conprel_liquidaciones_2023")


@pytest.fixture(scope="module")
def pre_tablas():
    return he.cargar_tablas(FIX / "conprel_presupuestos_2023")


@pytest.fixture(scope="module")
def liq(liq_tablas):
    return he.normalizar(he.filtrar_provincias(liq_tablas), 2023, "Liquidaciones")


# --------------------------------------------------------------------------- CONPREL


def test_urls():
    u = he.url_access(2023, "Liquidaciones")
    assert "TipoDato=Liquidaciones" in u and "Ejercicio=2023" in u and "TipoPublicacion=Access" in u
    with pytest.raises(ValueError):
        he.url_access(2023, "Otra")


def test_filtro_provincias_excluye_fuera_cv(liq_tablas):
    assert "08019AA000" in liq_tablas["tb_inventario"]["codbdgel"].to_list()
    f = he.filtrar_provincias(liq_tablas)
    assert set(f["tb_inventario"]["codbdgel"].str.slice(0, 2)) <= set(he.PROVINCIAS_CV)
    assert "99999" not in f["tb_economica_cons"]["id"].to_list()
    assert f["tb_cuentasEconomica"].height == liq_tablas["tb_cuentasEconomica"].height


def test_esquema_largo(liq):
    assert liq.columns == he.COLUMNAS
    assert set(liq["entidad_codigo"]) == {CHELLA, MORELLA}
    assert set(liq["provincia"]) == {"46", "12"}
    assert set(liq["anio"]) == {2023}
    assert set(liq["tipo"]) == {"ingreso", "gasto"}
    assert set(liq["clasificacion"]) == {"economica", "programa"}
    assert set(liq["fase"]) <= {"definitivo", "reconocido", "pagado", "pagado_cerrados"}
    assert liq["importe"].null_count() == 0
    assert (liq["importe"] != 0).all()
    assert set(liq["codigo_ine"]) == {"46107", "12080"}
    assert liq["descripcion"].null_count() == 0


def test_programas_solo_gasto_reconocido_con_capitulo(liq):
    prg = liq.filter(pl.col("clasificacion") == "programa")
    assert set(prg["tipo"]) == {"gasto"}
    assert set(prg["fase"]) == {"reconocido"}
    assert prg["capitulo"].null_count() == 0


def test_coherencia_economica_vs_programas(liq):
    """Obligaciones reconocidas: suma de capítulos == suma de áreas de gasto."""
    for ent in (CHELLA, MORELLA):
        g = liq.filter(
            pl.col("entidad_codigo") == ent,
            pl.col("tipo") == "gasto",
            pl.col("fase") == "reconocido",
            pl.col("nivel") == 1,
        )
        eco = g.filter(pl.col("clasificacion") == "economica")["importe"].sum()
        prg = g.filter(pl.col("clasificacion") == "programa")["importe"].sum()
        assert eco > 0
        assert eco == pytest.approx(prg, rel=1e-6)


def test_jerarquia_economica(liq):
    """Los capítulos suman lo mismo que los subconceptos/conceptos hoja (sin doble conteo)."""
    g = liq.filter(
        pl.col("entidad_codigo") == MORELLA,
        pl.col("clasificacion") == "economica",
        pl.col("tipo") == "gasto",
        pl.col("fase") == "reconocido",
    )
    cap = g.filter(pl.col("nivel") == 1)["importe"].sum()
    art = g.filter(pl.col("nivel") == 2)["importe"].sum()
    assert cap == pytest.approx(art, rel=1e-6)


def test_no_consolidado_tiene_entes(liq_tablas):
    df = he.normalizar(he.filtrar_provincias(liq_tablas), 2023, "Liquidaciones", consolidado=False)
    entes = df.filter(pl.col("entidad_codigo") == CHELLA)["ente_codigo"].unique().to_list()
    assert len(entes) >= 2 and CHELLA in entes


def test_presupuestos_fase_inicial(pre_tablas):
    df = he.normalizar(he.filtrar_provincias(pre_tablas), 2023, "Presupuestos")
    assert set(df["fase"]) == {"inicial"}
    assert df["fuente"].unique().to_list() == ["conprel_presupuestos"]
    g = df.filter(
        pl.col("tipo") == "gasto", pl.col("nivel") == 1, pl.col("entidad_codigo") == MORELLA
    )
    assert g.filter(pl.col("clasificacion") == "economica")["importe"].sum() == pytest.approx(
        g.filter(pl.col("clasificacion") == "programa")["importe"].sum(), rel=1e-6
    )


def test_tipo_entidad():
    assert he.tipo_entidad("46250AA000") == "ayuntamiento"
    assert he.tipo_entidad("03000DD000") == "diputacion"
    assert he.tipo_entidad("12008MM000") == "mancomunidad"


# --------------------------------------------------------------------------- GVA


@pytest.fixture(scope="module")
def gva_gastos():
    return gva_ckan.leer_csv_ejecucion(FIX / "gva_ejecucion_gastos_2024_ivaj.csv")


def test_gva_gastos_normalizados(gva_gastos):
    df = gva_ckan.normalizar_ejecucion(gva_gastos, "gasto")
    assert df.columns == gva_ckan.COLUMNAS
    assert set(df["mes"]) == {12}  # por defecto, último mes (acumulado anual)
    assert set(df["entidad_codigo"]) == {"0020"}
    assert set(df["fase"]) <= set(gva_ckan.FASES_GASTO.values())
    assert set(df["clasificacion"]) == {"economica", "programa"}
    assert not df["codigo"].str.starts_with("G").any()
    # ambas vistas suman lo mismo por fase
    tot = (
        df.group_by("clasificacion", "fase")
        .agg(pl.col("importe").sum())
        .pivot("clasificacion", index="fase")
    )
    for row in tot.iter_rows(named=True):
        assert row["economica"] == pytest.approx(row["programa"], rel=1e-9)


def test_gva_mes_explicito(gva_gastos):
    df11 = gva_ckan.normalizar_ejecucion(gva_gastos, "gasto", mes=11)
    df12 = gva_ckan.normalizar_ejecucion(gva_gastos, "gasto", mes=12)

    def rec(d):
        return d.filter(pl.col("clasificacion") == "economica", pl.col("fase") == "reconocido")[
            "importe"
        ].sum()

    assert set(df11["mes"]) == {11}
    assert rec(df12) >= rec(df11)  # acumulado


def test_gva_ingresos():
    df = gva_ckan.normalizar_ejecucion(
        gva_ckan.leer_csv_ejecucion(FIX / "gva_ejecucion_ingresos_2024_ivaj.csv"), "ingreso"
    )
    assert set(df["tipo"]) == {"ingreso"}
    assert set(df["clasificacion"]) == {"economica"}
    assert set(df["fase"]) <= set(gva_ckan.FASES_INGRESO.values())


def test_datastore_paginacion(monkeypatch):
    llamadas = []

    def fake_get_json(url, params=None, cache=True):
        llamadas.append(params["offset"])
        off, lim = params["offset"], params["limit"]
        recs = [{"_id": i, "x": i} for i in range(off, min(off + lim, 5))]
        return {"success": True, "result": {"records": recs, "total": 5}}

    monkeypatch.setattr(gva_ckan, "get_json", fake_get_json)
    df = gva_ckan.datastore_search("abc", limite=2)
    assert df["x"].to_list() == [0, 1, 2, 3, 4]
    assert "_id" not in df.columns
    assert llamadas == [0, 2, 4]


def test_avances_y_prioridad_de_ediciones_definitivas(monkeypatch):
    pagina = b"""<a onclick="DescargarFicheroAccess('2031', 'Liquidaciones')">
        Datos actualizados 30/11/2032</a>
        <a onclick="DescargarFicheroAccess('2032','Presupuestos')">
        Datos actualizados 30/11/2032</a>
        <a onclick="DescargarFicheroAccess()">Consulta definitiva</a>"""
    assert he.avances(pagina) == {
        ("Presupuestos", 2032): "2032-11-30",
        ("Liquidaciones", 2031): "2032-11-30",
    }
    monkeypatch.setattr(he, "get", lambda *args, **kwargs: pagina)
    monkeypatch.setattr(he, "ejercicios_disponibles", lambda tipo: [2030, 2031])
    publicaciones = he.publicaciones()
    assert publicaciones["Liquidaciones", 2031] is None
    assert publicaciones["Presupuestos", 2032] == "2032-11-30"
    with pytest.raises(ValueError, match="formato"):
        he.avances(pagina.replace(b"30/11/2032", b"otra estructura"))


def test_sustituir_avance_sin_perder_una_edicion_valida(monkeypatch, tmp_path, liq_tablas):
    monkeypatch.setattr(he, "RAW", tmp_path)
    llamadas = []

    def obtener(anio, tipo, base):
        llamadas.append(anio)
        destino = base / f"{tipo}{anio}.zip"
        destino.write_bytes(b"fixture")
        return destino

    def procesar(anio, tipo, *, accdb, destino):
        ruta = destino / f"{tipo}{anio}_cv"
        ruta.mkdir()
        (ruta / "_ok").write_text("ok")
        for nombre, tabla in liq_tablas.items():
            tabla.write_parquet(ruta / f"{nombre}.parquet")
        return ruta

    monkeypatch.setattr(he, "descargar_conprel", obtener)
    monkeypatch.setattr(he, "extraer_cv", procesar)
    destino = tmp_path / "Liquidaciones2031_cv"
    assert he.actualizar_edicion(2031, "Liquidaciones", "2032-07-01")
    assert not he.actualizar_edicion(2031, "Liquidaciones", "2032-07-01")
    assert he.actualizar_edicion(2031, "Liquidaciones", "2032-11-30")
    assert he.edicion(destino)["avance"] == "2032-11-30"
    with pytest.raises(ValueError, match="retrocedido"):
        he.actualizar_edicion(2031, "Liquidaciones", "2032-07-01")
    with monkeypatch.context() as m:
        m.setattr(he, "contar_ayuntamientos", lambda *args: 0)
        with pytest.raises(ValueError):
            he.actualizar_edicion(2031, "Liquidaciones", None)
    assert he.edicion(destino)["avance"] == "2032-11-30"
    assert he.actualizar_edicion(2031, "Liquidaciones", None)
    assert he.edicion(destino)["avance"] is None
    assert not he.actualizar_edicion(2031, "Liquidaciones", "2032-12-01")
    assert len(llamadas) == 4


def test_publicar_avances_y_dejar_ausencias_sin_valor(monkeypatch, tmp_path):
    import json

    import duckdb

    from analysis import export_site
    from analysis.portal import publicar

    monkeypatch.setattr(export_site, "OUT", tmp_path)
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE presupuestos_eell(entidad_codigo VARCHAR, anio INTEGER, fase VARCHAR);
            INSERT INTO presupuestos_eell VALUES ('01', 2031, 'reconocido'),
                ('01', 2032, 'inicial'), ('02', 2032, 'inicial');
            CREATE TABLE ediciones_conprel(tipo VARCHAR, anio INTEGER, avance VARCHAR);
            INSERT INTO ediciones_conprel VALUES
                ('Liquidaciones', 2031, '2032-11-30'), ('Presupuestos', 2032, '2032-11-30')
        """)
        export_site._exporta_resumen(con, export_site._tablas(con))

    res = json.loads((tmp_path / "resumen.json").read_text())["eell"]
    assert res["ultima_liquidacion"] == 2031
    assert res["hasta"] == 2032
    assert [e["anio"] for e in res["ediciones"]] == [2032, 2031]
    pl.DataFrame(
        {"ine": ["01", "02"], "d": ["M0,1", "M1,2"], "ancho": 5, "alto": 5, "x": 1, "y": 2}
    ).write_parquet(tmp_path / "municipios_mapa.parquet")
    pl.DataFrame({"codigo_ine": ["01", "02"], "nombre": ["A", "B"]}).write_parquet(
        tmp_path / "eell_entidades.parquet"
    )
    pl.DataFrame(
        {
            "codigo_ine": ["01", "01", "02"],
            "anio": [2031, 2032, 2032],
            "poblacion": [100, 120, 25],
            "reconocido": [1050.0, None, None],
        }
    ).write_parquet(tmp_path / "eell_capitulos.parquet")
    publicar.portada(tmp_path, [{"id": "eell", "estado": "ok", **res}])
    datos = json.loads((tmp_path / "portada.json").read_text())
    assert datos["anio"] == 2031
    assert datos["avance"] == "2032-11-30"
    assert datos["con_datos"] == 1
    assert [m["valor"] for m in datos["municipios"]] == [10.5, None]
