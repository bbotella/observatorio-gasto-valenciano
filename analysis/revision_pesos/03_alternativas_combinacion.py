"""Compara fórmulas de combinación frente a la etiqueta de la Sindicatura (bootstrap por informe)."""
from comun import *
import math
d, defs = cargar()
y = d.incidencia.to_numpy(); g = d.informe.to_numpy()
PADRE = {"emergencia_impropia": "emergencia", "emergencia_dana_tardia": "emergencia", "fraccionamiento_concentrado": "fraccionamiento",
         "empresa_reciente_sin_concurrencia": "empresa_reciente", "oferta_sin_baja_ofertas_encima": "oferta_sin_baja",
         "oferta_sin_baja_unica_admitida": "oferta_sin_baja"}
# precisión de la muestra (p, p ponderada por gravedad) — de 01_recalculo
P = {"oferta_unica": (1, 1), "oferta_unica_sda": (.986, .493), "negociado_sin_publicidad": (.226, .226), "emergencia": (.124, .124),
     "emergencia_impropia": (.63, .63), "emergencia_dana_tardia": (.583, .583), "plazo_corto": (.695, .695), "plazo_corto_un_dia": (.72, .36),
     "menor_cerca_umbral": (.456, .456), "menor_supera_umbral": (.713, .669), "menor_igual_umbral": (1, .1), "fraccionamiento": (.668, .529),
     "fraccionamiento_concentrado": (.549, .51), "fraccionamiento_vinculadas": (.585, .553), "modificacion_excesiva": (.217, .217),
     "prorroga_excesiva": (.4, .4), "empresa_reciente": (0, 0), "empresa_reciente_sin_concurrencia": (1, 1), "oferta_sin_baja": (0, 0),
     "oferta_sin_baja_ofertas_encima": (.69, .69), "oferta_sin_baja_unica_admitida": (.716, .716), "adjudicacion_sobre_presupuesto": (.309, .309)}
FAM = {"fraccionamiento": "menores", "fraccionamiento_concentrado": "menores", "fraccionamiento_vinculadas": "menores",
       "menor_cerca_umbral": "menores", "menor_supera_umbral": "menores", "menor_igual_umbral": "menores"}
fam = lambda i: FAM.get(i, PADRE.get(i, i))
lg = lambda p: math.log(p / (1 - p))
def w_formula(p, nef=22, lo=.1, hi=.9):
    ps = (p * nef + .5) / (nef + 1); return min(1, max(0, (lg(ps) - lg(lo)) / (lg(hi) - lg(lo))))
def total(i, col=1):  # peso total de la alerta (padre incluido) según la fórmula, sin bono
    return w_formula(P[i][col])
def efectivos(s):  # quita los padres cuando hay un hijo (el hijo ya lleva su precisión)
    return {i for i in s if not any(PADRE.get(h) == i for h in s)}
def suma_actual(s): return sum(defs.get(i, 0) for i in s)
def suma_formula(s): return sum(total(i) for i in efectivos(s))
def noisy_or(s, col=1, cap=.98):
    return 1 - np.prod([1 - min(P[i][col], cap) for i in efectivos(s)]) if s else 0.
def max_fam_suma(s):  # máximo dentro de cada familia, suma entre familias
    f = {}
    for i in efectivos(s): f[fam(i)] = max(f.get(fam(i), 0), total(i))
    return sum(f.values())
def noisy_or_fam(s):
    f = {}
    for i in efectivos(s): f[fam(i)] = max(f.get(fam(i), 0), min(P[i][1], .98))
    return 1 - np.prod([1 - v for v in f.values()]) if f else 0.
def sin_osb_doble(s):  # actual, pero oferta_sin_baja a 0 (como proponía la fórmula)
    return sum(0 if i == "oferta_sin_baja" else defs.get(i, 0) for i in s)
BONO = {"menor_cerca_umbral", "fraccionamiento", "emergencia", "plazo_corto", "plazo_corto_un_dia", "oferta_unica"}
def sin_bono(s): return sum(max(0, defs.get(i, 0) - .1 * (i in BONO)) for i in s)
sc = {"actual (suma)": d.alertas.map(suma_actual), "alguna alerta (0/1)": d.alertas.map(lambda s: float(len(s) > 0)),
      "nº de alertas": d.alertas.map(len), "peso máximo": d.alertas.map(lambda s: max([defs.get(i, 0) for i in s], default=0)),
      "suma fórmula sin bono, hijo sustituye padre": d.alertas.map(suma_formula), "actual sin bono Sindicatura": d.alertas.map(sin_bono),
      "actual con oferta_sin_baja=0": d.alertas.map(sin_osb_doble),
      "noisy-OR (p gravedad)": d.alertas.map(noisy_or), "noisy-OR (p cruda)": d.alertas.map(lambda s: noisy_or(s, 0)),
      "máx por familia + suma": d.alertas.map(max_fam_suma), "noisy-OR máx por familia": d.alertas.map(noisy_or_fam)}
sc = {k: v.to_numpy(float) for k, v in sc.items()}
dif = ~np.isclose(sc["actual (suma)"], d.puntuacion); print("contratos donde suma(unión de alertas de los lotes) != puntuación publicada (máx. de lotes):", dif.sum(), "| nº con varios contratos PLACSP:", (d.contratos.map(len) > 1).sum())
sc["publicada (máx. entre lotes)"] = d.puntuacion.to_numpy(float)
print("== AUC global, bootstrap por informe (41 clusters) =="); print(boot_cluster(y, g, sc, "actual (suma)").to_string(index=False))
print("\n== AUC intra-informe (parejas del mismo informe; 20 informes con variación) =="); print(boot_cluster(y, g, sc, "actual (suma)", intra=True).to_string(index=False))
m = d.alertas.map(len).to_numpy() > 0
print("\n== solo contratos con alguna alerta (n=%d, %d con incidencia) ==" % (m.sum(), y[m].sum()))
print(boot_cluster(y[m], g[m], {k: v[m] for k, v in sc.items() if k != "alguna alerta (0/1)"}, "actual (suma)").to_string(index=False))
# bootstrap ingenuo (por contrato) frente a por informe, para el AUC de la puntuación
rng = np.random.default_rng(1); a = []
for _ in range(4000):
    i = rng.integers(0, len(y), len(y)); a.append(auc(y[i], sc["actual (suma)"][i]))
print("\nIC ingenuo por contrato del AUC actual:", np.round(np.percentile(a, [2.5, 97.5]), 3))
from scipy.stats import spearmanr
for k in sc: print(f"spearman con actual (con alerta) {k}: {spearmanr(sc['actual (suma)'][m], sc[k][m])[0]:.3f}")
