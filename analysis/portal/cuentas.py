"""Cuentas individuales de entidades locales y sociedades. Cruces por ejercicio y NIF."""

from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict

import polars as pl

from analysis.portal.comun import unico
from analysis.portal.identidad import PATRON_PJ
from analysis.portal.inventarios import mapa_ine
from ingest.estados_sindicatura import leer

FASES = [
    "inicial",
    "modificaciones",
    "definitivo",
    "obligaciones",
    "pagos",
    "pendiente",
    "remanente",
]


def _identificar(datos):
    anio, nif, entidad, nombre, tipo, fecha = datos
    if (
        not re.fullmatch(PATRON_PJ, nif)
        or not nombre
        or not isinstance(entidad, int)
        or entidad <= 0
    ):
        raise ValueError("Entidad no identificada en la cuenta")
    return {
        "anio": anio,
        "nif": nif,
        "id_entidad": entidad,
        "nombre": nombre,
        "tipo": tipo,
        "registro": dt.date.fromisoformat(fecha).isoformat(),
    }


def liquidaciones(gasto, resultado, mapa):
    # Dos estados independientes en el mismo libro. En el resultado presupuestario
    # la fila 7 resume todas las operaciones, sin volver a sumar los subtotales.
    total = {(a, n, e): valor for a, n, e, valor in resultado}
    grupos = defaultdict(list)
    for r in gasto:
        grupos[tuple(r[:3])].append(r)
    if len(total) != len(resultado) or grupos.keys() != total.keys():
        raise ValueError("No hay un resultado presupuestario único por liquidación")
    resumen, detalle = [], []
    for k, filas in sorted(grupos.items()):
        primera = filas[0]
        datos = _identificar(primera[:6])
        ine = mapa.get(datos["nif"])
        capitulos = {r[6] for r in filas}
        if (
            len(capitulos) != len(filas)
            or not capitulos <= set("0123456789")
            or any(r[:6] != primera[:6] or r[7] != primera[7] for r in filas)
            or (datos["tipo"] == "Ayuntamiento") != bool(ine)
            or primera[7] not in ("Basico", "ApliPpto")
            or ("0" in capitulos and len(filas) != 1)
        ):
            raise ValueError("Capítulos, modelo o identificador municipal inconsistentes")
        avisos = set()
        if "0" in capitulos and not any(primera[8:]):
            avisos.add("sin desglose ni importes")
        for r in sorted(filas, key=lambda x: x[6]):
            ini, mods, final, obl, pag, pend, rem = r[8:]
            if any(type(n) is not int for n in r[8:]):
                raise ValueError("Importe ausente en la liquidación")
            if ini + mods != final:
                avisos.add("créditos")
            if pag + pend != obl:
                avisos.add("pagos")
            if primera[7] != "Basico" and final - obl != rem:
                avisos.add("remanente")
            if r[6] != "0":
                detalle.append(
                    {
                        "anio": k[0],
                        "nif": k[1],
                        "ine": ine,
                        "capitulo": r[6],
                        **{
                            campo: valor / 100
                            for campo, valor in zip(FASES[:-1], r[8:-1], strict=True)
                        },
                    }
                )
        totales = {campo: sum(r[i] for r in filas) for i, campo in enumerate(FASES, 8)}
        if total[k] != totales["obligaciones"]:
            avisos.add("resultado")
        resumen.append(
            {
                **datos,
                "ine": ine,
                "capitulos": len(capitulos - {"0"}),
                **{campo: totales[campo] / 100 for campo in FASES[:-1]},
                "control": ", ".join(sorted(avisos)) or None,
            }
        )
    return {
        "liquidaciones_entidad": unico(
            pl.DataFrame(resumen, infer_schema_length=None), "anio", "nif"
        ),
        "liquidaciones_capitulos": unico(
            pl.DataFrame(detalle, infer_schema_length=None), "anio", "nif", "capitulo"
        ),
    }


def sociedades(balance, pyg):
    financieros, entidades = defaultdict(dict), {}
    for r in balance:
        k = tuple(r[:3])
        if entidades.setdefault(k, r[:6]) != r[:6]:
            raise ValueError("Ficha de sociedad incoherente")
        codigo = {
            ("Activo", "T"): "activo",
            ("Pasivo", "D"): "patrimonio_pasivo",
            ("Pasivo", "A"): "patrimonio",
            ("Pasivo", "A17"): "saldo",
        }[tuple(r[6:8])]
        if codigo in financieros[k]:
            raise ValueError("Partida del balance repetida")
        financieros[k][codigo] = r[-1]
    for a, n, e, codigo, importe in pyg:
        k = (a, n, e)
        campo = "negocio" if codigo == "A01" else "resultado"
        if k not in entidades or campo in financieros[k] or codigo not in ("A01", "D", "F"):
            raise ValueError("Cuenta de pérdidas y ganancias ambigua")
        financieros[k][campo] = importe
    filas = []
    for k, v in sorted(financieros.items()):
        if len(v) != 6 or None in v.values():
            raise ValueError("Estado financiero incompleto")
        filas.append(
            {
                **_identificar(entidades[k]),
                **{
                    campo: v[campo] / 100
                    for campo in ("activo", "patrimonio", "negocio", "resultado")
                },
                "cuadra_balance": v["activo"] == v["patrimonio_pasivo"],
                "cuadra_resultado": v["resultado"] == v["saldo"],
            }
        )
    return unico(pl.DataFrame(filas, infer_schema_length=None), "anio", "nif")


def preparar(datos, mapa):
    return {
        **liquidaciones(datos["liq_ppto_gast_entidad"], datos["acc_res_ppto_entidad"], mapa),
        "sociedades_cuentas": sociedades(datos["acc_sm_balance"], datos["acc_sm_pyg"]),
    }


def cuentas(rutas, municipios):
    (libro,) = (p for p in rutas if p.name == "cuentas-eell.zip")
    return preparar(leer(libro), mapa_ine(rutas, municipios))
