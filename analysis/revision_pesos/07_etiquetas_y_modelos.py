"""(a) AUC de la puntuación frente a etiquetas por categoría; (b) modelos con prior informativo / signo, CV agrupada por informe."""
from comun import *
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from scipy.optimize import minimize
d, defs = cargar()
g = d.informe.to_numpy(); s = d.puntuacion.to_numpy(float)
OBJ = {"fraccionamiento", "procedimiento_inadecuado", "emergencia_injustificada", "concurrencia"}  # lo que los indicadores pretenden detectar (fijado a priori)
DOC = {"documentacion_expediente", "plazos", "ejecucion_recepcion", "publicidad_transparencia", "otros"}
labels = {"cualquier incidencia": d.incidencia.to_numpy(),
          "incidencia objetivo (fracc/proced/emerg/concurrencia)": d.categorias.map(lambda c: int(bool(c & OBJ))).to_numpy(),
          "incidencia no documental": d.categorias.map(lambda c: int(bool(c - DOC))).to_numpy(),
          "solo documental/plazos/ejecución": d.categorias.map(lambda c: int(bool(c) and not (c - DOC))).to_numpy()}
c4 = set(con_ro().execute("select contrato_id from matices_contratos where regla='C4'").df().contrato_id)
def nueva(row):  # propuesta: celdas de menores (máx. de familia) + oferta_sin_baja sin doble conteo
    a = row.alertas; fam = 0.
    cu, fr = "menor_cerca_umbral" in a, "fraccionamiento" in a
    if cu and fr: fam = .85
    elif cu: fam = .10 if any(x in c4 for x in row.contratos) else .75
    elif fr: fam = .55
    resto = sum(defs.get(i, 0) for i in a if i not in {"menor_cerca_umbral", "fraccionamiento", "fraccionamiento_concentrado"})
    if a & {"oferta_sin_baja_ofertas_encima", "oferta_sin_baja_unica_admitida"}: resto -= defs["oferta_sin_baja"]
    return fam + resto
s2 = d.apply(nueva, axis=1).to_numpy(float)
for k, y in labels.items():
    print(f"\n== {k}: n+={y.sum()} ==")
    print(boot_cluster(y, g, {"publicada": s, "propuesta celdas menores": s2, "alguna alerta": (s > 0).astype(float)}, "publicada", B=3000).to_string(index=False))
    m = d.feed.to_numpy() == "menores"
    if len(np.unique(y[m])) == 2:
        print(" solo menores (n=%d, n+=%d):" % (m.sum(), y[m].sum())); print(boot_cluster(y[m], g[m], {"publicada": s[m], "propuesta celdas menores": s2[m]}, "publicada", B=3000).to_string(index=False))
# ---------- modelos ----------
y = labels["cualquier incidencia"]
inds = sorted(set().union(*d.alertas)); X = pd.DataFrame({i: d.alertas.map(lambda a, i=i: float(i in a)) for i in inds}); X = X.loc[:, X.sum() >= 5]
w0 = np.array([defs.get(i, 0) for i in X.columns]); Xn = X.to_numpy()
def nll(theta, X, y, lam, prior, k):  # theta = [a, w...]; penaliza (w - k*prior)^2 ; k = theta[-1] si prior no None
    a = theta[0]; w = theta[1:1 + X.shape[1]]
    z = a + X @ w; ll = np.sum(np.logaddexp(0, z) - y * z)
    if prior is None: return ll + lam * np.sum(w ** 2)
    kk = theta[-1]; return ll + lam * np.sum((w - kk * prior) ** 2)
def fit(Xtr, ytr, modo, lam=2.0):
    p = Xtr.shape[1]
    if modo == "escala":  # 1 parámetro: logit = a + k*puntuación (no cambia el orden; control)
        r = minimize(lambda t: np.sum(np.logaddexp(0, t[0] + t[1] * (Xtr @ w0)) - ytr * (t[0] + t[1] * (Xtr @ w0))), [0, 0]); return lambda Xte: r.x[0] + r.x[1] * (Xte @ w0)
    if modo == "prior":  # ridge hacia k·pesos actuales
        r = minimize(nll, np.r_[0, w0, 1.], args=(Xtr, ytr, lam, w0, None), method="L-BFGS-B"); return lambda Xte: r.x[0] + Xte @ r.x[1:1 + p]
    if modo == "prior_fuerte":
        r = minimize(nll, np.r_[0, w0, 1.], args=(Xtr, ytr, 20.0, w0, None), method="L-BFGS-B"); return lambda Xte: r.x[0] + Xte @ r.x[1:1 + p]
    if modo == "nonneg":  # L2 hacia 0 con signo >= 0 (monotonía)
        r = minimize(nll, np.r_[0, np.full(p, .1)], args=(Xtr, ytr, 1.0, None, None), method="L-BFGS-B", bounds=[(None, None)] + [(0, None)] * p); return lambda Xte: r.x[0] + Xte @ r.x[1:]
    if modo == "l2":
        m = LogisticRegression(C=.5, max_iter=2000).fit(Xtr, ytr); return lambda Xte: m.decision_function(Xte)
def cv(modo, reps=20):
    rng = np.random.default_rng(2026); pred = np.zeros(len(y)); u = np.unique(g)
    for _ in range(reps):
        mp = dict(zip(u, rng.permutation(len(u)))); gg = np.array([mp[v] for v in g])
        for tr, te in GroupKFold(5).split(Xn, y, gg):
            f = fit(Xn[tr], y[tr], modo); z = f(Xn[te])
            pred[te] += (z - z.mean() * 0) / reps
    return pred
sc = {"publicada (suma unión)": Xn @ w0}
for modo in ["escala", "l2", "nonneg", "prior", "prior_fuerte"]: sc[modo] = cv(modo)
print("\n== Modelos ajustados a 'cualquier incidencia', CV agrupada 5×20, IC por bootstrap de informes ==")
print(boot_cluster(y, g, sc, "publicada (suma unión)", B=3000).to_string(index=False))
