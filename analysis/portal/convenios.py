"""Comparación de las dos publicaciones oficiales del Registro de Convenios."""

from __future__ import annotations

import json
import re
from decimal import ROUND_HALF_EVEN, Decimal

import polars as pl

from analysis.portal.comun import unico
from ingest import convenios as entrada
from ingest import gva_oberta
from ingest.encomiendas import REGISTRO
from ingest.publicos import recibo

MENCION = re.compile(r"encomienda|comanda de gestió|encàrrec de gestió", re.I)


def abiertos(rutas):
    """Una fila por acuerdo. Un importe repetido por firmante nunca se suma."""
    t, p = gva_oberta.leer_convenios(rutas)
    documentos = pl.DataFrame(
        [{"anio": int(path.stem.split("-")[-1]), "url": recibo(path)["url"]} for path in rutas]
    )
    firmantes = p.group_by("convenio_id").agg(
        partes=pl.len(),
        informadas=pl.col("importe_parte").count(),
        externas=pl.col("externa").sum(),
        importe_partes=pl.when(pl.col("importe_parte").is_not_null().any()).then(
            pl.col("importe_parte").sum().round(2)
        ),
    )
    tabla = (
        t.select(
            "anio",
            "convenio_id",
            "numero_registro",
            "importe",
            codigo="cod_convenio",
            organo="organo_nombre",
            fecha=pl.col("fecha_firma").cast(pl.String),
            tipo="tipo_convenio",
        )
        .join(firmantes, on="convenio_id", how="left", validate="1:1")
        .join(documentos, on="anio", how="left", validate="m:1")
        .sort("anio", "fecha", "codigo", descending=True)
    )
    if tabla["partes"].sum() != p.height or tabla["url"].null_count():
        raise ValueError("El archivo de convenios ha perdido firmantes o referencias")
    return unico(tabla, "convenio_id")


def son_redondeos(preciso, publicado):
    """Cinco cifras significativas. No sustituir el importe del archivo aunque coincida."""
    if not preciso or not publicado or preciso == publicado:
        return False
    bruto = Decimal(preciso)
    unidad = Decimal(1).scaleb(bruto.adjusted() - 4)
    return unidad > 1 and bruto.quantize(unidad, rounding=ROUND_HALF_EVEN) == publicado


def comparacion(fila, anterior):
    if not anterior:
        return "Sin ficha comparable"
    if anterior["fecha"] != fila["fecha"]:
        return "Revisar fecha"
    if fila["centimos"] == anterior["centimos"]:
        return "Mismo importe"
    if son_redondeos(fila["centimos"], anterior["centimos"]):
        return "Compatible con redondeo"
    return "Importes distintos"


def reparto(fila, guardada):
    datos = fila.get("detalle", {})
    if "gva" in datos or "externa" in datos:
        gva, externa = datos.get("gva"), datos.get("externa")
        procedencia = "Ficha del registro"
    else:

        def cantidad(k):
            v = guardada.get(k)
            return round(v * 100) if v is not None else None

        gva, externa = cantidad("parte_gva"), cantidad("parte_externa")
        procedencia = "Tabla de firmantes" if gva is not None or externa is not None else None
    if gva is None and externa is None:
        estado = "Sin desglose"
    elif gva is None or externa is None:
        estado = "Desglose parcial"
    elif gva + externa != fila["centimos"]:
        estado = "Revisar suma"
    else:
        estado = "Desglose completo"
    return {
        "gva": gva / 100 if gva is not None else None,
        "externa": externa / 100 if externa is not None else None,
        "desglose": estado,
        "origen_desglose": procedencia,
    }


def registro(base, encomiendas, directorio=entrada.DESTINO):
    fichas = unico(pl.read_parquet(base / "convenios.parquet"), "id")
    anteriores = {r["id"]: r for r in fichas.iter_rows(named=True)}
    abiertos = pl.read_parquet(base / "convenios_abiertos.parquet")
    archivos = {
        (r["anio"], r["codigo"] + "D"): r | {"centimos": round(r["importe"] * 100)}
        for r in abiertos.iter_rows(named=True)
    }
    incluidas = {r["id"] for p in encomiendas["paginas"] for r in p["filas"]}
    documentos = []
    filas = []
    for path in sorted(directorio.glob("????.json")):
        d = json.loads(path.read_bytes())
        entrada.comprobar(d)
        anio = d["anio"]
        if anio != int(path.stem):
            raise ValueError("Registro de convenios de otro ejercicio")

        def doc(archivo, r, consulta=d["consulta"]):
            documentos.append(
                {"archivo": archivo, "sha256": r["sha256"], "url": r["url"], "fecha": consulta}
            )

        if len(d["tramos"]) > 1:
            doc(f"{anio} · total de resultados", d["control"])
        for j, r in enumerate(d["tramos"], start=1):
            doc(f"{anio} · intervalo {j}", r)
        for r in d["fichas"]:
            k = r["id"]
            original = anteriores.get(k, {})
            if original and (
                original["fecha_firma"].isoformat() != r["fecha"]
                or round(original["importe"] * 100) != r["centimos"]
            ):
                # El detalle anterior no puede enriquecer un acuerdo modificado.
                original = {}
            detalle = r.get("detalle", {})
            if detalle:
                doc(f"Ficha {k}", detalle)
                for i, adjunto in enumerate(detalle.get("anexos", []), 1):
                    doc(f"Ficha {k} · anexo {i}", adjunto)
            ficha = archivos.get((anio, k))
            comparado = comparacion(r, ficha)
            coinciden = ficha and ficha["fecha"] == r["fecha"]
            numero = detalle.get("numero", original.get("numero_registro"))
            registro_csv = ficha["numero_registro"] if coinciden else None
            if k in incluidas:
                marca = "Filtro oficial"
            elif MENCION.search(r["titulo"]):
                marca = "Mención en el título"
            else:
                marca = "Otros convenios"
            filas.append(
                {
                    **{
                        c: r[c]
                        for c in (
                            "id",
                            "fecha",
                            "tipo",
                            "organo",
                            "entidad",
                            "titulo",
                            "apariciones",
                        )
                    },
                    "anio": anio,
                    "importe": r["centimos"] / 100,
                    "consulta": d["consulta"],
                    "url": REGISTRO + "?verDetalle=" + k,
                    "encomienda": marca,
                    "numero_registro": numero,
                    "fin": detalle.get("fin")
                    or (str(original["fin_vigencia"]) if original.get("fin_vigencia") else None),
                    "en_archivo": comparado,
                    "registro_csv": registro_csv,
                    "otro_numero": bool(
                        numero and registro_csv and numero.lstrip("0") != registro_csv.lstrip("0")
                    ),
                    "importe_csv": ficha["importe"] if coinciden else None,
                    "url_csv": ficha["url"] if coinciden else None,
                    "en_detalle": bool(original),
                    "ficha_revisada": bool(detalle),
                    **reparto(r, original),
                }
            )
    t = unico(
        pl.DataFrame(
            filas,
            infer_schema_length=None,
            schema_overrides={
                "gva": pl.Float64,
                "externa": pl.Float64,
                "importe_csv": pl.Float64,
            },
        ),
        "id",
    ).sort("fecha", "id", descending=True)
    return t, documentos
