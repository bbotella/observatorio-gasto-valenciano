"""Datos comunes: contratos de la Sindicatura emparejados (solo lectura)."""
import sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
import duckdb, numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score
R = str(__import__("pathlib").Path(__file__).resolve().parents[2]) + "/"
S = str(__import__("pathlib").Path(__file__).parent) + "/"

def con_ro():
    for _ in range(30):
        try:
            return duckdb.connect(R + "data/warehouse.duckdb", read_only=True)
        except duckdb.IOException:
            time.sleep(5)
    raise RuntimeError("bloqueado")

def cargar():
    import os
    os.chdir(R)
    from analysis import validacion_contratos as vc
    con = con_ro()
    d = vc.emparejar(con).reset_index(drop=True)
    d["contrato_id"] = d["contratos"].map(lambda v: sorted(v)[0])
    con.register("_ids", d[["iid", "contrato_id"]])
    ctx = con.execute("""SELECT i.iid, c.feed, c.tipo_contrato, c.procedimiento, c.ambito,
        coalesce(c.importe_adjudicacion_sin_iva,0) AS importe FROM _ids i JOIN contratos c ON c.id=i.contrato_id""").df()
    d = d.merge(ctx, on="iid", how="left")
    defs = dict(con.execute("select indicador,peso from indicadores_def").fetchall())
    d["alertas"] = d["alertas"].map(lambda v: set(v) if v is not None else set())
    d["categorias"] = d["categorias"].map(lambda v: set(v) if v is not None else set())
    d["informe"] = d["informe"].fillna("sin_informe")
    con.close()
    return d, defs

def auc(y, s):
    return roc_auc_score(y, s) if len(np.unique(y)) == 2 else np.nan

def auc_intra(y, s, g):
    """AUC condicionado: solo parejas (con, sin incidencia) del mismo informe."""
    num = den = 0.0
    for k in np.unique(g):
        m = g == k; yy, ss = y[m], s[m]
        p, n = ss[yy == 1], ss[yy == 0]
        if len(p) and len(n):
            dif = p[:, None] - n[None, :]
            num += (dif > 0).sum() + .5 * (dif == 0).sum(); den += dif.size
    return num / den if den else np.nan

def boot_cluster(y, g, scores: dict, ref: str, B=4000, seed=7, intra=False):
    """IC 95 % por bootstrap de informes (clusters) del AUC y de la diferencia frente a `ref`."""
    rng = np.random.default_rng(seed); gs = np.unique(g); idx = {k: np.where(g == k)[0] for k in gs}
    f = (lambda yy, ss, gg: auc_intra(yy, ss, gg)) if intra else (lambda yy, ss, gg: auc(yy, ss))
    out = {k: [] for k in scores}
    for _ in range(B):
        pick = rng.choice(gs, len(gs)); ii = np.concatenate([idx[k] for k in pick])
        gg = np.concatenate([np.full(len(idx[k]), j) for j, k in enumerate(pick)])
        if len(np.unique(y[ii])) < 2: continue
        for k, s in scores.items(): out[k].append(f(y[ii], s[ii], gg))
    rows = []
    for k, s in scores.items():
        a = np.array(out[k]); dref = a - np.array(out[ref])
        rows.append(dict(modelo=k, auc=f(y, s, g), lo=np.nanpercentile(a, 2.5), hi=np.nanpercentile(a, 97.5),
                         dif=f(y, s, g) - f(y, scores[ref], g), dif_lo=np.nanpercentile(dref, 2.5), dif_hi=np.nanpercentile(dref, 97.5)))
    return pd.DataFrame(rows).round(3)
