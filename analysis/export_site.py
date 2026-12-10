"""Exporta del almacén los ficheros ligeros que consume el portal (site/src/data/).

Uso:  uv run python -m analysis.export_site
"""

from __future__ import annotations

import json
from pathlib import Path

from warehouse.build import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "src" / "data"
MIN_CONTRATOS_ORGANO = 10  # por debajo, las tasas no son significativas


def _tablas(con) -> set[str]:
    return {t for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}


def _parquet(con, sql: str, nombre: str) -> None:
    dest = OUT / nombre
    con.execute(f"COPY ({sql}) TO '{dest}' (FORMAT parquet, COMPRESSION zstd)")
    print(f"  {nombre}: {dest.stat().st_size / 1e3:.0f} kB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with connect(read_only=True) as con:
        t = _tablas(con)
        meta = {
            "actualizado": con.execute("SELECT current_date::VARCHAR").fetchone()[0],
            "fuentes": {},
        }
        if "contratos" in t:
            meta["fuentes"]["contratos"] = con.execute(
                """SELECT count(*), min(fecha_ref)::VARCHAR, max(fecha_ref)::VARCHAR
                   FROM riesgo_contratos"""
            ).fetchone()
        if "subvenciones" in t:
            meta["fuentes"]["subvenciones"] = con.execute(
                """SELECT count(*), min(fecha_concesion)::VARCHAR, max(fecha_concesion)::VARCHAR
                   FROM subvenciones"""
            ).fetchone()
        (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))

        _parquet(con, "SELECT * FROM indicadores_def ORDER BY peso DESC", "indicadores.parquet")

        if "alertas_contratos" in t:
            _parquet(
                con,
                """SELECT a.indicador, r.periodo, r.ambito, count(*) AS n
                   FROM alertas_contratos a JOIN riesgo_contratos r USING (contrato_id)
                   GROUP BY ALL""",
                "alertas_resumen.parquet",
            )
            _parquet(
                con,
                f"""SELECT organo_id, organo_nombre, ambito, provincia, periodo, n_contratos,
                           n_menores, importe, n_competitivos, n_oferta_unica,
                           tasa_oferta_unica, cuota_menores, n_adjudicatarios, hhi,
                           cuota_mayor, n_con_alertas,
                           n_con_alertas / n_contratos AS tasa_alertas
                    FROM alertas_organos WHERE n_contratos >= {MIN_CONTRATOS_ORGANO}""",
                "organos.parquet",
            )
            _parquet(
                con,
                """SELECT r.contrato_id, r.feed, r.organo_nombre, r.ambito, r.provincia,
                          r.objeto, r.tipo_contrato, r.procedimiento,
                          r.importe_adjudicacion_sin_iva AS importe, r.fecha_ref AS fecha,
                          r.periodo, r.puntuacion, array_to_string(r.indicadores, ', ')
                            AS indicadores, r.link,
                          (SELECT string_agg(DISTINCT adjudicatario_nombre, '; ')
                             FROM adjudicaciones a WHERE a.contrato_id = r.contrato_id)
                            AS adjudicatarios
                   FROM riesgo_contratos r WHERE r.puntuacion > 0
                   ORDER BY r.puntuacion DESC, r.importe_adjudicacion_sin_iva DESC NULLS LAST""",
                "contratos_alertas.parquet",
            )
        if "cambios_organos_gva" in t:
            _parquet(con, "SELECT * FROM cambios_organos_gva", "cambios_organos_gva.parquet")
            _parquet(
                con,
                "SELECT * FROM proveedores_emergentes_gva",
                "proveedores_emergentes_gva.parquet",
            )
            _parquet(con, "SELECT * FROM serie_mensual_gva", "serie_mensual_gva.parquet")
        if "cambios_organos" in t:
            _parquet(con, "SELECT * FROM cambios_organos", "cambios_organos.parquet")
            _parquet(con, "SELECT * FROM proveedores_emergentes", "proveedores_emergentes.parquet")
            _parquet(con, "SELECT * FROM serie_mensual", "serie_mensual.parquet")
        if "alertas_concedentes" in t:
            _parquet(con, "SELECT * FROM alertas_concedentes", "concedentes.parquet")
        if "lobby_resumen" in t:
            _parquet(
                con,
                """SELECT * FROM lobby_resumen
                   WHERE contratos_posteriores + ayudas_posteriores > 0""",
                "lobby_resumen.parquet",
            )
            for tabla in ("lobby_contratos", "lobby_subvenciones"):
                if tabla in t:
                    _parquet(con, f"SELECT * FROM {tabla}", f"{tabla}.parquet")
        if "alertas_presupuesto" in t:
            _parquet(
                con,
                """SELECT a.*, m.entidad_nombre, m.provincia, m.poblacion, m.tramo, m.periodo
                   FROM alertas_presupuesto a JOIN metricas_presupuesto m
                   USING (entidad_codigo, anio)""",
                "presupuesto_alertas.parquet",
            )


if __name__ == "__main__":
    main()
