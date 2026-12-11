"""Calcula todos los indicadores sobre data/warehouse.duckdb.

Uso:  uv run python -m analysis.run
"""

from __future__ import annotations

from analysis import comparacion
from analysis.indicadores import contratos, empresas, lobbies, presupuestos, subvenciones
from warehouse.build import connect


def tablas(con) -> set[str]:
    return {t for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}


def main() -> None:
    with connect() as con:
        t = tablas(con)
        if "empresas_alias" in t or "entidades_sociales" in t:
            empresas.build(con)  # cruce BORME y registros: antes que contratos y subvenciones
            print("- cruce con el BORME")
        if "contratos" in t:
            contratos.build(con)  # crea indicadores_def: debe ir primero
            print("- indicadores de contratos")
            comparacion.build(con)
            print("- comparación línea base / estudio")
        if "regcon" in t:
            comparacion.build(
                con, tabla="contratos_regcon", adjudicaciones="adjudicaciones_regcon", sufijo="_gva"
            )
            print("- comparación sobre el Registro Oficial de Contratos de la Generalitat")
        if "presupuestos_eell" in t and "entidades" in t:
            presupuestos.build(con)
            print("- indicadores presupuestarios")
        if "subvenciones" in t:
            subvenciones.build(con)
            print("- indicadores de subvenciones")
        if "subvenciones_gva" in t and "municipios_dana" in t:
            from analysis import dana

            dana.build(con, dana.decretos_dana())
            dana.build_pago_superior(con)
            print("- ayudas de la DANA")
        if "contratos" in t and ("ted" in t or "regcon" in t):
            from analysis import cruces_contratos

            cruces_contratos.build(con)
            print("- cruces PLACSP × TED y REGCON × PLACSP")
        if "regia_grupos" in t:
            lobbies.build(con)
            print("- cruce con el registro de grupos de interés (REGIA)")
        if "regcon" in t:
            from analysis import dana

            dana.build_contratos(con)  # después de REGIA: usa lobby_contratos
            print("- contratos de la DANA")
        print(
            con.sql(
                """SELECT indicador, count(*) AS n FROM (
                     SELECT indicador FROM alertas_contratos
                     UNION ALL SELECT indicador FROM alertas_subvenciones
                   ) GROUP BY 1 ORDER BY 2 DESC"""
                if "subvenciones" in t
                else "SELECT indicador, count(*) AS n FROM alertas_contratos "
                "GROUP BY 1 ORDER BY 2 DESC"
            )
        )


if __name__ == "__main__":
    main()
