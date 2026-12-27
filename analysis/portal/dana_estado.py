"""DANA. Separar límites, resoluciones, renuncias y concesiones registradas."""

from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from decimal import Decimal

import polars as pl
from lxml import html

from analysis.portal import dana_proyectos
from analysis.portal.compradores import locales
from analysis.portal.comun import texto, unico
from analysis.portal.planes import _decimal, _local
from ingest import dana_estado as age
from ingest.bdns import split_beneficiario
from ingest.hacienda_eell import dir3_eell
from ingest.sindicatura_control import claves_desde_nombres, texto_paginas

DIP = {
    "DIP03": "Diputación de Alicante",
    "DIP12": "Diputación de Castellón",
    "DIP46": "Diputación de València",
}
CONVENIOS = {
    # Expedientes que requieren acudir al convenio por discordancia del título
    # con el beneficiario o con el topónimo, más el convenio propio de Albal.
    "870886": ("DIP46", "DIPUTACIÓN DE VALENCIA"),
    "876282": ("46007", "AYUNTAMIENTO DE ALBAL"),
    "858204": ("46094", "AYUNTAMIENTO DE CATARROJA"),
    "857856": ("46238", "AYUNTAMIENTO DE TAVERNES DE LA VALLDIGNA"),
}
IMPORTE = r"([\d.]+,\d\d)"


def _control(cifras, filas, suma):
    if len(cifras) != filas or sum(cifras) != Decimal(suma):
        raise ValueError("No cuadra el anexo de subvenciones estatales")


def limites(doc, codigo, claves):
    """Importes de referencia del BOE, sin inferir concesión alguna."""
    pagina = html.fromstring(doc.read_bytes(), parser=html.HTMLParser(encoding="UTF-8"))
    importes = {}
    todas = []
    for tr in pagina.xpath("//table//tr"):
        c = [texto(td.text_content()).rstrip(".") for td in tr.xpath("./td")]
        if not c:
            continue
        if codigo == "945597" and len(c) == 7:
            nombre = c[1]
        elif codigo == "827889" and len(c) == 2:
            nombre = c[0].replace("VALENCIA – PEDANÍAS SUR", "Valencia")
        elif codigo == "834011" and len(c) == 4:
            nombre = c[1]
        else:
            continue
        euros = _decimal(c[-1])
        todas.append(euros)
        if nombre.upper().replace("Í", "I") in {"ALHAURIN DE LA TORRE", "LETUR", "MIRA"}:
            continue
        ine = _local(nombre, "46", claves)
        if not ine or ine in importes:
            raise ValueError("Entidad ambigua en un anexo del BOE")
        importes[ine] = euros
    n, total = {"945597": (62, "60000000"), "834011": (78, "46641294"), "827889": (78, "50000000")}[
        codigo
    ]
    _control(todas, n, total)
    return importes


def obras(pdf, claves):
    registros = {}
    patron = r"Valencia/València\.\s+(.*?)\.\s+" + IMPORTE + r"\s*$"
    for i, pagina in enumerate(texto_paginas(pdf), 1):
        for nombre, euros in re.findall(patron, pagina, re.M):
            adm = (
                "DIP46"
                if nombre == "Diputación Provincial de Valencia"
                else _local(nombre.removeprefix("Ayuntamiento de "), "46", claves)
            )
            if not adm or adm in registros:
                raise ValueError("Municipio de reconstrucción desconocido o repetido")
            registros[adm] = (i, _decimal(euros))
    _control([v for _, v in registros.values()], 75, "1720952494.82")
    return registros


def por_nif(pdf, grupos, directorio):
    """Los NIF y las cuantías de una fila pueden quedar a distinta altura.

    Contrastar por página ambas columnas, el total impreso y las sumas por anexo.
    Las partidas (entre paréntesis) no se vuelven a sumar.
    """
    paginas = texto_paginas(pdf)
    encontrados = {}
    for rango, filas, total, renuncia in grupos:
        valores = []
        for i in rango:
            pagina = paginas[i - 1]
            ids = re.findall(r"\bP\d{7}[A-Z]\b", pagina)
            importes = [_decimal(v) for v in re.findall(r"(?<![(\d.])" + IMPORTE + r"\s*€", pagina)]
            if i == rango[-1] and importes.pop() != Decimal(total):
                raise ValueError("Cambió el total impreso en la resolución")
            for nif, euros in zip(ids, importes, strict=True):
                valores.append(euros)
                if nif.startswith(("P02", "P16", "P29")):
                    continue
                adm = directorio[nif][1]
                if (adm, renuncia) in encontrados:
                    raise ValueError("NIF repetido en un mismo anexo")
                encontrados[adm, renuncia] = (i, euros)
        _control(valores, filas, total)
    return encontrados


def agua(pdf, claves):
    """El total de cada municipio también incluye operadores y entidades supramunicipales."""
    importes = defaultdict(Decimal)
    paginas = {}
    for i, pagina in enumerate(texto_paginas(pdf), 1):
        contenido = "\n".join(texto(linea) for linea in pagina.splitlines())
        for bloque in re.split(r"(?m)^(?:Beneficiario|\(2\)(?= AYUNTAMIENTO)) +", contenido)[1:]:
            m = re.match(r"(?:AYUNTAMIENTO|AJUNTAMENT)(?: DE)? (.+)", bloque)
            if not m or m[1] in {"ALHAURÍN DE LA TORRE", "LETUR", "MIRA"}:
                continue
            adm = _local(m[1], "46", claves)
            if not adm or paginas.setdefault(adm, i) != i:
                raise ValueError("Beneficiario municipal ambiguo en el anexo de agua")
            # En Alzira la misma celda asigna (1) a EPSAR, (2) al ayuntamiento y (3) a un tercero.
            patron = (r"\(2\) " if adm == "46017" else "") + IMPORTE + r"\s*€"
            importe = re.search(patron, bloque)
            if not importe:
                raise ValueError("Importe ausente en la tabla de agua")
            importes[adm] += _decimal(importe[1])
    _control(list(importes.values()), 21, "140831929.77")
    return {k: (paginas[k], v) for k, v in importes.items()}


def recurso(pdf, euros):
    for i, pagina in enumerate(texto_paginas(pdf), 1):
        m = re.search(
            IMPORTE + r" euros, siendo la cuantía total de la subvención concedida de " + IMPORTE,
            texto(pagina),
        )
        if m and euros + _decimal(m[1]) == _decimal(m[2]) and "Carlet" in pagina:
            return i, _decimal(m[2])
    raise ValueError("No cuadra el recurso de Carlet")


def _actos(rutas, claves, directorio, sumas):
    filas = []

    def agregar(
        n, adm, inicial, *, pagina=None, final=None, motivo=None, ajuste=None, segunda=None
    ):
        doc = age.disposicion(n) if n in age.DISPOSICIONES else age.adjunto(n)
        if final is not None and not segunda:
            segunda = age.adjunto(n)
        filas.append(
            {
                "bdns": n,
                "linea": age.LINEAS[n],
                "adm": adm,
                "ine": None if adm in DIP else adm,
                "inicial": float(inicial) if inicial is not None else None,
                "final": float(final) if final is not None else None,
                "documento": doc,
                "pagina": pagina,
                "resolucion": segunda,
                "pag_final": ajuste,
                "acto": motivo or ("Máximo" if final is None else "Concesión"),
            }
        )

    def pdf(n):
        return rutas[f"dana-age-res-{n}.pdf"]

    for adm, (i, v) in obras(rutas["dana-age-obras.pdf"], claves).items():
        agregar("813044", adm, v, pagina=i, final=v, ajuste=i)
    for adm, total in sumas.items():
        agregar(
            "816415",
            adm,
            total,
            final=total,
            ajuste=27 if adm == "DIP12" else 29,
            segunda=age.PROYECTOS,
        )
    for n, id_ in age.BOE.items():
        bases = limites(rutas[f"dana-boe-{id_}.html"], n, claves)
        if n == "945597":
            resol = por_nif(pdf(n), [(range(4, 8), 62, "59881285.76", False)], directorio)
            if set(resol) != {(k, False) for k in bases}:
                raise ValueError("Distinto ámbito de la resolución de adaptación")
            for adm, v in bases.items():
                i, final = resol[adm, False]
                if v != final and not (
                    adm == "46190"
                    and v - final == Decimal("118714.24")
                    and "renuncia parcial" in texto(texto_paginas(pdf(n))[3])
                ):
                    raise ValueError("Ajuste de adaptación sin justificar")
                agregar(
                    n,
                    adm,
                    v,
                    final=final,
                    ajuste=i,
                    motivo="Renuncia parcial" if v != final else None,
                )
        else:
            for adm, v in bases.items():
                agregar(n, adm, v)
    # Los dos anexos de accesibilidad incluyen Requena. Tiene importe concedido
    # y renunciado. Ninguna de las dos cantidades sustituye a la otra.
    n = "831557"
    accesibilidad = por_nif(
        pdf(n),
        [(range(3, 4), 26, "1696450", False), (range(4, 6), 53, "1303550", True)],
        directorio,
    )
    for adm in sorted({k for k, _ in accesibilidad}):
        i, v = accesibilidad.get((adm, False), (None, None))
        j, renuncia = accesibilidad.get((adm, True), (None, None))
        motivo = ("Renuncia parcial" if v else "Renuncia") if renuncia else "Concesión"
        agregar(n, adm, renuncia, pagina=j, final=v, ajuste=i, motivo=motivo)
    n = "879753"
    for adm, (i, v) in agua(pdf(n), claves).items():
        if adm == "46085":
            j, monto = recurso(pdf("879753-carlet"), v)
            agregar(
                n,
                adm,
                v,
                pagina=i,
                final=monto,
                motivo="Recurso",
                ajuste=j,
                segunda=age.adjunto("879753-carlet"),
            )
        else:
            agregar(n, adm, v, pagina=i, final=v, ajuste=i)
    return unico(pl.DataFrame(filas, infer_schema_length=None), "bdns", "adm").sort("bdns", "adm")


def _agenda(n, titulo, directorio, rutas, claves):
    if n in CONVENIOS:
        adm, nombre = CONVENIOS[n]
        pdf = texto_paginas(rutas[f"dana-age-res-{n}.pdf"])
        if nombre not in texto(pdf[0]).upper() or adm not in directorio:
            raise ValueError("El convenio de agenda urbana no identifica al firmante")
        m = re.search(r"El importe de la subvención será de ([\d.]+) euros", texto(pdf[5]))
        if not m:
            raise ValueError("Falta la cuantía del convenio")
        return adm, _decimal(m[1]), age.adjunto(n)
    prefijo = r"^CONVENIO ENTRE MIVAU Y (?:(?:EL )?AYUNTAMIENTO DE )?"
    nombre = re.sub(prefijo, "", titulo.upper()).split("POR EL QUE")[0].strip("., ")
    return _local(nombre, "46", claves), None, None


def _registro(r, conv, tipo, oficiales, nombres, rutas, claves):
    n = conv["numeroConvocatoria"]
    if (
        r["nivel1"] != "ESTADO"
        or r["numeroConvocatoria"] != n
        or r["idConvocatoria"] != conv["id"]
        or r["nivel3"] != conv["nivel3"]
        or not re.fullmatch(r"SB\d+", r["codConcesion"])
    ):
        raise ValueError("Concesión estatal con referencia discordante")
    nif = split_beneficiario(r["beneficiario"])[0]
    if nif not in oficiales:
        return None
    dir3, adm = oficiales[nif]
    importe = Decimal(r["importe"])
    if (
        r["instrumento"].strip().upper() != "SUBVENCIÓN Y ENTREGA DINERARIA SIN CONTRAPRESTACIÓN"
        or not importe.is_finite()
        or importe < 0
        or round(importe, 2) != importe
    ):
        raise ValueError("Instrumento o importe estatal inesperado")
    firmante = convenio = None
    if tipo == age.AGENDA:
        firmante, cuantia, convenio = _agenda(n, conv["descripcion"], nombres, rutas, claves)
        if cuantia is not None and cuantia != importe:
            raise ValueError("No cuadra el importe del convenio de agenda urbana")
    pendiente = tipo == age.AGENDA and firmante != adm
    return {
        "bdns": n,
        "linea": tipo,
        "registro": r["codConcesion"],
        "anio": dt.date.fromisoformat(r["fechaConcesion"]).year,
        "fecha": r["fechaConcesion"],
        "alta": dt.date.fromisoformat(r["fechaAlta"]).isoformat(),
        "organo": texto(r["nivel3"]),
        "importe": float(importe),
        "nif": nif,
        "dir3": dir3,
        "titular": nombres[adm],
        "adm_bdns": adm,
        "adm": None if pendiente else adm,
        "ine": None if pendiente or adm in DIP else adm,
        "firmante": nombres.get(firmante),
        "convenio": convenio,
        "discrepancia": pendiente,
    }


def _control_obras(expediente, registros):
    if (
        expediente["codigoBDNS"] != "813044"
        or expediente["organo"]["nivel1"] != "ESTADO"
        or age.DOCUMENTOS["813044"] not in [r["id"] for r in expediente["documentos"]]
    ):
        raise ValueError("La ficha no remite al anexo de reconstrucción")
    if registros:
        _control([r["importe"] for r in registros], 78, str(expediente["presupuestoTotal"]))


def preparar(rutas, municipios):
    rutas = {p.name: p for p in rutas}
    directorio = locales(dir3_eell(rutas["dir3-eell.xlsx"]))
    nombres = municipios | DIP
    claves = claves_desde_nombres(list(municipios.items()))
    concesiones = []
    indice = age.convocatorias(rutas["dana-age-indice.json"])
    for n, (tipo, conv) in indice.items():
        publicadas = age.resultados(rutas[f"dana-age-{n}.json"])
        if n == "813044":
            _control_obras(age.leer(rutas["dana-age-obras.json"]), publicadas)
        for r in publicadas:
            registro = _registro(r, conv, tipo, directorio, nombres, rutas, claves)
            if registro:
                concesiones.append(registro)
    proyectos, sumas = dana_proyectos.desglosar(rutas, claves, nombres)
    anexos = _actos(rutas, claves, directorio, sumas)
    orden = dana_proyectos.fecha_orden(rutas)
    for fila in concesiones:
        empleo = fila["bdns"] == "871626"
        fila["fecha_orden"] = orden if empleo else None
        fila["anterior_orden"] = empleo and fila["fecha"] < orden
    registros = pl.DataFrame(concesiones, infer_schema_length=None)
    if not registros.is_empty():
        registros = unico(registros, "registro").sort("bdns", "registro")
    return {"dana_estado": registros, "dana_anexos": anexos, "dana_proyectos": proyectos}


def conservar(actual, anterior, fechas, hoy):
    """Preservar cada convocatoria íntegra que queda fuera de la ventana móvil."""
    partidas = []
    archivos = {}
    if actual.height:
        actual = actual.with_columns(archivo_bdns=pl.lit(None, dtype=pl.String))
        partidas.append(actual)
    if anterior is not None:
        for (n,), antes in anterior.partition_by("bdns", as_dict=True).items():
            ahora = actual.filter(pl.col("bdns") == n) if actual.height else actual
            if ahora.height:
                if set(antes["registro"]) - set(ahora["registro"]):
                    raise ValueError("Desaparecen concesiones dentro de una convocatoria estatal")
                continue
            if antes["anio"].max() > hoy.year - 4:
                raise ValueError("Desaparece una convocatoria estatal reciente")
            corte = antes.item(0, "archivo_bdns") or fechas[n]
            archivos[n] = corte
            partidas.append(antes.with_columns(archivo_bdns=pl.lit(corte)))
    if not partidas:
        raise ValueError("No hay concesiones estatales para las entidades locales")
    salida = unico(pl.concat(partidas, how="vertical_relaxed"), "registro")
    return salida.sort("bdns", "registro"), archivos


def contraste(tablas, anterior, fechas, hoy):
    """Una cuantía máxima y una renuncia no son una concesión registrada."""
    estado, archivos = conservar(tablas["dana_estado"], anterior, fechas, hoy)
    visibles = estado.filter(~pl.col("discrepancia"))
    anexos = tablas["dana_anexos"]
    candidatas = visibles.filter(pl.col("bdns").is_in(anexos["bdns"].unique().to_list()))
    if candidatas.join(anexos, on=["bdns", "adm"], how="anti").height:
        raise ValueError("Concesión sin entidad en la disposición correspondiente")
    cotejo = anexos.join(
        candidatas.select("adm", "bdns", "registro", "importe", "archivo_bdns"),
        on=["bdns", "adm"],
        how="left",
        validate="1:1",
    )
    if cotejo.filter((pl.col("bdns") == "813044") & pl.col("importe").is_null()).height:
        raise ValueError("Faltan beneficiarios del anexo de reconstrucción")
    if "dana_proyectos" in tablas:
        provincias = (
            candidatas.filter(pl.col("bdns") == "816415")
            .select("adm", "registro", "archivo_bdns")
            .with_columns(estado=pl.lit("Financiado"))
        )
        if set(provincias["adm"]) != {"DIP12", "DIP46"}:
            raise ValueError("No constan las dos diputaciones beneficiarias")
        tablas["dana_proyectos"] = tablas["dana_proyectos"].join(
            provincias, on=["adm", "estado"], how="left", validate="m:1"
        )
    tablas["dana_estado"] = estado
    tablas["dana_anexos"] = cotejo.with_columns(
        estado=pl.when(pl.col("acto") == "Renuncia")
        .then(
            pl.when(pl.col("importe").is_null())
            .then(pl.lit("Renuncia sin concesión"))
            .otherwise(pl.lit("Revisar renuncia"))
        )
        .when(pl.col("importe").is_null())
        .then(pl.lit("Sin concesión localizada"))
        .when(pl.col("acto") == "Máximo")
        .then(
            pl.when(pl.col("importe") > pl.col("inicial"))
            .then(pl.lit("Supera el máximo"))
            .when(pl.col("importe") == pl.col("inicial"))
            .then(pl.lit("En el máximo"))
            .otherwise(pl.lit("Por debajo del máximo"))
        )
        .when(pl.col("importe") == pl.col("final"))
        .then(pl.lit("Coincide"))
        .otherwise(pl.lit("Distinto importe"))
    ).sort("bdns", "adm")
    return archivos
