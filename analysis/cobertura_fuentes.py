"""Contrasta muestras locales de Hacienda con los municipios publicados por el portal.

Uso, enlaces y límites en docs/fuentes/ampliacion.md. Solo lee ficheros locales.
Las cifras son recuentos de municipios, no una valoración de sus cuentas.
"""

import argparse
import re
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import openpyxl
import polars as pl

ENTIDADES = Path(__file__).resolve().parents[1] / "site/src/data/eell_entidades.parquet"


def _ine(codigo: str) -> str:
    """Hacienda escribe el tipo de ayuntamiento tanto A-A como AA."""
    m = re.fullmatch(r"17-(\d{2})-(\d{3})-A-?A-000", codigo)
    if not m:
        raise ValueError(f"Código municipal inesperado en la Comunitat Valenciana: {codigo}")
    return m[1] + m[2]


def _columna(fila, nombre):
    for i, valor in enumerate(fila):
        if " ".join(str(valor).split()).startswith(nombre):
            return i
    raise ValueError(f"Ha cambiado la cabecera, falta {nombre!r}")


def _datos(libro, tipo: str) -> Iterator[tuple[str, str, float | str | None]]:
    """Devuelve indicador, código INE y valor. Separa entidad principal y dependientes."""
    if tipo == "deuda":
        filas = iter(libro["Datos"].values)
        cab = next(f for f in filas if f[0] == "Ejercicio")
        importe = _columna(cab, "Deuda viva")
        for f in filas:
            if f[1] == "17":
                yield f"Deuda {f[0]}", f[3] + f[5], f[importe]
    elif tipo == "saldo":
        filas = iter(libro["T_AA_final_publicar"].values)
        cab = next(f for f in filas if f[0] and "entidad local" in str(f[0]).lower())
        columnas = {
            i: " ".join(c.split())
            for i, c in enumerate(cab)
            if isinstance(c, str) and ("Liquidación" in c or "Trimestre" in c)
        }
        for f in filas:
            if f[2:4] == ("A", "A"):
                for i, periodo in columnas.items():
                    yield f"413 {periodo}", f[0] + f[1], f[i]
    elif tipo == "pmp":
        for hoja in ("Cesión", "Variables"):
            filas = iter(libro[hoja].values)
            for cab in filas:
                if "Código de Entidad" in cab:
                    break
                if hoja == "Variables" and any("trimestralmente" in str(c) for c in cab):
                    return  # mes sin publicación trimestral
            else:
                raise ValueError(f"Falta la cabecera de PMP en {hoja}")
            importe = _columna(cab, "Periodo Medio de Pago")
            for f in filas:
                if f[1] == "Comunitat Valenciana" and f[4] == "Ayuntamiento":
                    yield f"PMP {hoja}", _ine(f[3]), f[importe]
    elif tipo == "cesel":
        filas = iter(libro["CE1a y CE2a"].values)
        cab = next(f for f in filas if "Código Ente Principal" in f)
        coste = _columna(cab, "coste_efectivo")
        for f in filas:
            if f[3] == "Ayuntamiento" and f[2] == f[5] and str(f[8]) == "165":
                yield "CESEL alumbrado", _ine(f[2]), f[coste]
    elif tipo == "compensaciones":
        filas = iter(libro["DANA Valencia"].values)
        cab = next(f for f in filas if "Código INE" in f)
        acumulado = _columna(cab, "Acumulado")
        for f in filas:
            if re.fullmatch(r"\d{5}", str(f[1])):
                yield "Compensación DANA", str(f[1]), f[acumulado]


def cobertura(ruta: Path, tipo: str, municipios: set[str]) -> list[dict]:
    series = {}
    with ruta.open("rb") as fichero:
        libro = openpyxl.load_workbook(fichero, read_only=True, data_only=True)
        try:
            for indicador, ine, valor in _datos(libro, tipo):
                if ine not in municipios:
                    continue
                datos = series.setdefault(indicador, {})
                if ine in datos:
                    raise ValueError(f"Municipio repetido en {indicador}: {ine}")
                if valor is None or not str(valor).strip():
                    valor = None
                elif not isinstance(valor, (int, float)) and not (
                    tipo == "saldo" and valor == "Saldo negativo"
                ):
                    raise ValueError(f"Valor no numérico en {indicador}: {ine}")
                datos[ine] = valor
        finally:
            libro.close()
    if not series:
        raise ValueError(f"Sin coincidencias en {ruta}, comprobar formato y ámbito")
    if tipo == "pmp":
        cesion = series.get("PMP Cesión", {})
        variables = series.get("PMP Variables", {})
        if cesion.keys() & variables.keys():
            raise ValueError("Un ayuntamiento figura en ambos regímenes de PMP")
        series["PMP conjunto"] = cesion | variables
    resultado = []
    for indicador, datos in series.items():
        valores = [v for v in datos.values() if isinstance(v, (int, float))]
        resultado.append(
            {
                "indicador": indicador,
                "con_fila": len(datos),
                "con_cifra": len(valores),
                "ceros": valores.count(0),
                "positivos": sum(v > 0 for v in valores),
                "negativos_sin_cifra": sum(v == "Saldo negativo" for v in datos.values()),
                "en_blanco": sum(v is None for v in datos.values()),
                "sin_fila": len(municipios) - len(datos),
            }
        )
        if tipo == "compensaciones" and valores:
            total = sum(Decimal(str(v)) for v in valores)
            resultado[-1]["acumulado_euros"] = f"{total:.2f}"
    return resultado


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entidades", type=Path, default=ENTIDADES)
    tipos = ("deuda", "saldo", "pmp", "cesel", "compensaciones")
    for tipo in tipos:
        parser.add_argument("--" + tipo, type=Path, action="append", default=[])
    args = parser.parse_args()
    if not any(getattr(args, t) for t in tipos):
        parser.error("Indica al menos un fichero XLSX")
    municipios = set(pl.read_parquet(args.entidades, columns=["codigo_ine"])["codigo_ine"])
    for tipo in tipos:
        for ruta in getattr(args, tipo):
            print(ruta.name)
            for fila in cobertura(ruta, tipo, municipios):
                print("  ", "  ".join(f"{k}={v}" for k, v in fila.items()))


if __name__ == "__main__":
    main()
