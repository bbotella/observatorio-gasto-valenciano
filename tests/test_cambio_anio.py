"""Simula varios cambios de año sin reloj global, red ni datos reales."""

import datetime as dt
import json

import duckdb
import httpx
import pandas as pd
import polars as pl
import pytest

from analysis import export_site as web
from analysis import partidos, politica, validacion, validacion_contratos
from analysis.indicadores import festivos
from ingest import electoral, gva_ckan, gva_historico, gva_oberta
from pipeline import actualizar, periodos
from warehouse import build


@pytest.mark.parametrize("anio", [2027, 2031])
def test_exporta_en_enero(tmp_path, monkeypatch, anio):
    """El año que empieza sí se exporta. Fechas anteriores a 2019 o futuras no se cuelan."""
    monkeypatch.setattr(web, "OUT", tmp_path)
    with duckdb.connect() as con:
        con.execute(f"CREATE TEMP MACRO current_date() AS DATE '{anio}-01-01'")
        con.execute(f"""
            CREATE TABLE contratos AS
              SELECT y AS id, make_date(y, 1, 1) AS fecha_ref, 'local' AS ambito,
                     'Abierto' AS procedimiento, 2e6 AS importe_adjudicacion_sin_iva,
                     'obras' AS tipo_contrato, 'A' AS organo_nombre, 'A' AS organo_superior,
                     false AS dana, 'obra' AS objeto, 1 AS n_ofertas_max, 'url' AS link,
                     'url' AS url_placsp, '46001' AS administracion, '46001' AS codigo_ine,
                     'licitaciones' AS feed, '1' AS sistema_contratacion_code,
                     'ADJ' AS estado_code, 1 AS n_adjudicatarios
              FROM (VALUES (2018), (2019), ({anio - 1}), ({anio}), ({anio + 1})) AS t(y);
            CREATE VIEW contratos_regcon AS SELECT * FROM contratos;
            CREATE TABLE adjudicaciones AS
              SELECT id AS contrato_id, 'B12345678' AS adjudicatario_nif,
                     'Sociedad' AS adjudicatario_nombre FROM contratos;
            CREATE VIEW adjudicaciones_regcon AS
               SELECT a.*, c.importe_adjudicacion_sin_iva AS importe_atribuible
               FROM adjudicaciones a JOIN contratos c ON c.id=a.contrato_id;
            CREATE TABLE resultados(contrato_id INT, adjudicatario_nif VARCHAR,
                                    importe_sin_iva DOUBLE, adjudicatario_unico BOOLEAN);
            CREATE TABLE riesgo_contratos AS
              SELECT id AS contrato_id, 1.0 AS puntuacion, ['i'] AS indicadores FROM contratos;
            CREATE TABLE alertas_contratos AS SELECT id AS contrato_id, 'i' AS indicador
              FROM contratos;
            CREATE TABLE regia_reuniones AS SELECT id AS id_reunion, fecha_ref AS fecha
              FROM contratos;
            CREATE TABLE regia_grupos AS SELECT id AS id_reunion, 'B12345678' AS nif FROM contratos;
            CREATE TABLE regia_cargos AS SELECT id AS id_reunion, 'cargo' AS cargo FROM contratos;
        """)
        t = web._tablas(con)
        web._exporta_contratos(con, t)
        web._exporta_entidades(con, t)
        web._exporta_contexto(con, t)
        web._exporta_resumen(con, t)

    resumen = json.loads((tmp_path / "resumen.json").read_text())
    for fuente in ("regcon", "placsp", "regia"):
        assert resumen[fuente]["hasta"] == f"{anio}-01-01"
        assert resumen[fuente]["n"] == 3

    def leer(nombre):
        return pl.read_parquet(tmp_path / f"{nombre}.parquet")

    for nombre in ("contratos_anual", "entidad_contratos_anual", "regia_anual"):
        assert set(leer(nombre)["anio"]) == {2019, anio - 1, anio}
    top = leer("contratos_adjudicatarios")
    globales = top.filter(pl.col("anio").is_null(), pl.col("ambito").is_null())
    assert sorted(globales["contratos"]) == [3, 3]
    anual = top.filter(pl.col("anio") == anio, pl.col("ambito") == "local")
    assert sorted(anual["contratos"]) == [1, 1]
    assert anual["importe"].to_list() == [2e6, 2e6]
    assert top.filter(pl.col("anio") == anio + 1).is_empty()
    assert leer("contratos_grandes").height == 6
    assert leer("contratos_grandes").filter(pl.col("anio") == anio).height == 2
    assert leer("regia_cargos")["reuniones"][0] == 3
    assert leer("entidad_adjudicatarios")["contratos"][0] == 3
    assert leer("entidad_contratos_alerta").height == leer("entidad_alertas")["n"][0] == 3


def test_periodo_de_fiscalizacion_solo_de_los_emparejados(tmp_path, monkeypatch):
    fuente = tmp_path / "informes.jsonl"
    monkeypatch.setattr(validacion_contratos, "SEMILLA", fuente)
    monkeypatch.setattr(web, "OUT", tmp_path)
    fuente.write_text(
        "".join(
            json.dumps(
                {
                    "informe": f"informe-{a}",
                    "en_muestra": True,
                    "fiscalizado": "Ajuntament de Xirivella",
                    "tipo_informe": "entidad",
                    "ejercicio": a,
                    "con_incidencia": a == 2030,
                    "tipo_incidencia": ["plazos"] if a == 2030 else [],
                    "expediente": f"EX-{a}",
                }
            )
            + "\n"
            for a in range(2029, 2032)
        )
    )
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE contratos AS SELECT a AS id, 'EX-' || a AS expediente,
                 make_date(a, 1, 1) AS fecha_ref,
                 'Alcaldía del Ayuntamiento de Xirivella' AS organo_nombre, '' AS link
                 FROM range(2029, 2031) t(a);
            CREATE TABLE riesgo_contratos AS SELECT id AS contrato_id, 0.1 AS puntuacion
                 FROM contratos;
            CREATE TABLE alertas_contratos AS SELECT id AS contrato_id, 'plazo_corto' AS indicador
                 FROM contratos WHERE id = 2030;
        """)
        tabla = "validacion_contratos_resumen"
        con.register(tabla, validacion_contratos.calcular(con)[tabla])
        web._exporta_resumen(con, {tabla})
    r = json.loads((tmp_path / "resumen.json").read_text())
    assert r["validacion_contratos"] == {"n": 2, "desde": 2029, "hasta": 2030}


def test_cuentas_pendientes_sin_duplicar_nefis(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "OUT", tmp_path)
    with duckdb.connect() as con:
        con.execute("""
            CREATE TEMP MACRO current_date() AS DATE '2031-02-01';
            CREATE TABLE presupuesto_gva AS
            SELECT 'G001' AS entidad_codigo, 'gasto' AS tipo, 'economica' AS clasificacion,
                   'inicial' AS fase, '1' AS codigo, 1 AS nivel, *
            FROM (VALUES ('gva_nefis_gastos', 2029, 12, 9),
                         ('gva_nefis_gastos', 2030, 12, 10),
                         ('gva_nefis_gastos', 2031, 1, 11),
                         ('gva_nefis_gastos', 2032, 1, 12))
                 AS x(fuente, anio, mes, importe)
        """)
        assert con.execute(web._GVA_CAPITULOS).fetchall()
        con.execute("""INSERT INTO presupuesto_gva VALUES
            ('G001','gasto','economica','inicial','1',1,'sindicatura_cuenta_general',2030,12,100)
        """)
        t = {"presupuesto_gva"}
        web._exporta_presupuestos(con, t)
        web._exporta_resumen(con, t)
        assert pl.read_parquet(tmp_path / "gva_capitulos.parquet")["importe"].to_list() == [
            9,
            100,
            11,
        ]
        assert json.loads((tmp_path / "resumen.json").read_text())["presupuesto_gva"] == {
            "anio": 2031,
            "mes": 1,
            "inicial": 11,
        }
        con.execute("DELETE FROM presupuesto_gva WHERE fuente = 'gva_nefis_gastos'")
        web._exporta_resumen(con, t)
        assert json.loads((tmp_path / "resumen.json").read_text())["presupuesto_gva"] == {
            "anio": 2030,
            "mes": 12,
            "inicial": 100,
        }


def test_matriz_no_descarga_meses_futuros():
    for fecha in (dt.date(2026, 12, 31), dt.date(2027, 1, 1), dt.date(2035, 6, 30)):
        tramos = periodos.matriz_placsp(fecha)["include"]
        assert [x["anio"] for x in tramos] == list(range(2019, fecha.year + 1))
        assert tramos[-1]["hasta"] == fecha.strftime("%Y-%m")
        assert [x["hasta"] for x in tramos[:-1]] == [
            f"{a}-12" for a in periodos.ejercicios_cerrados(fecha)
        ]


def _csv_nefis(anio, mes):
    cab = "ejercicio;ac_mes;cd_org_ent;ds_org_ent_c;cd_sco;ds_eco_sub_c;im_recon\n"
    return cab + (f"{anio};{mes};G001;GVA;G10001;10001-Gastos;200,00\n" if mes else "")


def test_nefis_nuevo_y_cierre_tardio(tmp_path, monkeypatch):
    monkeypatch.setattr(actualizar, "HOY", dt.date(2031, 3, 1))
    monkeypatch.setattr(gva_ckan, "RAW", tmp_path)
    llamadas = []

    def recursos(nombre, *, cache):
        assert not cache
        return pl.DataFrame({"nombre": ["GASTOS", "INGRESOS"], "url": [nombre + x for x in "GI"]})

    def descargar(url, dest, *, overwrite):
        llamadas.append((url, overwrite))
        dest.write_text(_csv_nefis(2030, 12) if overwrite else _csv_nefis(2031, 2))
        return dest

    monkeypatch.setattr(gva_ckan, "recursos", recursos)
    monkeypatch.setattr(gva_ckan, "download", descargar)
    gasto = tmp_path / "ejecucion_gastos_2030.csv"
    gasto.write_text(_csv_nefis(2030, 11))
    (tmp_path / "ejecucion_ingresos_2030.csv").write_text(_csv_nefis(2030, 12))
    actualizar.nefis(False)
    gva_ckan.descargar_ejecucion(2031)
    assert gva_ckan.ultimo_mes(gasto, 2030) == 12
    assert llamadas == [("sec-nefis-visor-2030G", True), ("sec-nefis-visor-2031G", False)]


@pytest.mark.parametrize(
    "nuevo",
    [
        _csv_nefis(2031, None),
        _csv_nefis(2030, 12),
        _csv_nefis(2031, 13),
        _csv_nefis(2031, 2),
        "<html>Disponible próximamente</html>",
    ],
)
def test_nefis_conserva_el_ultimo_csv_bueno(tmp_path, monkeypatch, nuevo):
    monkeypatch.setattr(gva_ckan, "RAW", tmp_path)
    recurso = {"id": "test", "format": "CSV", "name": "GASTOS", "url": "g.csv"}
    monkeypatch.setattr(gva_ckan, "package_show", lambda *a, **k: {"resources": [recurso]})

    def descargar(url, dest, *, overwrite):
        dest.write_text(nuevo)
        return dest

    monkeypatch.setattr(gva_ckan, "download", descargar)
    original = tmp_path / "ejecucion_gastos_2031.csv"
    original.write_text(_csv_nefis(2031, 3))
    with pytest.raises(ValueError):
        gva_ckan.descargar_ejecucion(2031, actualizar=True)
    assert original.read_text() == _csv_nefis(2031, 3)


def test_nefis_sin_recursos_se_puede_reintentar(tmp_path, monkeypatch):
    monkeypatch.setattr(gva_ckan, "RAW", tmp_path)
    monkeypatch.setattr(gva_ckan, "package_show", lambda *a, **k: {"resources": []})
    with pytest.raises(RuntimeError, match="No hay CSV"):
        gva_ckan.descargar_ejecucion(2031)
    assert not list(tmp_path.iterdir())


def test_semilla_conserva_cierres_si_falta_el_ultimo(tmp_path, monkeypatch):
    monkeypatch.setattr(gva_historico, "SEMILLAS", tmp_path)

    def cargar(anios):
        if 2030 in anios:
            raise RuntimeError("no publicado")
        return gva_historico._filas([{"anio": a, "entidad_codigo": "G001"} for a in anios])

    cargar([2028]).write_parquet(tmp_path / "prueba.parquet")
    datos = gva_historico._o_semilla("prueba", cargar, [2028, 2029, 2030])
    assert sorted(datos["anio"]) == [2028, 2029]
    assert sorted(pl.read_parquet(tmp_path / "prueba.parquet")["anio"]) == [2028, 2029]

    def con_error_antiguo(anios):
        if 2028 in anios:
            raise ValueError("cambio de formato")
        return gva_historico._filas([{"anio": a, "entidad_codigo": "G001"} for a in anios])

    datos = gva_historico._o_semilla("prueba", con_error_antiguo, [2028, 2029, 2030])
    assert sorted(datos["anio"]) == [2028, 2029, 2030]


def test_regcon_aun_no_publicado_y_errores(monkeypatch, tmp_path):
    anio = dt.date.today().year
    url = "https://example.org/package_show"
    estado = 404

    def descargar(nombre, *, overwrite):
        if nombre.endswith(str(anio)):
            if estado == 200:
                return []
            httpx.Response(estado, request=httpx.Request("GET", url)).raise_for_status()
        return [nombre]

    monkeypatch.setattr(gva_oberta, "RAW", tmp_path)
    monkeypatch.setattr(gva_oberta, "descargar_dataset", descargar)
    monkeypatch.setattr(gva_oberta, "leer_csv_gva", lambda p: pl.DataFrame({"id": [p]}))
    monkeypatch.setattr(gva_oberta, "normalizar_contratos", lambda x: x)
    datos = gva_oberta.cargar_contratos([anio - 1, anio])
    assert datos["id"].to_list() == [f"eco-gvo-contratos-{anio - 1}"]
    estado = 200
    assert gva_oberta.cargar_contratos([anio - 1, anio]).equals(datos)
    with pytest.raises(RuntimeError, match="no contiene CSV"):
        gva_oberta.cargar_contratos([anio])
    estado = 500
    with pytest.raises(httpx.HTTPStatusError):
        gva_oberta.cargar_contratos([anio - 1, anio])
    estado = 404
    copia = tmp_path / gva_oberta.dataset_contratos(anio) / "contratos.csv"
    copia.parent.mkdir()
    copia.touch()
    with pytest.raises(httpx.HTTPStatusError):
        gva_oberta.cargar_contratos([anio - 1, anio])
    estado = 200
    with pytest.raises(RuntimeError, match="no contiene CSV"):
        gva_oberta.cargar_contratos([anio - 1, anio])


def test_festivos_previstos_y_correcciones(tmp_path):
    ruta = tmp_path / "festivos.yaml"
    ruta.write_text("festivos:\n  2030: [{fecha: '2030-02-11'}]\n")
    fechas = festivos.fechas(ruta, hasta=2031)
    assert [f for f in fechas if f.year == 2030] == [dt.date(2030, 2, 11)]
    assert dt.date(2031, 1, 1) in fechas
    assert festivos.pascua(2031) + dt.timedelta(days=1) in fechas


def test_municipios_dana_sigue_leyendo_bdns_en_2030(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "RAW", tmp_path)
    (tmp_path / "bdns").mkdir()
    (tmp_path / "bdns" / "concesiones_203001.jsonl").write_text(
        json.dumps(
            {
                "beneficiario_nif": "P0000000A",
                "num_convocatoria": 1,
                "importe": 100,
                "convocatoria": "DANA RECONSTRUCCION",
                "fecha_concesion": "2030-01-03",
            }
        )
    )
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE entidades AS SELECT 'P0000000A' nif, '00000' codigo_ine, 'X' nombre"
        )
        build._municipios_dana_bdns(con)
        assert con.execute("SELECT importe FROM municipios_dana_bdns").fetchone() == (100,)


def test_icv_descubre_nueva_legislatura():
    csv = b"cod_ine,noms_mun,comarca,p_2023,p_2027,p_otro\n46001,X,Y,12,13,14\n"
    datos = electoral.leer_partido_gobernante(csv)
    assert datos["legislatura"].to_list() == [2023, 2027]
    assert datos["partido_gobernante"].to_list() == ["PP", "PSOE"]


def test_paneles_no_se_congelan():
    with duckdb.connect() as con:
        con.execute("""
            CREATE TEMP MACRO current_date() AS DATE '2031-01-01';
            CREATE TABLE gobierno_municipal AS
                SELECT '46001' cod_ine, unnest([2019, 2023]) legislatura,
                       false cambio_partido, 'PP' familia_gobernante;
            CREATE TABLE metricas_presupuesto AS
                SELECT '46001' codigo_ine, 2022 anio, 'A' tramo;
            CREATE TABLE municipios_dana (codigo_ine VARCHAR);
            CREATE TABLE control_interno_eell AS
                SELECT '46001' codigo_ine, 2029 ejercicio, 'ayuntamiento' tipo_entidad,
                       true rinde, false aco, false ofp;
            CREATE TABLE contratos AS
                SELECT '46001' codigo_ine, '46001' administracion, 1 id, 'menores' feed,
                       1 n_ofertas_max, 'Abierto' procedimiento, 100 importe_adjudicacion_sin_iva,
                       '1' sistema_contratacion_code, DATE '2031-01-01' fecha_ref;
            CREATE TABLE alertas_contratos (contrato_id INTEGER, indicador VARCHAR);
        """)
        assert politica.panel(con)["ejercicio"].tolist() == [2029]
        assert politica.panel_contratos(con)["ejercicio"].tolist() == [2031]


def test_seguimiento_exige_ejercicios_consecutivos():
    eventos = pd.DataFrame(
        {
            "fuente": "control",
            "resultado": "ofp",
            "grupo": "A",
            "ejercicio": [2026, 2029, 2030],
            "p_valor": 0.01,
            "coef": -1,
        }
    )
    assert not politica.seguimiento(eventos.iloc[:2]).iloc[0].persistente
    assert politica.seguimiento(eventos).iloc[0].persistente


def test_prediccion_amplia_la_prueba_sin_inventar_el_anio_anterior():
    def muestra(anios):
        return pd.DataFrame(
            [
                {
                    "codigo_ine": municipio,
                    "ejercicio": anio,
                    "ofp": municipio % 2,
                    "aco": municipio % 2,
                    **dict.fromkeys([*validacion.CONTROLES, *validacion.INDICADORES], municipio),
                }
                for municipio in range(4)
                for anio in anios
            ]
        ).sample(frac=1, random_state=1)

    for anios, pares in [([2021, 2022, 2030], 0), ([2021, 2022, 2023, 2029, 2030], 8)]:
        pred = validacion.prediccion(muestra(anios))
        assert set(pred.hasta) == {2030}
        prev = pred.modelo == "incidencia_año_anterior"
        assert set(pred[prev].n_prueba) == {pares}
        assert set(pred[~prev].n_prueba) == {4 * (len(anios) - 2)}
        assert set(pred[~prev].n_entrenamiento) == {8}
        if not pares:
            assert pred[prev].auc_prueba.isna().all()


def test_formula_de_partidos_no_extrapola_la_eleccion_de_2023():
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE subvenciones AS
            SELECT make_date(y, 1, 1) fecha_concesion, 'PARTIDO POPULAR' beneficiario_nombre,
                   100 importe, 'SUBSECRETARÍA JUSTICIA' nivel3, NULL nivel2,
                   'FUNCIONAMIENTO' convocatoria FROM (VALUES (2024), (2030)) AS t(y);
            CREATE TABLE sind_electoral_formaciones AS
            SELECT 'PP' formacion, 100 votos, 10 escanos, 2023 eleccion;
        """)
        d = partidos.funcionamiento(con).set_index("anio")
        assert d.loc[2024, "importe_formula"] == pytest.approx(100)
        assert d.loc[2030, "importe"] == 100
        assert pd.isna(d.loc[2030, "importe_formula"])
        assert pd.isna(d.loc[2030, "escanos"])


def test_padron_mantiene_la_base_y_espera_a_las_tres_provincias(monkeypatch):
    from ingest import hacienda_eell as h

    llamadas = []

    def obtener(url, params):
        llamadas.append(params["nult"])
        prov = next(p for p, tabla in h.INE_TABLAS_PADRON.items() if url.endswith(str(tabla)))
        return [
            {
                "MetaData": [
                    {"T3_Variable": "Municipios", "Nombre": "X", "Codigo": prov + "001"},
                    {"T3_Variable": "Sexo", "Codigo": "0"},
                ],
                "Data": [
                    {"Anyo": y, "Valor": 100} for y in ([2030] if prov == "12" else [2030, 2031])
                ],
            }
        ]

    monkeypatch.setattr(h, "get_json", obtener)
    monkeypatch.setattr(h, "ejercicios_cerrados", lambda: range(2019, 2031))
    monkeypatch.setattr(
        h, "dir3_eell", lambda: pl.DataFrame({"dir3": ["L01030015"], "provincia": ["03"]})
    )
    d = h.entidades_cv()
    assert llamadas == [13, 13, 13]
    assert set(d["anio_padron"]) == {2030}
    assert d.height == 3


def test_bienios_muestreo_sin_reclasificar_revision_original():
    from analysis.revision_subvenciones import _anio

    fechas = pd.Series(["2022", "2024", "2025", "2026", "2027", "2028", "2030", None])
    assert list(_anio(fechas)) == [
        "2022-23",
        "2024",
        "2025-26",
        "2025-26",
        "2027-28",
        "2027-28",
        "2029-30",
        "sin fecha",
    ]


def test_primeros_contratos_del_anio_solo_en_algunos_grupos():
    panel = pd.DataFrame(
        [
            {
                "ejercicio": anio,
                "grupo": grupo,
                "tramo": "p",
                "codigo_ine": f"{grupo}{k}",
                "tasa": (k * anio + len(grupo)) % 23 / 23,
            }
            for anio in (2021, 2022, 2023, 2024, 2031)
            for grupo in (*politica.GRUPOS, "sin_cambio")
            if anio < 2031 or grupo in ("a_pp", "sin_cambio")
            for k in range(15)
        ]
    )
    eventos = politica._eventos(panel, "tasa")
    assert set(eventos.loc[eventos.ejercicio == 2031, "grupo"]) == {"a_pp"}
    sin_referencia = panel[(panel.ejercicio != 2031) | (panel.grupo != "sin_cambio")]
    assert 2031 not in set(politica._eventos(sin_referencia, "tasa").ejercicio)


def test_catalogo_de_ayudas_abierto_sin_csv_y_ultimo_cierre(monkeypatch, tmp_path):
    from ingest import gva_subvenciones as g

    hoy = dt.date(2034, 1, 1)
    monkeypatch.setattr(g, "OUT_DIR", tmp_path)

    def pagina(*meses):
        cuerpo = "".join(
            f"""<li class="resource-item"><a title="Ayudas"
            href="https://dadesobertes.gva.es/x/download/gva_{k}-{k}31.csv"></a></li>"""
            for k in meses
        )
        return httpx.Response(
            200, text=f"<ul>{cuerpo}</ul>", request=httpx.Request("GET", "https://example.org")
        )

    monkeypatch.setattr(g, "_get", lambda url: pagina())
    assert g.recursos(2034, hoy) == []
    with pytest.raises(ValueError):
        g.recursos(2033, hoy)
    (tmp_path / "203401.parquet").touch()
    with pytest.raises(ValueError):
        g.recursos(2034, hoy)
    monkeypatch.setattr(g, "_get", lambda url: pagina("203401", "203403"))
    assert [k for k, _ in g.recursos(2034, hoy)] == ["203401"]


def test_pmp_ejercicio_seleccionado_no_es_el_ultimo():
    from lxml import html

    from ingest import municipal

    class Servidor:
        hoy = dt.date(2031, 1, 3)

        def pagina(self, url, params=None):
            anio = "2030" if params is None else params["lista_ejercicios"]
            meses = ["diciembre"] if anio == "2030" else ["enero", "febrero"]
            links = "".join(
                f'<a href="descarga.aspx?ejercicio={anio}&amp;periodo={mes}'
                '&amp;fichero=fichero1"></a>'
                for mes in meses
            )
            return html.fromstring(f"""<select name="lista_ejercicios">
                <option value="2032">2032</option><option value="2031">2031</option>
                <option selected value="2030">2030</option></select>
                <input name="boton_consultar" value="Consultar"/>{links}""")

        def archivo(self, nombre, url, **kwargs):
            return nombre

    assert municipal.pmp(Servidor()) == ["pmp-2031-01.xlsx", "pmp-2030-12.xlsx"]

def test_lider_anual_fuera_de_los_300_primeros_globales(monkeypatch, tmp_path):
    """El filtro debe recalcular la lista a partir del universo, sin cortar antes de tiempo."""
    monkeypatch.setattr(web, "OUT", tmp_path)
    with duckdb.connect() as con:
        con.execute("""
            CREATE TEMP MACRO current_date() AS DATE '2036-02-01';
            CREATE TABLE contratos_regcon AS
            SELECT i AS id, CASE WHEN i=301 THEN DATE '2036-01-02'
                               ELSE DATE '2035-02-02' END AS fecha_ref,
              'autonomica' AS ambito, 'Abierto' AS procedimiento,
              CASE WHEN i=301 THEN 1e6 ELSE 2e6 END AS importe_adjudicacion_sin_iva,
              'prueba' AS tipo_contrato, 'A' AS organo_nombre, 'A' AS organo_superior,
              false AS dana, 'prueba' AS objeto, 3 AS n_ofertas_max, 'url' AS url_placsp
            FROM range(1,302) AS t(i);
            CREATE VIEW adjudicaciones_regcon AS
            SELECT id AS contrato_id, printf('B%08d', id) AS adjudicatario_nif,
                'Sociedad '||id AS adjudicatario_nombre,
                importe_adjudicacion_sin_iva AS importe_atribuible FROM contratos_regcon;
        """)
        web._exporta_contratos(con, web._tablas(con))
    top = pl.read_parquet(tmp_path / "contratos_adjudicatarios.parquet").filter(
        pl.col("ambito").is_null()
    )
    todos = top.filter(pl.col("anio").is_null())
    assert todos.height == 300 and "B00000301" not in todos["nif"]
    assert top.filter(pl.col("anio") == 2036)["nif"].to_list() == ["B00000301"]
