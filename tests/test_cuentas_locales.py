"""Cruces de entidades locales sin depender de descargas ni del proceso de Tableau."""

import datetime as dt
import hashlib
import io
import json
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import httpx
import polars as pl
import pytest
from lxml import html

from analysis.portal import actividad_local, cobertura, cuentas, documentos_locales, inventarios
from ingest import cuentas_locales, estados_sindicatura

NIF = "P4600100A"
MAPA = {NIF: "46001"}


def test_comprobar_zip_de_tableau_aunque_cambie_el_empaquetado(tmp_path):
    from analysis.portal import control
    from pipeline.verificar_series import contrastar

    def libro(datos, metodo=ZIP_STORED):
        archivo = tmp_path / "cuentas-eell.zip"
        with ZipFile(archivo, "w", compression=metodo) as z:
            for nombre, contenido in datos:
                z.writestr(nombre, contenido)
        return {
            "archivo": archivo.name,
            "url": "https://public.tableau.com/workbooks/libro.twb",
            "sha256": hashlib.sha256(archivo.read_bytes()).hexdigest(),
            **cuentas_locales.contenido(archivo),
        }

    archivos = [("a.twb", "tabla"), ("datos/b.hyper", "extracto")]
    inicial = libro(archivos)
    alternativa = libro(archivos[::-1], ZIP_DEFLATED)
    dir3 = {"url": "https://ejemplo.es/dir3.xlsx", "sha256": "a" * 64}
    assert inicial["sha256"] != alternativa["sha256"]
    assert inicial["miembros"] == 2
    control.comprobar_documento(inicial)
    originales = [inicial, dir3]
    registro = contrastar([dir3, alternativa], originales)
    fuente = {"id": "cuentas_locales", "documentos": originales}
    vigente = control.comprobar_copia(fuente, registro)
    assert vigente["verificacion_contenido"] == registro["fecha"]
    assert "verificacion_externa" not in vigente
    for docs in (
        [libro(archivos[:1]), dir3],
        [libro([("otro.twb", "tabla"), archivos[1]]), dir3],
        [libro([("a.twb", "cambio"), archivos[1]]), dir3],
        [alternativa, dir3 | {"sha256": "0" * 64}],
    ):
        with pytest.raises(ValueError, match="revisadas"):
            contrastar(docs, originales)
        revisada = control.comprobar_copia(vigente | {"documentos": docs}, registro)
        assert "verificacion_contenido" not in revisada
    for error in ({"miembros": 0}, {"archivo": "b.zip"}, {"sha256_contenido": "cambio"}):
        with pytest.raises(control.PerdidaCobertura):
            control.comprobar_documento(inicial | error)

    assert cuentas_locales.contenido(tmp_path / "dir3-eell.xlsx") == {}
    with pytest.raises(ValueError, match="Contenido inesperado"):
        libro([])
    with pytest.warns(UserWarning, match="Duplicate"), pytest.raises(ValueError):
        libro(archivos * 2)


def test_corte_invens_no_mezcla_ediciones_y_libro_actual():
    def pagina(*enlaces):
        return html.fromstring(
            "<main>" + "".join(f'<a href="{u}">índice</a>' for u in enlaces) + "</main>"
        )

    libro = "/Attachment/2031/2/invens.xlsx"
    pdf = libro.replace("xlsx", "pdf")
    obsoleto = "/Attachment/2030/10/invens.xlsX"
    fuentes = cuentas_locales.enlaces_invens(
        pagina(
            obsoleto,
            libro,
            pdf,
            pdf,
            "https://otro.invalid" + libro,
            "/Attachment/2033/1/resolucio-invens.pdf",
        )
    )
    assert fuentes == {
        "xlsx": cuentas_locales.SINDIC.rstrip("/") + libro,
        "pdf": cuentas_locales.SINDIC.rstrip("/") + pdf,
    }
    with pytest.raises(ValueError, match="pareja"):
        cuentas_locales.enlaces_invens(pagina(obsoleto, pdf))
    vista = '<param name="name" value="cuentas_2032/detalle">'
    assert cuentas_locales.libro(html.fromstring(vista)).endswith("/cuentas_2032.twb")
    with pytest.raises(ValueError):
        cuentas_locales.libro(html.fromstring(vista.replace("cuentas_2032", "../libro")))


def test_extractos_solo_lee_estados_contables_identificados():
    def libro(incompleto=False):
        datos = io.BytesIO()
        with ZipFile(datos, "w") as z:
            fuentes = []
            for i, nombre in enumerate(estados_sindicatura.CONSULTAS):
                if incompleto and not i:
                    continue
                fichero = f"datos/extracto{i}.hyper"
                fuentes.append(
                    f'<datasource caption="{nombre}">'
                    f'<connection class="hyper" dbname="{fichero}"/></datasource>'
                )
                z.writestr(fichero, b"")
            z.writestr(
                "libro.twb",
                "<workbook><datasources>" + "".join(fuentes) + "</datasources></workbook>",
            )
        return ZipFile(datos)

    with libro() as z:
        assert estados_sindicatura.extractos(z).keys() == estados_sindicatura.CONSULTAS.keys()
    with libro(True) as z, pytest.raises(ValueError, match="Faltan estados"):
        estados_sindicatura.extractos(z)


def test_solo_recupera_el_libro_oficial_si_el_indice_no_responde():
    class Descarga:
        avisos_indice = {}

        def pagina(self, url):
            raise httpx.ConnectTimeout(url)

        def archivo(self, nombre, url, **opciones):
            return url

    d = Descarga()
    url = "https://public.tableau.com/workbooks/libro_de_cuentas_2037.twb"
    anterior = {"archivo": "cuentas-eell.zip", "url": url}
    for docs in ([], [dict(anterior, url=url + "?x")], [anterior, anterior]):
        with pytest.raises(httpx.ConnectTimeout):
            cuentas_locales.cuentas(d, docs)
    assert cuentas_locales.cuentas(d, [anterior])[0] == url
    assert cuentas_locales.CUENTAS in d.avisos_indice
    d.pagina = lambda u: html.fromstring("<main>Sin enlace</main>")
    with pytest.raises(ValueError):
        cuentas_locales.cuentas(d, [anterior])
    d.pagina = lambda u: html.fromstring('<param name="name" value="actual/portada">')
    assert cuentas_locales.cuentas(d, [anterior])[0].endswith("/actual.twb")
    assert not d.avisos_indice


def test_invente_se_limita_al_censo_publicado_aunque_no_responda_la_sindicatura(tmp_path):
    censo = tmp_path / "invens.parquet"
    pl.DataFrame({"nif": [NIF, None], "corte": ["2036-11-30"] * 2}).write_parquet(censo)
    archivos = []
    for i, nif in enumerate(["P4600200B", "P4600300C", NIF]):
        ruta = tmp_path / f"invente-{i}.json"
        r = dict(nif=nif, codigoInvente=f"INV{i}", nombre="Entidad", codigoDir3="", fechaAlta="")
        ruta.write_text(json.dumps({"EntidadesSPI": [r]}))
        ruta.with_suffix(".json.meta").write_text(json.dumps({"fecha": "2037-01-21"}))
        archivos.append(ruta)
    with pytest.raises(ValueError, match="tres ámbitos"):
        inventarios.invente(archivos[:-1], censo)
    resultado = inventarios.invente(archivos, censo)
    assert resultado.select("nif", "corte", "corte_invens").rows() == [
        (NIF, "2037-01-21", "2036-11-30")
    ]


def test_invens_coteja_solo_ejercicios_comunes_y_preserva_la_fecha():
    def fila(anio, fecha):
        return [
            anio,
            "Local",
            "Principal",
            NIF,
            "Ajuntament",
            "Municipio",
            "València",
            NIF,
            1,
            "Ajuntament",
            "Municipio",
            None,
            None,
            "Sí",
            "En termini",
            fecha,
            "",
            "",
        ]

    filas = [(2, fila(2031, dt.date(2032, 9, 10))), (3, fila(2032, dt.date(2032, 12, 15)))]
    texto = f"portada\f2031 Local Principal {NIF} Ajuntament Municipio Sí En termini"
    pdf = inventarios.contraste_pdf(texto)
    df = inventarios.preparar_invens(filas, MAPA, "2033-10-15", pdf)
    assert df["pagina"].to_list() == [2, None]
    assert df["fecha_dudosa"].to_list() == [False, True]
    assert df["presentada"][1] == "2032-12-15"
    with pytest.raises(ValueError, match="discrepan"):
        inventarios.preparar_invens(filas, MAPA, "2033-10-15", {(2031, NIF): ("No", 2)})
    with pytest.raises(ValueError, match="duplicado"):
        inventarios.contraste_pdf(texto + "\n" + texto)
    with pytest.raises(ValueError):
        inventarios.preparar_invens(filas, {**MAPA, "P4600200B": "46002"}, "2033-10-15", pdf)


def test_fases_y_modelo_basico_sin_capitulo_ficticio():
    def fila(anio, cap, modelo="ApliPpto"):
        return [
            anio,
            NIF,
            12,
            "Municipio",
            "Ayuntamiento",
            "2034-01-21",
            cap,
            modelo,
            1000,
            25,
            1025,
            700,
            600,
            100,
            325,
        ]

    gasto = [fila(2030, "1"), fila(2030, "6"), fila(2031, "0", "Basico"), fila(2032, "2")]
    gasto[-1][-2] += 1
    resultados = [[2030, NIF, 12, 1400], [2031, NIF, 12, 700], [2032, NIF, 12, 701]]
    d = cuentas.liquidaciones(gasto, resultados, MAPA)
    assert d["liquidaciones_entidad"].select("anio", "capitulos", "pagos", "control").rows() == [
        (2030, 2, 12.0, None),
        (2031, 0, 6.0, None),
        (2032, 1, 6.0, "pagos, resultado"),
    ]
    assert d["liquidaciones_capitulos"]["capitulo"].to_list() == ["1", "6", "2"]
    with pytest.raises(ValueError, match="resultado presupuestario"):
        cuentas.liquidaciones(gasto, resultados[1:], MAPA)
    with pytest.raises(ValueError, match="Capítulos"):
        cuentas.liquidaciones([*gasto, gasto[0]], resultados, MAPA)


def test_balance_y_resultado_son_controles_distintos():
    id_ = (2030, "A46000000", 3)
    ficha = (*id_, "Sociedad", "Sociedad mercantil", "2031-02-01")
    balance = [
        (*ficha, *linea)
        for linea in [
            ("Activo", "T", 400),
            ("Pasivo", "D", 400),
            ("Pasivo", "A", 320),
            ("Pasivo", "A17", -20),
        ]
    ]
    pyg = [(*id_, "A01", 560), (*id_, "F", -15)]
    r = cuentas.sociedades(balance, pyg).row(0, named=True)
    assert r["cuadra_balance"] and not r["cuadra_resultado"]
    assert r["resultado"] == -0.15
    with pytest.raises(ValueError):
        cuentas.sociedades(balance, pyg + [(*id_, "D", -20)])


def test_capitulos_de_la_matriz_no_suman_dependientes_ni_subtotales():
    inventario = pl.DataFrame(
        {"id": ["1", "2"], "idente": ["1", "1"], "codbdgel": ["46001AA000", "46001AV001"]}
    )
    eco = pl.DataFrame(
        {
            "id": ["1", "1", "1", "2"],
            "idente": ["1"] * 4,
            "tipreig": ["G", "I", "G", "G"],
            "cdcta": ["2", "2", "21", "2"],
            "importe": ["1000,03", "30", "50", "80"],
        }
    )
    d = cobertura.individual(inventario, eco, 2030, "Presupuestos")
    assert d.rows() == [(2030, "46001", "2", 1000.03)]
    assert cobertura.comparar({"1": (10,)}, {"1": (10,), "2": (0,)}, ["importe"]) == "Coincide"
    assert cobertura.comparar({"1": (10,)}, {"1": (None,)}, ["importe"]) == "Incompleto"
    assert cobertura.comparar({"2": (1,)}, {"1": (2,)}, ["importe"]) == "Difieren capítulos 1, 2"
    assert cobertura.comparar({}, {"1": (0,)}, ["importe"]) is None


def test_edictos_discrepantes_se_exponen_sin_completar_la_cobertura():
    d = dict(
        ine="46001",
        anio=2031,
        url="https://bop.dival.es/ejemplo",
        sha256="2" * 64,
        fecha="2030-12-31",
        capitulos={"1": 10000, "2": 900},
        total=10900,
    )
    assert documentos_locales.presupuesto(d)[0]["inicial"] == 109
    d.update(total=11000)
    with pytest.raises(ValueError):
        documentos_locales.presupuesto(d)
    d.update(incidencia="Total discrepante")
    r, detalle = documentos_locales.presupuesto(d)
    assert r["inicial"] is None and r["publicado"] == 110 and r["suma"] == 109
    assert len(detalle) == 2
    with pytest.raises(ValueError):
        documentos_locales.presupuesto(dict(d, url="https://bop.dival.es.ejemplo.invalid/"))


def test_un_tramite_de_cierre_no_es_una_liquidacion_ni_una_rendicion():
    tabla = json.loads((documentos_locales.BASE / "tramites.json").read_bytes())
    for d in tabla:
        r, caps = documentos_locales.tramite(d)
        assert not caps and r["fase"] == "Trámite de cierre"
        assert r["control"] == "Sin cifras" and "obligaciones" not in r
        with pytest.raises(ValueError, match="carecer de importes"):
            documentos_locales.tramite(dict(d, total=0))
        with pytest.raises(ValueError, match="procedencia"):
            documentos_locales.tramite(dict(d, url="https://ejemplo.invalid/"))


def test_liquidaciones_documentadas_cuadran_todas_las_fases():
    tabla = json.loads((documentos_locales.BASE / "liquidaciones.json").read_bytes())
    for d in tabla:
        r, caps = documentos_locales.liquidacion(d)
        assert sum(round(c["obligaciones"] * 100) for c in caps) == round(r["publicado"] * 100)
        d["total"][4] += 1
        with pytest.raises(ValueError, match="Diferencia"):
            documentos_locales.liquidacion(d)


def test_actividad_a_nombre_del_ente_y_en_su_ejercicio():
    inv = pl.DataFrame({"anio": [2033], "nif": [NIF]})
    perfiles = pl.DataFrame({"plataforma": ["a", "b"], "nif": [NIF, NIF]})
    compras = pl.DataFrame(
        {
            "plataforma": ["a", "b"],
            "anio": [2033, 2033],
            "expedientes": [1, 2],
            "por_dir3": [1, 0],
            "con_importe": [0, 0],
            "importe": [None, None],
        },
        schema_overrides={"importe": pl.Float64},
    )
    ops = pl.DataFrame(
        {
            "nif": [NIF] * 3,
            "fecha": ["2033-02-02", "2033-03-16", "2034-01-01"],
            "fuente": ["GVA", "PLACSP", "BDNS"],
            "importe": [20.0, 60.0, 90.0],
            "pagado": [2.0, None, 11.0],
        }
    ).lazy()
    r = actividad_local.actividad(inv, perfiles, compras, ops)
    assert sorted(r.select("papel", "expedientes", "importe", "pagado").rows()) == [
        ("Adjudicatario", 1, 60.0, None),
        ("Beneficiario", 1, 20.0, 2.0),
        ("Comprador", 3, None, None),
    ]
