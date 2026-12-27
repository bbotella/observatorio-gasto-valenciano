"""Los regímenes son atributos de concesiones, nunca nuevos pagos.

Solo se publican líneas de personas jurídicas y recuentos generales. El código
de concesión, la convocatoria y el NIF deben coincidir con el registro principal.
"""

from __future__ import annotations

import json
import re
from collections import Counter

import polars as pl

from analysis.portal.comun import clave, marco, texto, unico
from analysis.portal.identidad import OCULTO, PATRON_PJ
from ingest import bdns
from ingest.regimenes import ambitos


def paginas(rutas, prefijo):
    grupos = {}
    for path in rutas:
        if path.name.startswith(prefijo):
            grupo, pagina = path.stem.rsplit("-", 1)
            grupos.setdefault(grupo, {})[int(pagina)] = path
    if not grupos:
        raise ValueError("No hay consulta de la BDNS")
    for nombre, archivos in sorted(grupos.items()):
        total = None
        n = 0
        for i, path in sorted(archivos.items()):
            res = json.loads(path.read_bytes())
            if total is None:
                total = res["totalElements"]
            if (
                res["number"] != i
                or res["totalElements"] != total
                or res["numberOfElements"] != len(res["content"])
            ):
                raise ValueError("Paginación inconsistente en la BDNS")
            n += len(res["content"])
            for r in res["content"]:
                yield nombre, r
        if n != total or not res["last"] or set(archivos) != set(range(len(archivos))):
            raise ValueError("Consulta de la BDNS incompleta")


def concesiones(paths, vista):
    vistas = set()
    filas = []
    todos = Counter()
    for grupo, r in paginas(paths, "reg-" + vista + "-"):
        codigo = r.get("codConcesion") or r["codigoConcesion"]
        if not re.fullmatch(r"[A-Z]{2}\d+", codigo) or codigo in vistas:
            raise ValueError("Se repite o cambia un identificador de concesión")
        vistas.add(codigo)
        tipo = grupo.split("-")[-1][0]
        fecha = r["fechaConcesion"]
        anio = int(fecha[:4])
        todos[anio, tipo] += 1
        nif, nombre = bdns.split_beneficiario(r.get("beneficiario"))
        if (
            not nif
            or not re.fullmatch(PATRON_PJ, nif)
            or re.fullmatch(r"[A-Z](00000000|99999999)", nif)
        ):
            continue
        filas.append(
            (
                anio,
                tipo,
                fecha,
                codigo,
                nif,
                texto(nombre)
                if nombre
                and not re.search(OCULTO, nombre)
                and not re.search(r"(?i)\b(?:doña|don|dña|d\.|dª)\s|@|\*{2}", nombre)
                else None,
                str(r["numeroConvocatoria"]),
                texto(r["convocante"]),
                r.get("reglamento"),
                r.get("objetivo"),
                r.get("sectorActividad") or r.get("sectores"),
                r.get("instrumento"),
                r.get("ayudaEstado"),
                r.get("importe"),
                r.get("ayudaEquivalente"),
            )
        )
    datos = unico(
        marco(
            filas,
            "anio",
            "tipo",
            "fecha",
            "codigo",
            "nif",
            "nombre",
            "bdns",
            "convocante",
            "reglamento",
            "objetivo",
            "sector",
            "instrumento",
            "expediente_ue",
            "nominal",
            "equivalente",
        ),
        "codigo",
    )
    resumen = (
        marco([(a, t, n) for (a, t), n in todos.items()], "anio", "tipo", "apuntes")
        .join(
            datos.group_by("anio", "tipo").agg(
                pl.len().alias("identificadas"), pl.col("nif").n_unique().alias("empresas")
            ),
            on=["anio", "tipo"],
            how="left",
        )
        .fill_null(0)
    )
    return {vista: datos, vista + "_resumen": resumen}


def directorio_ampliado(directorio, tablas):
    """Los contadores de las cuatro fuentes originales mantienen su perímetro."""
    registros = []
    for k in ("ayudasestado", "minimis"):
        registros.append(
            tablas[k].select("nif", "nombre", "anio").with_columns(pl.lit(k).alias("origen"))
        )
    registros.append(
        tablas["emp"]
        .filter(pl.col("nif").is_not_null())
        .select("nif", pl.col("medio").alias("nombre"), "anio", pl.lit("emp").alias("origen"))
    )
    registros.append(
        tablas["cordis"]
        .filter(pl.col("nif").is_not_null())
        .select("nif", "nombre", "anio", pl.lit("cordis").alias("origen"))
    )
    otras = (
        pl.concat(registros)
        .sort(["anio", "nombre"], descending=[True, False], nulls_last=True)
        .group_by("nif")
        .agg(
            pl.col("nombre").drop_nulls().first().alias("alternativo"),
            pl.col("anio").min().alias("inicio"),
            pl.col("anio").max().alias("fin"),
            *(
                (pl.col("origen") == f).sum().alias("n_" + f)
                for f in ("ayudasestado", "minimis", "emp", "cordis")
            ),
        )
    )
    return unico(
        directorio.join(otras, on="nif", how="full", coalesce=True)
        .with_columns(
            pl.coalesce("nombre", "alternativo", "nif").alias("nombre"),
            pl.min_horizontal("desde", "inicio").alias("desde"),
            pl.max_horizontal("hasta", "fin").alias("hasta"),
        )
        .drop("alternativo", "inicio", "fin"),
        "nif",
    )


def contrastar(con, tablas):
    claves = ["codigo", "nif", "bdns", "fecha", "anio"]
    registros = con.sql("""
        SELECT DISTINCT identificador AS codigo, nif,referencia AS bdns,fecha::VARCHAR AS fecha,
               count(*) OVER(PARTITION BY identificador) AS publicaciones
        FROM _portal_bdns
    """).pl()
    regimenes = pl.concat(
        [
            tablas[k].select(claves).with_columns(pl.lit(k).alias("regimen"))
            for k in ("ayudasestado", "minimis")
        ]
    )
    unidas = regimenes.join(registros, on=claves[:4], how="left")
    if unidas.height != regimenes.height:
        raise ValueError("Un cruce de regímenes duplicaría una concesión")
    validadas = unidas.filter(pl.col("publicaciones") == 1).select("codigo", "regimen")
    con.register("_portal_marcas", validadas)
    try:
        con.execute("""
            INSERT OR REPLACE INTO _portal_regimenes
            SELECT codigo, string_agg(
                CASE WHEN regimen='minimis' THEN 'De minimis' ELSE 'Ayuda de Estado' END,
                ' · ' ORDER BY regimen
            ) FROM _portal_marcas GROUP BY codigo
        """)
    finally:
        con.unregister("_portal_marcas")
    return unidas.select(
        "codigo",
        "regimen",
        "anio",
        "publicaciones",
        pl.col("codigo").is_duplicated().alias("ambos"),
    )


def planes(paths, municipios):
    por_nombre = {p.name: p for p in paths}
    arboles = ambitos([json.loads(por_nombre[f"agrupa-{s}.json"].read_bytes()) for s in "ALO"])
    filas = []
    anexos = []
    incluidos = set()
    for grupo, r in paginas(paths, "indice-pes-"):
        id_ = r["id"]
        if id_ in incluidos:
            continue
        incluidos.add(id_)
        ficha = json.loads(por_nombre[f"plan-pes-{id_}.json"].read_bytes())
        tipo = grupo.split("-")[-1][0]
        ambito = ficha["ambitos"]
        codigos = [k for k, v in arboles[tipo].items() if any(clave(a) == clave(v) for a in ambito)]
        if not codigos:
            raise ValueError("No coincide el ámbito declarado por el plan")
        ente = None
        if tipo == "L" and len(codigos) == len(ambito) == 1:
            codigo = codigos[0]
            if codigo[:5] in municipios:
                ente = codigo[:5]
            elif codigo.endswith("0000"):
                ente = "DIP" + codigo[:2]
        if tipo == "A":
            ente = "GVA"
        docs = ficha["documentos"]
        filas.append(
            (
                id_,
                tipo,
                ente,
                " · ".join(ambito),
                texto(ficha["descripcion"]),
                ficha["tipoPlan"],
                ficha["vigenciaDesde"],
                ficha["vigenciaHasta"],
                ficha.get("fechaAprobacion"),
                len(docs),
            )
        )
        for doc in docs:
            anexos.append((id_, doc["id"], doc.get("ejercicio"), doc["tipoDocumento"]))
    return {
        "planes_ayudas": unico(
            marco(
                filas,
                "plan",
                "tipo",
                "adm",
                "ambito",
                "descripcion",
                "clase",
                "anio",
                "hasta",
                "aprobado",
                "documentos",
            ),
            "plan",
        ),
        "planes_documentos": unico(
            marco(anexos, "plan", "documento", "ejercicio", "clase"), "plan", "documento"
        ),
    }
