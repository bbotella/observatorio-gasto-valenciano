import datetime as dt
import json

import httpx
import pytest

from analysis.portal import presidencia as portal
from ingest import altos_cargos as ac
from ingest import presidencia as boe
from ingest.publicos import Descargas

FIRMA = "2030-12-30"
INICIO = dt.date(2030, 12, 31)
DIA = dt.timedelta(days=1)
TITULO = (
    "Real Decreto 250/2030, de 30 de diciembre, por el que se nombra Presidenta de la "
    "Generalitat Valenciana a doña Persona de Prueba."
)
CESE = (
    "Real Decreto 255/2030, de 31 de diciembre, por el que se dispone el cese de doña "
    "Persona de Prueba como Presidenta de la Generalitat Valenciana."
)
SIN_BOE = b"""<response><status><code>404</code>
<text>La informaci\xc3\xb3n solicitada no existe</text></status><data/></response>"""


def sumario(dia, *titulos):
    items = []
    for i, titulo in enumerate(titulos, 1):
        ref = f"BOE-A-{dia.year}-{i}"
        items.append(
            {
                "titulo": titulo,
                "identificador": ref,
                "url_html": f"https://www.boe.es/diario_boe/txt.php?id={ref}",
            }
        )
    return json.dumps(
        {
            "status": {"code": "200"},
            "data": {
                "sumario": {
                    "metadatos": {
                        "publicacion": "BOE",
                        "fecha_publicacion": dia.strftime("%Y%m%d"),
                    },
                    "diario": [{"seccion": {"item": items}}],
                }
            },
        }
    ).encode()


def test_presidencia_distingue_firma_y_publicacion_al_cambiar_el_anio():
    dia = INICIO + DIA
    filas = ac.actos_boe(sumario(dia, CESE, TITULO), dia)
    assert [(r["tipo"], r["fecha_decreto"]) for r in filas] == [
        ("cese", INICIO.isoformat()),
        ("nombramiento", FIRMA),
    ]
    assert filas[0]["fecha_efecto"] == dia.isoformat()
    assert filas[1]["persona"] == "Persona de Prueba"
    with pytest.raises(ValueError, match="otro día"):
        ac.actos_boe(sumario(dia, TITULO), dia + DIA)
    with pytest.raises(ValueError, match="sin disposiciones"):
        ac.actos_boe(sumario(dia), dia)
    with pytest.raises(ValueError, match="título nuevo"):
        ac.actos_boe(sumario(dia, TITULO.replace("se nombra", "nombra")), dia)
    with pytest.raises(ValueError, match="identificador"):
        ac.actos_boe(sumario(dia, TITULO).replace(b"www.boe.es", b"example.es"), dia)


@pytest.fixture()
def ediciones(monkeypatch, tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    (evento,) = ac.actos_boe(sumario(INICIO, TITULO), INICIO)
    ac._escribir_jsonl(base / "nombramientos.jsonl", [evento])
    monkeypatch.setattr(boe, "SEMILLAS", base)
    lecturas = []
    dias = {
        INICIO: (200, sumario(INICIO, TITULO)),
        INICIO + DIA: (404, SIN_BOE),
        INICIO + 2 * DIA: (200, sumario(INICIO + 2 * DIA, "Otro acto")),
        INICIO + 3 * DIA: (200, sumario(INICIO + 3 * DIA, CESE)),
        INICIO + 4 * DIA: (200, sumario(INICIO + 4 * DIA, "Otro decreto")),
        INICIO + 5 * DIA: (200, SIN_BOE),
    }

    def responder(url, *, headers):
        assert headers == {"Accept": "application/json"}
        dia = dt.date.fromisoformat(url.removeprefix(boe.API))
        lecturas.append(dia)
        estado, contenido = dias[dia]
        return httpx.Response(estado, content=contenido, request=httpx.Request("GET", url))

    d = Descargas(base=tmp_path / "datos", hoy=INICIO + 5 * DIA)
    monkeypatch.setattr(d, "_pedir", responder)
    try:
        yield d, dias, lecturas
    finally:
        d.sesion.close()


def test_nuevos_actos_corte_dias_sin_edicion_y_lectura_incremental(ediciones):
    d, dias, lecturas = ediciones
    rutas = boe.archivos(d)
    tabla = portal.decretos(rutas)
    assert len(lecturas) == len(dias)
    assert len(rutas) == 3
    assert tabla["movimiento"].to_list() == ["Cese", "Nombramiento"]
    assert tabla["ultima"].unique().to_list() == ["2031-01-04"]
    assert "persona" not in tabla and "titulo" not in tabla
    lecturas.clear()
    d.hoy += DIA
    dias[d.hoy] = (200, sumario(d.hoy, "Nuevo número del BOE"))
    tabla2 = portal.decretos(boe.archivos(d))
    assert tabla2.height == tabla.height
    assert tabla2["ultima"].unique().to_list() == ["2031-01-06"]
    assert INICIO + 2 * DIA not in lecturas
    assert INICIO + 3 * DIA not in lecturas
    assert INICIO + DIA in lecturas
    assert INICIO + 5 * DIA in lecturas


def test_si_el_ultimo_dia_hay_acto_no_lo_duplica(ediciones):
    d, _, _ = ediciones
    d.hoy = INICIO + 3 * DIA
    rutas = boe.archivos(d)
    assert len(rutas) == 2
    assert portal.decretos(rutas)["ultima"].unique().to_list() == ["2031-01-03"]
    with pytest.raises(ValueError, match="incompleta"):
        portal.decretos(rutas[1:])
    rutas[1].write_bytes(sumario(d.hoy, "Otro"))
    with pytest.raises(ValueError, match="huella"):
        portal.decretos(rutas)


@pytest.mark.parametrize("estado,contenido", [(503, b"error"), (404, b"Not found"), (200, b"{}")])
def test_un_error_intermedio_no_mueve_el_corte(ediciones, estado, contenido):
    d, dias, _ = ediciones
    d.hoy = INICIO + 2 * DIA
    boe.archivos(d)
    anterior = (d.base / "presidencia-boe-corte.json").read_bytes()
    d.hoy += 2 * DIA
    dias[INICIO + 3 * DIA] = (estado, contenido)
    with pytest.raises((httpx.HTTPStatusError, KeyError)):
        boe.archivos(d)
    assert (d.base / "presidencia-boe-corte.json").read_bytes() == anterior
    assert "2031-01-03" not in boe._negativos(d.base / boe.SIN_ACTOS)


def test_presidentes_locales_no_abren_sesion_y_respetan_fechas(monkeypatch, tmp_path):
    from ingest import publicos

    monkeypatch.setattr(publicos, "RAW", tmp_path)
    monkeypatch.setattr(publicos, "Descargas", lambda **_: pytest.fail("No debe usarse la red"))
    fecha = dt.date(2023, 7, 15)
    filas = ac.presidentes_boe(red=False, desde=fecha, hasta=fecha)
    assert {r["signatura"] for r in filas} == {"BOE-A-2023-16403", "BOE-A-2023-16405"}
    assert ac.presidentes_boe(red=False, desde=fecha + DIA, hasta=fecha + 2 * DIA) == []
