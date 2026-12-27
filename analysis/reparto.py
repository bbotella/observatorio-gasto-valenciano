"""Importe atribuible por adjudicatario en PLACSP, común a todas las fichas del portal."""

from __future__ import annotations


def adjudicaciones(con):
    """No repartir a partes iguales. Validar todos los NIF, incluso los no publicables.

    Las adjudicaciones del almacén ya tienen una fila por contrato y NIF. Los
    resultados parciales o con varios adjudicatarios por lote no permiten
    desagregar el contrato. La comparación de importes se hace al céntimo.
    """
    if not con.execute("SELECT 1 FROM duckdb_tables() WHERE table_name='resultados'").fetchone():
        # Almacenes reducidos sin resultados por lote. Solo se puede asociar un
        # importe a una adjudicación individual, nunca al resto de participantes.
        con.execute("""
            CREATE OR REPLACE TEMP TABLE _reparto AS
            SELECT a.contrato_id, a.adjudicatario_nif AS nif, a.adjudicatario_nombre AS nombre,
                   CASE WHEN count(*) OVER(PARTITION BY a.contrato_id)=1
                        THEN c.importe_adjudicacion_sin_iva END AS importe
            FROM adjudicaciones a JOIN contratos c ON c.id=a.contrato_id
        """)
        return
    con.execute("""
        CREATE OR REPLACE TEMP TABLE _reparto AS
        WITH base AS (
          SELECT contrato_id, adjudicatario_nif AS nif,
                 CASE WHEN count(*)=count(importe_sin_iva)
                            AND min(importe_sin_iva)>=0 AND bool_and(adjudicatario_unico)
                      THEN sum(importe_sin_iva) END AS valor
          FROM resultados GROUP BY 1,2
        ), adj AS (
          SELECT contrato_id, adjudicatario_nif AS nif, adjudicatario_nombre AS nombre,
                 count(*) OVER (PARTITION BY contrato_id) AS n
          FROM adjudicaciones
        ), validados AS (
          SELECT contrato_id, sum(valor) AS total, count(*) AS n FROM base
          GROUP BY 1 HAVING bool_and(nif IS NOT NULL AND valor IS NOT NULL AND valor >= 0)
        ), pares AS (
          SELECT a.*, b.valor,
                 count(b.valor) OVER (PARTITION BY a.contrato_id) AS enlazados
          FROM adj a LEFT JOIN base b USING(contrato_id,nif)
        )
        SELECT c.id AS contrato_id, p.nif, p.nombre,
               CASE WHEN p.n=1 AND coalesce(c.n_adjudicatarios, 1)<=1
                        THEN c.importe_adjudicacion_sin_iva
                    WHEN v.n>1 AND v.n=p.n AND p.enlazados=p.n
                        AND abs(v.total-c.importe_adjudicacion_sin_iva)<0.005
                        THEN p.valor END AS importe
        FROM pares p JOIN contratos c ON c.id=p.contrato_id
        LEFT JOIN validados v ON v.contrato_id=p.contrato_id
        WHERE c.estado_code IN ('ADJ','RES')
    """)
