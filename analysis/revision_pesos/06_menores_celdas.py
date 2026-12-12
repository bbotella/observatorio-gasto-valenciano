"""Familia de menores: precisión por celda (muestra manual) y contraste con la Sindicatura (regla C4)."""
from comun import *
from scipy.stats import fisher_exact
import math
c = pd.read_csv(R + "data/raw/revisiones/reevaluacion_contratos.csv")
con = con_ro()
al = con.execute("select distinct contrato_id,indicador from alertas_contratos").df()
en = al.groupby("contrato_id")["indicador"].apply(set).to_dict()
c4 = set(con.execute("select contrato_id from matices_contratos where regla='C4'").df().contrato_id)
print(con.execute("""with a as (select contrato_id, bool_or(indicador='menor_cerca_umbral') cu, bool_or(indicador='fraccionamiento') fr, bool_or(indicador='fraccionamiento_concentrado') fc
  from alertas_contratos group by 1), m as (select distinct contrato_id from matices_contratos where regla='C4')
  select cu, fr, fc, m.contrato_id is not null c4, count(*) n from a left join m using(contrato_id) where cu or fr group by all order by n desc""").df().to_string())
GRAV = {"recurrente_mismo_tipo": .5, "falta_un_dia": .5, "oferta_unica_sda": .5, "supera_exclusividad": .5, "igual_umbral": .1}
def celda(i):
    e = en.get(i, set()); cu, fr, fc = "menor_cerca_umbral" in e, "fraccionamiento" in e, "fraccionamiento_concentrado" in e
    if cu and fr: return "C cerca+fracc"
    if cu: return "A cerca aislado (C4)" if i in c4 else "B cerca sin C4, sin fracc"
    if fr: return "E fracc+concentrado" if fc else "D fracc solo"
    return "— (alerta ya no vigente)"
c["celda"] = c.id.map(celda); c["s"] = (c.clase == "señal_plausible").astype(float)
c["sg"] = c.s * c.subcausa.map(GRAV).fillna(1.)
lg = lambda p: math.log(p / (1 - p))
def w_formula(p, nef, lo=.1, hi=.9):
    ps = (p * nef + .5) / (nef + 1); return min(1, max(0, (lg(ps) - lg(lo)) / (lg(hi) - lg(lo))))
m = c[c.indicador.isin(["menor_cerca_umbral", "fraccionamiento", "fraccionamiento_concentrado"])]
def f(g):
    w = g.peso; nef = w.sum() ** 2 / (w ** 2).sum(); p = np.average(g.s, weights=w); pg = np.average(g.sg, weights=w)
    return pd.Series(dict(n=len(g), señales=g.s.sum(), nef=nef, p=p, p_grav=pg, peso_formula=w_formula(pg, nef)))
print("\nPor muestra y celda:"); print(m.groupby(["indicador", "celda"]).apply(f).round(2).to_string())
print("\nCeldas, uniendo las tres muestras (sin ponderar; casos repetidos una vez):")
u = m.drop_duplicates("id"); print(u.groupby("celda").apply(lambda g: pd.Series(dict(n=len(g), señales=g.s.sum(), p=g.s.mean(), p_grav=g.sg.mean(), peso_formula=w_formula(g.sg.mean(), len(g))))).round(2).to_string())
# Sindicatura
d, defs = cargar()
d["c4"] = d.contratos.map(lambda v: any(x in c4 for x in v)); d["cu"] = d.alertas.map(lambda s: "menor_cerca_umbral" in s); d["fr"] = d.alertas.map(lambda s: "fraccionamiento" in s)
d["cat_fracc"] = d.categorias.map(lambda s: "fraccionamiento" in s)
d["grupo"] = np.select([d.cu & d.fr, d.cu & d.c4, d.cu, d.fr], ["C cerca+fracc", "A cerca aislado (C4)", "B cerca sin C4", "D/E fracc sin cerca"], "sin alerta de menores")
dm = d[d.feed == "menores"]
print("\nSindicatura, solo menores (n=%d):" % len(dm)); print(dm.groupby("grupo").agg(n=("incidencia", "size"), incid_fracc=("cat_fracc", "sum"), cualquier_incid=("incidencia", "mean")).round(2).to_string())
