"""Lectura local y acotada del libro que enlaza la Sindicatura de Comptes.

Los nombres de archivo del libro no se usan como rutas de salida. No se ejecutan
consultas del libro, macros ni conexiones externas. Importes en céntimos.
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from lxml import etree

from pipeline.periodos import PRIMER_ANIO

CABECERA = """
    CAST("ejercicio" AS INTEGER), nif, entidad_id, nombre_entidad, nombre_tipo,
    CAST(fecha_reg_final AS TEXT)
"""
CAMPOS = ("CRED_INI", "MOD_CRED", "CRED_DEF", "OBLIG", "PAG", "OBLIG_PEND_PAG", "REM_CRED")
IMPORTES = ", ".join(
    f'CAST(SUM(CAST("{col}" AS NUMERIC(18, 2))) * 100 AS BIGINT)' for col in CAMPOS
)
# BolVinJur ofrece una segunda agrupación del mismo gasto, en bolsas de
# vinculación jurídica. El modelo básico puede publicar solo el total (capítulo 0).
GASTO = f"""
    SELECT "EJERCICIO", nif, entidad_id, nombre_entidad, nombre_tipo,
           CAST(fecha_reg_final AS TEXT), capitol_despeses, "TIPO",
           {IMPORTES}
    FROM "Extract"."Extract"
    WHERE "TIPO" IN ('ApliPpto', 'Basico') AND rendida = 1
      AND "EJERCICIO" >= {PRIMER_ANIO}
      AND "EJERCICIO" = CAST(ejercicio1 AS INTEGER) AND "ID_ENTIDAD" = entidad_id
    GROUP BY 1,2,3,4,5,6,7,8
"""
RESULTADO = f"""
    SELECT CAST(ejercicio AS INTEGER), nif, entidad_id,
           CAST(CAST("OBLIG" AS NUMERIC(18, 2)) * 100 AS BIGINT)
    FROM "Extract"."Extract"
    WHERE "COD_FILA" = '7' AND CAST(ejercicio AS INTEGER) >= {PRIMER_ANIO} AND rendida = 1
"""
BALANCE = f"""
    SELECT {CABECERA}, "PARTE", "COD_FILA",
           CAST(CAST("EJ_ACTUAL" AS NUMERIC(18, 2)) * 100 AS BIGINT)
    FROM "Extract"."Extract"
    WHERE CAST(ejercicio AS INTEGER) >= {PRIMER_ANIO} AND rendida = 1
      AND (("PARTE" = 'Activo' AND "COD_FILA" = 'T')
        OR ("PARTE" = 'Pasivo' AND "COD_FILA" IN ('A','A17','D')))
"""
PERDIDAS = f"""
    SELECT CAST(ejercicio AS INTEGER), nif, entidad_id, "COD_FILA",
           CAST(CAST("EJ_ACTUAL" AS NUMERIC(18, 2)) * 100 AS BIGINT)
    FROM "Extract"."Extract"
    WHERE CAST(ejercicio AS INTEGER) >= {PRIMER_ANIO} AND rendida = 1
      AND ("COD_FILA" IN ('A01','F')
        OR ("COD_FILA" = 'D' AND "DESTAG" LIKE 'D)RESULTADO DEL EJERCICIO%'))
"""
CONSULTAS = {
    "liq_ppto_gast_entidad": GASTO,
    "acc_res_ppto_entidad": RESULTADO,
    "acc_sm_balance": BALANCE,
    "acc_sm_pyg": PERDIDAS,
}


def extractos(z: zipfile.ZipFile):
    por_nombre = {i.filename: i for i in z.infolist()}
    if len(por_nombre) != len(z.infolist()):
        raise ValueError("Nombre duplicado en el libro de cuentas")
    libros = [i for n, i in por_nombre.items() if n.endswith(".twb")]
    if len(libros) != 1 or libros[0].file_size > 64 * 1024**2:
        raise ValueError("Libro de cuentas desconocido")
    doc = etree.fromstring(
        z.read(libros[0]), parser=etree.XMLParser(resolve_entities=False, no_network=True)
    )
    tablas = {}
    for ds in doc.xpath("./datasources/datasource"):
        tabla = ds.get("caption", "").strip()
        if tabla not in CONSULTAS:
            continue
        rutas = set(ds.xpath('.//connection[@class="hyper"]/@dbname'))
        if len(rutas) != 1 or tabla in tablas:
            raise ValueError("Extracto contable ambiguo")
        nombre = rutas.pop()
        if (
            not nombre.endswith(".hyper")
            or nombre not in por_nombre
            or por_nombre[nombre].file_size > 512 * 1024**2
        ):
            raise ValueError("Extracto contable desconocido o demasiado grande")
        tablas[tabla] = nombre
    if tablas.keys() != CONSULTAS.keys() or len(set(tablas.values())) != len(tablas):
        raise ValueError("Faltan estados en el libro de cuentas")
    return tablas


def leer(path: Path):
    from tableauhyperapi import Connection, HyperProcess, Telemetry

    datos = {}
    with (
        zipfile.ZipFile(path) as z,
        TemporaryDirectory() as tmp,
        HyperProcess(
            telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_config": ""}
        ) as motor,
    ):
        for nombre, fichero in extractos(z).items():
            destino = Path(tmp) / (nombre + ".hyper")
            with z.open(fichero) as fuente, destino.open("xb") as salida:
                shutil.copyfileobj(fuente, salida)
            with Connection(endpoint=motor.endpoint, database=str(destino)) as con:
                datos[nombre] = con.execute_list_query(CONSULTAS[nombre])
            if not datos[nombre]:
                raise ValueError("Estado contable vacío")
    return datos
