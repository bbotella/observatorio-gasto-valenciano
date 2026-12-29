"""Defensas del catálogo ampliado. Todas las pruebas usan datos sintéticos."""

import datetime as dt
import gzip

import duckdb
import polars as pl
import pytest

from analysis.portal import control, estudios, fondos, identidad, publicar, servicios, tesoreria
from analysis.portal.catalogo import Fuente
from ingest import municipal, placsp_bulk
from ingest import tesoreria as pagos


def test_referencias_de_personas_y_canales_de_contacto():
    with pytest.raises(ValueError):
        control.limpiar(pl.DataFrame({"nif": ["12345678X"]}))
    with pytest.raises(ValueError):
        control.limpiar(pl.DataFrame({"factura": ["ABC"]}))
    f = control.limpiar(
        pl.DataFrame(
            {"nif": ["B12345678"], "texto": ["A · X1234567Z / 12345678T / algo@example.org"]}
        )
    )
    assert f.item(0, "texto") == "A · [omitido] / [omitido] / [omitido]"
    assert f.item(0, "nif") == "B12345678"


def test_no_asigna_terceros_con_varios_nif_ni_suprime_forma_social():
    f = identidad.con_nombre(
        pl.DataFrame(
            {
                "nombre": ["COMPAÑÍA S.A.", "Compañia SA", "Compania SL", "Tercero protegido"],
                "nif": ["B12345678", "A12345678", "B11111111", "P22222222"],
            }
        )
    )
    vinculos = identidad.directorio_univoco(f)
    t = tesoreria.vincular(pl.DataFrame({"tercero": ["Compañía SA", "COMPAÑÍA S.L."]}), vinculos)
    assert t["nif"].to_list() == [None, "B11111111"]


def test_ue_valor_repetido_solo_una_vez_y_versiones_no_comparables():
    with duckdb.connect() as con:
        con.execute("""CREATE TABLE subvenciones_gva AS
          SELECT * FROM (VALUES
          ('1212', DATE '2031-02-02', 'X', 700, 10),
          ('1212', DATE '2031-02-03', 'X', 700, 15),
          ('1234', DATE '2031-02-02', 'X', 700, 10),
          ('1234', DATE '2031-02-20', 'X', 900, 12)
          ) v(cod_bdns,fecha_concesion,conselleria,financiacion_ue,importe)""")
        reales = estudios.europeas(con)
    assert reales["financiacion"].to_list() == [700, None]
    assert reales["concedido"].to_list() == [25, 22]
    assert reales["versiones"].to_list() == [1, 2]


def test_fcm_no_acusa_falta_si_no_se_publica_la_convocatoria():
    assert fondos.contraste(10, 10, None, False) == "Coinciden anexo y BDNS"
    assert fondos.contraste(10, 10, None) == "Sin fila en GVA"
    assert fondos.contraste(10, None, None) == "Sin fila en ambos registros"
    assert fondos.contraste(10, 10, 9) == "Cuantías distintas"


def test_senales_robustas_solo_con_pares_y_variabilidad():
    f = pl.DataFrame(
        {"ine": [str(i) for i in range(20)], "por_habitante": [*range(40, 59), 200]}
    ).with_columns(
        anio=2031,
        programa=1,
        servicio=pl.lit("Alumbrado"),
        gestion=pl.lit("Directa"),
        tramo=pl.lit("b"),
    )
    r = servicios.comparar(f)
    assert r.filter(pl.col("destaca"))["ine"].to_list() == ["19"]
    assert servicios.comparar(f.tail(10))["muestra"].count() == 0
    sin_dispersion = f.with_columns(
        pl.when(pl.col("ine") != "19").then(2).otherwise(200).alias("por_habitante")
    )
    assert not servicios.comparar(sin_dispersion)["destaca"].any()


def test_factura_con_varias_lineas_no_se_cuenta_varias_veces():
    pagos = pl.DataFrame(
        {"centimos": [100_000, 100_000, 200_000, 200_000], "factura": ["a", "a", "b", "c"]}
    ).with_columns(
        anio=2031,
        mes=1,
        centro=2,
        seccion=3,
        caja=4,
        organo=5,
        unidad=6,
        economica=7,
        concepto=8,
        nif=pl.lit("A12345678"),
        registro=pl.lit(dt.date(2031, 1, 1)),
    )
    assert not tesoreria.repeticion(pagos.head(3)).height
    repetida = tesoreria.repeticion(pagos)
    assert repetida.item(0, "codigos") == 3
    assert repetida.item(0, "euros") == 6000
    assert "factura" not in repetida.columns


def test_calendarios_publicados_y_recursos_parciales():
    meses = pagos.periodos(
        {
            "a_csv.zip": "2032_01 Enero",
            "ultimos.csv": "2032_02",
            "b.csv.zip": "2032_11 Noviembre",
            "c.csv": "2031_12",
        },
        2032,
    )
    assert meses == {"01": "a_csv.zip", "11": "b.csv.zip"}
    with pytest.raises(ValueError):
        pagos.periodos({"a.csv": "2032_01", "b.csv": "2032-01"}, 2032)
    xml = b"""<WFS><FeatureType><Name>a:Despoblamiento.2031</Name></FeatureType>
          <FeatureType><Name>Beneficiarios.2032</Name></FeatureType></WFS>"""
    assert municipal.capas(xml)["Beneficiarios"] == ["Beneficiarios.2032"]


def test_grupo_no_reemplaza_tablas_si_falta_un_periodo(tmp_path):
    a = pl.DataFrame({"anio": [2030, 2031], "mes": [12, 1], "apuntes": [50, 100]})
    previa = control.publicar_grupo(tmp_path, {"a": a, "b": a}, {})
    with pytest.raises(ValueError):
        control.publicar_grupo(
            tmp_path, {"a": a.with_columns(apuntes=200), "b": a.with_columns(anio=2031)}, previa
        )
    for k in ("a", "b"):
        assert pl.read_parquet(tmp_path / f"{k}.parquet").equals(a)


def test_se_recupera_tras_cambio_de_formato_y_hay_aviso(tmp_path):
    def fallar(_):
        raise KeyError("valor que no debe llegar a la web")

    f = Fuente("prueba", "Nombre", "Editor", "https://example.org", "prueba.csv", fallar, fallar)
    with pytest.raises(RuntimeError):
        publicar.renovar(f, None, tmp_path, {}, False)
    previa = control.publicar_grupo(tmp_path, {"a": pl.DataFrame({"cantidad": [1]})}, {})
    antes = {
        "id": "prueba",
        "tablas": previa,
        "verificado": "2030-10-10",
        "filas": 1,
        "estado": "ok",
    }
    resultado = publicar.renovar(f, None, tmp_path, antes, False)
    assert resultado["estado"] == "conservada" and "valor" not in resultado["aviso"]
    assert resultado["verificado"] == "2030-10-10"
    historial = control.novedades({"fuentes": [antes]}, [resultado], "2030-11-02")
    assert historial[0]["cambios"] == [{"id": "prueba", "tipo": "estado", "estado": "conservada"}]


def test_placsp_no_borra_la_copia_si_falla_una_relectura(monkeypatch, tmp_path):
    monkeypatch.setattr(placsp_bulk, "CV_DIR", tmp_path)
    destino = placsp_bulk.destino("menores", 2031, 1)
    destino.parent.mkdir()
    destino.write_bytes(gzip.compress(b"registro\n" * 500))
    monkeypatch.setattr(placsp_bulk.placsp, "download_zip", lambda *a, **kw: tmp_path / "nuevo.zip")
    monkeypatch.setattr(placsp_bulk.placsp, "iter_cv", lambda p: iter([{"id": "ejemplo"}]))
    with pytest.raises(ValueError):
        placsp_bulk.procesar("menores", 2031, 1, renovar=True)
    assert gzip.decompress(destino.read_bytes()) == b"registro\n" * 500


def test_proteccion_del_resumen_general():
    antes = {k: {"n": 100} for k in control.PRINCIPALES}
    control.proteger_resumen(antes, antes)
    with pytest.raises(ValueError):
        control.proteger_resumen(antes, antes | {"bdns": {"n": 85}})
    antes["regcon"]["reparto_lotes"] = 20
    with pytest.raises(ValueError, match="regcon"):
        control.proteger_resumen(antes, antes | {"regcon": {"n": 100}})


def test_corte_de_nefis_avanza_sin_perder_otros_ejercicios():
    antes = {"filas": 1000, "hasta": "2030-10", "periodos": {"2029-12": 500, "2030-10": 500}}
    despues = {"filas": 1010, "hasta": "2030-11", "periodos": {"2029-12": 500, "2030-11": 510}}
    control.comprobar(despues, antes, "ejecucion_pagos")
    with pytest.raises(ValueError):
        control.comprobar(antes, despues, "ejecucion_pagos")
    with pytest.raises(ValueError):
        control.comprobar(despues, antes, "movimientos_mes")
    with pytest.raises(ValueError):
        control.comprobar(despues | {"periodos": {"2030-11": 1010}}, antes, "ejecucion_pagos")


def test_lotes_atribuidos_solo_con_nif_inequivoco_y_total_verificado():
    from analysis import reparto

    with duckdb.connect() as con:
        con.execute("""
          CREATE TABLE contratos AS SELECT id, 1000 AS importe_adjudicacion_sin_iva,
            'ADJ' AS estado_code, IF(id=1,1,2) AS n_adjudicatarios FROM range(1,9) t(id);
          CREATE TABLE adjudicaciones AS
            SELECT id AS contrato_id, n AS adjudicatario_nif, n AS adjudicatario_nombre
            FROM contratos CROSS JOIN (VALUES ('A12345678'), ('B00222222')) t(n)
            WHERE id>1 OR n='A12345678';
          CREATE TABLE resultados AS
            SELECT contrato_id, IF(contrato_id=5 AND adjudicatario_nif='A12345678',
              'F11334455',adjudicatario_nif) AS adjudicatario_nif,
              CASE WHEN adjudicatario_nif='A12345678' THEN 300
                   WHEN contrato_id=3 THEN 699
                   WHEN contrato_id=4 THEN NULL ELSE 700 END AS importe_sin_iva,
              contrato_id!=6 AS adjudicatario_unico FROM adjudicaciones
            WHERE contrato_id NOT IN (1,7)
            UNION ALL SELECT 8, 'A12345678', NULL, true;
        """)
        reparto.adjudicaciones(con)
        filas = con.sql("""
          SELECT contrato_id, nif, importe FROM _reparto ORDER BY 1,2
        """).fetchall()
        assert [x[2] for x in filas[:3]] == [1000, 300, 700]
        assert len(filas) == 15 and all(x[2] is None for x in filas[3:])


def test_incrementos_globales_no_ocultan_caidas_mensuales_y_trimestrales():
    b = pl.DataFrame({"anio": [2030, 2030], "mes": [1, 2], "apuntes": [100, 100]})
    c = b.with_columns(apuntes=pl.Series([50, 160]))
    with pytest.raises(control.PerdidaCobertura, match="apuntes_por_periodo"):
        control.comprobar(control.cobertura(c), control.cobertura(b), "caja_mes")
    b = pl.DataFrame({"anio": [2030] * 5, "trimestre": [1, 2, 3, 4, 0]})
    c = b.with_columns(trimestre=pl.Series([1, 2, 2, 4, 0]))
    with pytest.raises(control.PerdidaCobertura, match="trimestres"):
        control.comprobar(control.cobertura(c), control.cobertura(b), "saldo")


def test_panel_cuadra_por_ejercicio_y_expediente(tmp_path):
    anuales = tmp_path / "contratos_anual.parquet"
    detalle = tmp_path / "contratos_alertas.parquet"
    pl.DataFrame({"fuente": ["placsp"] * 2, "anio": [2030, 2031], "n": [5, 10]}).write_parquet(
        anuales
    )
    (tmp_path / "meta.json").write_text(
        '{"cobertura_contratos":[{"anio":2030, "n":5}, {"anio":2031, "n":10}]}'
    )
    (tmp_path / "resumen.json").write_text('{"contratos_con_alertas":2, "placsp":{"n":15}}')
    alertas = pl.DataFrame({"contrato_id": ["A", "B"], "anio": [2030, 2031]})
    alertas.write_parquet(detalle)
    original = control.volumen_anual(tmp_path)
    control.comprobar_panel(tmp_path, original)
    with pytest.raises(control.PerdidaCobertura, match="2030"):
        control.comprobar_panel(tmp_path, {("placsp", 2030): 10, ("placsp", 2031): 5})
    alertas.with_columns(contrato_id=pl.lit("A")).write_parquet(detalle)
    with pytest.raises(control.PerdidaCobertura, match="detalle"):
        control.comprobar_panel(tmp_path, original)


def test_los_avisos_persisten_hasta_que_se_consulta_con_exito():
    aviso = {"id": "eell", "estado": "conservada", "filas": 100}
    assert control.situacion(aviso, False, False) == "conservada"
    assert control.situacion(aviso, True, False) == "ok"
    omitida = aviso | {"estado": "sin consultar"}
    revisada = aviso | {"estado": "ok"}
    assert control.novedades({"fuentes": [revisada]}, [omitida], "2031-02-01") == []
    assert control.novedades({"fuentes": [aviso]}, [revisada], "2031-02-01")
    previo = {k: {"anio": 2031, "mes": 5} for k in control.PRINCIPALES}
    nuevo = previo | {"presupuesto_gva": {"anio": 2031, "mes": 4}}
    with pytest.raises(control.PerdidaCobertura, match="mes"):
        control.proteger_resumen(previo, nuevo)


def test_verificacion_final_incluye_archivos_anteriores_y_no_muestra_el_valor(tmp_path):
    ruta = tmp_path / "contratos.parquet"
    pl.DataFrame({"nifs_adjudicatario": ["A12345678, B12345678"]}).write_parquet(ruta)
    control.comprobar_publicacion(tmp_path)
    for campo, valor in [
        ("antiguo", "texto con 12345678A"),
        ("titular_nif", "B00000000"),
        ("nifs_adjudicatario", "A12345678, 12345678A"),
        ("enlace", "https://example.org/a@example.org"),
    ]:
        pl.DataFrame({campo: [valor]}).write_parquet(ruta)
        with pytest.raises(ValueError) as error:
            control.comprobar_publicacion(tmp_path)
        assert valor not in str(error.value)
    (tmp_path / "meta.json").write_text('{"valor":"X1234567Z"}')
    with pytest.raises(ValueError, match="meta.json"):
        control.comprobar_publicacion(tmp_path)


def test_recibo_comprueba_contenido_y_recupera_copia_incompleta(tmp_path):
    import httpx

    from ingest.publicos import Descargas

    url = "https://example.org/datos.csv"
    llamadas = []

    def obtener():
        llamadas.append(True)
        return httpx.Response(200, content=b"a,b\n1,2", request=httpx.Request("GET", url))

    def descargar(d):
        return [d.archivo("datos.csv", url, obtener=obtener)]

    fuente = Fuente("demo", "Datos", "Editor", url, "datos.csv", descargar, lambda x: x)
    d = Descargas(base=tmp_path)
    try:
        (ruta,) = fuente.archivos(d)
        assert fuente.archivos(d, local=True) == fuente.archivos(d)
        assert len(llamadas) == 1
        ruta.write_bytes(b"a,b\n9,9")
        with pytest.raises(ValueError, match="huella"):
            fuente.archivos(d, local=True)
        assert fuente.archivos(d) == [ruta]
        assert ruta.read_bytes() == b"a,b\n1,2"
        ruta.with_name("datos.csv.meta").write_text("{")
        assert fuente.archivos(d) == [ruta]
        assert len(llamadas) == 3
    finally:
        d.sesion.close()


def test_verificacion_externa_caduca_con_un_solo_cambio():
    from pipeline.verificar_series import contrastar

    a = {"url": "https://example.org/a", "sha256": "1" * 64}
    b = {"url": "https://example.org/b", "sha256": "2" * 64}
    documentos = [a, b]
    registro = contrastar(documentos[::-1], documentos)
    f = {"id": "prueba", "estado": "conservada", "documentos": documentos}
    vigente = control.comprobar_copia(f, registro)
    assert vigente["estado"] == "conservada"
    assert vigente["verificacion_externa"] == registro["fecha"]
    for otros in [
        [a],
        [b, b],
        [a, b | {"sha256": "3" * 64}],
        [b | {"url": a["url"]}, a | {"url": b["url"]}],
    ]:
        with pytest.raises(ValueError):
            contrastar(otros, documentos)
        assert "verificacion_externa" not in control.comprobar_copia(
            vigente | {"documentos": otros}, registro
        )
    assert "verificacion_externa" not in control.comprobar_copia(vigente, None)


def test_estado_no_admite_indices_truncados_ni_mapas_desfasados(tmp_path, monkeypatch):
    from analysis.portal import catalogo

    monkeypatch.setattr(catalogo, "catalogo", lambda *_: [])
    monkeypatch.setattr(control, "PRINCIPALES", {})
    monkeypatch.setattr("analysis.portal.documentales.FUENTES", {})
    monkeypatch.setattr(control.dotaciones, "INDICES", {})
    monkeypatch.setattr(control, "PARTES", 1)
    for k in ("directorio", "municipios_mapa", "ficha_00", "referencias_00"):
        pl.DataFrame({"ine": ["03031"]}).write_parquet(tmp_path / f"{k}.parquet")
    pl.DataFrame({"codigo_ine": ["03031"]}).write_parquet(tmp_path / "eell_entidades.parquet")
    fuentes = [
        {"id": "sindicatura", "estado": "conservada"},
        {
            "id": "indices",
            "estado": "ok",
            "filas": 1,
            "ficha": 1,
            "referencias": 1,
            "tablas": {"directorio": {"filas": 1}},
        },
    ]
    portada = {"municipios": [{"ine": "03031", "valor": 0}], "con_datos": 1, "avisos": 1}
    control.escribir_json(tmp_path / "estado.json", {"fuentes": fuentes})
    control.escribir_json(tmp_path / "portada.json", portada)
    control.comprobar_manifiesto(tmp_path)

    control.escribir_json(tmp_path / "portada.json", portada | {"avisos": 0})
    with pytest.raises(control.PerdidaCobertura, match="portada"):
        control.comprobar_manifiesto(tmp_path)
    fuentes[1]["referencias"] = 2
    control.escribir_json(tmp_path / "estado.json", {"fuentes": fuentes})
    with pytest.raises(control.PerdidaCobertura, match="Índice incompleto"):
        control.comprobar_manifiesto(tmp_path)
    fuentes[1]["tablas"]["directorio"]["filas"] = 10
    control.escribir_json(tmp_path / "estado.json", {"fuentes": fuentes})
    with pytest.raises(control.PerdidaCobertura, match="recuento"):
        control.comprobar_manifiesto(tmp_path)
    control.escribir_json(tmp_path / "estado.json", {"fuentes": fuentes * 2})
    with pytest.raises(control.PerdidaCobertura, match="una entrada"):
        control.comprobar_manifiesto(tmp_path)


def test_ventana_de_concesiones_y_cambios_del_fondo():
    primero = dt.date(2029, 12, 31)
    dia = dt.date(2030, 1, 1)
    filas = pl.DataFrame(
        [
            {
                "anio": 2025,
                "linea": "General",
                "bdns": "700",
                "nif": "P4624600E",
                "dir3": "L01462441",
                "ine": "46244",
                "municipio": "Torrent",
                "anexo": 33000.0,
                "registro": 33000.0,
                "gva": 33000.0,
                "concesion": "C01",
                "hay_gva": True,
                "estado": "Coinciden",
                "diferencia": False,
            }
        ]
    )
    sin_detalle = filas.with_columns(
        registro=None, concesion=None, estado=pl.lit("Sin fila en BDNS"), diferencia=True
    )
    repuesta, copia = fondos.conservar_bdns(sin_detalle, filas, {"700": primero.isoformat()}, dia)
    assert copia == {"700": "2029-12-31"}
    assert repuesta.item(0, "registro") == 33000
    assert not repuesta.item(0, "diferencia")
    de_nuevo, mismo = fondos.conservar_bdns(sin_detalle, repuesta, {}, dia)
    assert mismo == copia and de_nuevo.equals(repuesta)
    with pytest.raises(ValueError, match="anexo"):
        fondos.conservar_bdns(sin_detalle.with_columns(anexo=42.0), repuesta, {}, dia)
    with pytest.raises(ValueError, match="Retroceso"):
        fondos.conservar_bdns(sin_detalle, filas, {}, dt.date(2026, 1, 1))
    with pytest.raises(ValueError, match="autonómico"):
        fondos.conservar_bdns(filas.with_columns(gva=None), filas, {}, dia)

    v1 = fondos.revisiones(filas, None, primero)
    assert v1.equals(fondos.revisiones(repuesta, v1, dia))
    distintas = filas.with_columns(
        registro=99.0, estado=pl.lit("Cuantías distintas"), diferencia=True
    )
    v2 = fondos.revisiones(distintas, v1, dia)
    v3 = fondos.revisiones(filas, v2, dia)
    assert v3["cambio"].to_list() == ["Primera lectura", "Aparece diferencia", "Ahora coincide"]
    assert v3["version"].to_list() == [1, 2, 3]
    assert v3.equals(fondos.revisiones(filas, v3, dia))


def test_se_migra_la_serie_antes_de_usar_nuevas_columnas(tmp_path):
    ant = {"tablas": {"fcm": {"filas": 1}}}
    assert not publicar.reutilizable(tmp_path, "fcm", ant)
    archivo = tmp_path / "fcm.parquet"
    pl.DataFrame({"nif": ["P0000100A"]}).write_parquet(archivo)
    assert not publicar.reutilizable(tmp_path, "fcm", ant)
    pl.DataFrame({k: [None] for k in publicar.REQUISITOS["fcm"]["fcm"]}).write_parquet(archivo)
    assert publicar.reutilizable(tmp_path, "fcm", ant)
    assert publicar.reutilizable(tmp_path, "fcm", ant, elegidas=["fisabio"])
    assert not publicar.reutilizable(tmp_path, "fcm", ant, elegidas=["fcm"])
    assert not publicar.reutilizable(tmp_path, "movimientos", ant)


def test_se_reintenta_solo_una_descarga_transitoria(monkeypatch, tmp_path):
    import httpx
    from tenacity import wait_none

    from ingest import http

    estados = [503, 200, 404]

    def obtener(request):
        return httpx.Response(estados.pop(0), content=b"datos")

    with httpx.Client(transport=httpx.MockTransport(obtener)) as cliente:
        monkeypatch.setattr(http, "client", lambda: cliente)
        descargar = http.download.retry_with(wait=wait_none())
        destino = tmp_path / "prueba.csv"
        assert descargar("https://example.org", destino).read_bytes() == b"datos"
        with pytest.raises(httpx.HTTPStatusError):
            descargar("https://example.org", destino, overwrite=True)
        assert not estados
        assert destino.read_bytes() == b"datos"


@pytest.mark.parametrize(
    "error",
    [
        {"url": "https://usuario@example.org/"},
        {"url": "https://example.org/indice;jsessionid=abc"},
        {"url": "https://example.org/descarga?access_token=abc"},
        {"url": "https://example.org/descarga?X-Amz-Signature=abc"},
        {"archivo": "/tmp/archivo"},
        {"sha256": "incompleta"},
    ],
)
def test_manifiesto_publica_solo_direcciones_reutilizables(error):
    doc = {"url": "https://example.org/?ejercicio=2034", "archivo": "datos", "sha256": "a" * 64}
    control.comprobar_documento(doc)
    with pytest.raises(control.PerdidaCobertura, match="enlace público"):
        control.comprobar_documento(doc | error)


def test_clasificacion_y_contadores_respetan_el_ambito(tmp_path):
    todos = pl.DataFrame(
        {
            "fuente": ["placsp"] * 3,
            "anio": [2030, 2030, 2031],
            "ambito": ["local", "autonomica", "local"],
            "n": [5, 6, 1],
        }
    )
    todos.write_parquet(tmp_path / "contratos_anual.parquet")
    panel = tmp_path / "meta.json"
    control.escribir_json(panel, {"cobertura_contratos": todos.to_dicts()})
    mayores = tmp_path / "contratos_grandes.parquet"
    grandes = todos.head(1).with_columns(importe=pl.lit(1e6), fecha=pl.lit(dt.date(2030, 1, 23)))
    grandes.write_parquet(mayores)
    clasificacion = tmp_path / "contratos_adjudicatarios.parquet"
    top = pl.DataFrame(
        {
            "anio": [2030, 2030, None, None],
            "ambito": ["local", None, "local", None],
        }
    ).with_columns(
        fuente=pl.lit("placsp"),
        nif=pl.lit("B12345678"),
        contratos=pl.lit(1),
        sin_importe=pl.lit(0),
        organos=pl.lit(1),
        importe=pl.lit(1e6),
        importe_estudio=pl.lit(1e6),
        importe_base=pl.lit(None, dtype=pl.Float64),
    )
    top.write_parquet(clasificacion)
    # Hay una adjudicación en 2030. Los expedientes nuevos aún no se han adjudicado.
    control.comprobar_clasificacion(tmp_path)
    for t, motivo in [
        (top.head(3), "Faltan clasificaciones"),
        (pl.concat([top, top.head(1)]), "duplicada"),
        (top.with_columns(importe_base=pl.lit(0.01)), "importes"),
    ]:
        t.write_parquet(clasificacion)
        with pytest.raises(control.PerdidaCobertura, match=motivo):
            control.comprobar_clasificacion(tmp_path)
    top.write_parquet(clasificacion)
    grandes.with_columns(anio=pl.lit(2031)).write_parquet(mayores)
    with pytest.raises(control.PerdidaCobertura, match="millón"):
        control.comprobar_clasificacion(tmp_path)
    grandes.write_parquet(mayores)
    # El total anual sigue sumando 11 pero cambia de ámbito.
    otro = todos.with_columns(n=pl.Series([6, 5, 1]))
    control.escribir_json(panel, {"cobertura_contratos": otro.to_dicts()})
    with pytest.raises(control.PerdidaCobertura, match="ámbitos"):
        control.comprobar_clasificacion(tmp_path)


def test_fichas_reproducen_la_clasificacion_sin_deducir_el_ambito(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "PARTES", 1)
    origen = pl.DataFrame(
        {
            "fuente": ["PLACSP"] * 2 + ["BDNS"],
            "nif": ["B12345678"] * 3,
            "fecha": ["2030-01-03", "2030-10-12", "2030-10-30"],
            "adm": [None, None, "GVA"],
            "ambito": ["local", "local", None],
            "importe": [132.55, None, 1_000.0],
        }
    )
    archivo = tmp_path / "ficha_00.parquet"
    origen.write_parquet(archivo)
    top = pl.DataFrame(
        {
            "anio": [2030, 2030, None, None],
            "ambito": ["local", None, "local", None],
        }
    ).with_columns(
        fuente=pl.lit("placsp"),
        nif=pl.lit("B12345678"),
        contratos=pl.lit(2),
        sin_importe=pl.lit(1),
        importe=pl.lit(132.55),
    )
    top.write_parquet(tmp_path / "contratos_adjudicatarios.parquet")
    menciones = pl.DataFrame(
        {
            "nifs_adjudicatario": ["B12345678"],
            "registro": ["PLACSP"],
            "anio": [2030],
            "contratos": [1],
            "sin_importe": [0],
            "importe": [132.55],
        }
    )
    campanas = tmp_path / "partidos_proveedores_contratistas.parquet"
    menciones.write_parquet(campanas)
    control.contrastar_proveedores(tmp_path)
    for error in (
        origen.with_columns(ambito=pl.lit("estatal_en_cv")),
        origen.with_columns(importe=pl.col("importe").fill_null(0.0)),
        origen.with_columns(importe=pl.col("importe") + 0.01),
        origen.filter(pl.col("importe").is_not_null()),
        origen.with_columns(fecha=pl.lit("2031-02-01")),
    ):
        error.write_parquet(archivo)
        with pytest.raises(control.PerdidaCobertura, match="fichas"):
            control.contrastar_proveedores(tmp_path)
    origen.write_parquet(archivo)
    for cambio in [
        {"anio": 2031},
        {"registro": "REGCON"},
        {"importe": 132.56},
        {"contratos": 2},
        {"sin_importe": 1},
    ]:
        menciones.with_columns(**{k: pl.lit(v) for k, v in cambio.items()}).write_parquet(campanas)
        with pytest.raises(control.PerdidaCobertura, match="menciones electorales"):
            control.contrastar_proveedores(tmp_path)


def test_lectura_de_hacienda_respeta_las_pausas_del_servidor(monkeypatch, tmp_path):
    import httpx

    from ingest import publicos

    reloj = [1000.0]
    pausas = []

    def avanzar(segundos):
        reloj[0] += segundos
        if segundos:
            pausas.append(segundos)

    monkeypatch.setattr(publicos.time, "sleep", avanzar)
    monkeypatch.setattr(publicos.time, "monotonic", lambda: reloj[0])
    estados = [(503, "9"), (503, None), (503, None), (503, None), (200, None), (429, "180")]

    def servidor(peticion):
        if peticion.url.host == "example.org":
            return httpx.Response(200, content=b"<html/>")
        estado, pausa = estados.pop(0)
        return httpx.Response(
            estado,
            headers={"Retry-After": pausa} if pausa else {},
            content=b"a,b\n1,2",
        )

    recursos = publicos.Descargas(tmp_path)
    recursos.sesion.close()
    url = "https://www.hacienda.gob.es/"
    with httpx.Client(transport=httpx.MockTransport(servidor)) as sesion:
        recursos.sesion = sesion
        destino = recursos.archivo("datos.csv", url + "datos.csv")
        assert pausas == [9, 6, 12, 24]
        with pytest.raises(httpx.HTTPStatusError):
            recursos.archivo("datos.csv", url + "datos.csv", dias=0)
        assert not estados
        assert destino.read_bytes() == b"a,b\n1,2"
        with pytest.raises(httpx.HTTPStatusError):
            recursos.pagina(url + "otra")
        assert recursos.pagina("https://example.org/") is not None
        avanzar(181)
        estados.append((404, None))
        with pytest.raises(httpx.HTTPStatusError) as fallo:
            recursos.pagina(url + "otra")
        assert fallo.value.response.status_code == 404
        assert not estados


def test_retry_after_admite_fecha_http_y_descarta_fechas_pasadas():
    from ingest.publicos import espera_servidor

    ahora = dt.datetime(2030, 1, 1, 12, tzinfo=dt.UTC)
    assert espera_servidor("Tue, 01 Jan 2030 12:00:35 GMT", ahora) == 35
    for valor in ("Tue, 01 Jan 2030 10:00:00 GMT", "-8", "incorrecta", ""):
        assert espera_servidor(valor, ahora) == 0


def test_una_verificacion_del_indice_solo_certifica_su_contenido(tmp_path):
    (tmp_path / "normas.json").write_text("[]")
    ruta = tmp_path / "articulos.json"
    ruta.write_text('[{"a": "2"}]')
    registro = {
        "fecha": "2032-01-03",
        "articulos": 1,
        "normas": 1,
        "huella": control.huella_normativa(tmp_path),
    }
    prueba = {"id": "articulos", "filas": 1, "estado": "parcial"}
    actual = control.comprobar_copia(prueba, registro, tmp_path)
    assert actual["cotejo_indice"] == registro and actual["estado"] == "parcial"
    ruta.write_text('[{"a": "3"}]')
    assert "cotejo_indice" not in control.comprobar_copia(actual, registro, tmp_path)
    corte = {"fecha": "2032-01-03", "ultimo": "2031-12-31", "consultado_hasta": "2032-01-02"}
    b = control.comprobar_copia({"id": "borme", "hasta": "2031-12-31"}, corte, tmp_path)
    assert b["cotejo_indice"] == corte
    assert "cotejo_indice" not in control.comprobar_copia(
        b | {"hasta": "2032-01-01"}, corte, tmp_path
    )
