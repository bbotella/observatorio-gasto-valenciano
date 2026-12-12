"""Recalcula los pesos de subvenciones y compara escalas (subvenciones vs contratos)."""
from comun import *
import math
c = pd.read_csv(R + "data/raw/revisiones/reevaluacion_subvenciones.csv")
print(c.columns.tolist()); print(c.clase.value_counts().to_string())
con = con_ro(); defs = dict(con.execute("select indicador,peso from indicadores_def").fetchall())
lg = lambda p: math.log(p / (1 - p))
def w(p, nef, lo, hi, a): ps = (p * nef + a) / (nef + 2 * a); return (lg(ps) - lg(lo)) / (lg(hi) - lg(lo))
rows = []
sig = c.clase.astype(str).str.contains("señal|senal")
for ind, g in c.groupby("indicador"):
    ww = g.peso.to_numpy(float); s = sig[g.index].to_numpy(); nef = ww.sum() ** 2 / (ww ** 2).sum(); p = ww[s].sum() / ww.sum()
    rows.append(dict(ind=ind, n=len(g), nef=round(nef, 1), p=round(p, 3), peso_subv=round(np.clip(w(p, nef, .05, .75, 1), .1, 1), 2),
                     misma_p_escala_contratos=round(np.clip(w(p, nef, .10, .90, .5), 0, 1), 2), en_def=defs.get(ind)))
print(pd.DataFrame(rows).to_string())
print("\nEquivalencias: precisión -> peso en cada escala")
for p in [.05, .1, .25, .33, .5, .75, .9]:
    print(p, "subv:", round(np.clip(w(p, 1e6, .05, .75, 1), .1, 1), 2), " contratos:", round(np.clip(w(p, 1e6, .1, .9, .5), 0, 1), 2))
al = con.execute("select subvencion_id, list(distinct indicador order by indicador) i from alertas_subvenciones group by 1").df()
print(al.i.map(tuple).value_counts().head(12).to_string())
