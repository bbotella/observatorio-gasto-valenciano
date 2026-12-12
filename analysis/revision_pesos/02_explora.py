from comun import *
d, defs = cargar()
y = d.incidencia.to_numpy()
print(len(d), y.sum(), d.informe.nunique())
print("con alguna alerta:", (d.alertas.map(len) > 0).mean(), "puntuacion>0:", (d.puntuacion > 0).mean())
print(d.puntuacion.round(2).value_counts().sort_index().to_string())
print(d.feed.value_counts().to_string()); print(d.groupby("feed").incidencia.agg(["mean", "size"]))
t = d.groupby("informe").incidencia.agg(["mean", "size"]); print(t.describe()); print((t["mean"].isin([0, 1])).sum(), "informes sin variación;", t[t["mean"].isin([0,1])]["size"].sum(), "contratos")
from collections import Counter
print(Counter(a for s in d.alertas for a in s).most_common())
print(Counter(a for s in d.categorias for a in s).most_common())
print("n alertas:", d.alertas.map(len).value_counts().sort_index().to_dict())
