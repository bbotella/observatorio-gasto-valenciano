"""Canales de encargos y consultas preliminares con ZIP del catálogo de PLACSP."""

from __future__ import annotations

import datetime as dt

import httpx

from ingest.placsp import BASE_URL
from ingest.publicos import Descargas

# El primer ZIP de encargos que sirve PLACSP (2022) incluye avisos de 2021.
# No hay distribución independiente de 2021 en el índice de archivos.
CANALES = {"EMP": (1383, 2022, 1), "CPM": (1403, 2022, 4)}


def base(tipo):
    return f"{BASE_URL}/sindicacion_{CANALES[tipo][0]}/{tipo}_SectorPublico"


def descargas(d: Descargas, tipo: str):
    _, origen, primer_mes = CANALES[tipo]
    paths = []
    for anio in range(origen, d.hoy.year + 1):
        if anio < d.hoy.year:
            try:
                paths.append(
                    d.archivo(
                        f"{tipo}_{anio}.zip",
                        f"{base(tipo)}_{anio}.zip",
                        dias=14 if anio == d.hoy.year - 1 else 120,
                    )
                )
                continue
            except (httpx.HTTPStatusError, ValueError) as e:
                if isinstance(e, httpx.HTTPStatusError) and e.response.status_code != 404:
                    raise
        for mes in range(
            primer_mes if anio == origen else 1, (d.hoy.month if anio == d.hoy.year else 12) + 1
        ):
            periodo = f"{anio}{mes:02}"
            dias = 1 if (d.hoy - dt.date(anio, mes, 1)).days <= 65 else 90
            try:
                paths.append(
                    d.archivo(f"{tipo}_{periodo}.zip", f"{base(tipo)}_{periodo}.zip", dias=dias)
                )
            except (httpx.HTTPStatusError, ValueError) as e:
                if (anio, mes) != (d.hoy.year, d.hoy.month) or (
                    isinstance(e, httpx.HTTPStatusError) and e.response.status_code != 404
                ):
                    raise
                # Si el ZIP del mes aún no existe, la cabecera cubre solo las últimas publicaciones.
                paths.append(d.archivo(f"{tipo}_vivo.atom", base(tipo) + ".atom"))
    return paths


PERFILES = "https://contrataciondelsectorpublico.gob.es/datosabiertos/OrganosContratacion.xlsx"
FICHA = (
    "https://datos.gob.es/es/catalogo/e05250001-perfiles-de-contratante-de-los-organos-de-"
    "contratacion-alojados-en-la-plataforma-de-contratacion-del-sector-publico"
)


def perfiles(d: Descargas):
    from ingest.hacienda_eell import DIR3_EELL

    return [
        d.archivo("organos.xlsx", PERFILES),
        d.archivo("dir3-eell.xlsx", DIR3_EELL, dias=14),
    ]
