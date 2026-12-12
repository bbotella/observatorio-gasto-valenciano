"""Inventario de Entes del Sector Público Local (Hacienda, Base de Datos General de
Entidades Locales).

Fuente: https://serviciostelematicosext.hacienda.gob.es/sgcief/InventarioBDGEL
(«Utilidades → Listado inventario»). La página trae la tabla completa de España en HTML
(unos 16.000 entes). Se guardan los **entes dependientes** de las entidades locales de
las tres provincias de la Comunitat Valenciana: sociedades mercantiles, fundaciones,
consorcios, organismos autónomos, etc. Para cada uno se guarda su NIF y el NIF de la
entidad de la que depende.

Usos en el almacén:
- ``subvenciones.beneficiario_publico``: una sociedad o fundación del inventario es sector
  público aunque tenga forma privada (NIF A, B o G);
- ``contratos.codigo_ine``: contratos de un ente dependiente sin municipio en la
  jerarquía de PLACSP.

El fichero es pequeño y estable, así que se versiona en ``data/semillas/bdgel`` y el
almacén lo lee de ahí. Si la descarga falla, se conserva la copia anterior.

Uso:  uv run python -m ingest.bdgel
"""

from __future__ import annotations

import io

import pandas as pd

from ingest.http import RAW_DIR, client

BASE = "https://serviciostelematicosext.hacienda.gob.es/sgcief/InventarioBDGEL"
SEMILLA = RAW_DIR.parent / "semillas" / "bdgel" / "entes_dependientes_cv.parquet"
PROVINCIAS_CV = (3, 12, 46)


def parsear(html: str) -> pd.DataFrame:
    t = pd.read_html(io.StringIO(html), attrs={"id": "tablaListadoInventario"})[0]
    d = t[t["PROV"].isin(PROVINCIAS_CV) & t["CIF dependiente"].notna()]
    return (
        pd.DataFrame(
            {
                "nif": d["CIF dependiente"].str.strip().str.upper(),
                "nombre": d["Dependiente"].str.strip(),
                "tipo": d["TIPO1.1"].astype(str) + d["TIPO2.1"].astype(str),
                "clasificacion": d["Clasificación"],
                "participacion_mayoritaria": d["Participación mayoritaria"],
                "entidad_nif": d["CIF"].str.strip().str.upper(),
                "entidad_nombre": d["Entidad Local"].str.strip(),
                "provincia": d["PROV"].astype(int).map("{:02d}".format),
            }
        )
        .drop_duplicates("nif")
        .sort_values("nif")
        .reset_index(drop=True)
    )


def descargar() -> str:
    """El listado solo se sirve dentro de una sesión anónima (cookie de la aplicación)."""
    c = client()
    c.get(f"{BASE}/Home/AccesoAnonimoInventario").raise_for_status()
    r = c.get(f"{BASE}/Reports/ListadoInventario", timeout=180)
    r.raise_for_status()
    return r.text


def main() -> None:
    df = parsear(descargar())
    if len(df) < 100:  # la tabla de la CV tiene unos 260 entes: algo ha cambiado
        raise SystemExit(f"BDGEL: solo {len(df)} entes dependientes en la CV; no se guarda")
    SEMILLA.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(SEMILLA, index=False, compression="zstd")
    print(f"BDGEL: {len(df)} entes dependientes en la CV -> {SEMILLA}")
    print(df["nif"].str[0].value_counts().to_dict())


if __name__ == "__main__":
    main()
