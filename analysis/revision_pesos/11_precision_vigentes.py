"""Precisión y peso de fórmula usando solo los casos de la muestra cuya alerta sigue vigente."""
from comun import *
import math
c = pd.read_csv(R + "data/raw/revisiones/reevaluacion_contratos.csv")
con = con_ro(); defs = dict(con.execute("select indicador,peso from indicadores_def").fetchall())
al = con.execute("select distinct contrato_id,indicador from alertas_contratos").df(); en = al.groupby("contrato_id")["indicador"].apply(set).to_dict()
PADRE = {"emergencia_impropia": "emergencia", "emergencia_dana_tardia": "emergencia", "fraccionamiento_concentrado": "fraccionamiento",
         "empresa_reciente_sin_concurrencia": "empresa_reciente", "oferta_sin_baja_ofertas_encima": "oferta_sin_baja", "oferta_sin_baja_unica_admitida": "oferta_sin_baja"}
GR = {"recurrente_mismo_tipo": .5, "falta_un_dia": .5, "oferta_unica_sda": .5, "supera_exclusividad": .5, "igual_umbral": .1}
c["vig"] = [i in en.get(k, set()) for i, k in zip(c.indicador, c.id)]
c["sg"] = (c.clase == "señal_plausible") * c.subcausa.map(GR).fillna(1.)
lg = lambda p: math.log(p / (1 - p))
def wf(p, n): ps = (p * n + .5) / (n + 1); return min(1, max(0, (lg(ps) - lg(.1)) / (lg(.9) - lg(.1))))
rows = []
for ind, g in c.groupby("indicador", sort=False):
    def e(d):
        w = d.peso; n = w.sum() ** 2 / (w ** 2).sum(); p = np.average(d.sg, weights=w); return p, n, wf(p, n)
    p0, n0, w0 = e(g); v = g[g.vig]
    if len(v) == len(g) or len(v) < 3: continue
    p1, n1, w1 = e(v)
    tot = defs.get(ind, 0) + defs.get(PADRE.get(ind), 0)
    rows.append(dict(ind=ind, n=len(g), n_vig=len(v), p_grav=round(p0, 2), p_grav_vig=round(p1, 2), nef_vig=round(n1, 1), formula_todos=round(w0, 2), formula_vig=round(w1, 2), total_actual=tot))
print(pd.DataFrame(rows).to_string())
