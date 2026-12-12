"""Recalcula los pesos de contratos desde la muestra clasificada y los compara con indicadores_def."""
import math, duckdb, numpy as np, pandas as pd
pd.set_option("display.width", 250)
R = str(__import__("pathlib").Path(__file__).resolve().parents[2]) + "/"
c = pd.read_csv(R + "data/raw/revisiones/reevaluacion_contratos.csv")
con = duckdb.connect(R + "data/warehouse.duckdb", read_only=True)
defs = dict(con.execute("select indicador,peso from indicadores_def").fetchall())
al = con.execute("select distinct contrato_id,indicador from alertas_contratos").df()
en = al.groupby("contrato_id")["indicador"].apply(set).to_dict()
c["en"] = c["id"].map(lambda i: en.get(i, set()))
PADRE = {"emergencia_impropia": "emergencia", "emergencia_dana_tardia": "emergencia",
         "fraccionamiento_concentrado": "fraccionamiento",
         "empresa_reciente_sin_concurrencia": "empresa_reciente",
         "oferta_sin_baja_ofertas_encima": "oferta_sin_baja", "oferta_sin_baja_unica_admitida": "oferta_sin_baja"}
GRAV = {"recurrente_mismo_tipo": .5, "falta_un_dia": .5, "oferta_unica_sda": .5, "supera_exclusividad": .5, "igual_umbral": .1}
SIND = {"menor_cerca_umbral", "fraccionamiento", "emergencia", "plazo_corto", "plazo_corto_un_dia", "oferta_unica"}
lg = lambda p: math.log(p / (1 - p))
def prec(g):
    w = g.peso.to_numpy(float); s = (g.clase == "señal_plausible").to_numpy()
    gr = np.where(s, g.subcausa.map(GRAV).fillna(1.).to_numpy(float), 0.)
    nef = w.sum() ** 2 / (w ** 2).sum()
    return dict(n=len(g), nef=nef, p=w[s].sum() / w.sum(), pg=(w * gr).sum() / w.sum(), sharetop=w.max() / w.sum())
def peso_raw(p, nef, lo=.10, hi=.90):
    ps = (p * nef + .5) / (nef + 1)
    return (lg(ps) - lg(lo)) / (lg(hi) - lg(lo)), ps
rows = []
for ind, g in c.groupby("indicador", sort=False):
    r = prec(g); hijos = [h for h, p in PADRE.items() if p == ind]
    resto = g[~g.en.map(lambda x: bool(x & set(hijos)))] if hijos else g
    rr = prec(resto) if len(resto) else dict(pg=np.nan, nef=0)
    x, ps = peso_raw(r["pg"], r["nef"]); xr, _ = peso_raw(rr["pg"], rr["nef"]) if rr["nef"] else (np.nan, 0)
    # sin gravedad
    x0, _ = peso_raw(r["p"], r["nef"])
    # bootstrap del peso (remuestreo dentro de la muestra, ponderado)
    rng = np.random.default_rng(1); bs = []
    for _ in range(2000):
        b = g.iloc[rng.integers(0, len(g), len(g))]; q = prec(b); bs.append(peso_raw(q["pg"], q["nef"])[0])
    rows.append(dict(ind=ind, n=r["n"], nef=round(r["nef"], 1), p=round(r["p"], 3), p_grav=round(r["pg"], 3), p_resto=round(rr["pg"], 3),
                     nef_resto=round(rr["nef"], 1), p_star=round(ps, 3), peso_formula=round(np.clip(x, 0, 1), 3), bono=.1 * (ind in SIND),
                     peso_resto=round(np.clip(xr, 0, 1), 3) if rr["nef"] else np.nan, peso_sin_grav=round(np.clip(x0, 0, 1), 3),
                     bs_lo=round(np.clip(np.percentile(bs, 2.5), 0, 1), 2), bs_hi=round(np.clip(np.percentile(bs, 97.5), 0, 1), 2),
                     max_w_share=round(r["sharetop"], 2), en_def=defs.get(ind)))
t = pd.DataFrame(rows).set_index("ind")
r20 = lambda v: round(min(1, max(0, v)) * 20) / 20
tot = {i: min(1, r20(t.at[i, "peso_formula"]) + t.at[i, "bono"]) for i in t.index}
base = {i: min(1, r20(t.at[i, "peso_resto"]) + t.at[i, "bono"]) if not np.isnan(t.at[i, "peso_resto"]) else np.nan for i in t.index}
t["total_formula"] = pd.Series(tot)
t["propuesto_formula"] = [round(max(0, tot[i] - base[PADRE[i]]), 2) if i in PADRE else base[i] for i in t.index]
t["total_real_def"] = [defs.get(i, 0) + (defs.get(PADRE[i], 0) if i in PADRE else 0) for i in t.index]
print(t.to_string())
print("\nclases por defecto ('*'):"); print(c.groupby("indicador").por_defecto.mean().round(2).to_string())
