"""Cotejar las obligaciones de la fundación con dos publicaciones del Registro de Convenios."""

from __future__ import annotations

import datetime as dt
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal

import polars as pl

from analysis.portal.comun import clave, tabla, texto, unico
from ingest.http import ROOT
from ingest.publicos import recibo


def numero(cadena):
    # La inscripción puede llevar ceros iniciales, prefijo «Sí INF» o espacios.
    # No se infiere el año a partir de la fecha de firma.
    partes = re.findall(r"(?<!\d)(\d+)\s*/\s*(20\d\d)(?!\d)", cadena or "")
    if len(partes) != 1:
        return None
    n, anio = partes[0]
    return f"{int(n)}/{anio}" if int(n) else None


def cantidad(v):
    if v is None or texto(v).upper() in {"", "N/A", "CLÁUSULA III", "A DETERMINAR"}:
        return None
    if isinstance(v, str) and re.fullmatch(r"\d{1,3}(?:\.\d{3})*,\d\d\s*€?", texto(v)):
        v = texto(v).rstrip("€ ").replace(".", "").replace(",", ".")
    n = Decimal(str(v))
    if not n.is_finite() or n < 0 or n != n.quantize(Decimal("0.01")):
        raise ValueError("Obligación económica de Fisabio no reconocida")
    return float(n)


def leer(hoja, anio, url):
    cab = next(i for i, fila in enumerate(hoja) if "Entidad" in fila)
    inicio = hoja[cab].index("Entidad")
    nombres = [clave(c) for c in hoja[cab][inicio : inicio + 7]]
    if (
        nombres[:4] != ["ENTIDAD", "FECHADEFIRMA", "DURACION", "OBJETO"]
        or nombres[4] not in {"OBLIGACIONES", "OBLIGACIONESECONOMICAS"}
        or nombres[5:] != ["INSCRIPCIONREGISTROGVA", "PUBLICACIONREGISTRODECONVENIOSGVA"]
    ):
        raise ValueError("Han cambiado las columnas de convenios de Fisabio")
    for pos, fila in enumerate(hoja[cab + 1 :], cab + 2):
        if not any(v is not None and v != "" for v in fila):
            continue
        entidad, firma, _, objeto, v, inscripcion, publicacion = fila[inicio : inicio + 7]
        num = numero(inscripcion)
        if not entidad or not objeto or not num:
            raise ValueError("Fila de Fisabio sin convenio o inscripción inequívoca")
        if isinstance(firma, dt.datetime):
            firma = firma.date()
        fecha = firma.isoformat() if isinstance(firma, dt.date) else None
        # Se conservan las erratas del original. Una fecha incompleta no enlaza convenios.
        if not fecha and not re.fullmatch(r"[\d/.-]{6,12}", texto(firma)):
            raise ValueError("Formato de fecha no reconocido en el archivo de Fisabio")
        if "CONFIDENCIAL" in clave(publicacion):
            acceso = "Confidencial según Fisabio"
        elif clave(publicacion).startswith("CONSULTA"):
            acceso = "Consulta indicada"
        else:
            raise ValueError("Disponibilidad desconocida del texto del convenio")
        # No se recogen las partes, el objeto ni los enlaces incrustados o las firmas.
        yield {
            "anio": anio,
            "fila": pos,
            "registro": num,
            "fecha": fecha,
            "fecha_incompleta": None if fecha else texto(firma),
            "importe": cantidad(v),
            "acceso": acceso,
            "url": url,
        }


def libros(rutas):
    filas = []
    for path in rutas:
        anio = int(path.stem.split("-")[-1])
        datos = list(leer(tabla(path), anio, recibo(path)["url"]))
        if not datos:
            raise ValueError("Libro vacío de Fisabio")
        filas.extend(datos)
    return unico(
        pl.DataFrame(
            filas,
            schema_overrides={
                "importe": pl.Float64,
                "fecha": pl.String,
                "fecha_incompleta": pl.String,
            },
        ),
        "anio",
        "fila",
    )


def por_inscripcion(t):
    grupos = defaultdict(list)
    for r in t.iter_rows(named=True):
        if n := numero(r["numero_registro"]):
            grupos[n].append(r)
    return grupos


def comparar(fila, repeticiones, grupo, historico=False):
    if repeticiones != 1 or len(grupo) > 1:
        return "Inscripción repetida", None
    if not grupo:
        return "Sin coincidencia", None
    (r,) = grupo
    entidad = clave(r.get("organo"))
    if not historico:
        # Algunas fichas antiguas sustituyen las vocales acentuadas por U+FFFD.
        # Reconocer la denominación completa sin cambiar el título de origen.
        entidad += clave(
            r["titulo"].replace(
                "INVESTIGACI�N SANITARIA Y BIOM�DICA", "INVESTIGACIÓN SANITARIA Y BIOMÉDICA"
            )
        )
    if "FISABIO" not in entidad and "INVESTIGACIONSANITARIAYBIOMEDICA" not in entidad:
        return "Entidad sin confirmar", None
    if not fila["fecha"]:
        return "Fecha sin validar", None
    if fila["fecha"] != r["fecha"]:
        return "Fechas distintas", None
    if fila["importe"] is None or r["importe"] is None:
        return "Sin cuantía comparable", r
    iguales = round(fila["importe"] * 100) == round(r["importe"] * 100)
    return "Mismo importe" if iguales else "Importes distintos", r


def contraste_archivo(fila, anterior, revisiones):
    """Solo se conserva la nota si las dos fuentes siguen diciendo lo revisado."""
    if not anterior or fila.get("acceso") != "Consulta indicada":
        return None, None
    r = revisiones.get(anterior["convenio_id"])
    if (
        not r
        or any(fila.get(k) != r[k] for k in ("anio", "fila", "registro", "fecha", "url"))
        or fila["importe"] is None
        or anterior["importe"] is None
        or r["centimos_csv"] != 0
        or r["centimos_libro"] <= 0
        or round(fila["importe"] * 100) != r["centimos_libro"]
        or round(anterior["importe"] * 100) != r["centimos_csv"]
    ):
        return None, None
    if not re.fullmatch(r"[a-f0-9]{64}", r["sha256_adjunto"]):
        raise ValueError("Huella incorrecta en el contraste con el adjunto de Fisabio")
    nota = (
        f"La {r['apartado']} del documento enlazado desde la fila {fila['fila']} "
        f"del libro confirma la aportación indicada por Fisabio. "
        f"El CSV consigna cero. Consulta del {dt.date.fromisoformat(r['consulta']):%d/%m/%Y}."
    )
    return nota, r["sha256_adjunto"]


def cruzar(libros, registro, abiertos):
    """Una línea por fila de los libros. Un número repetido en una fuente no crea pares."""
    revisiones = json.loads((ROOT / "data/semillas/convenios/archivo_fisabio.json").read_bytes())
    cuenta = Counter(libros["registro"])
    fichas = por_inscripcion(registro)
    anteriores = por_inscripcion(abiertos)
    pares = []
    for fila in libros.iter_rows(named=True):
        k = fila["registro"]
        resultado, actual = comparar(fila, cuenta[k], fichas[k])
        anterior, csv = comparar(fila, cuenta[k], anteriores[k], True)
        nota, huella = contraste_archivo(fila, csv, revisiones)
        pares.append(
            {
                "anio": fila["anio"],
                "fila": fila["fila"],
                "contraste": resultado,
                "id": actual["id"] if actual else None,
                "archivo": anterior,
                "id_csv": csv["convenio_id"] if csv else None,
                "nota_archivo": nota,
                "huella_adjunto": huella,
            }
        )
    return unico(
        pl.DataFrame(
            pares,
            schema_overrides={
                "id": pl.String,
                "id_csv": pl.String,
                "nota_archivo": pl.String,
                "huella_adjunto": pl.String,
            },
        ),
        "anio",
        "fila",
    )
