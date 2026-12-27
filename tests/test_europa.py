"""Cohesión, localización y participación europea con ejemplos inventados."""

import datetime as dt
import zipfile
from decimal import Decimal

import polars as pl
import pytest

from analysis.portal import europa
from ingest.europa import FEDER, FSE


def test_cotejar_sin_usar_el_importe_para_forzar_un_vinculo(monkeypatch):
    def fila(cci, i, nombre, eur):
        return (
            cci,
            i,
            str(i),
            nombre,
            dt.date(2030, 1, 1),
            dt.date(2030, 12, 31),
            eur,
            0.5,
            "102 Ejemplo",
            None,
            None,
            None,
            "2031-12",
        )

    def key(cci, nombre):
        return europa._clave_ue(cci, nombre, "2030-01-01", "2030-12-31", "102")

    referencia = [
        fila(FEDER, 1, "Plan - A", 350),
        fila(FEDER, 2, "Plan B", 100),
        fila(FEDER, 3, "Plan B", 105),
        fila(FEDER, 4, "Plan C", 400),
        fila(FEDER, 5, "Plan D", 5),
        fila(FSE, 1, "Plan A", 580),
    ]
    koh = {
        key(FEDER, "Plan A"): [("Q1", Decimal("350.01"))],
        key(FEDER, "Plan B"): [("Q2", Decimal("100"))],
        key(FEDER, "Plan C"): [("Q3", None)],
        key(FEDER, "Plan D"): [("Q4", Decimal("5")), ("Q5", Decimal("6"))],
        key(FSE, "Plan A"): [("Q6", Decimal("580"))],
    }
    monkeypatch.setattr(europa, "_nacional", lambda r, m: referencia)
    monkeypatch.setattr(europa, "_kohesio", lambda r: (koh, {FEDER: 5, FSE: 1}))
    df = europa.cohesion([], {})["cohesion"]
    assert df.select("kohesio", "diferencia", "contraste").rows() == [
        ("Q1", -0.01, "Distinto coste"),
        (None, None, "Varias filas"),
        (None, None, "Varias filas"),
        ("Q3", None, "Sin cifra europea"),
        (None, None, "Varias filas"),
        ("Q6", 0, "Coincide"),
    ]
    assert "nombre" not in df.columns


def test_kohesio_comprueba_limite_de_descarga(tmp_path):
    p = tmp_path / "europa-kohesio.csv"
    q = tmp_path / "europa-control.csv"
    p.write_text("programme_code,operation_unique_identifier\n" + FEDER + ",Q1\n" + FSE + ",Q2\n")
    q.write_text("programme_code,filas,operaciones\n" + FEDER + ",2,2\n" + FSE + ",1,1\n")
    with pytest.raises(ValueError, match="parcial"):
        europa._kohesio({p.stem: p, q.stem: q})


def test_la_capa_cuenta_ubicaciones_sin_convertirlas_en_gasto(tmp_path):
    p = tmp_path / "ue-icv.csv"
    q = tmp_path / "ue-icv.xml"
    r = tmp_path / "icv-despoblamiento.csv"
    q.write_text('<FeatureCollection numberMatched="2"/>')
    pl.DataFrame(
        {
            "id": [1, 2],
            "WKT": ["POINT (1 1)", "POINT (4 1)"],
            "programa_nombre": ["P.O.FEDER"] * 2,
            "provincia": ["Valencia/València"] * 2,
            "municipio": ["Ademuz"] * 2,
            "act_eje": ["A"] * 2,
            "oper_nombre": ["Plan"] * 2,
            "oper_coste_subv": [100, 100],
            "destinatariofinal": ["dato privado"] * 2,
        }
    ).write_csv(p)
    pl.DataFrame(
        {
            "cod_ine_mun": ["46001", "46002"],
            "WKT": ["POLYGON ((0 0, 0 2, 2 2, 2 0, 0 0))", "POLYGON ((3 0, 3 2, 5 2, 5 0, 3 0))"],
        }
    ).write_csv(r)
    mun = {"46001": "Ademuz", "46002": "Ador"}
    df = europa.ubicaciones([p, q, r], mun)
    assert df.rows() == [("46001", "FEDER", "A", 2, 1, 1, 0)]
    q.write_text('<FeatureCollection numberMatched="3"/>')
    with pytest.raises(ValueError, match="incompleto"):
        europa.ubicaciones([p, q, r], mun)


def test_horizonte_neto_del_participante_con_tercero_y_sin_sede_en_la_region(tmp_path):
    proyecto = (
        "id;acronym;status;title;startDate;endDate;terminationDate;totalCost;"
        "ecMaxContribution;topics;ecSignatureDate;frameworkProgramme;objective\n"
        "11;Luz;SIGNED;Proyecto;2030-02-02;2032-03-02;;250;200;X;;HORIZON;texto\n"
    )
    org = (
        "projectID;country;organisationID;order;nutsCode;vatNumber;name;role;activityType;"
        "endOfParticipation;contentUpdateDate;ecContribution;netEcContribution\n"
        "11;ES;1;1;ES523;ESB11111111;Uno SL;coordinator;PRC;false;2030-08-01;110;70\n"
        "11;ES;2;2;ES523;ES12345678X;Persona;thirdParty;PRC;false;2030-08-01;0;40\n"
        "11;ES;3;3;ES300;ESB33333333;Tres SL;participant;PRC;false;2030-08-01;90;90\n"
    )
    p = tmp_path / "cordis-HORIZON.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("project.csv", proyecto)
        z.writestr("organization.csv", org)
    filas = list(europa._participaciones(p, "HORIZON"))
    assert [r[16] for r in filas] == [70, 40]
    assert filas[1][11:13] == (None, None)
    assert filas[1][8] is None
    assert filas[0][5] is None
    assert europa._periodo("Actualizado en febrero de 2035") == "2035-02"
