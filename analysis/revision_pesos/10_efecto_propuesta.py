"""Efecto de la propuesta sobre la muestra manual (en muestra para las celdas de menores) y nº de contratos afectados."""
from comun import *
from scipy.stats import fisher_exact
c = pd.read_csv(R + "data/raw/revisiones/reevaluacion_contratos.csv")
con = con_ro(); defs = dict(con.execute("select indicador,peso from indicadores_def").fetchall())
al = con.execute("select distinct contrato_id,indicador from alertas_contratos").df(); en = al.groupby("contrato_id")["indicador"].apply(set).to_dict()
c4 = set(con.execute("select contrato_id from matices_contratos where regla='C4'").df().contrato_id)
MEN = {"menor_cerca_umbral", "fraccionamiento", "fraccionamiento_concentrado"}
BONO_FUERA = {"emergencia": .10, "plazo_corto": .10, "plazo_corto_un_dia": .10}  # bono sin respaldo actual
def actual(i): return sum(defs.get(k, 0) for k in en.get(i, ()))
def propuesta(i, quitar_bono=False):
    a = en.get(i, set()); cu, fr = "menor_cerca_umbral" in a, "fraccionamiento" in a
    fam = .85 if cu and fr else (.10 if i in c4 else .75) if cu else .55 if fr else 0.
    r = sum(defs.get(k, 0) - (BONO_FUERA.get(k, 0) if quitar_bono else 0) for k in a if k not in MEN)
    if a & {"oferta_sin_baja_ofertas_encima", "oferta_sin_baja_unica_admitida"}: r -= defs["oferta_sin_baja"]
    return fam + r
c["s"] = (c.clase == "señal_plausible").astype(float); c["act"] = c.id.map(actual); c["prop"] = c.id.map(propuesta); c["prop2"] = c.id.map(lambda i: propuesta(i, True))
c["vig"] = [i in en.get(k, set()) for i, k in zip(c.indicador, c.id)]
v = c[c.vig]
def wauc(df, col):
    p, n = df[df.s == 1], df[df.s == 0]; d = p[col].to_numpy()[:, None] - n[col].to_numpy()[None, :]; w = p.peso.to_numpy()[:, None] * n.peso.to_numpy()[None, :]
    return (((d > 0) + .5 * (d == 0)) * w).sum() / w.sum()
def boot(df, f, B=1000, seed=5):
    rng = np.random.default_rng(seed); out = []
    for _ in range(B):
        out.append(f(df.iloc[rng.integers(0, len(df), len(df))]))
    return np.percentile(out, [2.5, 97.5]).round(3)
# peso normalizado: cada muestra de indicador pesa por su nº de alertas (peso = factor de expansión)
print("Concordancia (AUC ponderado) puntuación del contrato vs etiqueta manual, casos vigentes n=%d" % len(v))
for nombre, df in [("todas las muestras", v), ("muestras de menores (cerca, fracc, concentrado)", v[v.indicador.isin(MEN)]), ("resto de muestras", v[~v.indicador.isin(MEN)])]:
    a, p = wauc(df, "act"), wauc(df, "prop")
    print(f" {nombre}: actual {a:.3f}  propuesta {p:.3f}  dif {p-a:+.3f} IC95 {boot(df, lambda b: wauc(b, 'prop') - wauc(b, 'act'))}")
# validación cruzada dejando-uno-fuera de las celdas de menores (pesos de celda recalculados sin el caso)
import math
lg = lambda p: math.log(p / (1 - p))
def wf(p, n): ps = (p * n + .5) / (n + 1); return min(1, max(0, (lg(ps) - lg(.1)) / (lg(.9) - lg(.1))))
GR = {"recurrente_mismo_tipo": .5}
m = v[v.indicador.isin(MEN)].drop_duplicates("id").reset_index(drop=True)
def cel(i):
    a = en.get(i, set()); cu, fr = "menor_cerca_umbral" in a, "fraccionamiento" in a
    return "C" if cu and fr else ("A" if i in c4 else "B") if cu else "D"
m["cel"] = m.id.map(cel); m["sg"] = m.s * m.subcausa.map(GR).fillna(1)
loo = []
for j in range(len(m)):
    r = m.drop(j); g = r[r.cel == m.cel[j]]; loo.append(wf(g.sg.mean(), len(g)))
m["loo"] = loo
print("\nCeldas de menores, dejando-uno-fuera (sin ponderar, n=%d): AUC actual %.3f, celdas LOO %.3f, dif IC95 %s" % (len(m), wauc(m.assign(peso=1), "act"), wauc(m.assign(peso=1), "loo"), boot(m.assign(peso=1), lambda b: wauc(b, "loo") - wauc(b, "act"))))
print(m.groupby("cel").agg(n=("s", "size"), señales=("s", "sum"), peso_actual=("act", "median"), peso_loo=("loo", "mean")).round(2).to_string())
g = c[(c.indicador == "menor_cerca_umbral")]; k = g.id.isin(c4)
for nombre, gg in [("cerca_umbral con C4 (aislado)", g[k]), ("cerca_umbral sin C4", g[~k])]:
    w = gg.peso; nef = w.sum() ** 2 / (w ** 2).sum(); p = np.average(gg.s, weights=w)
    from analysis.revision_subvenciones import wilson
    print(nombre, "n=%d nef=%.1f p=%.2f Wilson %s" % (len(gg), nef, p, np.round(wilson(p, nef), 2)))
print("Fisher C4 vs no C4 (sin ponderar):", fisher_exact([[int(g[k].s.sum()), int((1 - g[k].s).sum())], [int(g[~k].s.sum()), int((1 - g[~k].s).sum())]]))
r = con.execute("select contrato_id, puntuacion from riesgo_contratos where puntuacion>0").df()
r["prop"] = r.contrato_id.map(propuesta); r["prop2"] = r.contrato_id.map(lambda i: propuesta(i, True))
print("\ncontratos con puntuación>0:", len(r), "| cambian:", (~np.isclose(r.puntuacion, r.prop)).sum(), "| >=1 actual:", (r.puntuacion >= 1).sum(), "| >=1 propuesta:", (r.prop >= .999).sum())
print("bajan de >=0.5 a <0.5:", ((r.puntuacion >= .5) & (r.prop < .5)).sum(), "| oferta_sin_baja doble conteo afecta a:", sum(1 for i in r.contrato_id if en.get(i, set()) & {"oferta_sin_baja_ofertas_encima", "oferta_sin_baja_unica_admitida"}))
from scipy.stats import spearmanr; print("Spearman actual-propuesta:", round(spearmanr(r.puntuacion, r.prop)[0], 3))
