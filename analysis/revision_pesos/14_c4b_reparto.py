"""C4b: ¿separa la similitud por n-gramas de caracteres las señales de los 30 aislados revisados?

Compara cada aislado de data/raw/revisiones/revision_c4_aislados.csv con los contratos de su
administración: menores de otras empresas, del mismo adjudicatario y licitaciones con objeto
parecido (coseno TF-IDF de n-gramas de 4-5 caracteres). Imprime la tabla de sensibilidad del
umbral de similitud y del importe que deben sumar (docs/analisis/revision_menores.md, C4b).

Uso:  REV_DB=ruta uv run python analysis/revision_pesos/14_c4b_reparto.py
"""
from comun import R, con_ro
import os
import duckdb, pandas as pd, numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from analysis.indicadores.contratos import _tokens, _jaccard
con = duckdb.connect(os.environ["REV_DB"], read_only=True) if os.environ.get("REV_DB") else con_ro()
rev = pd.read_csv(R + "data/raw/revisiones/revision_c4_aislados.csv")
rev["y"] = (rev.clase == "señal_plausible").astype(int)
con.register("_r", rev[["id"]])
casos = con.sql("""SELECT c.id, c.administracion adm, c.organo_id org, c.tipo_contrato tipo, c.fecha_ref f,
  c.objeto, c.importe_adjudicacion_sin_iva imp, a.adjudicatario_nif nif
  FROM contratos c JOIN _r USING(id) LEFT JOIN (SELECT contrato_id, any_value(adjudicatario_nif) adjudicatario_nif FROM adjudicaciones GROUP BY 1) a ON a.contrato_id=c.id""").df()
con.register("_adm", casos[["adm"]].drop_duplicates())
ctx = con.sql("""SELECT c.id, c.administracion adm, c.organo_id org, c.tipo_contrato tipo, c.fecha_ref f, c.feed,
  c.objeto, c.importe_adjudicacion_sin_iva imp, a.adjudicatario_nif nif
  FROM contratos c JOIN _adm ON _adm.adm = c.administracion LEFT JOIN (SELECT contrato_id, any_value(adjudicatario_nif) adjudicatario_nif FROM adjudicaciones GROUP BY 1) a ON a.contrato_id=c.id
  WHERE c.objeto IS NOT NULL""").df()
ctx["f"] = pd.to_datetime(ctx.f); casos["f"] = pd.to_datetime(casos.f)
import unicodedata, re
def norm(s): return "".join(ch for ch in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(ch)).lower()
vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(4,5), preprocessor=norm, min_df=1, sublinear_tf=True).fit(ctx.objeto)
X = vec.transform(ctx.objeto)
rows=[]
for _, a in casos.iterrows():
    xa = vec.transform([a.objeto])
    m = (ctx.adm==a.adm)&(ctx.id!=a.id)
    sub = ctx[m].copy(); sub["cos"] = (X[m.to_numpy()] @ xa.T).toarray().ravel()
    dt = (sub.f - a.f).abs().dt.days
    r = {"id":a.id}
    for t in (0.3,0.4,0.5):
        s = sub[sub.cos>=t]
        r[f"otros_nif_12m_{t}"] = int(((s.nif!=a.nif)&(dt[s.index]<=365)&(s.feed=="menores")).sum())
        r[f"mismo_nif_24m_{t}"] = int(((s.nif==a.nif)&(dt[s.index]<=730)).sum())
        r[f"lic_12m_{t}"] = int(((s.feed!="menores")&(dt[s.index]<=365)).sum())
    rows.append(r)
F = rev[["id","y","subcausa"]].merge(pd.DataFrame(rows), on="id")
pd.set_option("display.width",250)
print(F.drop(columns="id").to_string())
for c in F.columns[3:]:
    b = F[c]>0
    print(f"{c:22s} marcados {b.sum():2d} señal {F.y[b].sum():2d} | no marcados {(~b).sum():2d} señal {F.y[~b].sum():2d}")
from sklearn.metrics import roc_auc_score
rows=[]
for _, a in casos.iterrows():
    xa = vec.transform([a.objeto])
    m = (ctx.adm==a.adm)&(ctx.id!=a.id)
    sub = ctx[m].copy(); sub["cos"] = (X[m.to_numpy()] @ xa.T).toarray().ravel()
    dt = (sub.f - a.f).abs().dt.days
    o = sub[(sub.nif!=a.nif)&(dt<=365)&(sub.feed=="menores")&(sub.tipo==a.tipo)]
    r={"id":a.id,"maxcos":o.cos.max() if len(o) else 0}
    for t in (0.3,0.4,0.5):
        s=o[o.cos>=t]; r[f"suma_{t}"]=int(s.imp.fillna(0).sum()+a.imp>=2*a.imp*0.95 and len(s)>=1 and s.imp.fillna(0).sum()+a.imp>=1.5*a.imp)
        r[f"sumaumbral_{t}"]=int(len(s)>=1 and (s.imp.fillna(0).sum()+a.imp)>= (15000 if a.tipo!="Obras" else 40000)*1.0 and s.imp.fillna(0).sum()>=0.5*a.imp)
    rows.append(r)
G = rev[["id","y"]].merge(pd.DataFrame(rows), on="id")
print("AUC maxcos", roc_auc_score(G.y, G.maxcos))
for c in G.columns[3:]:
    b=G[c]>0; print(f"{c:18s} marcados {b.sum():2d} señal {G.y[b].sum():2d} | no {(~b).sum():2d} señal {G.y[~b].sum():2d}")
print("--- sensibilidad")
for t in (0.25,0.3,0.35):
  for k in (1.0,1.5,2.0):
    fl=[]
    for _, a in casos.iterrows():
        xa = vec.transform([a.objeto]); m=(ctx.adm==a.adm)&(ctx.id!=a.id)
        sub=ctx[m].copy(); sub["cos"]=(X[m.to_numpy()]@xa.T).toarray().ravel(); dt=(sub.f-a.f).abs().dt.days
        o=sub[(sub.nif!=a.nif)&(dt<=365)&(sub.feed=="menores")&(sub.tipo==a.tipo)&(sub.cos>=t)]
        fl.append(int(len(o)>=1 and o.imp.fillna(0).sum()>=(k-1)*a.imp + 1e-9 and o.imp.fillna(0).sum()>0))
    H=casos[["id"]].assign(fl=fl).merge(rev[["id","y"]]); b=H.fl>0
    print(t,k,f"marcados {b.sum()} señal {H.y[b].sum()} | no {(~b).sum()} señal {H.y[~b].sum()}")
