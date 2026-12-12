"""¿Sube la precisión manual cuando el contrato acumula otras alertas? (test de la suma de pesos)"""
from comun import *
import statsmodels.api as sm
c = pd.read_csv(R + "data/raw/revisiones/reevaluacion_contratos.csv")
con = con_ro()
defs = dict(con.execute("select indicador,peso from indicadores_def").fetchall())
al = con.execute("select distinct contrato_id,indicador from alertas_contratos").df()
en = al.groupby("contrato_id")["indicador"].apply(set).to_dict()
PADRE = {"emergencia_impropia": "emergencia", "emergencia_dana_tardia": "emergencia", "fraccionamiento_concentrado": "fraccionamiento",
         "empresa_reciente_sin_concurrencia": "empresa_reciente", "oferta_sin_baja_ofertas_encima": "oferta_sin_baja",
         "oferta_sin_baja_unica_admitida": "oferta_sin_baja"}
c["en"] = c["id"].map(lambda i: en.get(i, set()))
c["sigue"] = [i in e for i, e in zip(c.indicador, c.en)]
print("casos de la muestra cuya alerta ya no existe en alertas_contratos:"); print(c.groupby("indicador").sigue.agg(lambda s: (~s).sum()).loc[lambda s: s > 0].to_string())
def otras(r):  # otras alertas, sin el propio indicador, su padre ni sus hijos
    fam = {r.indicador, PADRE.get(r.indicador)} | {h for h, p in PADRE.items() if p == r.indicador}
    return {i for i in r.en if i not in fam}
c["otras"] = c.apply(otras, axis=1); c["n_otras"] = c.otras.map(len); c["w_otras"] = c.otras.map(lambda s: sum(defs.get(i, 0) for i in s))
c["s"] = (c.clase == "señal_plausible").astype(float); c["det"] = c.clase != "indeterminado"
def wp(g): return pd.Series(dict(n=len(g), p=np.average(g.s, weights=g.peso), p_sin_ponderar=g.s.mean()))
c["tiene_otras"] = c.w_otras > 0
print("\nPrecisión según el contrato tenga o no OTRAS alertas con peso (todas las muestras):"); print(c.groupby("tiene_otras").apply(wp).round(3))
t = c.groupby(["indicador", "tiene_otras"]).apply(wp).unstack(); print(t.round(2).to_string())
# logística con efectos fijos de indicador: señal ~ w_otras (solo indicadores con variación)
from sklearn.linear_model import LogisticRegression
var = c.groupby("indicador").s.transform("mean").between(.01, .99); cc = c[var].reset_index(drop=True)
def coef(df, w=None):
    X = pd.get_dummies(df.indicador, dtype=float); X["w_otras"] = df.w_otras
    return LogisticRegression(C=100, max_iter=5000).fit(X, df.s, sample_weight=w).coef_[0][-1]
wn = (cc.peso / cc.groupby("indicador").peso.transform("mean")).to_numpy()
rng = np.random.default_rng(3); b = []; bw = []
for _ in range(1000):
    i = rng.integers(0, len(cc), len(cc)); bb = cc.iloc[i]
    b.append(coef(bb)); bw.append(coef(bb, wn[i]))
print("coef w_otras sin ponderar (n=%d): %.2f  IC95 (%.2f, %.2f)" % (len(cc), coef(cc), *np.percentile(b, [2.5, 97.5])))
print("coef w_otras ponderado: %.2f  IC95 (%.2f, %.2f)" % (coef(cc, wn), *np.percentile(bw, [2.5, 97.5])))
print("bajo aditividad en logit el coeficiente sería ≈ +4,39 por punto de peso (logit .9 − logit .1)")
print("\n== Familia de menores: precisión (ponderada) por combinación ==")
for ind in ["fraccionamiento", "fraccionamiento_concentrado", "menor_cerca_umbral", "fraccionamiento_vinculadas", "menor_supera_umbral"]:
    g = c[c.indicador == ind]
    for o in ["menor_cerca_umbral", "fraccionamiento", "fraccionamiento_concentrado"]:
        if o == ind: continue
        k = g.en.map(lambda s: o in s)
        if k.sum() >= 3 and (~k).sum() >= 3:
            print(f"{ind:30s} con {o:28s}: {np.average(g.s[k], weights=g.peso[k]):.2f} (n={k.sum()})  sin: {np.average(g.s[~k], weights=g.peso[~k]):.2f} (n={(~k).sum()})")
# frecuencia de co-ocurrencia y puntuaciones resultantes en el universo
r = con.execute("""select list_sort(indicadores) i, count(*) n, any_value(puntuacion) p from riesgo_contratos where puntuacion>0 group by 1 order by n desc limit 15""").df()
print(r.to_string())
print(con.execute("""select count(*) filter (where puntuacion>=1) ge1, count(*) filter (where puntuacion>=1 and not list_contains(indicadores,'oferta_unica') and feed='menores') ge1_menor_sin_ou,
  count(*) filter (where list_contains(indicadores,'oferta_unica') and len(indicadores)=1) solo_ou, count(*) filter (where puntuacion>0) con from riesgo_contratos""").df().to_string())
