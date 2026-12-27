"""Conciliación por convocatoria y NIF público local. No se imputan ceros a ausencias."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

import polars as pl

from analysis.conciliacion_fondo import PROV, _anexo, _bdns, _unico
from analysis.portal import transferencias
from analysis.portal.comun import clave, marco, unico
from analysis.portal.finanzas import TOPONIMOS
from ingest.fondos import convocatorias
from ingest.hacienda_eell import dir3_eell
from ingest.http import RAW_DIR, ROOT
from ingest.publicos import recibo
from ingest.sindicatura_control import claves_desde_nombres, mapear_ine, texto_paginas

# Transcripción de las páginas 8–12 del único anexo escaneado, sujeta a la huella del PDF.
ESCANEOS = {
    "412c56e9086540cf979d99363732d2d3385f73090678fe9a9392314bc1c0d20d": "724345.csv",
}
VARIANTES = TOPONIMOS | {
    "POBLADETORNESALA": "Pobla Tornesa, la",
    "BALLESTAREL": "Ballestar (*)",
    "VALLDALMONACID": "Vall de Almonacid",
    "VALLDEGALLINERA": "Vall de Gallinera, la",
}


def _por_codigo(filas, municipios, directorio):
    unidades = {
        r["dir3"][3:8]: r
        for r in directorio
        if r["dir3"].startswith("L01") and r["estado_dir3"] == "V"
    }
    anexo = {}
    for pagina, ine, euros in filas:
        r = unidades[ine]
        fila = (ine, municipios[ine], r["dir3"], len(anexo) + 1, pagina, euros)
        _unico(anexo, r["nif"], fila)
    return anexo


def _transcripcion(archivo, municipios):
    claves = claves_desde_nombres(list(municipios.items()))
    with (ROOT / "data" / "semillas" / "fcm" / archivo).open() as f:
        for r in csv.DictReader(f, delimiter=";"):
            nombre = VARIANTES.get(clave(r["municipio"]), r["municipio"])
            opciones = {mapear_ine(nombre, prov, "ayuntamiento", claves) for prov in PROV.values()}
            opciones.discard(None)
            if len(opciones) != 1:
                raise ValueError(f"Municipio ambiguo en el documento escaneado: {nombre}")
            yield int(r["pagina"]), opciones.pop(), Decimal(r["euros"])


def _lineas(pag):
    # Cambios históricos de topónimo, celdas que ocupan dos líneas y formato sin €.
    pag = re.sub(r"del Niño\s*\n\s*Perdido", "del Niño Perdido", pag)
    pag = re.sub(r"de las\s*\n\s*Nieves", "de las Nieves", pag)
    pag = re.sub(r"Vicente del\s*\n\s*Raspeig", "Vicente del Raspeig", pag)
    pag = re.sub(r"Torre\s*\n\s*Manzanas", "Torremanzanas", pag)
    pag = re.sub(r"Maçanes,\s*\n\s*la/Torremanzanas", "Maçanes, la/Torremanzanas", pag)
    pag = re.sub(
        r"(?m)^[ \t]*(.+?)(?= +(?:València/Valencia|Castelló/Castellón|Alacant/Alicante))",
        lambda m: VARIANTES.get(clave(m[1]), m[1]),
        pag,
    )
    return re.sub(r"(?m)(/\w+ +[\d.]+\.\d{3}) *$", r"\1 €", pag)


def anexo_fondo(pdf: Path, municipios, directorio):
    huella = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if huella in ESCANEOS:
        filas = _transcripcion(ESCANEOS[huella], municipios)
        return _por_codigo(filas, municipios, directorio)
    paginas = texto_paginas(pdf)
    inicio = max(
        (i for i, t in enumerate(paginas) if "corrección de errores" in t.lower()), default=0
    )
    codigos = [
        (i + 1, m[1], Decimal(m[2].replace(".", "").replace(",", ".")))
        for i, pagina in enumerate(paginas)
        if i >= inicio
        for m in re.finditer(r"(?m)^\s*(\d{5}) +- +[^\n]+?\s+([\d.]+(?:,\d\d)?)\s*€", pagina)
    ]
    if codigos:
        return _por_codigo(codigos, municipios, directorio)
    normalizadas = [_lineas(texto) for texto in paginas]
    primera = next(
        (
            i + 1
            for i, t in enumerate(normalizadas)
            if i >= inicio and len(re.findall(r"(?m)[\d.]+(?:,\d\d)?\s*€\s*$", t)) >= 8
        ),
        None,
    )
    if primera is None:
        raise ValueError("Anexo sin filas reconocibles")
    return _anexo(normalizadas, primera, municipios, directorio)


def concesiones_gva(codigos, carpeta=RAW_DIR / "gva_subv"):
    cols = ["cod_bdns", "beneficiario_nif", "importe", "pagado"]
    df = (
        pl.scan_parquet(carpeta / "*.parquet")
        .select(cols)
        .filter(pl.col("cod_bdns").is_in(codigos))
        .collect()
    )
    resultado = {}
    for cod, nif, euros, pagado in df.iter_rows():
        _unico(resultado.setdefault(cod, {}), nif, (Decimal(str(euros)), pagado))
    return resultado


def contraste(asignado, bdns, gva, hay_gva=True):
    if asignado is None:
        return "Sin fila en el anexo"
    if bdns is None and gva is None and hay_gva:
        return "Sin fila en ambos registros"
    if bdns is None:
        return "Sin fila en BDNS"
    if gva is None and hay_gva:
        return "Sin fila en GVA"
    if asignado != bdns or (hay_gva and asignado != gva):
        return "Cuantías distintas"
    return "Coinciden" if hay_gva else "Coinciden anexo y BDNS"


def fondo(base: Path, municipios):
    directorio = dir3_eell(base / "dir3-eell.xlsx").to_dicts()
    convocadas = list(convocatorias(base / "consulta-fondo.json"))
    gva = concesiones_gva([r["numeroConvocatoria"] for r in convocadas])
    filas = []
    for r in convocadas:
        cod = r["numeroConvocatoria"]
        titulo = clave(r["descripcion"])
        linea = (
            "Complementaria"
            if "COMPLEMENTARIA" in titulo
            else "Despoblamiento"
            if "DESPOBLA" in titulo
            else "General"
        )
        anio = int(r["fechaRecepcion"][:4])
        pdf = base / f"fcm-{cod}.pdf"
        asignaciones = anexo_fondo(pdf, municipios, directorio)
        b = _bdns(json.loads(pdf.with_suffix(".json").read_bytes()), cod)
        g = gva.get(cod, {})
        if not asignaciones or (b.keys() | g.keys()) - asignaciones.keys():
            raise ValueError(f"Hay entidades sin identificar en el anexo de {cod}")
        if linea == "General" and len(asignaciones) < len(municipios):
            raise ValueError(f"Faltan municipios en {cod}")
        for nif, (ine, nombre, dir3, orden, pag, valor) in asignaciones.items():
            bv, concesion = b.get(nif, (None, None))
            gv, pago = g.get(nif, (None, None))
            estado = contraste(valor, bv, gv, bool(g))
            filas.append(
                (
                    anio,
                    linea,
                    cod,
                    ine or None,
                    nombre,
                    dir3,
                    nif,
                    orden,
                    pag,
                    float(valor),
                    float(gv) if gv is not None else None,
                    float(bv) if bv is not None else None,
                    pago,
                    concesion,
                    estado,
                    not estado.startswith("Coinciden"),
                    bool(g),
                    recibo(pdf)["url"],
                )
            )
    return unico(
        marco(
            filas,
            "anio",
            "linea",
            "bdns",
            "ine",
            "municipio",
            "dir3",
            "nif",
            "orden",
            "pagina",
            "anexo",
            "gva",
            "registro",
            "pagado",
            "concesion",
            "estado",
            "diferencia",
            "hay_gva",
            "pdf",
        ),
        "bdns",
        "dir3",
    ).join(
        transferencias.convocatorias(base, {r["numeroConvocatoria"] for r in convocadas}),
        on="bdns",
        how="left",
        validate="m:1",
    )
