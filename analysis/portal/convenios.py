"""Comparación de las dos publicaciones oficiales del Registro de Convenios."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

import polars as pl

from analysis.portal.comun import unico
from ingest import convenios as entrada
from ingest import fisabio, gva_oberta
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


def reparto(fila, guardada, transcripcion=None):
    datos = fila.get("detalle", {})
    partes = datos.get("partes_distintas", {})
    if "gva" in datos or "externa" in datos:
        gva, externa = datos.get("gva"), datos.get("externa")
        procedencia = "Ficha del registro"
    elif transcripcion:
        gva, externa = transcripcion["gva"], transcripcion["externa"]
        procedencia = "Transcripción de la ficha"
    else:

        def cantidad(k):
            v = guardada.get(k)
            return round(v * 100) if v is not None else None

        gva, externa = cantidad("parte_gva"), cantidad("parte_externa")
        procedencia = "Tabla de firmantes" if gva is not None or externa is not None else None
    if "partes_distintas" in datos:
        estado = "Difieren resumen y firmantes"
    elif gva is None and externa is None:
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
        "firmantes_gva": partes["gva"] / 100 if "gva" in partes else None,
        "firmantes_externa": partes["externa"] / 100 if "externa" in partes else None,
    }


def identidad(fila):
    """Vínculo revisado. Una reutilización del código no arrastra notas de otra ficha."""
    contenido = "\n".join(fila[k] or "" for k in ("fecha", "entidad", "titulo"))
    return hashlib.sha256(contenido.encode()).hexdigest()


def revision_vigente(fila, revision):
    if not revision or (
        revision["huella_ficha"] != identidad(fila) or revision["centimos"] != fila["centimos"]
    ):
        return {}
    return revision


def transcripcion(fila, guardada, revision):
    """Lectura de los campos visibles cuando no se conserva el HTML de la ficha."""
    datos = revision_vigente(fila, revision).get("transcripcion")
    if not datos or fila.get("detalle"):
        return {}
    consulta = date.fromisoformat(datos["consulta"])
    if (
        datos["gva"] + datos["externa"] != fila["centimos"]
        or max(datos["firma_gva"], datos["firma_externa"]) != fila["fecha"]
        or any(date.fromisoformat(datos[k]) > consulta for k in ("firma_gva", "firma_externa"))
        or date.fromisoformat(datos["fin"]) < date.fromisoformat(fila["fecha"])
        or not re.fullmatch(r"\d+/\d{4}", datos["numero"])
        or guardada.get("numero_registro") not in (None, datos["numero"])
        or guardada.get("fin_vigencia") not in (None, date.fromisoformat(datos["fin"]))
    ):
        raise ValueError("La transcripción no coincide con el convenio")
    return datos


def evidencia(fila, revision, documentos):
    revision = revision_vigente(fila, revision)
    adjuntos = fila.get("detalle", {}).get("anexos", [])
    if municipal := revision.get("municipal"):
        documentos.append(municipal)
        doc = municipal
        origen = "Documento municipal"
    elif doc := revision.get("fisabio"):
        if not doc["url"].startswith(fisabio.ORIGEN):
            raise ValueError("Documento externo a Fisabio")
        documentos.append(doc)
        origen = "Convenio de Fisabio"
    elif revision.get("sha256"):
        (doc,) = [a for a in adjuntos if a["sha256"] == revision["sha256"]]
        origen = "Revisar el adjunto" if revision.get("precaucion") else "Adjunto de GVA"
    else:
        doc = {}
        origen = revision.get("no_disponible", "Sin adjunto cotejado")
    url = doc.get("url")
    pagina = revision.get("pagina")
    if pagina:
        if not url or not url.lower().endswith(".pdf") or pagina < 1:
            raise ValueError("Página sin PDF de convenio")
        url += f"#page={pagina}"
    return {
        "soporte": origen,
        "documento": url,
        "pagina": pagina,
        "formato": ("PDF" if municipal else doc["url"].rsplit(".", 1)[-1].upper()) if doc else None,
        "nota": revision.get("nota"),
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
    path = directorio / "contrastes.json"
    revisiones = json.loads(path.read_bytes()) if path.exists() else {}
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
        limites = [(entrada.intervalo(t["url"], anio), t["url"]) for t in d["tramos"]]
        for r in d["fichas"]:
            k = r["id"]
            (listado,) = (
                url
                for (desde, hasta), url in limites
                if r["centimos"] >= 100 * desde and (hasta is None or r["centimos"] < 100 * hasta)
            )
            original = anteriores.get(k, {})
            if original and (
                original["fecha_firma"].isoformat() != r["fecha"]
                or round(original["importe"] * 100) != r["centimos"]
            ):
                # El detalle anterior no puede enriquecer un acuerdo modificado.
                original = {}
            detalle = r.get("detalle", {})
            revision = revisiones.get(k)
            lectura_manual = transcripcion(r, original, revision)
            if detalle.get("no_encontrado"):
                lectura = "Solo listado · ficha no encontrada"
            elif detalle:
                lectura = "Ficha consultada"
            elif lectura_manual:
                lectura = "Ficha transcrita"
            elif original:
                lectura = "Detalle anterior coincidente"
            else:
                lectura = "Solo listado"
            if detalle:
                doc(f"Ficha {k}", detalle)
                for i, adjunto in enumerate(detalle.get("anexos", []), 1):
                    doc(f"Ficha {k} · anexo {i}", adjunto)
            ficha = archivos.get((anio, k))
            comparado = comparacion(r, ficha)
            coinciden = ficha and ficha["fecha"] == r["fecha"]
            numero = (
                detalle.get("numero")
                or lectura_manual.get("numero")
                or original.get("numero_registro")
            )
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
                    "url_listado": listado,
                    "lectura": lectura,
                    "encomienda": marca,
                    "numero_registro": numero,
                    "fin": detalle.get("fin")
                    or lectura_manual.get("fin")
                    or (str(original["fin_vigencia"]) if original.get("fin_vigencia") else None),
                    "transcrita": lectura_manual.get("consulta"),
                    "en_archivo": comparado,
                    "registro_csv": registro_csv,
                    "otro_numero": bool(
                        numero and registro_csv and numero.lstrip("0") != registro_csv.lstrip("0")
                    ),
                    "importe_csv": ficha["importe"] if coinciden else None,
                    "url_csv": ficha["url"] if coinciden else None,
                    "en_detalle": bool(original),
                    **reparto(r, original, lectura_manual),
                    **evidencia(r, revision, documentos),
                }
            )
    t = unico(
        pl.DataFrame(
            filas,
            infer_schema_length=None,
            schema_overrides={
                "gva": pl.Float64,
                "externa": pl.Float64,
                "firmantes_gva": pl.Float64,
                "firmantes_externa": pl.Float64,
                "importe_csv": pl.Float64,
            },
        ),
        "id",
    ).sort("fecha", "id", descending=True)
    return t, documentos
