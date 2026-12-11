"""Datos de GVA Oberta descargados a mano (``docs/descarga_manual_gvaoberta.md``).

El robots.txt de gvaoberta.gva.es veta a los agentes de IA, así que estos ficheros los
descarga una persona y se dejan en ``data/raw/manual/gvaoberta/``. Este módulo solo los
lee y normaliza (no accede a la red):

- **Agenda de altos cargos** (``agenda/agenda.jsonl``): un acto por fila con fecha,
  titular, cargo, conselleria o entidad, título y lugar.
- **Registro de convenios** (``convenios/detalle.jsonl``): ficha de cada convenio en
  texto; se extraen fechas de firma y vigencia, objeto, importe, materias, número de
  registro y las entidades firmantes con su importe (``Entidad GV`` / ``Entidad externa``).

Salida: ``data/raw/gvaoberta_proc/{agenda,convenios,convenios_partes}.parquet``.

Uso:  uv run python -m ingest.gvaoberta_manual
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import polars as pl

from ingest.http import RAW_DIR

ORIGEN = RAW_DIR / "manual" / "gvaoberta"
SALIDA = RAW_DIR / "gvaoberta_proc"

_FECHA = r"(\d{2}/\d{2}/\d{4})"
_IMPORTE = r"(\d{1,3}(?:\.\d{3})*(?:,\d+)?)"


def _euros(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _entre(texto: str, inicio: str, fines: tuple[str, ...]) -> str | None:
    m = re.search(re.escape(inicio) + r"\s*(.*)", texto, re.S)
    if not m:
        return None
    resto = m.group(1)
    corte = min((i for f in fines if (i := resto.find(f)) >= 0), default=len(resto))
    return resto[:corte].strip() or None


def partes(texto: str) -> list[dict]:
    """Entidades firmantes: tramo tras «Entidades: Tipo Importe en € Fecha de la firma
    Entidad», con bloques «Entidad GV|Entidad externa [importe] [fecha] NOMBRE»."""
    m = re.search(r"Entidades:\s*Tipo Importe en € Fecha de la firma Entidad\s*(.*)", texto, re.S)
    if not m:
        return []
    bloque = re.split(r"Número de registro:", m.group(1))[0]
    trozos = re.split(r"(Entidad GV|Entidad externa)", bloque)
    out = []
    for tipo, cuerpo in zip(trozos[1::2], trozos[2::2], strict=False):
        cuerpo = cuerpo.strip()
        imp = re.match(_IMPORTE + r"\s+", cuerpo)
        importe = _euros(imp.group(1)) if imp else None
        if imp:
            cuerpo = cuerpo[imp.end() :]
        f = re.match(_FECHA + r"\s+", cuerpo)
        fecha = f.group(1) if f else None
        if f:
            cuerpo = cuerpo[f.end() :]
        nombre = cuerpo.strip(" .")
        if nombre:
            out.append(
                {
                    "tipo": "gv" if tipo == "Entidad GV" else "externa",
                    "importe": importe,
                    "fecha_firma": fecha,
                    "entidad": nombre,
                }
            )
    return out


def convenio(r: dict) -> dict:
    t = r.get("detalle_texto") or ""
    fines = ("Fecha de", "Objeto:", "amount-agreement:", "Materias:", "Documentos:",
             "Entidades:", "Número de registro:")  # fmt: skip
    return {
        "id": r["id"],
        "numero_registro": r.get("numero_registro")
        or (m.group(1) if (m := re.search(r"Número de registro:\s*(\S+)", t)) else None),
        "titulo": r.get("titulo"),
        "tipo": r.get("tipo"),
        "conselleria": r.get("conselleria"),
        "entidad_externa": r.get("entidad_externa"),
        "fecha_firma": (m.group(1) if (m := re.search(r"Fecha de la firma:\s*" + _FECHA, t))
                        else None),
        "inicio_vigencia": (m.group(1)
                            if (m := re.search(r"Fecha de inicio de vigencia:\s*" + _FECHA, t))
                            else None),
        "fin_vigencia": (m.group(1)
                         if (m := re.search(r"Fecha de finalización de vigencia:\s*" + _FECHA, t))
                         else None),
        "objeto": _entre(t, "Objeto:", fines[2:]),
        "importe": _euros(m.group(1))
        if (m := re.search(r"amount-agreement:\s*" + _IMPORTE, t))
        else None,
        "materias": _entre(t, "Materias:", ("Documentos:", "Entidades:")),
        "documentos": len(r.get("docs") or []),
        "ejercicio_busqueda": r.get("ejercicio_busqueda"),
    }  # fmt: skip


def _fecha_col(col: str) -> pl.Expr:
    return pl.col(col).str.to_date("%d/%m/%Y", strict=False)


def cargar_convenios(path: Path) -> tuple[pl.DataFrame, pl.DataFrame]:
    filas, ps = [], []
    for linea in path.open(encoding="utf-8"):
        if not linea.strip():
            continue
        r = json.loads(linea)
        filas.append(convenio(r))
        for p in partes(r.get("detalle_texto") or ""):
            ps.append({"id": r["id"], **p})
    conv = pl.DataFrame(filas, infer_schema_length=None).with_columns(
        _fecha_col("fecha_firma"), _fecha_col("inicio_vigencia"), _fecha_col("fin_vigencia")
    )
    conv = conv.unique("id", keep="last")
    partes_df = pl.DataFrame(
        ps, schema={"id": pl.Utf8, "tipo": pl.Utf8, "importe": pl.Float64,
                    "fecha_firma": pl.Utf8, "entidad": pl.Utf8}
    ).with_columns(_fecha_col("fecha_firma")).unique()  # fmt: skip
    return conv, partes_df


def cargar_agenda(path: Path) -> pl.DataFrame:
    df = pl.read_ndjson(path, infer_schema_length=None)
    return (
        df.with_columns(
            _fecha_col("fecha"),
            pl.col("titular").str.strip_chars(),
            pl.col("titulo").str.strip_chars(),
        )
        .unique("id", keep="last")
        .sort("fecha")
    )


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    agenda = ORIGEN / "agenda" / "agenda.jsonl"
    if agenda.exists():
        a = cargar_agenda(agenda)
        a.write_parquet(SALIDA / "agenda.parquet")
        print(f"agenda: {a.height} actos, {a['titular'].n_unique()} titulares, "
              f"{a['fecha'].min()} – {a['fecha'].max()}")  # fmt: skip
    detalle = ORIGEN / "convenios" / "detalle.jsonl"
    if detalle.exists():
        c, p = cargar_convenios(detalle)
        c.write_parquet(SALIDA / "convenios.parquet")
        p.write_parquet(SALIDA / "convenios_partes.parquet")
        print(f"convenios: {c.height} ({c['importe'].sum() / 1e6:,.0f} M€), partes: {p.height}, "
              f"sin fecha de firma: {c['fecha_firma'].null_count()}")  # fmt: skip


if __name__ == "__main__":
    main()
