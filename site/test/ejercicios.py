"""Prueba de navegación con un año adicional, sin modificar la exportación real."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

WEB = Path(__file__).resolve().parents[1]
DATOS = WEB / "src/data"
TABLAS = [
    "gva_capitulos",
    "eell_capitulos",
    "eell_pares",
    "subv_gva_concedentes",
    "contratos_anual",
    "contratos_adjudicatarios",
    "contratos_grandes",
    "bop_fondo",
    "bop_anuncios",
    "programas_ue",
    "dana_estado",
    "caja_mes",
    "caja_centros",
    "deuda",
    "alertas_resumen",
    "organos",
    "contratos_alertas",
]


def ficha_simulada(carpeta, anio):
    nif = "B12345678"
    directorio = pl.read_parquet(DATOS / "directorio.parquet").filter(pl.col("nif") != nif)
    inventada = pl.DataFrame({"nif": [nif], "nombre": ["Simulación anual"]})
    pl.concat([directorio, inventada], how="diagonal_relaxed").write_parquet(
        carpeta / "directorio.parquet"
    )
    filas = [
        {
            "fuente": f,
            "ambito": ambito,
            "nif": nif,
            "fecha": f"{a}-01-02",
            "importe": i * 100.0,
            "referencia": f"REFERENCIA-{i}",
            "identificador": f"ID{i}",
            "organo": "Organismo de prueba",
            "clase": "Prueba",
        }
        for i, (f, ambito, a) in enumerate(
            (
                ("PLACSP", "local", anio),
                ("PLACSP", "autonomica", anio),
                ("PLACSP", "local", anio - 2),
                ("BDNS", None, anio - 2),
            ),
            1,
        )
    ]
    pl.DataFrame(filas).write_parquet(carpeta / f"ficha_{int(nif[1:8]) % 16:02d}.parquet")


def preparar(carpeta):
    """Duplicar un ejercicio y dejar un hueco. No se debe ofrecer el año intermedio."""
    meta = json.loads((DATOS / "meta.json").read_bytes())
    antes = meta["cobertura_contratos"]
    ultimo = max(int(r["anio"]) for r in antes)
    ultimo_local = max(int(r["anio"]) for r in antes if r["ambito"] == "local")
    tablas = {t: pl.read_parquet(DATOS / f"{t}.parquet") for t in TABLAS}
    grupos = {
        t: pl.read_parquet(DATOS / f"{t}.parquet")
        for t in ("partidos_dotaciones", "partidos_dotaciones_detalle")
    }
    anio = (
        max(
            ultimo,
            *(int(a["anio"].max()) for a in tablas.values()),
            *(int(a["ejercicio"].max()) for a in grupos.values()),
        )
        + 2
    )
    estado = json.loads((DATOS / "estado.json").read_bytes())
    # Distinguir las revisiones del mismo día y no inventar un año sin actividad.
    estado["historial"] = [
        {"fecha": f"{a}-01-02", "cambios": [{"id": k, "tipo": "datos", "delta": 1}]}
        for a, k in ((anio, "deuda"), (anio, "cesel"), (anio - 2, "pmp"))
    ]
    (carpeta / "estado.json").write_text(json.dumps(estado))
    ficha_simulada(carpeta, anio)
    for nombre, datos in grupos.items():
        recorte = datos.filter(
            pl.col("ejercicio") == pl.col("ejercicio").max().over("administracion")
        )
        nuevas = recorte.with_columns(
            pl.lit(anio).cast(datos.schema["ejercicio"]).alias("ejercicio")
        )
        pl.concat([datos, nuevas]).write_parquet(carpeta / f"{nombre}.parquet")
    for nombre, datos in tablas.items():
        if nombre in ("contratos_anual", "contratos_grandes", "contratos_adjudicatarios"):
            # Las plataformas y administraciones pueden estrenar ejercicio en días distintos.
            recorte = datos.filter(pl.col("anio") == pl.col("anio").max().over("fuente", "ambito"))
            if nombre == "contratos_anual":
                regcon = recorte.filter(pl.col("fuente") == "gva")["n"].sum()
            else:
                # Una marca por corte permite detectar si se cuela el ranking histórico.
                campo = "organo" if nombre == "contratos_grandes" else "nombre"
                recorte = recorte.with_columns(
                    pl.concat_str(
                        pl.lit("Simulado"),
                        "fuente",
                        pl.col("ambito").fill_null("total"),
                        separator=" ",
                    ).alias(campo)
                )
        elif nombre == "programas_ue":
            recorte = datos.filter(pl.col("periodo") == pl.col("periodo").max().over("cci"))
            recorte = recorte.with_columns(
                pl.lit(f"{anio}-01").alias("periodo"),
                pl.lit(1).cast(datos.schema["mes"]).alias("mes"),
                pl.lit(str(anio) + "01").alias("comunicacion"),
                pl.lit(False).alias("contrastado"),
            )
        else:
            recorte = datos.filter(pl.col("anio") == datos["anio"].max())
        nuevas = recorte.with_columns(pl.lit(anio).cast(datos.schema["anio"]).alias("anio"))
        pl.concat([datos, nuevas]).write_parquet(carpeta / f"{nombre}.parquet")
    # Un informe puede mencionar a la misma entidad en varios comicios. Simular
    # dos registros con coberturas distintas sin atribuir pruebas a empresas reales.
    proveedores = [
        {
            "fuente": "Informe de prueba",
            "nombre": "Simulación " + registro,
            "tipo": "proveedor",
            "proceso": "Corts " + str(anio - 4),
            "formacion": "Grupo",
            "registro": registro,
            "anio": ejercicio,
            "nifs_adjudicatario": "B12345678",
            "contratos": 1,
            "posibles": 1,
            "sin_importe": 0,
            "importe": 100.0,
        }
        for registro in ("PLACSP", "REGCON")
        for ejercicio in (anio - 2, anio)
        if registro != "REGCON" or ejercicio < anio
    ]
    pl.DataFrame(proveedores).write_parquet(carpeta / "partidos_proveedores_contratistas.parquet")
    adicionales = [
        dict(r, anio=anio, desde=f"{anio}-01-02", hasta=f"{anio}-01-04")
        for r in antes
        if int(r["anio"]) == (ultimo_local if r["ambito"] == "local" else ultimo)
    ]
    meta["cobertura_contratos"] = antes + adicionales
    (carpeta / "meta.json").write_text(json.dumps(meta))
    resumen = json.loads((DATOS / "resumen.json").read_bytes())
    resumen["regcon"]["reparto_lotes"] = True  # Clasificación simulada
    resumen["actualizado"] = f"{anio}-01-05"
    (carpeta / "resumen.json").write_text(json.dumps(resumen))
    return {
        "anio": anio,
        "anterior": int(tablas["subv_gva_concedentes"]["anio"].max()),
        "regcon": regcon,
        "locales": sum(r["n"] for r in adicionales if r["ambito"] == "local"),
    }


if __name__ == "__main__":
    with TemporaryDirectory() as carpeta:
        caso = preparar(Path(carpeta))
        subprocess.run(
            ["node", str(WEB / "test/navegacion.js"), carpeta, json.dumps(caso)], check=True
        )
