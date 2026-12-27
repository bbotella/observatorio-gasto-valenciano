"""Última versión de cada encargo o consulta de mercado según su identificador Atom.

En una publicación retirada se conserva solo el recuento por canal y ejercicio.
El estado de publicación tampoco acredita la ejecución material ni un pago.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter

import polars as pl
from lxml import etree

from analysis.portal.comun import clave, marco, texto, unico
from analysis.portal.identidad import PATRON_PJ
from ingest import placsp as pg

LINK = re.compile(
    r"^https://contrataciondelestado\.es(?::443)?/wps/poc\?uri=deeplink:detalle_licitacion"
    r"&idEvl=[A-Za-z0-9+%/_=-]+(?:&(?:ise|isConsPre)=1)?$"
)


def proyeccion(e, tipo):
    emp = tipo == "EMP"
    tag = "ContractFolderStatus" if emp else "PreliminaryMarketConsultationStatus"
    nodo = e.find("cac-place-ext:" + tag, pg.NS)
    if nodo is None:
        raise ValueError(f"El canal {tipo} ha cambiado de esquema")
    organo = pg._organo(nodo)
    motivo = pg.cv_motivo({"organo": organo})
    if not motivo:
        return None
    avisos = pg._avisos(nodo)
    fechas = [s for a in avisos for s in a["fechas"]]
    enlace = e.find("a:link", pg.NS)
    link = enlace.get("href") if enlace is not None else ""
    if not LINK.fullmatch(link):
        link = None
    estado = pg._t(nodo, "cbc-place-ext:" + tag + "Code")
    referencia = pg._t(nodo, "cbc:" + tag.removesuffix("Status") + "ID")
    proyecto = nodo.find("cac:ProcurementProject", pg.NS)
    p = pg._proyecto(proyecto)
    nif = nombre = limite = importe = total = None
    if emp:
        ficha = pg.parse_entry(e)
        adj = ficha["adjudicatarios"]
        if (
            len(adj) == 1
            and (valor := adj[0]["nif_norm"])
            and re.fullmatch(PATRON_PJ, valor)
            and not re.fullmatch("[A-Z](00000000|99999999)", valor)
        ):
            nif = valor
            nombre = adj[0]["nombre"]
        fecha = ficha["fecha_adjudicacion"]
        importe = p["presupuesto_sin_iva"]
        total = p["presupuesto_con_iva"]
    else:
        fecha = pg._t(nodo, "cbc:PlannedDate")
        limite = pg._t(nodo, "cbc:LimitDate")
    publicado = min(fechas, default=None)
    anio = int((publicado or fecha or pg._t(e, "a:updated"))[:4])
    # Restringir a identificadores de expediente y nombres administrativos o de medios propios.
    ref = texto(referencia) if referencia and len(referencia) < 105 else None
    return dict(
        anio=anio,
        organo=organo["nombre"],
        organo_nif=organo["nif"],
        ambito="Sede por CP" if motivo == "cp" else "Administración valenciana",
        estado=estado,
        referencia=ref,
        clase=pg.TIPOS_CONTRATO.get(p["tipo_code"]),
        publicado=publicado,
        fecha=fecha,
        limite=limite,
        link=link,
        nif=nif,
        medio=nombre,
        euros=importe,
        con_iva=total,
    )


def lecturas(path, tipo):
    for f in pg._iter_sources(path):
        for _, e in etree.iterparse(
            f,
            events=("end",),
            tag=(pg._ENTRY, pg._DELETED),
            resolve_entities=False,
            no_network=True,
        ):
            baja = e.tag == pg._DELETED
            id_ = e.get("ref") if baja else pg._t(e, "a:id")
            actual = e.get("when") if baja else pg._t(e, "a:updated")
            if not id_ or not actual:
                raise ValueError(f"Falta identificador o instante en {tipo}")
            instante = dt.datetime.fromisoformat(actual)
            yield id_, instante, baja, None if baja else proyeccion(e, tipo)
            e.clear()
            while e.getprevious() is not None:
                del e.getparent()[0]


def consolidar(eventos):
    ultima = {}
    cambios = {}
    retiradas = {}
    for id_, instante, baja, datos in eventos:
        # Las distribuciones anuales y mensuales se solapan parcialmente.
        if datos:
            cambios.setdefault(id_, set()).add(instante)
        if baja:
            retiradas[id_] = max(instante, retiradas.get(id_, instante))
        anterior = ultima.get(id_)
        if anterior is None or instante > anterior[0]:
            ultima[id_] = (instante, datos)
        elif (
            instante == anterior[0]
            and datos
            and anterior[1]
            and datos.get("link")
            and not anterior[1].get("link")
        ):
            # Los dos ZIP adyacentes pueden contener la misma actualización,
            # y solo uno incluir el enlace oficial. Una baja sigue prevaleciendo.
            ultima[id_] = (instante, datos)
    eliminadas = Counter()
    for id_, (instante, _) in list(ultima.items()):
        if id_ in retiradas and retiradas[id_] >= instante:
            if id_ in cambios:
                eliminadas[retiradas[id_].year] += 1
            del ultima[id_]
    activos = [
        dict(
            v,
            id=k.split("/")[-1],
            versiones=len(cambios[k]),
            actualizado=t.date().isoformat(),
            repuesto=k in retiradas,
        )
        for k, (t, v) in ultima.items()
        if v
    ]
    if not activos:
        raise ValueError("No hay anuncios valencianos")
    return unico(pl.DataFrame(activos, infer_schema_length=None), "id"), eliminadas


def preparar(paths, tipo):
    canal = "emp" if tipo == "EMP" else "cpm"
    activos, bajas = consolidar(e for path in paths for e in lecturas(path, tipo))
    if tipo == "EMP":
        activos = activos.drop("limite")
    else:
        activos = activos.drop("nif", "medio", "euros", "con_iva")
    resumen = activos.group_by("anio").agg(
        pl.len().alias("vigentes"), (pl.col("versiones") > 1).sum().alias("revisados")
    )
    eliminadas = marco([(a, n) for a, n in bajas.items()], "anio", "retiradas").cast(
        {"anio": pl.Int64, "retiradas": pl.Int64}
    )
    resumen = resumen.join(eliminadas, on="anio", how="full", coalesce=True).fill_null(0)
    return {canal: activos, canal + "_resumen": resumen}


def alicante(encargos, emp):
    """Comprobar si existe coincidencia única por medio propio, fecha e importe sin IVA."""
    publicados = emp.filter(pl.col("organo_nif") == "P0300000G")
    filas = []
    for r in encargos.iter_rows(named=True):
        candidatos = []
        for p in publicados.iter_rows(named=True):
            if (
                not r["fecha"]
                or r["fecha"] != p["fecha"]
                or r["euros"] is None
                or p["euros"] is None
            ):
                continue
            if abs(r["euros"] - p["euros"]) < 0.005 and clave(r["medio"]) in clave(p["medio"]):
                candidatos.append(p)
        ficha = candidatos[0] if len(candidatos) == 1 else {}
        filas.append(
            (
                r["anio"],
                r["referencia"],
                len(candidatos),
                ficha.get("id"),
                ficha.get("referencia"),
                ficha.get("link"),
            )
        )
    return unico(
        marco(filas, "anio", "referencia", "candidatos", "id", "ref_placsp", "link").with_columns(
            pl.col("id").is_duplicated().and_(pl.col("id").is_not_null()).alias("compartido")
        ),
        "anio",
        "referencia",
    )
