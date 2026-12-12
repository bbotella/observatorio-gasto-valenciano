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

def auc_pares(yy, zz):
    p, n = zz[yy == 1], zz[yy == 0]
    if not len(p) or not len(n): return 0., 0.
    dif = p[:, None] - n[None, :]; return (dif > 0).sum() + .5 * (dif == 0).sum(), dif.size
def cv_por_particion(modos, reps=40):
    """AUC calculado DENTRO de cada partición de prueba (parejas de la misma partición) y promediado con peso = nº de parejas.
    Evita el sesgo de agrupar predicciones de particiones con interceptos distintos."""
    rng = np.random.default_rng(2026); u = np.unique(g); res = {m: [] for m in modos + ["publicada"]}; signo = []
    for _ in range(reps):
        mp = dict(zip(u, rng.permutation(len(u)))); gg = np.array([mp[v] for v in g]); acc = {m: [0., 0.] for m in res}
        for tr, te in GroupKFold(5).split(Xn, y, gg):
            for m in modos:
                z = fit(Xn[tr], y[tr], m)(Xn[te]); a, b = auc_pares(y[te], z); acc[m][0] += a; acc[m][1] += b
            a, b = auc_pares(y[te], Xn[te] @ w0); acc["publicada"][0] += a; acc["publicada"][1] += b
            r = minimize(lambda t: np.sum(np.logaddexp(0, t[0] + t[1] * (Xn[tr] @ w0)) - y[tr] * (t[0] + t[1] * (Xn[tr] @ w0))), [0, 0]); signo.append(r.x[1])
        for m in res: res[m].append(acc[m][0] / acc[m][1])
    print("pendiente k de 'escala' por partición: media %.2f, %% negativas %.0f%%" % (np.mean(signo), 100 * np.mean(np.array(signo) < 0)))
    return pd.DataFrame({m: dict(auc_media=np.mean(v), p2_5=np.percentile(v, 2.5), p97_5=np.percentile(v, 97.5), dif_vs_publicada=np.mean(np.array(v) - np.array(res["publicada"])),
            dif_lo=np.percentile(np.array(v) - np.array(res["publicada"]), 2.5), dif_hi=np.percentile(np.array(v) - np.array(res["publicada"]), 97.5)) for m, v in res.items()}).T.round(3)
print("== AUC por partición (40 repeticiones × 5 particiones agrupadas por informe); los percentiles son entre repeticiones, no un IC muestral ==")
print(cv_por_particion(["escala", "l2", "nonneg", "prior", "prior_fuerte"]).to_string())
