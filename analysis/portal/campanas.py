"""Publicidad provincial. Detalle por soporte y contraste con el resumen de cada edición."""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal

from analysis.portal.comun import clave, marco, tabla, texto, unico
from analysis.publicidad_institucional import cabecera
from ingest.publicos import recibo

SOPORTES = {
    "ON LINE": ("ON LINE", "MEDIOS DIGITALES", "DIGITALES", "MEDIOS ON LINE"),
    "RADIO": ("RADIO", "RADIOS"),
    "TELEVISIÓN": ("TELEVISIÓN",),
    "REDES SOCIALES": ("REDES SOCIALES",),
    "PRENSA": ("PRENSA", "PRENSA ESCRITA"),
    "EXTERIOR": ("EXTERIOR", "PUBLICIDAD EXTERIOR"),
    "REVISTAS": ("REVISTAS",),
    "CREATIVIDADES": ("CREATIVIDADES",),
    "CARTELERÍA AUTOBUSES": ("CARTELERÍA AUTOBUSES", "COLOCACION EXTERIOR AUTOBUSES"),
    "LONAS": ("LONAS, ROLLERS, BANDEROLAS", "LONAS, BANDEROLAS", "LONAS/ROLLERS"),
    "VALLAS": ("COLOCACION EXTERIOR VALLAS", "COLOCAION EXTERIOR VALLAS"),
}
EQUIVALENTES = {clave(s): k for k, valores in SOPORTES.items() for s in valores}


def _soporte(s):
    k = clave(s.split("(")[0]).removeprefix("PRODUCCION")
    if k not in EQUIVALENTES:
        raise ValueError(f"Soporte no clasificado en publicidad: {s}")
    return EQUIVALENTES[k]


def _periodo(t):
    for fila in t[:6]:
        if m := re.search(r"DICIEMBRE (20\d\d) A NOVIEMBRE (20\d\d)", texto(fila[0]).upper()):
            return f"{m[1]}–{m[2]}"
    raise ValueError("Periodo de campañas no reconocido")


def desglosar(t, periodo, url):
    area = campana = soporte = None
    suma, control = Decimal(0), None
    for i, fila in enumerate(t, 1):
        a, c, s, medio, coste = fila[:5]
        if clave(a) == "TOTALGENERAL":
            control = Decimal(str(coste))
            break
        if a and not str(a).startswith("Total"):
            area = texto(a)
            campana = soporte = None
        if c and not str(c).startswith("Total"):
            campana, soporte = texto(c), None
        if s and not str(s).startswith("Total"):
            soporte = texto(s)
        if not medio or not isinstance(coste, (float, int)):
            continue
        if not all((area, campana, soporte)):
            raise ValueError("Inserción sin encabezado")
        cantidad = Decimal(str(coste))
        suma += cantidad
        medio = texto(medio)
        titulo, grupo, _ = cabecera(medio)
        yield (periodo, area, campana, _soporte(soporte), medio, titulo, grupo, coste, i, url)
    if control is None or round(suma, 2) != round(control, 2):
        raise ValueError(f"El total de {periodo} no coincide con sus inserciones")


def resumen(t):
    cab = next(r for r in t if clave(r[0]) == "CAMPANA")
    total = next(r for r in t if clave(r[0]) in ("TOTAL", "TOTALES", "TOTALGENERAL"))
    nota = next((str(r[0]) for r in t if "comisión" in str(r[0]).lower() and "%" in r[0]), "")
    pct = re.search(r"(\d+(?:[,.]\d+)?)\s*%\s*de comisión", nota, re.I)
    con_comision = {_soporte(s.lstrip("-")) for s in nota.splitlines() if s.strip().startswith("-")}
    if nota and not (pct and con_comision):
        raise ValueError("Ha cambiado la nota sobre la comisión de publicidad")
    resultado = {}
    for etiqueta, valor in zip(cab[2:-1], total[2:-1], strict=True):
        soporte = _soporte(etiqueta)
        porcentaje = None
        if pct:
            porcentaje = float(pct[1].replace(",", ".")) if soporte in con_comision else 0
        resultado[soporte] = (float(valor or 0), porcentaje)
    return resultado


def campanas(paths):
    detalle, fichas, datos = [], {}, []
    totales = defaultdict(lambda: Decimal(0))
    for p in paths:
        t = tabla(p)
        periodo = _periodo(t)
        url = recibo(p)["url"]
        if any("MEDIO" in f for f in t[:6]):
            for fila in desglosar(t, periodo, url):
                detalle.append(fila)
                totales[periodo, fila[3]] += Decimal(str(fila[7]))
        else:
            for soporte, (importe, pct) in resumen(t).items():
                fichas[periodo, soporte] = (importe, pct, url)
    for k in sorted(fichas.keys() | totales.keys()):
        bruto, pct, url = fichas.get(k, (None, None, None))
        neto = bruto / (1 + pct / 100) if pct is not None else None
        suma = float(totales.get(k, 0))
        diferencia = round(suma - neto, 2) if neto is not None else None
        datos.append((*k, suma, bruto, pct, neto, diferencia, url))
    return {
        "campanas_alicante": unico(
            marco(
                detalle,
                "periodo",
                "area",
                "campana",
                "soporte",
                "medio",
                "cabecera",
                "grupo",
                "coste",
                "fila",
                "url",
            ),
            "periodo",
            "fila",
        ),
        "campanas_contraste": marco(
            datos,
            "periodo",
            "soporte",
            "detalle",
            "resumen",
            "comision",
            "ajustado",
            "diferencia",
            "url",
        ),
    }


MESES = (
    "ENERO",
    "FEBRERO",
    "MARZO",
    "ABRIL",
    "MAYO",
    "JUNIO",
    "JULIO",
    "AGOSTO",
    "SEPTIEMBRE",
    "OCTUBRE",
    "NOVIEMBRE",
    "DICIEMBRE",
)
RE_AGENCIA = re.compile(
    r"^(.+?\bS\s*[. ]*[AL]\.?)\s+[CN]IF[: ]+([AB][- .\d]+)\s+Forma[i]?li[sz]ación"
    r"\s+contrato[: ]+(\d{2}/\d{2}/20\d\d)$",
    re.I,
)


def mensual(t, anio, trimestre, url):
    """Octubre–diciembre de 2021 detalla importes por acción. El resto, por mes.

    Distinguir una celda vacía de «no hay contrato» y del cero declarado.
    Un importe de una celda combinada no se desglosa ni se atribuye a la
    primera campaña del bloque.
    """
    import datetime as dt

    i = next(i for i, fila in enumerate(t) if clave(fila[1]) == "CONCEPTOCAMPANAS")
    detalle = clave(t[i][2]) == "MEDIOSPUBLICITARIOS"
    if not detalle and (clave(t[i][0]) != f"ANO{anio}" or clave(t[i][2]) != "ADJUDICATARIO"):
        raise ValueError("Cabecera de publicidad municipal desconocida")
    if clave(t[i][3]) != "IMPORTE":
        raise ValueError("Falta el importe de publicidad municipal")
    meses = {}
    acciones = []
    total = None
    mes = None
    for fila, r in enumerate(t[i + 1 :], i + 2):
        rotulo, accion, tercero = (texto(v) for v in r[:3])
        if not any((rotulo, accion, tercero)) and r[3] == "":
            continue
        if rotulo:
            # Errata del libro del tercer trimestre de 2026.
            etiqueta = {"AGOTO": "AGOSTO"}.get(clave(rotulo), clave(rotulo))
            mes = MESES.index(etiqueta) + 1
            if (mes - 1) // 3 + 1 != trimestre or mes in meses or total is not None:
                raise ValueError("Mes municipal fuera del trimestre")
            meses[mes] = dict(
                anio=anio,
                trimestre=trimestre,
                mes=mes,
                fila=fila,
                url=url,
                agencia=None,
                codigo=None,
                formalizacion=None,
                euros=None,
                conceptos=0,
                estado="Sin cifra",
            )
        if mes is None:
            raise ValueError("Falta el mes de la campaña")
        registro = meses[mes]
        importe = Decimal(str(r[3])) if r[3] != "" else None
        if clave(tercero) == "TOTAL":
            if detalle or total is not None or importe is None:
                raise ValueError("Total del libro de publicidad inesperado")
            total = importe
            continue
        if clave(accion) == "TOTAL" and detalle:
            if registro["euros"] != importe:
                raise ValueError("El detalle de publicidad no cuadra con el mes")
            registro["estado"] = "Desglose por acción"
            continue
        if not detalle and importe is not None:
            if registro["euros"] is not None or not (m := RE_AGENCIA.fullmatch(tercero)):
                raise ValueError("Importe duplicado o formato del adjudicatario no reconocido")
            codigo = clave(m[2])
            if not re.fullmatch(r"[AB]\d{8}", codigo):
                raise ValueError("Revisar el código de la agencia")
            registro.update(
                agencia=m[1],
                codigo=codigo,
                formalizacion=dt.datetime.strptime(m[3], "%d/%m/%Y").date().isoformat(),
                euros=importe,
                estado="Total mensual",
            )
        if detalle and importe is not None:
            if registro["estado"] == "Desglose por acción":
                raise ValueError("Importe después del total mensual")
            registro["euros"] = (registro["euros"] or Decimal(0)) + importe
        if clave(accion).startswith("NOHAYCONTRATO"):
            registro["estado"] = "Sin contrato declarado"
        elif accion and clave(accion) != "NOHUBO":
            registro["conceptos"] += 1
            acciones.append(
                dict(
                    anio=anio,
                    trimestre=trimestre,
                    mes=mes,
                    fila=fila,
                    accion=accion,
                    soporte=tercero if detalle and tercero else None,
                    euros=float(importe) if detalle and importe is not None else None,
                    url=url,
                )
            )

    if len(meses) != 3:
        raise ValueError("Trimestre de publicidad incompleto")
    if detalle:
        if not all(m["estado"] == "Desglose por acción" for m in meses.values()):
            raise ValueError("Falta un subtotal de publicidad")
    elif total != sum(m["euros"] or 0 for m in meses.values()):
        raise ValueError("Las mensualidades de publicidad no cuadran con el trimestre")
    for m in meses.values():
        if m["euros"] is not None:
            m["euros"] = float(m["euros"])
    return list(meses.values()), acciones


def ayuntamiento(paths):
    import polars as pl

    meses, acciones = [], []
    for p in paths:
        anio, trimestre = map(int, p.stem.split("-")[-2:])
        m, a = mensual(tabla(p), anio, trimestre, recibo(p)["url"])
        meses.extend(m)
        acciones.extend(a)
    return {
        "campanas_alc": unico(pl.DataFrame(meses, infer_schema_length=None), "anio", "mes"),
        "acciones_alc": unico(
            pl.DataFrame(acciones, infer_schema_length=None), "anio", "trimestre", "fila"
        ),
    }


def contrastar(meses, contratos):
    """Una candidatura se apoya en el organismo, la razón social y la fecha.

    No alterar un NIF municipal distinto ni utilizarlo para alimentar la ficha
    de una empresa. Este cotejo se publica separado de los importes adjudicados.
    """
    import polars as pl

    from analysis.portal.identidad import clave_empresa

    llaves = ["clave", "formalizacion"]
    unicos = (
        contratos.with_columns(clave_empresa("nombre"))
        .group_by(llaves)
        .agg(
            pl.len().alias("candidatos"),
            *[
                pl.when(pl.len() == 1).then(pl.first(k)).alias(k)
                for k in ("codigo_placsp", "referencia", "enlace")
            ],
        )
    )
    posterior = pl.col("formalizacion").str.slice(0, 7) > pl.concat_str(
        pl.col("anio"), pl.col("mes").cast(pl.String).str.pad_start(2, "0"), separator="-"
    )
    return (
        meses.with_columns(clave_empresa("agencia"))
        .join(unicos, on=llaves, how="left", validate="m:1")
        .with_columns(
            pl.when(pl.col("formalizacion").is_null())
            .then(pl.lit("Sin referencia de contrato"))
            .when(posterior)
            .then(pl.lit("Formalización posterior al mes"))
            .when(pl.col("candidatos").is_null())
            .then(pl.lit("Sin candidato"))
            .when(pl.col("candidatos") > 1)
            .then(pl.lit("Varios candidatos"))
            .when(pl.col("codigo_placsp") != pl.col("codigo"))
            .then(pl.lit("Difiere el NIF"))
            .otherwise(pl.lit("Coinciden nombre, fecha y NIF"))
            .alias("contraste")
        )
        .drop("clave")
    )


def contratos(con, meses):
    from analysis.export_site import _pj
    from analysis.portal.operaciones import _enlace, _referencia

    candidatos = con.sql(f"""
        SELECT a.nombre, a.nif AS codigo_placsp, c.fecha_formalizacion::VARCHAR AS formalizacion,
               {_enlace("c.link")} AS enlace, {_referencia("c.expediente")} AS referencia
        FROM contratos c JOIN _reparto a ON c.id=a.contrato_id
        WHERE c.organo_nif='P0301400H' AND c.cpv_division='79'
              AND c.fecha_formalizacion IS NOT NULL AND {_pj("a.nif")}
              AND c.feed='licitaciones'
    """).pl()
    return contrastar(meses, candidatos)
