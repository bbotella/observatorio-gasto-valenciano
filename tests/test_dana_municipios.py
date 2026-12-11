import polars as pl

from ingest import dana_municipios as dm


def test_combina_decretos_163_y_164():
    d164 = pl.DataFrame(
        {
            "cod_ine_mun": ["46005", "46011"],
            "noms_mun": ["Alaquàs", "Alberic"],
            "comarca": ["L'Horta Sud", "La Ribera Alta"],
            "dana": ["1", "2"],
            "riesgoperi": ["Alto", "Medio"],
        }
    )
    d163 = pl.DataFrame(
        {"cod_ine_mun": ["46005"], "nom_mun": ["Alaquàs"], "nivel_afectacion": ["Todo"]}
    )
    df = dm.combinar(d164, d163)
    r = {x["codigo_ine"]: x for x in df.to_dicts()}
    assert r["46005"]["en_decreto163"] and r["46005"]["tanda_decreto164"] == 1
    assert not r["46011"]["en_decreto163"] and r["46011"]["riesgo_inundacion"] == "medio"
