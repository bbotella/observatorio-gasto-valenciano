"""Perímetro institucional y rendición de cuentas. La adscripción es anual."""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from collections import Counter

import polars as pl

from analysis.portal.compradores import locales
from analysis.portal.comun import cabecera, clave, tabla, texto, unico
from analysis.portal.identidad import PATRON_PJ
from ingest.hacienda_eell import dir3_eell
from ingest.publicos import recibo

CAMPOS = [
    "Exercici",
    "Nivell",
    "Adscripció",
    "NIF",
    "Tipus d'ens",
    "Nom",
    "Àmbit territorial",
    "NIF ens principal",
    "Nombre d'ens de la unitat institucional",
    "Tipus ens principal",
    "Nom ens principal",
    "Data alta",
    "Data baixa",
    "Compte General",
    "Comptes retuts",
    "Data de rendició",
    "Demora en dies",
    "Incidències / Observacions",
]
ESTADOS = {
    "En termini": "En plazo",
    "Fora de termini": "Fuera de plazo",
    "No": "Sin rendición registrada",
    "": "Sin indicación",
}
AMBITOS = {"Local": "Local", "Autonòmic": "Autonómico", "Multinivell": "Multinivel"}
ADSCRIPCIONES = {"Principal": "Principal", "Adscrit": "Adscrita", "A determinar": "Por determinar"}


def mapa_ine(rutas, municipios):
    (directorio,) = (p for p in rutas if p.name == "dir3-eell.xlsx")
    mapa = {
        nif: adm for nif, (_, adm) in locales(dir3_eell(directorio)).items() if adm in municipios
    }
    if set(mapa.values()) != set(municipios) or len(mapa) != len(municipios):
        raise ValueError("DIR3 no identifica unívocamente los ayuntamientos")
    return mapa


def _nif(valor):
    nif = texto(valor).upper()
    if not nif or nif == "A DETERMINAR":
        return None
    if not re.fullmatch(PATRON_PJ, nif) or nif[1:] in ("00000000", "99999999"):
        raise ValueError("Identificador de persona jurídica no válido en el inventario")
    return nif


def _fecha(valor):
    return valor.isoformat() if valor else None


def filas_invens(ruta):
    campos, filas = cabecera(tabla(ruta), "Exercici")
    if list(map(clave, campos)) != list(map(clave, CAMPOS)):
        raise ValueError("Han cambiado las columnas de INVENS")
    return [(i, f) for i, f in enumerate(filas, 2) if any(f)]


def contraste_pdf(contenido):
    """El PDF diligenciado puede terminar un ejercicio antes del Excel."""
    pares = {}
    for pagina, bloque in enumerate(contenido.split("\f"), 1):
        for linea in bloque.splitlines():
            v = linea.split()
            if len(v) < 5 or v[1:3] != ["Local", "Principal"] or v[4] != "Ajuntament":
                continue
            id_ = (int(v[0]), _nif(v[3]))
            estado = next((k for k in ("Fora de termini", "En termini") if k in linea), None)
            if estado is None and re.search(r"Sí\s+No\b", linea):
                estado = "No"
            if id_ in pares or estado is None:
                raise ValueError("Estado municipal duplicado o ilegible en el PDF de INVENS")
            pares[id_] = estado, pagina
    if not pares:
        raise ValueError("Falta el anexo municipal de INVENS")
    return pares


def preparar_invens(filas, mapa, corte, pdf):
    resultados, aytos = [], {}
    for numero, r in filas:
        anio = int(r[0])
        nif, principal = _nif(r[3]), _nif(r[7])
        condicion, tipo, estado = texto(r[2]), texto(r[4]), texto(r[14])
        if condicion == "Principal" and principal != nif:
            raise ValueError("Entidad principal inconsistente")
        if (estado in ("En termini", "Fora de termini")) != bool(r[15]):
            raise ValueError("Estado sin fecha de rendición o fecha sin estado")
        pagina = None
        if tipo == "Ajuntament":
            if nif not in mapa or condicion != "Principal" or (anio, nif) in aytos:
                raise ValueError("Ayuntamiento sin correspondencia inequívoca en INVENS")
            aytos[anio, nif] = estado
            pagina = pdf.get((anio, nif), (None, None))[1]
        resultados.append(
            {
                "anio": anio,
                "ambito": AMBITOS[texto(r[1])],
                "adscripcion": ADSCRIPCIONES[condicion],
                "nif": nif,
                "tipo": tipo,
                "nombre": texto(r[5]),
                "territorio": texto(r[6]),
                "nif_matriz": principal,
                "matriz": texto(r[10]) or None,
                "ine": mapa.get(principal),
                "alta": _fecha(r[11]),
                "baja": _fecha(r[12]),
                "cuenta_general": texto(r[13]),
                "rendicion": ESTADOS[estado],
                "presentada": _fecha(r[15]),
                "fecha_dudosa": bool(r[15] and r[15].year <= anio),
                "demora": int(r[16]) if r[16] != "" else None,
                "fila": numero,
                "pagina": pagina,
                "corte": corte,
            }
        )
    # Comprobar cada municipio de cada ejercicio común, nunca inferir un año ausente.
    comunes = {a for a, _ in pdf}
    if {k: v for k, v in aytos.items() if k[0] in comunes} != {k: v[0] for k, v in pdf.items()}:
        raise ValueError("Libro y PDF de INVENS discrepan")
    anios = {r["anio"] for r in resultados}
    if not comunes or set(aytos) != {(a, n) for a in anios for n in mapa}:
        raise ValueError("Falta un municipio o un ejercicio en INVENS")
    df = pl.DataFrame(resultados, infer_schema_length=None).sort("anio", "fila")
    unico(df.filter(pl.col("nif").is_not_null()), "anio", "nif")
    return df


def invens(rutas, municipios):
    (libro,) = (p for p in rutas if p.name == "invens.xlsx")
    (pdf,) = (p for p in rutas if p.name == "invens.pdf")
    fecha = re.search(r"(\d\d)[_-](\d\d)[_-](20\d\d)", recibo(pdf)["url"])
    if not fecha:
        raise ValueError("El corte de INVENS requiere revisión")
    corte = dt.date(int(fecha[3]), int(fecha[2]), int(fecha[1])).isoformat()
    anexo = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], timeout=120).decode()
    return preparar_invens(
        filas_invens(libro), mapa_ine(rutas, municipios), corte, contraste_pdf(anexo)
    )


def invente(rutas, censo):
    """Acotar el inventario nacional al último INVENS validado, incluso si se conservó."""
    if {p.name for p in rutas} != {f"invente-{n}.json" for n in range(3)}:
        raise ValueError("Se requieren los tres ámbitos del inventario estatal")
    invens = pl.read_parquet(censo, columns=["nif", "corte"])
    nifs = set(invens["nif"].drop_nulls())
    if not nifs or invens["corte"].n_unique() != 1 or invens["corte"].null_count():
        raise ValueError("Falta un corte único y válido de INVENS")
    cruces = []
    for path in sorted(p for p in rutas if p.suffix == ".json"):
        ambito = {"0": "Compartido", "1": "Autonómico", "2": "Local"}[path.stem.split("-")[-1]]
        filas = json.loads(path.read_bytes())["EntidadesSPI"]
        if not filas:
            raise ValueError("Ámbito vacío en INVENTE")
        for r in filas:
            nif = (r["nif"] or "").strip().upper()
            if nif not in nifs:
                continue
            if not re.fullmatch(r"INV\d+", r["codigoInvente"]):
                raise ValueError("Código de INVENTE desconocido")
            cruces.append(
                {
                    "nif": nif,
                    "inventario": r["codigoInvente"],
                    "ambito": ambito,
                    "nombre": texto(r["nombre"]),
                    "dir3": texto(r["codigoDir3"] or "") or None,
                    "alta": dt.datetime.strptime(r["fechaAlta"], "%d/%m/%Y").date().isoformat()
                    if r["fechaAlta"]
                    else None,
                    "corte": recibo(path)["fecha"],
                    "corte_invens": invens["corte"][0],
                }
            )
    veces = Counter(f["nif"] for f in cruces)
    return unico(
        pl.DataFrame([f for f in cruces if veces[f["nif"]] == 1], infer_schema_length=None).sort(
            "nif"
        ),
        "nif",
    )
