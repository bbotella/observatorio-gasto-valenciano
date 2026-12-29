"""Contratos programa. Dotación, concesión y pago se conservan por separado."""

from __future__ import annotations

import json
import re
from collections import Counter
from urllib.parse import unquote

import polars as pl

from analysis.portal.comun import DATA, unico
from analysis.portal.identidad import PATRON_PJ
from analysis.portal.operaciones import PARTES
from ingest.contratos_programa import BLOQUES, DESTINO, SERVICIOS
from ingest.sociales import convocatorias, filas


def bdns(rutas):
    rutas = {p.stem: p for p in rutas}
    concesiones = []
    for bloque, linea in BLOQUES.items():
        for cod in convocatorias(rutas[f"social-{linea}"]):
            d = json.loads(rutas[f"social-ficha-{cod}"].read_bytes())
            if (
                str(d["codigoBDNS"]) != cod
                or d["organo"]["nivel2"] != "COMUNITAT VALENCIANA"
                or d["descripcion"].split()[0] != linea
            ):
                raise ValueError("La convocatoria no corresponde a la línea")
            for c in filas(rutas[f"social-conc-{cod}"]):
                nif = c["beneficiario"].split()[0]
                if (
                    not re.fullmatch(PATRON_PJ, nif)
                    or str(c["numeroConvocatoria"]) != cod
                    or c["nivel2"] != "COMUNITAT VALENCIANA"
                    or not re.fullmatch(r"SB\d+", c["codConcesion"])
                ):
                    raise ValueError("Revisar el beneficiario o el código de la concesión")
                concesiones.append(
                    {
                        "anio": int(c["fechaConcesion"][:4]),
                        "nif": nif,
                        "bloque": bloque,
                        "linea": linea,
                        "bdns": cod,
                        "concesion": c["codConcesion"],
                        "fecha": c["fechaConcesion"][:10],
                        "importe": float(c["importe"]),
                    }
                )
    return unico(pl.DataFrame(concesiones), "concesion").sort("anio", "nif", "linea", "concesion")


def _anuales(r, importes, inicio, fin):
    if len(importes) != 2 * (fin - inicio + 1) or not all(type(v) is int for v in importes):
        raise ValueError("Anualidades económicas incompletas")
    for j in range(0, len(importes), 2):
        yield {
            **r,
            "anio": inicio + j // 2,
            "generalitat": importes[j] / 100,
            "local": importes[j + 1] / 100,
        }


def validar_documentos(d):
    if sum(i["archivos"] for i in d["indices"]) != len(d["documentos"]):
        raise ValueError("Faltan documentos del índice de servicios sociales")
    urls = Counter(f["url"].rsplit("/", 1)[0] + "/" for f in d["documentos"])
    if urls != {i["url"]: i["archivos"] for i in d["indices"]}:
        raise ValueError("Los documentos no corresponden a sus índices")
    for f in d["documentos"]:
        if (
            not f["url"].startswith(SERVICIOS)
            or ".." in unquote(f["url"])
            or not re.fullmatch("[a-f0-9]{64}", f["sha256"])
            or not re.fullmatch(PATRON_PJ, f["nif"])
        ):
            raise ValueError("PDF de contrato programa no identificado")


def periodo(d):
    validar_documentos(d)
    inicio, fin = d["inicio"], d["fin"]
    contratos = {f["nif"]: f for f in d["documentos"] if f["tipo"] == "Contrato"}
    expedientes = Counter(f["expediente"] for f in contratos.values())
    if sum(f["tipo"] == "Contrato" for f in d["documentos"]) != len(contratos):
        raise ValueError("Hay dos contratos para la misma entidad en un ciclo")
    documentos, anuales = [], {}
    for f in sorted(d["documentos"], key=lambda f: f["tipo"] != "Contrato"):
        nif, tipo = f["nif"], f["tipo"]
        c = contratos[nif]
        nota = []
        if f.get("nota"):
            nota.append(f["nota"])
        if tipo == "Contrato":
            if expedientes[f["expediente"]] > 1:
                nota.append("La referencia se repite en otro contrato con distinto NIF.")
            for b, fila in f["bloques"].items():
                if fila["linea"] != BLOQUES[b] or not all(
                    1 <= fila[k] <= f["paginas"] for k in ("pagina", "pagina_es")
                ):
                    raise ValueError("Línea o página incorrecta")
                celda = {
                    "nif": nif,
                    "inicio": inicio,
                    "fin": fin,
                    "url": f["url"],
                    "bloque": b,
                    "linea": fila["linea"],
                    "pagina": fila["pagina"],
                    "pagina_es": fila["pagina_es"],
                }
                for anual in _anuales(celda, fila["importes"], f["anio"], fin):
                    anuales[nif, b, anual["anio"]] = anual
            for j, total in enumerate(f["clausula"]):
                suma = sum(t["importes"][2 * j] for t in f["bloques"].values())
                if suma != total:
                    nota.append(
                        f"En {f['anio'] + j} la cláusula sexta difiere de la ficha 8 "
                        f"en {(total - suma) / 100:,.2f} €.".replace(",", " ").replace(
                            ".00 €", " €"
                        )
                    )
        elif tipo == "Adenda":
            if f["referencias_distintas"]:
                nota.append("Hay otras referencias en el texto. Se muestra la de la portada.")
            if f["expediente"].split("/")[1:] != c["expediente"].split("/")[1:]:
                nota.append("El expediente de portada difiere del contrato de esta entidad.")
            b = f["bloque"]
            valores = f["importes"]
            if (
                f["linea"] != BLOQUES[b]
                or valores[0] + valores[2] != valores[4]
                or valores[1] + valores[3] != valores[5]
            ):
                raise ValueError("No cuadra el incremento del servicio")
            # Las adendas del SAD expresan el nuevo total del servicio. El importe
            # previo tiene que constar en cada anualidad del contrato original.
            if any(valores[:2]) and (
                b != "A" or c.get("sad") != valores[:2] * (fin - c["anio"] + 1)
            ):
                raise ValueError("Servicio original no comprobado en el contrato")
            for r in _anuales({}, valores[4:], f["anio"], fin):
                a = r["anio"]
                celda = anuales.setdefault(
                    (nif, b, a),
                    {
                        "nif": nif,
                        "inicio": inicio,
                        "fin": fin,
                        "anio": a,
                        "bloque": b,
                        "linea": BLOQUES[b],
                        "generalitat": None,
                        "local": None,
                        "url": c["url"],
                    },
                )
                if "cambio" in celda:
                    raise ValueError("Modificaciones simultáneas sin conciliar")
                celda.update(
                    cambio=tipo,
                    documento=f["url"],
                    pag_cambio=f["pagina"],
                    pag_cambio_es=f["pagina_es"],
                    pag_servicio=c.get("pagina_sad") if b == "A" else None,
                    servicios=f["servicios"],
                    anterior=valores[0] / 100,
                    servicio=r["generalitat"],
                    variacion=round(r["generalitat"] - valores[0] / 100, 2),
                    variacion_local=round(r["local"] - valores[1] / 100, 2),
                )
        elif tipo == "Extinción":
            for a, valor in f["renuncia"].items():
                r = anuales[nif, "A", int(a)]
                if "cambio" in r or round(r["generalitat"] * 100) != valor or r["local"]:
                    raise ValueError("La extinción requiere revisar las anualidades")
                r.update(
                    cambio=tipo,
                    documento=f["url"],
                    pag_cambio=f["pagina"],
                    variacion=-valor / 100,
                    variacion_local=0.0,
                )
        elif tipo == "Subsanación":
            for corregido in _anuales({}, f["importes"], c["anio"], fin):
                r = anuales[nif, f["bloque"], corregido["anio"]]
                if "cambio" in r:
                    raise ValueError("Varias modificaciones de la misma anualidad")
                r.update(
                    cambio=tipo,
                    documento=f["url"],
                    pag_cambio=f["pagina"],
                    variacion=round(corregido["generalitat"] - r["generalitat"], 2),
                    variacion_local=round(corregido["local"] - r["local"], 2),
                )
        else:
            raise ValueError("Tipo de documento no previsto")
        documentos.append(
            {
                "inicio": inicio,
                "fin": fin,
                "anio": f.get("anio"),
                "nif": nif,
                "tipo": tipo,
                "url": f["url"],
                "provincia": f["provincia"],
                "consulta": d["consulta"],
                "paginas": f["paginas"],
                "huella": f["sha256"],
                "expediente": f.get("expediente"),
                "nota": " ".join(nota) or None,
                "pagina": f.get("pagina", f.get("pagina_clausula", 1)),
            }
        )
    for r in anuales.values():
        r["revisado"] = round((r["generalitat"] or 0) + r.get("variacion", 0), 2)
        r["revisado_local"] = round((r["local"] or 0) + r.get("variacion_local", 0), 2)
    return documentos, list(anuales.values())


def ediciones(base=DESTINO):
    docs, financiacion = [], []
    for ruta in sorted(base.glob("*.json")):
        d, f = periodo(json.loads(ruta.read_bytes()))
        docs.extend(d)
        financiacion.extend(f)
    return (
        unico(pl.DataFrame(docs, infer_schema_length=None), "url"),
        unico(
            pl.DataFrame(financiacion, infer_schema_length=None), "inicio", "nif", "bloque", "anio"
        ),
    )


def contraste(anual, bd, ayudas):
    """Una concesión identificable por ciclo, línea y NIF. El importe pagado
    se atribuye a BDNS solo si también coinciden la fecha y los céntimos.
    La cifra declarada por GVA es consultable de forma independiente."""
    clave = ["nif", "linea", "bloque"]
    resumen = anual.group_by("inicio", "fin", *clave).agg(
        *(
            pl.when(pl.col(k).is_not_null().any()).then(pl.col(k).sum().round(2)).alias(k)
            for k in ("generalitat", "variacion", "revisado")
        ),
        pl.col("cambio").drop_nulls().first(),
        pl.col("url").first(),
        pl.col("documento").drop_nulls().first(),
    )
    claves = ["nif", "bdns", "fecha"]
    v = (
        bd.join(
            ayudas.group_by(claves).agg(
                pl.len().alias("filas_gva"),
                pl.col("importe").first().alias("concedido_gva"),
                pl.col(
                    "pagado", "reintegros", "devoluciones", "fichero_mes", "identificador"
                ).first(),
            ),
            on=claves,
            how="left",
            validate="1:1",
        )
        .with_columns(
            (
                (pl.col("filas_gva") == 1)
                & ((pl.col("concedido_gva") * 100).round() == (pl.col("importe") * 100).round())
            )
            .fill_null(False)
            .alias("coincide_gva")
        )
        .with_columns(
            pl.when(pl.col("coincide_gva")).then(pl.col("pagado")).alias("pagado"),
            pl.when(pl.col("filas_gva") == 1).then(pl.col("pagado")).alias("pagado_gva"),
            *(
                pl.when(pl.col("filas_gva") == 1).then(pl.col(k)).alias(k)
                for k in (
                    "concedido_gva",
                    "reintegros",
                    "devoluciones",
                    "fichero_mes",
                    "identificador",
                )
            ),
        )
    )
    ciclos = resumen.select("inicio", "fin").unique()
    por_ciclo = v.join(ciclos, how="cross").filter(
        pl.col("anio").is_between(pl.col("inicio"), pl.col("fin"))
    )
    if por_ciclo["concesion"].n_unique() != por_ciclo.height:
        raise ValueError("Hay ciclos de financiación solapados")
    cruce = resumen.join(por_ciclo, on=["inicio", "fin", *clave], how="left", validate="1:1")
    if cruce.height != resumen.height:
        raise ValueError("No se puede asociar la concesión a un único ciclo")
    return cruce.with_columns(
        (pl.col("importe") - pl.col("generalitat")).round(2).alias("diferencia"),
        (pl.col("importe") - pl.col("revisado")).round(2).alias("diferencia_revisado"),
    ).sort("inicio", "nif", "bloque")


def preparar(base):
    def ruta(nombre):
        archivo = base / (nombre + ".parquet")
        return archivo if archivo.exists() else DATA / archivo.name

    docs, anual = ediciones()
    bd = pl.read_parquet(ruta("programas_sociales"))
    ayudas = (
        pl.scan_parquet([ruta(f"ficha_{i:02d}") for i in range(PARTES)])
        .filter(
            (pl.col("fuente") == "GVA") & pl.col("referencia").is_in(bd["bdns"].unique().to_list())
        )
        .select(
            "nif",
            pl.col("referencia").alias("bdns"),
            "fecha",
            "importe",
            "pagado",
            "reintegros",
            "devoluciones",
            "fichero_mes",
            "identificador",
        )
        .collect()
    )
    return {
        "programa_documentos": docs,
        "programa_anual": anual,
        "programa_contraste": contraste(anual, bd, ayudas),
    }
