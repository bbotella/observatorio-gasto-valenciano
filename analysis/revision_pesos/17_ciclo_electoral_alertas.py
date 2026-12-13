"""¿Acumulan más alertas de riesgo las obras visibles adjudicadas antes de las elecciones de 2023?
(docs/analisis/ciclo_electoral.md). Uso: REV_DB=ruta uv run python analysis/revision_pesos/17_ciclo_electoral_alertas.py"""
import sys; sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
import duckdb, pandas as pd, numpy as np
from analysis import ciclo_electoral as ce
pd.set_option("display.width",250)
con=duckdb.connect(__import__("os").environ.get("REV_DB", "data/warehouse.duckdb"), read_only=True)
d=con.execute(f"""SELECT c.id, c.codigo_ine, c.fecha_ref::DATE f, c.feed, coalesce(c.importe_adjudicacion_sin_iva,0) imp,
  {ce._categoria_sql()} categoria, r.puntuacion, r.indicadores
  FROM contratos c JOIN (SELECT contrato_id, puntuacion, indicadores FROM riesgo_contratos) r ON r.contrato_id=c.id
  WHERE c.ambito='local' AND length(c.codigo_ine)=5 AND c.fecha_ref>=DATE '2022-06-01' AND c.fecha_ref<DATE '2026-06-01' AND c.importe_adjudicacion_sin_iva>0""").df()
d["f"]=pd.to_datetime(d.f); m,dd=d.f.dt.month,d.f.dt.day
d["anio"]=np.where(m>=6,d.f.dt.year+1,d.f.dt.year)
d["pre"]=(m==12)|(m<=4)|((m==5)&(dd<=27))
inds=lambda s: set(s) if isinstance(s,(list,np.ndarray)) else set()
d["S"]=d.indicadores.map(inds)
for k in ["fraccionamiento","menor_cerca_umbral","oferta_unica","plazo_corto","negociado_sin_publicidad","emergencia"]:
    d[k]=d.S.map(lambda s,k=k: k in s)
d["alerta"]=d.puntuacion>0; d["alta"]=d.puntuacion>=1
for cat in ["obras_visibles","resto"]:
    x=d[(d.categoria==cat)]
    t=x.groupby(["anio","pre"]).agg(n=("id","size"),menores=("feed",lambda s:(s=="menores").mean()),alerta=("alerta","mean"),alta=("alta","mean"),punt=("puntuacion","mean"),frac=("fraccionamiento","mean"),cerca=("menor_cerca_umbral","mean"),unica=("oferta_unica","mean"),plazo=("plazo_corto","mean"))
    print(cat); print(t.round(3).to_string())
