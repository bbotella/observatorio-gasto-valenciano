"""Cruce histórico con la BDNS, sin red ni acceso al almacén de producción."""

import polars as pl
import pytest

from analysis.portal import control
from analysis.portal import planifica_bdns as plan


def test_ampliacion_publicada():
    d = control.leer(plan.ARCHIVO)
    for ficha in d["documentos"]:
        control.comprobar_documento(ficha)
    altas = d["ampliacion"]["obras"]
    nombres = {r["ine"]: r["ine"] for r in altas}
    t = plan.ampliacion(d, nombres)
    assert t["obra"].to_list() == list(range(266, 275))
    assert t["ine"].n_unique() == 6
    assert round(t["total"].sum() * 100) == 891704657
    assert round(t["diputacion"].sum() * 100) == 438925399
    assert round(t["otros"].sum() * 100) == 452779258
    altas[0]["diputacion"] += 1
    with pytest.raises(ValueError, match="ampliación"):
        plan.ampliacion(d, nombres)


def muestra():
    d = control.leer(plan.ARCHIVO)
    nif = "P0304900D"
    caso = d["revisiones"][nif]
    obras = pl.DataFrame(
        [
            {
                "periodo": d["periodo"],
                "ine": "03049",
                "obra": int(k),
                "entidad": "Callosa de Segura",
                "diputacion": valor / 100,
            }
            for k, valor in caso["obras"].items()
        ]
    )
    ayudas = pl.DataFrame(
        [
            {"nif": nif, "identificador": k, "importe": valor / 100, "fecha": fecha}
            for k, (valor, fecha) in caso["codigos"].items()
        ]
    )
    return d, obras, ayudas, {"03049": nif}


def test_cambios_invalidan_la_lectura_sin_corregir_importes_de_oficio():
    d, obras, ayudas, nif = muestra()

    def cruzar(f):
        return plan.contrastar(d, obras, obras.clear(), f, nif).row(0, named=True)

    r = cruzar(ayudas.reverse())
    assert r["concesiones"] == 4
    assert (r["asignacion"], r["bdns"], r["diferencia"]) == (914505.55, 1336071.54, 421565.99)
    assert r["situacion"] == "Posible solapamiento"
    assert r["url"].endswith("1584666#page=2")
    for campo, valor in [("fecha", "2031-01-01"), ("identificador", "SB1"), ("importe", 5.42)]:
        cambio = ayudas.clone()
        cambio[0, campo] = valor
        n = cruzar(cambio)
        assert n["nota"] is n["url"] is None
        assert n["situacion"] == "Pendiente de revisión"
    limpia = ayudas.filter(pl.col("importe").is_in([666621.48, 247884.07]))
    assert cruzar(limpia)["situacion"] == "Mismo importe"


def test_importes_iguales_con_identificadores_distintos_y_ausencias():
    d, obras, ayudas, nif = muestra()
    d["revisiones"] = {}
    ayudas = ayudas.head(2).with_columns(importe=pl.lit(40625.74))
    menor = obras.head(1).with_columns(
        entidad=pl.lit(next(iter(d["menores"]))),
        ine=pl.lit(None, dtype=pl.String),
        obra=pl.lit(800, dtype=pl.Int64),
    )
    otras = ayudas.head(1).with_columns(nif=pl.lit("P0000000A"), identificador=pl.lit("SB3"))
    t = plan.contrastar(d, obras, menor, pl.concat([ayudas, otras]), nif)
    assert t.height == 3
    assert t.filter(pl.col("ine") == "03049").item(0, "bdns") == 81251.48
    assert t["diferencia"].null_count() == 2
    assert t["bdns"].null_count() == t["asignacion"].null_count() == 1
    with pytest.raises(ValueError, match="repetid"):
        plan.contrastar(d, obras, obras, ayudas, nif)
    with pytest.raises(ValueError, match="repetid"):
        plan.contrastar(d, obras, menor, pl.concat([ayudas, ayudas]), nif)


def test_no_asignar_un_nif_ambiguo():
    invens = pl.DataFrame(
        {
            "nif": ["P0304900D", "P0304900D", "P0300100E"],
            "tipo": ["Ajuntament"] * 3,
            "ine": ["03049"] * 3,
        }
    )
    assert plan.vinculos(invens.head(2)) == {"03049": "P0304900D"}
    with pytest.raises(ValueError, match="repetid"):
        plan.vinculos(invens)
