"""Verificar documentos de administraciones y entidades locales sin rehacer el almacén.

La opción --registrar solo actualiza la constancia de comprobación si coinciden
las URL y los bytes de los documentos con el manifiesto del portal. En el ZIP
de Tableau se comprueban los nombres y los bytes de cada archivo interior.
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from analysis.portal import control
from analysis.portal.catalogo import catalogo
from analysis.portal.comun import DATA
from ingest import cuentas_locales, dotaciones, sindicatura_contratacion, sindicatura_control
from ingest.publicos import Descargas, escribir_json, recibo

GRUPOS = (
    "planifica",
    "campanas",
    "ligate",
    "encargos_alicante",
    "caja_dip",
    "sindicatura",
    "saldo",
    "deuda",
    "deuda_provincial",
    "compensaciones",
    "dotaciones_DIP03",
    "vlc_ejecucion_gastos",
    "vlc_ejecucion_ingresos",
    "vlc_caja_fija",
    "vlc_nominativas",
    "vlc_pmp",
)
# A petición. Se pueden contrastar por separado el libro de Tableau, los inventarios
# y los listados anuales de convenios, sin descargar el resto del catálogo.
ADICIONALES = ("invens", "cuentas_locales", "invente", "impulsa", "fisabio")


def sindicom(descargas):
    informes = sindicatura_contratacion.descubrir()
    if not informes:
        raise ValueError("No se pudo verificar el índice de informes de contratación")
    urls = {p.url for p in informes}
    urls.update(
        sindicatura_control.url_informe(n)
        for n in sindicatura_control.descubrir_informes().values()
    )
    if any(urlsplit(url).hostname != "www.sindicom.gva.es" for url in urls):
        raise ValueError("Dominio inesperado en una publicación de la Sindicatura")
    return [descargas.archivo(f"informe-{i}.pdf", url) for i, url in enumerate(sorted(urls))]


def dotaciones_diputacion(descargas, documentos):
    # Repetir el descubrimiento sin tocar la semilla. Cualquier documento nuevo
    # exige volver a leer y validar el reparto antes de certificarlo.
    organismo = dotaciones.DIPA
    indice = dotaciones.INDICES[organismo]
    desde = min(int(d["ejercicio"]) for d in documentos)
    enlaces = dotaciones.publicaciones(
        descargas.pagina(indice), organismo, desde, descargas.hoy.year
    )
    return [descargas.archivo(f"reparto-{i}.xlsx", u) for i, (_, u, _) in enumerate(enlaces)]


def contrastar(actual, referencias):
    esperado = {r["url"]: control.huella_documento(r) for r in referencias}
    descargado = {r["url"]: control.huella_documento(r) for r in actual}
    if not esperado or len(esperado) != len(referencias) or len(descargado) != len(actual):
        raise ValueError("Referencias ausentes o repetidas")
    nuevas = descargado.keys() - esperado.keys()
    ausentes = esperado.keys() - descargado.keys()
    cambios = sum(esperado[u] != descargado[u] for u in esperado.keys() & descargado.keys())
    if nuevas or ausentes or cambios:
        raise ValueError(f"{len(nuevas)} nuevas, {len(ausentes)} ausentes, {cambios} revisadas")
    return {
        "fecha": dt.date.today().isoformat(),
        "documentos": len(actual),
        "huella": control.identidad_documentos(actual),
    }


def revisar(fuentes, descargas):
    referencia = {
        f["id"]: f["documentos"]
        for f in control.leer(DATA / "estado.json")["fuentes"]
        if f["id"] in fuentes
    }
    gestores = {f.id: f for f in catalogo({}, {}, None)}
    comprobaciones = {}
    for k in fuentes:
        print(f"== {k}", flush=True)
        try:
            if k == "sindicatura":
                rutas = sindicom(descargas)
            elif k == "dotaciones_DIP03":
                rutas = dotaciones_diputacion(descargas, referencia[k])
            else:
                rutas = gestores[k].archivos(descargas)
            actual = [recibo(p) | cuentas_locales.contenido(p) for p in rutas]
            comprobaciones[k] = contrastar(actual, referencia[k])
            unidad = "documento idéntico" if len(rutas) == 1 else "documentos idénticos"
            if any("sha256_contenido" in doc for doc in actual):
                unidad = "documentos con el mismo contenido"
            print(f"{k} · {len(rutas)} {unidad}", flush=True)
        except Exception as exc:
            print(f"{k} · falta verificar · {exc}", flush=True)
    return comprobaciones


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fuentes", nargs="+", choices=GRUPOS + ADICIONALES, default=GRUPOS)
    parser.add_argument(
        "--registrar",
        action="store_true",
        help="Guardar solo la fecha, el recuento y la huella conjunta",
    )
    args = parser.parse_args()
    with TemporaryDirectory() as carpeta:
        sesion = Descargas(Path(carpeta), forzar=True)
        try:
            verificado = revisar(args.fuentes, sesion)
        finally:
            sesion.sesion.close()
    if set(verificado) != set(args.fuentes):
        raise SystemExit("Faltan comprobaciones. Se conserva el registro anterior.")
    if args.registrar:
        previo = control.leer(control.VERIFICACIONES)
        escribir_json(control.VERIFICACIONES, previo | verificado)
    total = sum(x["documentos"] for x in verificado.values())
    print(total, "documento comprobado" if total == 1 else "documentos comprobados")


if __name__ == "__main__":
    main()
