from comun import *
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 90)
c = pd.read_csv(R + "data/raw/revisiones/reevaluacion_contratos.csv")
con = con_ro()
al = con.execute("select distinct contrato_id,indicador from alertas_contratos").df()
en = al.groupby("contrato_id")["indicador"].apply(set).to_dict()
mat = con.execute("select contrato_id, list(distinct regla) r from matices_contratos group by 1").df().set_index("contrato_id").r.to_dict()
c["en"] = c.id.map(lambda i: sorted(en.get(i, set()) - {"fraccionamiento_concentrado"})); c["mat"] = c.id.map(lambda i: sorted(mat.get(i, [])))
c["s"] = (c.clase == "señal_plausible")
for ind in ["fraccionamiento", "menor_cerca_umbral", "fraccionamiento_concentrado"]:
    g = c[c.indicador == ind]
    print("\n", ind); print(g[["estrato", "peso", "importe", "clase", "subcausa", "en", "mat", "por_defecto"]].assign(peso=g.peso.round(0)).to_string())
print(con.execute("select regla, indicador, count(*) from matices_contratos group by all order by 3 desc").df().to_string())
