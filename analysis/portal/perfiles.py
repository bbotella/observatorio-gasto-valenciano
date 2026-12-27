"""Contraste de los perfiles de Torrent y la Diputación de Alicante con PLACSP.

Cada fila mantiene el libro y el número de fila visible. No se exportan los
licitadores, los objetos, los identificadores de terceros ni los adjudicatarios.
"""

from __future__ import annotations

import datetime as dt
import re

import polars as pl

from analysis.portal.comun import cabecera, clave, marco, tabla, texto, unico
from analysis.portal.finanzas import importe
from analysis.portal.operaciones import _enlace

PERFIL = (
    "anio",
    "trimestre",
    "perfil",
    "referencia",
    "fecha",
    "euros",
    "con_iva",
    "base",
    "licitadores",
    "centro",
    "clase",
    "libro",
    "fila",
)


def cifra(valor):
    # No adivinar separadores erróneos, cánones, importes unitarios o porcentajes.
    if isinstance(valor, (float, int)):
        return round(valor, 2)
    if re.fullmatch(r"-?\d+(?:[,.]\d{1,2})?", texto(valor)):
        return importe(texto(valor))
    return None


def fecha(valor):
    if isinstance(valor, dt.date):
        return valor.isoformat()[:10]
    return None


def licitadores(v):
    if isinstance(v, (float, int)) and v >= 0 and int(v) == v:
        return int(v)
    return None


def torrent(paths):
    filas = []
    for p in paths:
        _, tipo, a, *t = p.stem.split("-")
        rs = tabla(p)
        n = next(i for i, r in enumerate(rs) if "Expediente" in r or "Nº Expte" in r)
        cols = [clave(v) for v in rs[n]]

        def columna(*prefijos, cab=cols):
            return next((i for i, v in enumerate(cab) if v.startswith(prefijos)), None)

        ref = columna("EXPEDIENTE")
        if ref is None:
            ref = cols.index(clave("Nº Expte"))
        euros = columna("IMPORTEADJ", "PRESUPUESTOADJ")
        ofertas = columna("NUMLICITADOR", clave("Nº licitador"), "LICITADORES")
        if ofertas is None:
            raise ValueError("Revisar el número de licitadores en Torrent")
        dia = columna("FECHA", "ADJUDICACION")
        if euros is None:
            base = "Sin adjudicación publicada"
        elif "SINIMP" in cols[euros] or clave(rs[n + 1][euros]) == "BASEIMPO":
            base = "Sin IVA"
        elif "CONIMP" in cols[euros]:
            base = "Con IVA"
        else:
            base = "Fiscalidad sin indicar"
        inicio = len(filas)
        for i, r in enumerate(rs[n + 1 :], n + 2):
            codigo = texto(r[ref])
            if codigo.startswith("Informe generado"):
                continue
            valor = cifra(r[euros]) if euros is not None else None
            if not codigo and valor is None:
                continue
            if codigo and not re.fullmatch(r"[\d/() -]{2,52}", codigo):
                raise ValueError("Referencia de Torrent no reconocida")
            filas.append(
                (
                    int(a),
                    int(t[0]) if t else None,
                    tipo,
                    codigo or None,
                    fecha(r[dia]) if dia else None,
                    valor if base != "Con IVA" else None,
                    valor if base == "Con IVA" else None,
                    base,
                    licitadores(r[ofertas]),
                    None,
                    None,
                    p.name,
                    i,
                )
            )
        if inicio == len(filas):
            raise ValueError("Libro de Torrent vacío")
    return unico(marco(filas, *PERFIL), "libro", "fila")


def ligate(paths):
    filas = []
    for p in paths:
        anio = int(p.stem.split("-")[1])
        rs = tabla(p)
        cab, datos = cabecera(rs, "REFERENCIA")
        ind = [
            cab.index(v)
            for v in [
                "REFERENCIA",
                "FECHA ADJUDICACIÓN",
                "ADJUDICADO (sin IVA)",
                "ADJUDICADO (con IVA)",
                "CENTRO GESTOR",
                "TIPO CONTRATO",
            ]
        ]
        for i, r in enumerate(datos, len(rs) - len(datos) + 1):
            ref, dia, sin, con, centro, clase = [r[j] for j in ind]
            if not re.fullmatch(r"DIPU/\d{4}/\d{2}/\d{4,}", ref) or not fecha(dia):
                raise ValueError("Referencia o fecha no reconocida en LIGATE")
            filas.append(
                (
                    anio,
                    (dia.month + 2) // 3 if dia.year == anio else None,
                    "menores",
                    ref,
                    fecha(dia),
                    importe(sin),
                    importe(con),
                    "Sin IVA",
                    None,
                    texto(centro),
                    texto(clase),
                    p.name,
                    i,
                )
            )
    return unico(marco(filas, *PERFIL), "referencia")


def encargos(paths):
    filas = []
    for p in paths:
        cab, datos = cabecera(tabla(p), "Datos del medio propio")
        if not (
            clave(cab[6]).startswith("IMPORTEDELENCARGOSIN")
            and clave(cab[7]).startswith("IMPORTETOTALCON")
        ):
            raise ValueError("Verificar el IVA de los encargos")
        for i, r in enumerate(datos, 6):
            if not r[11] and not r[2]:
                continue
            if not re.fullmatch(r"ENC/\d{4}/\d{2}/\d+", r[2]):
                raise ValueError("Código de encargo desconocido")
            medio = next(
                (k for k in ("GEONET", "PROAGUAS", "ALICANTE NATURA") if k in r[11].upper()), None
            )
            if not medio:
                raise ValueError("Revisar nueva entidad de medio propio")
            filas.append(
                (
                    int(p.stem.split("-")[-1]),
                    r[2],
                    texto(r[0]),
                    medio,
                    fecha(r[8]),
                    texto(r[3]),
                    texto(r[4]),
                    cifra(r[6]),
                    cifra(r[7]),
                    p.name,
                    i,
                )
            )
    return unico(
        marco(
            filas,
            "anio",
            "referencia",
            "centro",
            "medio",
            "fecha",
            "clase",
            "prorroga",
            "euros",
            "con_iva",
            "libro",
            "fila",
        ),
        "anio",
        "referencia",
    ).with_columns(pl.col("referencia").is_duplicated().alias("reutilizada"))


def euros_caja(v):
    if isinstance(v, str) and re.fullmatch(r"-?\d{1,3}(?:\.\d{3})*,\d\d €", texto(v)):
        return importe(texto(v).removesuffix(" €").replace(".", ""))
    return importe(v)


def caja(paths):
    filas = []
    for p in paths:
        _, _, a, t = p.stem.split("-")
        rs = tabla(p)
        # Hay nombres de pestaña reutilizados. El título dentro de la hoja sí identifica el corte.
        periodo = ("PRIMER", "SEGUNDO", "TERCER", "CUARTO")[int(t) - 1] + "TRIMESTRE" + a
        if not any(periodo in clave(v) for r in rs[:7] for v in r):
            raise ValueError("Revisar trimestre de la caja de la Diputación")
        cab, datos = cabecera(rs, "IMPORTE")
        i = [clave(v) for v in cab].index("IMPORTE")
        if clave(datos[-1][i - 1]) != "TOTALGENERAL":
            raise ValueError("Falta el total de caja fija de la Diputación")
        suma = 0
        for r in datos[:-1]:
            euros = euros_caja(r[i])
            suma += euros
            filas.append((int(a), int(t), texto(r[i - 1]).removeprefix("Total "), euros, p.name))
        if abs(suma - euros_caja(datos[-1][i])) > 0.01:
            raise ValueError("No cuadra el total de caja fija de la Diputación")
    return unico(
        marco(filas, "anio", "trimestre", "centro", "euros", "libro"), "anio", "trimestre", "centro"
    )


def cruzar(con, torrent, ligate):
    """Una clave de publicación no basta para imputar importes cuando hay lotes.

    En Torrent se conserva la referencia compuesta para consulta, sin adivinar
    cuál de sus dos códigos es el que identifica la licitación.
    """
    perfiles = pl.concat(
        [
            torrent.with_columns(pl.lit("P4624600E").alias("organismo")),
            ligate.with_columns(pl.lit("P0300000G").alias("organismo")),
        ],
        how="vertical_relaxed",
    )
    con.register("_portal_perfiles", perfiles)
    try:
        df = con.sql(f"""
           WITH originales AS (
              SELECT organismo, perfil, referencia, anio, libro, fila, euros, con_iva, base,
                     count(*) OVER(PARTITION BY organismo, perfil, referencia) AS filas_local
              FROM _portal_perfiles
           ), equivalencias AS (
              -- Algunos anuncios históricos no traen NIF. El DIR3 por sí solo
              -- mezcla la Diputación y sus organismos autónomos. La pareja
              -- DIR3 y nombre exacto debe llevar a un único NIF observado.
              SELECT organo_dir3, organo_nombre, min(organo_nif) AS confirmado
              FROM contratos
              WHERE organo_dir3 IS NOT NULL AND organo_dir3 <> ''
                AND organo_nombre IS NOT NULL AND organo_nombre <> ''
                AND organo_nif IS NOT NULL AND organo_nif <> ''
              GROUP BY ALL
              HAVING count(DISTINCT organo_nif)=1
                 AND min(organo_nif) IN ('P4624600E','P0300000G')
           ), plataforma AS (
              SELECT coalesce(nullif(organo_nif,''),confirmado) AS organismo,
                     CASE WHEN feed='menores' THEN 'menores' ELSE 'formalizados' END AS perfil,
                     upper(trim(expediente)) AS referencia, count(*) AS filas_placsp,
                     CASE WHEN count(*)=1 THEN
                         CASE WHEN max(nullif(organo_nif,'')) IS NULL
                           THEN 'DIR3 y órgano' ELSE 'NIF' END END AS identificacion,
                     bool_or(n_lotes>1 OR n_adjudicatarios>1) AS multiple,
                     CASE WHEN count(*)=1 THEN max({_enlace("link")}) END AS enlace,
                     CASE WHEN count(*)=1 THEN max(importe_adjudicacion_sin_iva) END AS sin_iva,
                     CASE WHEN count(*)=1 THEN max(importe_adjudicacion_con_iva)
                         END AS con_impuestos,
                     CASE WHEN count(*)=1 THEN max(n_ofertas_max) END AS ofertas
              FROM contratos LEFT JOIN equivalencias USING(organo_dir3,organo_nombre)
              WHERE coalesce(nullif(organo_nif,''),confirmado) IN ('P4624600E','P0300000G')
                AND estado_code IN ('ADJ','RES')
              GROUP BY 1,2,3
           ), cotejo AS (
              SELECT a.libro,a.fila,a.anio, a.organismo,
                     a.referencia, a.filas_local, b.filas_placsp, b.enlace, b.ofertas,
                     b.identificacion, coalesce(b.multiple,FALSE) AS multiple,
                     CASE WHEN a.base='Sin IVA' THEN b.sin_iva
                          WHEN a.base='Con IVA' THEN b.con_impuestos END AS placsp,
                     CASE WHEN a.base='Sin IVA' THEN a.euros
                          WHEN a.base='Con IVA' THEN a.con_iva END AS importe
              FROM originales a LEFT JOIN plataforma b USING(organismo,perfil,referencia)
           )
           SELECT libro, fila, anio, filas_local, coalesce(filas_placsp,0) AS filas_placsp,
                  enlace,ofertas,identificacion,
                  CASE WHEN filas_local=1 AND NOT multiple THEN placsp END AS placsp,
                  CASE WHEN filas_local=1 AND NOT multiple
                      THEN round(importe-placsp,2) END AS diferencia,
                  CASE WHEN referencia IS NULL THEN 'Sin referencia'
                       WHEN organismo='P4624600E' AND NOT regexp_full_match(
                            referencia,'[0-9]+(-[0-9]+)?/[0-9]{{4}}') THEN 'Referencia para revisar'
                       WHEN filas_placsp IS NULL THEN 'Sin cruce exacto'
                       WHEN filas_local>1 OR filas_placsp>1 THEN 'Varias filas'
                       WHEN multiple THEN 'Varios lotes o adjudicatarios'
                       WHEN importe IS NULL OR placsp IS NULL THEN 'Solo referencia'
                       WHEN abs(round(importe-placsp,2))>0.05 THEN 'Distinto importe'
                       WHEN abs(round(importe-placsp,2))>0 THEN 'Hasta 5 céntimos'
                       ELSE 'Coincide' END AS contraste
           FROM cotejo
        """).pl()
    finally:
        con.unregister("_portal_perfiles")
    if df.height != perfiles.height:
        raise ValueError("No cuadra el número de filas de los perfiles")
    return unico(df, "libro", "fila")


def nominativas(con, datos):
    """El año y el NIF permiten conocer el contexto, no probar que se trate de la misma ayuda."""
    agrupadas = (
        datos.filter(pl.col("nif").is_not_null() & ~pl.col("baja"))
        .group_by("anio", "nif")
        .agg(
            pl.col("euros").sum().round(2).alias("nominativas"),
            pl.col("apuntes").sum().alias("lineas"),
        )
    )
    bdns = con.sql("""
        SELECT year(fecha) AS anio, nif, count(*) AS concesiones, round(sum(importe),2) AS bdns
        FROM _portal_bdns WHERE adm='46250' GROUP BY 1,2
    """).pl()
    return unico(agrupadas.join(bdns, on=["anio", "nif"], how="left"), "anio", "nif")
