"""Correspondencia de organismos de la Generalitat y cruce subvención × contrato por organismo."""

import duckdb
import pytest

from analysis import organismos_gva as og
from analysis.indicadores import subvenciones as isub


@pytest.mark.parametrize(
    "nombre,nif,esperado",
    [
        ("Gerencia de Ferrocarrils de la Generalitat Valenciana", "Q9650001B", {"FGV"}),
        ("FERROCARRILS DE LA GENERALITAT VALENCIANA FGV — Unidad", None, {"FGV"}),
        ("INSTITUTO VALENCIANO DE COMPETITIVIDAD EMPRESARIAL (IVACE)", None, {"IVACE"}),
        ("DIRECCIÓN GENERAL DE EMPLEO Y FORMACIÓN", None, {"LABORA"}),
        ("Dirección General de LABORA Servicio Valenciano de Empleo y Formación", None, {"LABORA"}),
        ("Presidencia de Turisme Comunitat Valenciana", "Q9655770G", {"TURISME"}),
        ("SECRETARÍA AUTONÓMICA DE CULTURA Y DEPORTE", None, {"CULTURA", "DEPORTE"}),
        (
            "Conselleria de Educación, Cultura y Deporte",
            "S4611001A",
            {"EDUCACION", "CULTURA", "DEPORTE"},
        ),
        ("Departamento de Salud Alcoy. Dirección Económica-Gerencia", "S4611001A", {"SANIDAD"}),
        (
            "Vicepresidencia Segunda y Conselleria de Vivienda y Arquitectura Bioclimática",
            "S4611001A",
            {"VIVIENDA"},
        ),
        ("SECRETARIA AUTONÓMICA DEL GABINETE DEL PRESIDENT Y COMUNICACIÓN", None, {"PRESIDENCIA"}),
        ("Dirección General de Eficiencia y Régimen Económico", "S4611001A", {"GVA:sin_area"}),
        ("Gerencia de la Fundación X", "G12345678", {"NIF:G12345678"}),
        ("PALAU DE LES ARTS. FUNDACIÓN — D. Juridico", None, {"NOM:palau de les arts. fundacion"}),
    ],
)
def test_claves(nombre, nif, esperado):
    assert set(og.claves(nombre, nif)) == esperado


def test_mismo_organismo_y_otro_organismo():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE subvenciones (id BIGINT, fecha_concesion DATE, fecha_alta DATE,
           beneficiario_nif VARCHAR, beneficiario_nombre VARCHAR, persona_fisica BOOLEAN,
           importe DOUBLE, nivel1 VARCHAR, nivel2 VARCHAR, nivel3 VARCHAR, ambito VARCHAR,
           codigo_ine VARCHAR, concesion_directa BOOLEAN, nominativa BOOLEAN,
           convocatoria VARCHAR, tipo_convocatoria VARCHAR, administracion VARCHAR)"""
    )
    filas = [
        # El IVACE concede y contrata con A1: mismo organismo.
        (1, "A1", 100_000, "INSTITUTO VALENCIANO DE COMPETITIVIDAD EMPRESARIAL (IVACE)"),
        # Cultura concede a A1, que solo contrata con el IVACE: importe pequeño, nada.
        (2, "A1", 100_000, "SECRETARÍA AUTONÓMICA DE CULTURA Y DEPORTE"),
        # Presidencia concede 45 M€ a A3, que contrata 100 M€ con FGV: otro organismo.
        (3, "A3", 45_000_000, "SECRETARIA AUTONÓMICA DEL GABINETE DEL PRESIDENT"),
        # Cultura concede a A4, contratista de la Conselleria de Educación, Cultura y Deporte.
        (4, "A4", 20_000, "SECRETARÍA AUTONÓMICA DE CULTURA Y DEPORTE"),
        # Presidencia concede 1 M€ a A5, que solo tiene contratos genéricos de FGV: nada (N7).
        (5, "A5", 1_000_000, "SECRETARIA AUTONÓMICA DEL GABINETE DEL PRESIDENT"),
    ]
    for i, nif, imp, n3 in filas:
        c.execute(
            "INSERT INTO subvenciones VALUES (?, '2024-01-10', '2024-01-20', ?, 'X', FALSE, ?,"
            " 'AUTONOMICA', 'COMUNITAT VALENCIANA', ?, 'autonomica', NULL, TRUE, FALSE, 'c',"
            " 't', 'GVA')",
            [i, nif, imp, n3],
        )
    c.execute(
        """CREATE TABLE contratos AS SELECT * FROM (VALUES
           ('c1', 'GVA', 'Q4640001F', NULL,
            'Dirección General del Instituto Valenciano de Competitividad Empresarial (IVACE)',
            50000.0, DATE '2023-06-01', 'Preevaluación'),
           ('c3', 'GVA', 'Q9650001B', NULL,
            'Gerencia de Ferrocarrils de la Generalitat Valenciana', 100000000.0,
            DATE '2023-06-01', 'Suministro de tranvías'),
           ('c4', 'GVA', 'S4611001A', NULL, 'Conselleria de Educación, Cultura y Deporte',
            30000.0, DATE '2023-06-01', 'Actuaciones'),
           -- contrato basado en un acuerdo marco de otro organismo: genérico (N7)
           ('c5', 'GVA', 'Q9650001B', NULL,
            'Gerencia de Ferrocarrils de la Generalitat Valenciana', 900000.0,
            DATE '2023-06-01', 'Vehículos basados en el acuerdo marco'))
           AS t(id, administracion, organo_nif, organo_dir3, organo_nombre,
                importe_adjudicacion_sin_iva, fecha_ref, objeto)"""
    )
    c.execute(
        """CREATE TABLE adjudicaciones AS SELECT *, 'X' AS adjudicatario_nombre
           FROM (VALUES ('c1', 'A1'), ('c3', 'A3'),
           ('c4', 'A4'), ('c5', 'A5')) AS t(contrato_id, adjudicatario_nif)"""
    )
    isub.build(c)

    def flagged(ind):
        q = "SELECT subvencion_id FROM alertas_subvenciones WHERE indicador = ?"
        return {r[0] for r in c.execute(q, [ind]).fetchall()}

    assert flagged("beneficiario_tambien_contratista") == {1, 4}
    assert flagged("beneficiario_contratista_otro_organismo") == {3}
    assert c.execute("SELECT count(*) FROM organismos_gva").fetchone()[0] > 0
