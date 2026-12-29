"""Actualización de extremo a extremo: descarga incremental → almacén → indicadores → web.

Cada fuente se actualiza por separado y un fallo en una no detiene a las demás (se informa
al final y el proceso termina con código 1 si alguna falló, después de construir con lo que
haya). Es lo que ejecuta el workflow semanal de GitHub Actions.

Modos:

- por defecto (semanal): solo los periodos recientes de cada fuente (mes en curso y
  anteriores que la fuente aún completa);
- ``--completo``: histórico entero desde 2019 (primera carga o reconstrucción);
- ``--fuentes``: elige fuentes principales y series del portal (p. ej. ``--fuentes bdns fisabio``);
- ``--sin-construir``: solo descarga (lo usa la carga inicial en paralelo).

Las fuentes mensuales se revisan en los siete primeros días del mes. Los datos electorales
y los municipios de la DANA se consultan con ``--completo`` o si se solicitan explícitamente.

Uso:
    uv run python -m pipeline.actualizar
    uv run python -m pipeline.actualizar --completo --fuentes placsp --placsp-desde 2019-01 \\
        --placsp-hasta 2019-12 --sin-construir
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
import time
import traceback
from collections.abc import Callable

from ingest.http import RAW_DIR
from pipeline.periodos import PRIMER_ANIO

HOY = dt.date.today()


def _mes(d: dt.date, atras: int) -> dt.date:
    """Primer día del mes ``atras`` meses antes de ``d``."""
    y, m = d.year, d.month - atras
    while m <= 0:
        y, m = y - 1, m + 12
    return dt.date(y, m, 1)


def _py(*args: str) -> None:
    """Ejecuta ``python -m ...`` en un proceso aparte (aisla memoria y argv)."""
    subprocess.run([sys.executable, "-m", *args], check=True)


# --------------------------------------------------------------------------- fuentes


def placsp(completo: bool, desde: str | None = None, hasta: str | None = None) -> None:
    desde = desde or (f"{PRIMER_ANIO}-01" if completo else f"{_mes(HOY, 2):%Y-%m}")
    hasta = hasta or f"{HOY:%Y-%m}"
    _py("ingest.placsp_bulk", "--desde", desde, "--hasta", hasta, "--workers", "2",
        "--borrar-zip")  # fmt: skip


def bdns(completo: bool) -> None:
    from ingest import bdns as b

    # La API solo expone los últimos 4 años.
    desde = dt.date(HOY.year - 4, HOY.month, 1) if completo else _mes(HOY, 2)
    for tipo in ("concesiones", "convocatorias"):
        b.descargar(tipo, desde, HOY)
    b.descargar_detalles()


def borme(completo: bool) -> None:
    from ingest import borme as b

    if completo:
        desde = dt.date(PRIMER_ANIO, 1, 1)
    else:
        dias = sorted((RAW_DIR / "borme").glob("*/*.jsonl"))
        ultimo = dt.datetime.strptime(dias[-1].stem, "%Y%m%d").date() if dias else None
        # Revisar también huecos entre boletines ya presentes. Los días completos se omiten.
        desde = min(ultimo or HOY, HOY - dt.timedelta(days=30))
    b.descargar(desde, HOY)


def ted(completo: bool) -> None:
    desde = f"{PRIMER_ANIO}-01" if completo else f"{_mes(HOY, 2):%Y-%m}"
    args = ["ingest.ted", "--desde", desde]
    if not completo:
        args.append("--forzar")
    _py(*args)


def gva_subvenciones(completo: bool) -> None:
    from ingest import gva_subvenciones as g

    g.descargar(g.PRIMER_ANIO, completo=completo)


def regcon(completo: bool) -> None:
    """Relee también el ejercicio anterior cuando la ventana reciente cruza enero."""
    base = RAW_DIR / "gva_oberta"
    refrescar = PRIMER_ANIO if completo else _mes(HOY, 2).year
    _py("ingest.gva_oberta", "contratos", str(PRIMER_ANIO), str(HOY.year), str(refrescar))
    # Solo cuando el nuevo se ha generado: los de años anteriores (regcon_2019_AAAA).
    for viejo in base.glob("regcon_*.jsonl"):
        if viejo.name != f"regcon_{PRIMER_ANIO}_{HOY.year}.jsonl":
            viejo.unlink()
    _py("ingest.gva_oberta", "regia")


def nefis(completo: bool) -> None:
    """El almacén descarga los CSV ausentes. Refresca los abiertos sin borrar la copia
    previa si falla la descarga, incluido el ejercicio anterior hasta publicar diciembre."""
    from ingest import gva_ckan as g

    for anio in (HOY.year - 1, HOY.year):
        for tipo in ("gasto", "ingreso"):
            fichero = g.RAW / f"ejecucion_{tipo}s_{anio}.csv"
            if not fichero.exists():
                continue
            if anio < HOY.year and g.ultimo_mes(fichero, anio) == 12:
                continue
            g.descargar_ejecucion(anio, tipo, actualizar=True)


def legal(completo: bool) -> None:
    from analysis import dana

    fallos = []
    for modulo in ("legal.boe", "legal.dogv"):
        try:
            _py(modulo, "--todas")
        except subprocess.CalledProcessError:
            fallos.append(modulo)
    dana.decretos_dana(refrescar=True)
    if fallos:
        raise RuntimeError("Sin actualizar " + ", ".join(fallos))


def festivos(completo: bool) -> None:
    _py("ingest.calendario_laboral")


def hacienda(completo: bool) -> None:
    """Ediciones provisionales y definitivas, sin mezclar versiones del mismo año."""
    from ingest import hacienda_eell as h

    for (tipo, anio), avance in sorted(h.publicaciones().items()):
        if anio >= PRIMER_ANIO and h.actualizar_edicion(anio, tipo, avance):
            print(f"  CONPREL {tipo} {anio} · {avance or 'definitivo'}")


SEMILLA_SINDICATURA = RAW_DIR.parent / "semillas" / "sindicatura" / "control_intern.csv"


def sindicatura(completo: bool) -> None:
    """Versionar ambas extracciones solo si se verifica toda la serie."""
    from ingest.semilla_fiscalizacion import versionar

    _py("ingest.sindicatura_control")
    _py("ingest.sindicatura_contratacion")
    versionar()


def bdgel(completo: bool) -> None:
    """Inventario de entes locales (Hacienda): si falla, se conserva la copia versionada."""
    _py("ingest.bdgel")


def dotaciones(completo: bool) -> None:
    from ingest import dotaciones as grupos

    grupos.actualizar()


def registros(completo: bool) -> None:
    _py("ingest.registros")


def electoral(completo: bool) -> None:
    _py("ingest.electoral")


def dana_municipios(completo: bool) -> None:
    _py("ingest.dana_municipios")  # listado oficial, estable: se guarda en data/semillas


SEMANALES: dict[str, Callable[[bool], None]] = {
    "placsp": placsp,
    "bdns": bdns,
    "borme": borme,
    "ted": ted,
    "gva_subvenciones": gva_subvenciones,
    "regcon": regcon,
    "nefis": nefis,
    "legal": legal,
}
MENSUALES: dict[str, Callable[[bool], None]] = {
    "festivos": festivos,
    "hacienda": hacienda,
    "sindicatura": sindicatura,
    "registros": registros,
    "bdgel": bdgel,
    "dotaciones": dotaciones,
}
SOLO_COMPLETO: dict[str, Callable[[bool], None]] = {
    "electoral": electoral,
    "dana_municipios": dana_municipios,
}
FUENTES = {**SEMANALES, **MENSUALES, **SOLO_COMPLETO}


def construir() -> list[str]:
    """Almacén, indicadores y exportación. Los estudios (cambio de gobierno, validación,
    verificaciones, pagos) dependen de fuentes o servicios que pueden fallar: si fallan, se
    exporta igualmente."""
    _py("warehouse.build")
    _py("analysis.run")
    fallos = []
    for estudio in (
        "analysis.politica",
        "analysis.verificaciones",  # TED y PLACSP: comprueba las listas de cruces
        "analysis.pagos",  # convocatorias con más pagado que concedido
        "analysis.conflictos",  # cargos públicos ↔ BORME ↔ contratos (no se publica)
        # Redes vuelve a puntuar tras detectar adjudicaciones vinculadas.
        "analysis.redes",  # empresas vinculadas por administradores comunes
        "analysis.validacion",
        "analysis.validacion_contratos",  # contratos revisados por la Sindicatura
        "analysis.medios",  # publicidad institucional y ayudas a medios
        "analysis.medios_audiencias",  # dinero frente a audiencia (datos a mano, local)
        "ingest.publicidad_institucional",  # informes GVA de publicidad (PDF a mano, local)
        "analysis.publicidad_institucional",  # reparto por medio de esos informes
        "analysis.modelo_contratos",  # pesos ajustados a la Sindicatura (comparación)
        "analysis.ciclo_electoral",  # gasto municipal antes de las elecciones locales
        "analysis.partidos",  # financiación de los partidos (semillas de partidos)
        "analysis.anomalias",  # Benford y contratos atípicos
        "analysis.agenda",  # agenda de altos cargos ↔ empresas (descarga manual, local)
        "analysis.compatibilidades",  # compatibilidades ↔ contratistas (interno)
    ):
        try:
            _py(estudio)
        except subprocess.CalledProcessError:
            fallos.append(estudio)
    _py("analysis.export_site")
    return fallos


def opciones(argv: list[str] | None = None) -> argparse.Namespace:
    from analysis.portal.catalogo import catalogo

    series = {f.id for f in catalogo(None, None, None)}
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--completo", action="store_true")
    ap.add_argument("--fuentes", nargs="+", choices=sorted(FUENTES.keys() | series))
    ap.add_argument("--sin-construir", action="store_true")
    ap.add_argument("--placsp-desde")
    ap.add_argument("--placsp-hasta")
    a = ap.parse_args(argv)

    if a.fuentes:
        if a.sin_construir and series.intersection(a.fuentes):
            ap.error("Las series del portal necesitan el almacén. Quita --sin-construir.")
        a.fuentes = list(dict.fromkeys(a.fuentes))
    return a


def main(argv: list[str] | None = None) -> int:
    a = opciones(argv)
    if a.fuentes:
        elegidas = a.fuentes
    elif a.completo:
        elegidas = list(FUENTES)
    else:
        elegidas = list(SEMANALES) + (list(MENSUALES) if HOY.day <= 7 else [])

    fallos = []
    for nombre in elegidas:
        if nombre not in FUENTES:
            continue  # Se procesa después con el directorio y las tablas del almacén.
        t0 = time.time()
        print(f"== {nombre}", flush=True)
        try:
            if nombre == "placsp":
                placsp(a.completo, a.placsp_desde, a.placsp_hasta)
            else:
                FUENTES[nombre](a.completo)
            print(f"   {nombre}: OK ({time.time() - t0:.0f} s)", flush=True)
        except Exception:  # noqa: BLE001 - se sigue con las demás fuentes
            traceback.print_exc()
            if (
                a.sin_construir
                and nombre == "sindicatura"
                and SEMILLA_SINDICATURA.is_file()
                and (SEMILLA_SINDICATURA.parent / "incidencias_contratacion.jsonl").is_file()
            ):
                print(
                    "::warning::Sindicatura sin conexión. Se usan los informes versionados."
                )
                continue
            fallos.append(nombre)
            print(f"   {nombre}: FALLO ({time.time() - t0:.0f} s)", flush=True)

    if not a.sin_construir:
        from analysis.portal import control, publicar
        from analysis.portal.comun import DATA

        marca = RAW_DIR.parent / "logs" / "portal.validado"
        marca.unlink(missing_ok=True)
        anterior = control.leer(DATA / "resumen.json")
        volumen = control.volumen_anual(DATA)
        print("== almacén, indicadores y exportación", flush=True)
        fallos += construir()
        control.comprobar_panel(DATA, volumen)
        control.comprobar_fiscalizacion(DATA, fallos)
        print("== series municipales, tesorería, investigaciones e índices", flush=True)
        conservadas = publicar.construir(
            DATA, elegidas=elegidas, avisos=fallos, red=not a.fuentes, antes=anterior
        )
        print("== verificar los ficheros públicos", flush=True)
        control.comprobar_manifiesto(DATA)
        control.comprobar_publicacion(DATA)
        marca.parent.mkdir(exist_ok=True, parents=True)
        marca.write_text(HOY.isoformat())
        fallos += conservadas
    if fallos:
        print(f"Fuentes con fallos: {', '.join(fallos)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
