"""Contrasta anexos del Fondo de Cooperación con BDNS y GVA, sin red ni almacén.

Imprime solo diferencias en CSV. Para documentos con rectificación se indica la primera
página del anexo corregido. Ver los ejemplos y límites en docs/fuentes/fondo_cooperacion.md.
"""

import argparse
import csv
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import polars as pl

from analysis.cobertura_fuentes import ENTIDADES
from ingest.hacienda_eell import dir3_eell
from ingest.sindicatura_control import clave_nombre, claves_desde_nombres, mapear_ine, texto_paginas

PROV = {"Alacant/Alicante": "03", "Castelló/Castellón": "12", "València/Valencia": "46"}
GENERAL = re.compile(r"(.*?)\s*(Alacant/Alicante|Castelló/Castellón|València/Valencia)$")
EUROS = re.compile(r"\s+([0-9.]+(?:,\d{2})?)\s*€$")
CAMPOS = (
    "codigo_ine", "municipio", "dir3", "orden_anexos", "pagina_dogv", "asignacion_dogv_eur",
    "importe_gva_eur", "importe_bdns_eur", "codigo_concesion_bdns", "contraste",
)  # fmt: skip


def _unico(tabla, clave, valor):
    if not clave or clave in tabla:
        raise ValueError(f"Identificador vacío o duplicado: {clave}")
    tabla[clave] = valor


def _anexo(paginas, primera, municipios, directorio):
    """Las filas de la línea general llevan provincia. Las de despoblamiento, comarca."""
    claves = claves_desde_nombres(list(municipios.items()))
    menores = {}
    unidades = {}
    for r in directorio:
        codigo = r["dir3"]
        if r["estado_dir3"] != "V":
            continue
        if codigo.startswith("L01"):
            _unico(unidades, codigo[3:8], r)
        elif codigo.startswith("L04"):
            nombre = r["nombre_dir3"].split(", Entidad Local Menor")[0]
            _unico(menores, (r["provincia"], clave_nombre(nombre)), r)
    resultado = {}
    for pagina, texto in enumerate(paginas, 1):
        if pagina < primera:
            continue
        lineas = texto.splitlines()
        for i, linea in enumerate(lineas):
            euros = EUROS.search(linea.strip())
            if not euros:
                continue
            izquierda = linea.strip()[: euros.start()].strip()
            if m := GENERAL.fullmatch(izquierda):
                # En los nombres a tres líneas, la cifra queda en la línea central.
                nombre = m[1] or (lineas[i - 1].strip() if i else "")
                provincias = [PROV[m[2]]]
            else:
                nombre = re.split(r"\s{2,}", izquierda)[0]
                provincias = PROV.values()
            if nombre.endswith("(*)") and m:
                nombre = nombre[:-3].strip()
                unidad = menores[PROV[m[2]], clave_nombre(nombre)]
                ine = ""
            else:
                posibles = {mapear_ine(nombre, p, "ayuntamiento", claves) for p in provincias}
                posibles.discard(None)
                if len(posibles) != 1:
                    raise ValueError(f"Revisar el topónimo de la página {pagina}: {nombre}")
                ine = posibles.pop()
                unidad = unidades[ine]
                nombre = municipios[ine]
            importe = Decimal(euros[1].replace(".", "").replace(",", "."))
            fila = (ine, nombre, unidad["dir3"], len(resultado) + 1, pagina, importe)
            _unico(resultado, unidad["nif"], fila)
    return resultado


def _bdns(datos, convocatoria):
    if not datos["last"] or datos["number"] != 0 or len(datos["content"]) != datos["totalElements"]:
        raise ValueError("La muestra BDNS no contiene todas las concesiones")
    registros = {}
    for r in datos["content"]:
        if str(r["numeroConvocatoria"]) != convocatoria:
            raise ValueError("La convocatoria de BDNS no coincide")
        nif = r["beneficiario"].split()[0]
        _unico(registros, nif, (Decimal(str(r["importe"])), r["codConcesion"]))
    return registros


def _gva(fichero, convocatoria):
    registros = {}
    for r in csv.DictReader(fichero, delimiter=";"):
        if r["cd_bdns"].strip() == convocatoria:
            _unico(registros, r["beneficiario"].strip(), Decimal(r["importe"].replace(",", ".")))
    if not registros:
        raise ValueError("La convocatoria no figura en el CSV de GVA")
    return registros


def diferencias(anexo, bdns, gva):
    if (bdns.keys() | gva.keys()) - anexo.keys():
        raise ValueError("Hay beneficiarios ajenos al anexo. Revisar la línea y el directorio")
    for nif, fila in anexo.items():
        importe, codigo = bdns.get(nif, (None, None))
        autonomico = gva.get(nif)
        if importe == autonomico == fila[-1]:
            continue
        if importe is None and autonomico is None:
            motivo = "sin_fila_gva_y_bdns"
        elif importe is None:
            motivo = "sin_fila_bdns"
        elif autonomico is None:
            motivo = "sin_fila_gva"
        elif importe != autonomico:
            motivo = "importes_distintos_gva_y_bdns"
        else:
            motivo = "importe_distinto_del_anexo"
        yield (*fila, autonomico, importe, codigo, motivo)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for nombre in ("pdf", "dir3", "bdns", "gva"):
        p.add_argument("--" + nombre, type=Path, required=True)
    p.add_argument("--convocatoria", required=True)
    p.add_argument("--primera-pagina", type=int, required=True)
    p.add_argument("--filas", type=int, required=True)
    p.add_argument("--total", type=Decimal, required=True)
    args = p.parse_args()
    municipios = dict(pl.read_parquet(ENTIDADES, columns=["codigo_ine", "nombre"]).rows())
    directorio = dir3_eell(args.dir3).iter_rows(named=True)
    anexo = _anexo(texto_paginas(args.pdf), args.primera_pagina, municipios, directorio)
    if not anexo or len(anexo) != args.filas or sum(r[-1] for r in anexo.values()) != args.total:
        p.error("El anexo no cuadra con el número de entidades y la suma de control")
    bdns = _bdns(json.loads(args.bdns.read_bytes(), parse_float=Decimal), args.convocatoria)
    with args.gva.open(encoding="utf-8-sig", newline="") as f:
        gva = _gva(f, args.convocatoria)
    filas = list(diferencias(anexo, bdns, gva))
    print(
        f"DOGV {len(anexo)}, GVA {len(gva)}, BDNS {len(bdns)}, diferencias {len(filas)}",
        file=sys.stderr,
    )
    salida = csv.writer(sys.stdout, lineterminator="\n")
    salida.writerow(CAMPOS)
    salida.writerows(filas)


if __name__ == "__main__":
    main()
