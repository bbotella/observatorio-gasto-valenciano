"""El cruce con fiscalización debe desconocer el resultado del modelo."""

import json

import duckdb
import pytest

from analysis import validacion_contratos as v
from analysis.portal import control


def test_un_solo_adjudicado_del_organo_sin_elegir_la_puntuacion_mayor(tmp_path, monkeypatch):
    equivalencias = tmp_path / "pares.csv"
    equivalencias.write_text("fiscalizado;organo_placsp\nCiudad;Alcaldía\n")
    semilla = tmp_path / "datos.jsonl"
    monkeypatch.setattr(v, "SEMILLA", semilla)
    monkeypatch.setattr(v, "ORGANOS", equivalencias)
    filas = [
        dict(
            informe=f"doc-{i}",
            fiscalizado="Ciudad",
            tipo_informe="entidad",
            ejercicio=2030,
            expediente=f"{n}/2030",
            en_muestra=n != 5,
            con_incidencia=n == 1,
            tipo_incidencia=["plazos"] if n == 1 else [],
        )
        for i, n in enumerate([1, 2, 3, 3, 4, 5, 6])
    ]
    semilla.write_text("".join(json.dumps(f) + "\n" for f in filas))
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE contratos AS SELECT id, expediente, organo_nombre,
                 DATE '2030-01-02' fecha_ref,
              'https://contrataciondelestado.es/ficha' link FROM (VALUES
               (10,'1/2030','Alcaldía'), (11,'1/2030','Otro órgano'),
               (20,'2/2030','Otro órgano'), (30,'3/2030','Alcaldía'),
               (40,'4/2030','Alcaldía'), (41,'4/2030','Alcaldía'),
               (50,'5/2030','Alcaldía'), (60,'6/2030','Alcaldía')
            ) t(id,expediente,organo_nombre);
            CREATE TABLE riesgo_contratos AS SELECT id contrato_id,
              CASE WHEN id=11 THEN 1.0 ELSE 0.1 END puntuacion FROM contratos;
            CREATE TABLE alertas_contratos AS SELECT 11 contrato_id, 'oferta_unica' indicador
              UNION ALL SELECT 10,'plazo_corto';
        """)
        resultados = v.calcular(con)
    fila = resultados["validacion_contratos_indicadores"].iloc[0]
    assert fila.indicador == "plazo_corto" and fila.incidencia_con_alerta == 1
    assert fila.n_sin_alerta == fila.n_con_alerta == 1
    datos = resultados["validacion_contratos_muestra"]
    assert datos.cruce.value_counts().to_dict() == {
        "Cruce único": 2,
        "No coincide el órgano": 1,
        "Contrato revisado varias veces": 2,
        "Varios candidatos del órgano": 1,
        "Solo texto, fuera del cuadro": 1,
    }
    assert datos.link.notna().sum() == 2
    assert resultados["validacion_contratos_categorias"].q_bh.between(0, 1).all()


def test_un_modelo_fallido_impide_mezclar_su_muestra_con_la_anterior(tmp_path):
    with pytest.raises(control.PerdidaCobertura, match="recalcular"):
        control.comprobar_fiscalizacion(tmp_path, ["analysis.modelo_contratos"])
