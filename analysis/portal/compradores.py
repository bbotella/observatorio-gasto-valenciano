"""Directorio oficial de órganos y cruce de sus identificadores con anuncios PLACSP."""

from __future__ import annotations

import datetime as dt
import re

import polars as pl

from analysis.portal.comun import cabecera, tabla, texto, unico
from analysis.portal.identidad import PATRON_PJ
from ingest.hacienda_eell import dir3_eell
from pipeline.periodos import PRIMER_ANIO

CABECERA = [
    "ID Plataforma",
    "Nombre Órgano Contratación",
    "Ubicación sector público",
    "Dependencia primer nivel",
    "Dependencia segundo nivel",
    "NIF",
    "DIR3",
    "Código Postal",
    "Medio Propio",
    "Activo / Inactivo",
]
TIPOS = {
    "ENTIDADES LOCALES": "Local",
    "COMUNIDADES Y CIUDADES AUTÓNOMAS": "Autonómico",
    "SOCIEDADES, FUNDACIONES Y CONSORCIOS ENTIDADES LOCALES": "Instrumental local",
    "SOCIEDADES, FUNDACIONES Y CONSORCIOS COMUNIDADES AUTÓNOMAS": "Instrumental autonómico",
    "UNIVERSIDADES": "Universidad",
    "INSTITUCIONES INDEPENDIENTES": "Institución independiente",
}


def locales(directorio):
    entes = {}
    for r in directorio.filter(pl.col("estado_dir3") == "V").iter_rows(named=True):
        codigo = r["dir3"]
        if re.fullmatch(r"L01(?:03|12|46)\d{4}", codigo):
            adm = codigo[3:8]
        elif codigo in ("L02000003", "L02000012", "L02000046"):
            adm = "DIP" + codigo[-2:]
        else:
            continue
        if r["nif"] in entes:
            raise ValueError("Entidad local ambigua en DIR3")
        entes[r["nif"]] = (codigo, adm)
    return entes


def preparar(libro, directorio):
    oficiales = locales(directorio)
    por_codigo = {
        r["dir3"]: (r["nif"], r["nombre_dir3"].casefold())
        for r in directorio.filter(pl.col("estado_dir3") == "V").iter_rows(named=True)
        if r["nif"] in oficiales and r["dir3"] == oficiales[r["nif"]][0]
    }
    cab, datos = cabecera(libro, "ID Plataforma")
    if cab != CABECERA:
        raise ValueError("Columnas desconocidas del catálogo de perfiles")
    fecha = next(r[2] for r in libro if r[1] == "Fecha de generación:")
    fecha = dt.datetime.strptime(fecha, "%d/%m/%Y").date().isoformat()
    filas = []
    for i, r in enumerate(datos, len(libro) - len(datos) + 1):
        id_, nombre, sector, uno, dos, nif, dir3, _, medio, estado = map(texto, r)
        nif = nif.upper()
        if not re.fullmatch(PATRON_PJ, nif) or nif[1:] in ("00000000", "99999999"):
            nif = None
        en_directorio = nif in oficiales
        jerarquia = "Comunidad Valenciana" in (uno, dos.split(">")[0].strip())
        # El código postal o el DIR3 pueden ser incorrectos y no bastan para asignar el perfil.
        if not jerarquia and not en_directorio:
            continue
        if not re.fullmatch(r"\d{10,18}", id_) or not nombre:
            raise ValueError("Identificador o denominación de órgano desconocidos")
        if estado not in {"Activo", "Inactivo"} or medio not in {"Sí", "No"}:
            raise ValueError("Estado del comprador desconocido")
        if not re.fullmatch(r"[A-Z0-9]{6,12}", dir3):
            dir3 = None
        contraste = "Sin contraste local"
        adm = esperado = nif_oficial = None
        if en_directorio:
            nif_oficial = nif
            esperado, adm = oficiales[nif]
            if not dir3:
                contraste = "Sin DIR3 en el perfil"
            elif dir3 == esperado:
                contraste = "Coinciden NIF y DIR3"
            else:
                contraste = "DIR3 distinto"
        elif jerarquia and dir3 in por_codigo:
            # Una referencia de navegación. Nunca sustituye el NIF del fichero ni imputa gasto.
            codigo, entidad = por_codigo[dir3]
            if entidad and nombre.casefold() in {
                "pleno del " + entidad,
                "pleno de la " + entidad,
                "alcaldía del " + entidad,
                "alcaldia del " + entidad,
            }:
                esperado, adm = oficiales[codigo]
                nif_oficial = codigo
                contraste = (
                    "DIR3 y nombre, NIF distinto" if nif else "DIR3 y nombre, sin NIF válido"
                )
        filas.append(
            {
                "plataforma": id_,
                "nombre": nombre,
                "nif": nif,
                "dir3": dir3,
                "ambito": TIPOS.get(sector, TIPOS.get(uno, "Otro")),
                "perimetro": "Dependencia valenciana" if jerarquia else "Solo NIF de entidad local",
                "dependencia": dos.replace(">", " › ") or None,
                "estado": estado,
                "medio": medio,
                "adm": adm,
                "oficial": esperado,
                "nif_oficial": nif_oficial,
                "contraste": contraste,
                "corte": fecha,
                "fila": i,
            }
        )
    return unico(pl.DataFrame(filas, infer_schema_length=None), "plataforma").sort("plataforma")


def catalogo(paths):
    origen = next(p for p in paths if p.name == "organos.xlsx")
    directorio = next(p for p in paths if p.name == "dir3-eell.xlsx")
    return preparar(tabla(origen), dir3_eell(directorio))


def historial(actual, previo=None):
    """Conservar cada cambio. Las fechas expresan observación, no vigencia legal."""
    corte = actual.item(0, "corte")
    ids = ["plataforma"]
    comparar = [c for c in actual.columns if c not in ("corte", "fila")]
    nuevas = actual.with_columns(
        pl.col("corte").alias("primera_vista"),
        pl.col("corte").alias("ultima_vista"),
        vigente=pl.lit(True),
    )

    if previo is None:
        return nuevas.with_columns(version=pl.lit(1, dtype=pl.Int64))
    if corte < previo["ultima_vista"].max():
        raise ValueError("El directorio publicado ha retrocedido")
    # Hay días con varias ediciones. No duplicar si solo cambian la fecha o la fila.
    abiertas = previo.filter("vigente")
    iguales = abiertas.join(actual, on=comparar, how="semi", nulls_equal=True)
    ultimas = previo.group_by(ids).agg((pl.col("version").max() + 1).alias("siguiente"))
    continuas = (
        nuevas.join(
            iguales.select(*ids, "version", pl.col("primera_vista").alias("inicio")),
            on=ids,
            how="left",
            validate="1:1",
        )
        .join(ultimas, on=ids, how="left", validate="1:1")
        .with_columns(
            pl.coalesce("inicio", "primera_vista").alias("primera_vista"),
            pl.coalesce("version", "siguiente", pl.lit(1)).alias("version"),
        )
        .drop("inicio", "siguiente")
    )
    cerradas = abiertas.join(iguales, on=ids, how="anti").with_columns(vigente=pl.lit(False))
    return unico(
        pl.concat([previo.filter(~pl.col("vigente")), cerradas, continuas], how="diagonal_relaxed"),
        "plataforma",
        "version",
    ).sort("plataforma", "version")


def actividad(con, perfiles):
    """El perfil tiene un identificador distinto del de su administración."""
    con.register("_compradores", perfiles)
    try:
        df = con.sql(f"""
           WITH equivalencias AS (
              SELECT dir3, nombre, min(plataforma) AS perfil
              FROM _compradores WHERE dir3 IS NOT NULL GROUP BY ALL HAVING count(*)=1
           ), relaciones AS (
              SELECT c.id,c.fecha_ref,c.feed,c.importe_adjudicacion_sin_iva AS importe,
                     c.organo_id_plataforma IS NOT NULL AS explicito, b.plataforma,
                     c.organo_nombre IS DISTINCT FROM b.nombre AS cambio_nombre,
                     nullif(c.organo_nif,'') IS NOT NULL AND b.nif IS NOT NULL
                        AND c.organo_nif<>b.nif AS cambia_nif
              FROM contratos c LEFT JOIN equivalencias d
                ON c.organo_id_plataforma IS NULL AND c.organo_dir3=d.dir3
                  AND c.organo_nombre=d.nombre
              JOIN _compradores b ON b.plataforma=coalesce(c.organo_id_plataforma,d.perfil)
              WHERE c.fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date
           )
           SELECT plataforma,year(fecha_ref) AS anio,count(*) AS expedientes,
                  count(*) FILTER(WHERE explicito) AS por_id,
                  count(*) FILTER(WHERE NOT explicito) AS por_dir3,
                  count(*) FILTER(WHERE feed='menores') AS menores,
                  count(*) FILTER(WHERE cambio_nombre) AS otro_nombre,
                  count(importe) AS con_importe,round(sum(importe),2) AS importe,
                  min(fecha_ref)::VARCHAR AS desde,max(fecha_ref)::VARCHAR AS hasta
           FROM relaciones WHERE NOT cambia_nif
           GROUP BY ALL ORDER BY plataforma,anio
        """).pl()
        return unico(df, "plataforma", "anio")
    finally:
        con.unregister("_compradores")
