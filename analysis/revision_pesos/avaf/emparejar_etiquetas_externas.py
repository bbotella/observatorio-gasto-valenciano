"""Prueba de emparejamiento de etiquetas externas (AVAF) con los contratos de PLACSP.

Lee la semilla ``data/semillas/antifraucv/etiquetas_contratacion.jsonl``
(``ingest.antifraucv_etiquetas``) y busca cada caso en la tabla ``contratos`` de una copia de
solo lectura del almacén. Tres criterios, de más a menos fiable:

1. ``expediente``: código de expediente de contratación citado por la AVAF igual al de PLACSP
   (normalizado: mayúsculas, solo letras y cifras) y del mismo órgano.
2. ``expediente_prefijo``: el código de PLACSP empieza por el citado (``04101/2021/103`` ->
   ``04101/2021/103-SU``), mismo órgano. ``expediente_unico``: código distintivo (letras y
   cifras, >= 8 caracteres) que en PLACSP solo aparece en un órgano, aunque el nombre del
   órgano de la AVAF no case o falte (fichas anonimizadas).
3. ``objeto``: mismo órgano, contrato anterior a la resolución (hasta ``VENTANA`` años) y al
   menos ``MIN_TOKENS`` palabras distintivas del título/resumen de la AVAF en el objeto del
   contrato, contando solo palabras raras entre los contratos del órgano (``MAX_DF``); solo si
   el mejor candidato no empata con más de ``MAX_EMPATES``. Es un
   emparejamiento aproximado, para revisar a mano.

El órgano se compara por las palabras distintivas del nombre (sin «Ayuntamiento de», acentos
ni artículos) con alias castellano/valenciano para los municipios más comunes.

Uso:
    uv run python -m analysis.emparejar_etiquetas_externas --almacen RUTA_COPIA.duckdb
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
SEMILLA = ROOT / "data" / "raw" / "antifraucv" / "etiquetas_contratacion.jsonl"
VENTANA = 8  # años antes de la resolución en los que se busca el contrato
MIN_TOKENS = 2
MAX_EMPATES = 3
MAX_DF = 0.01  # fracción máxima de contratos del órgano con la palabra
MAX_DF_MIN = 5

_VACIAS = set(
    """de del la las el los y e en a al por para con sin su sus un una unos unas que se o u
    d l s sa sl slu sau ayuntamiento ajuntament excmo excma diputacion diputacio provincial
    conselleria generalitat valenciana comunitat comunidad""".split()
)
# Palabras demasiado genéricas para emparejar objetos de contrato
_GENERICAS = set(
    """contrato contratos contratacion contractacio servicio servicios suministro suministros
    obra obras irregularidades irregularidad presuntas presunta presunto presuntos materia
    administrativa administrativo municipal municipales ayuntamiento expediente expedientes
    gestion diversas varias relacion denuncia alerta adjudicacion licitacion procedimiento
    procedimientos menores menor publica publico publicos publicas realizacion actuaciones
    pago pagos factura facturas importe empresa empresas investigacion agencia ejecucion
    contractual contractuales prestacion objeto valencia valencian valenciana
    fecha numero final informe informes siguientes sobre datos informacion apartado documentos
    documento documentacion delegacion determinados diferentes tanto segun lugar posibles
    realizados realizado realizada realizadas cobertura local situacion ciudad profesionales
    administracion asistencia punto entidad entidades municipio parte partes caso casos
    resolucion acuerdo decreto anterior siguiente mismo misma dicho dicha hechos persona
    personas denunciante alertadora enero febrero marzo abril mayo junio julio agosto
    septiembre octubre noviembre diciembre trabajos necesarios general generales tecnico
    tecnica tecnicos actividad actividades programa programas centro centros proyecto
    proyectos ejecutar efectos importes precio precios cuantia anual anuales plazo plazos""".split()
)
ALIAS = {
    "valencia": ["valencia"],
    "alcoy": ["alcoi", "alcoy"],
    "alcoi": ["alcoi", "alcoy"],
    "elche": ["elx", "elche"],
    "villareal": ["vila-real", "vila real", "villarreal"],
    "villarreal": ["vila-real", "vila real", "villarreal"],
    "castellon de la plana": ["castello", "castellon"],
    "castello de la plana": ["castello", "castellon"],
    "alicante": ["alicante", "alacant"],
    "jativa": ["xativa"],
    "calpe": ["calp", "calpe"],
    "javea": ["xabia", "javea"],
    "oropesa del mar": ["oropesa"],
    "los montesinos": ["montesinos"],
    "la vall d uixo": ["vall d'uixo", "vall d uixo", "vall de uxo"],
}


def norm(s: str | None) -> str:
    s = "".join(
        c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)
    ).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def norm_exp(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def claves_organo(organo: str | None) -> list[list[str]]:
    """Alternativas de palabras que deben aparecer todas en ``organo_nombre``."""
    if not organo:
        return []
    o = norm(re.split(r"[–(]| dependiente | - ", organo)[0])
    m = re.match(r"(?:ayuntamiento|ajuntament) (?:de |d )?(.+)$", o)
    if m:
        lugar = m.group(1).strip()
        alias = ALIAS.get(lugar, [lugar])
        return [["ajuntament", a] for a in alias] + [["ayuntamiento", a] for a in alias]
    toks = [t for t in o.split() if t not in _VACIAS and len(t) > 2]
    return [toks[:3]] if toks else []


def tokens(texto: str) -> set[str]:
    return {t for t in norm(texto).split() if len(t) >= 5 and t not in _GENERICAS | _VACIAS}


def _filtro_organo(claves: list[list[str]]) -> tuple[str, list[str]]:
    """Condición SQL: todas las palabras de alguna alternativa, como palabras completas (para
    no confundir Albal con Albalat ni Alcoy con Muro de Alcoy, el municipio debe ir justo tras
    «Ayuntamiento de» / «Ajuntament d'»)."""
    partes, params = [], []
    col = "regexp_replace(lower(strip_accents(organo_nombre)), '[^a-z0-9]+', ' ', 'g')"
    for alt in claves:
        if alt[0] in ("ajuntament", "ayuntamiento"):
            lugar = re.escape(norm(alt[1]))
            partes.append(f"regexp_matches({col}, ?)")
            params.append(rf"\b{alt[0]} (?:de |d )?(?:la |el |l )?{lugar}(?: |$)")
            continue
        conds = []
        for t in alt:
            conds.append(f"regexp_matches({col}, ?)")
            params.append(rf"\b{re.escape(t)}\b")
        partes.append("(" + " AND ".join(conds) + ")")
    return " OR ".join(partes), params


def emparejar(con: duckdb.DuckDBPyConnection, etiquetas: list[dict]) -> list[dict]:
    out = []
    for e in etiquetas:
        r = {"expediente_avaf": e.get("expediente_avaf"), "organo": e.get("organo"),
             "titulo": e.get("titulo"), "resultado": e.get("resultado"),
             "criterio": None, "contratos": []}  # fmt: skip
        out.append(r)
        anio = int((e.get("fecha") or "2100")[:4])
        exps = [norm_exp(x) for x in e.get("expedientes") or []]
        exps = [x for x in exps if len(x) >= 5]
        claves = claves_organo(e.get("organo"))
        cands = []
        if claves:
            where, params = _filtro_organo(claves)
            # Hasta 2 años después de la resolución: PLACSP fecha a veces la formalización o
            # la última actualización de contratos antiguos.
            cands = con.execute(
                f"""SELECT id, expediente, organo_nombre, objeto, fecha_ref
                    FROM contratos
                    WHERE ({where}) AND year(fecha_ref) BETWEEN ? AND ?""",
                params + [anio - VENTANA, anio + 2],
            ).fetchall()
        exacto = [c for c in cands if c[1] and norm_exp(c[1]) in exps]
        if exacto:
            r["criterio"], r["contratos"] = "expediente", exacto
            continue
        prefijo = [c for c in cands if c[1] and any(norm_exp(c[1]).startswith(x) for x in exps)
                   and any(len(x) >= 7 for x in exps)]  # fmt: skip
        if prefijo:
            r["criterio"], r["contratos"] = "expediente_prefijo", prefijo
            continue
        # Códigos distintivos (letras y cifras, >= 8 caracteres) que en todo PLACSP solo
        # aparecen en un órgano: sirven aunque el nombre del órgano no case (o sea anónimo).
        distintivos = [x for x in exps if len(x) >= 8 and re.search(r"[A-Z]", x)
                       and re.search(r"\d", x)]  # fmt: skip
        if distintivos:
            unicos = con.execute(
                f"""SELECT id, expediente, organo_nombre, objeto, fecha_ref FROM contratos
                    WHERE regexp_replace(upper(expediente), '[^A-Z0-9]', '', 'g')
                          IN ({",".join("?" * len(distintivos))})
                      AND year(fecha_ref) BETWEEN ? AND ?""",
                distintivos + [anio - VENTANA, anio + 2],
            ).fetchall()
            if unicos and len({c[2] for c in unicos}) == 1:
                r["criterio"], r["contratos"] = "expediente_unico", unicos
                continue
        if not cands:
            continue
        titulo = re.sub(r"(?i)^resoluci[oó]n de conclusi[oó]n de actuaciones\.?.*$", "",
                        e.get("titulo") or "")  # fmt: skip
        tk = tokens(titulo + " " + (e.get("resumen") or "")[:500])
        tk -= {t for alt in claves for t in alt}
        if len(tk) < MIN_TOKENS:
            continue
        # Solo cuentan las palabras raras entre los contratos del órgano (<= MAX_DF de ellos)
        toks_c = [tokens(c[3] or "") for c in cands]
        df = Counter(t for tc in toks_c for t in tc & tk)
        raras = {t for t in tk if 0 < df[t] <= max(MAX_DF_MIN, MAX_DF * len(cands))}
        puntuados = sorted(((len(raras & tc), c) for tc, c in zip(toks_c, cands, strict=True)),
                           key=lambda x: -x[0])  # fmt: skip
        mejor = puntuados[0][0]
        top = [c for s, c in puntuados if s == mejor]
        if mejor >= MIN_TOKENS and len(top) <= MAX_EMPATES:
            r["criterio"], r["contratos"] = "objeto", top
            r["tokens_comunes"] = sorted(raras & tokens(top[0][3] or ""))
    return out


# Revisión manual de emparejamientos (diciembre de 2026): el contrato de PLACSP existe pero
# no es el investigado, sino el que regulariza la situación después. No sirven como etiqueta
# de contrato irregular.
REVISION_MANUAL = {
    "2020/G01_01/332": "regularización: contratos de 2021 formalizados tras tres años de "
    "servicio sin contrato (Fundación Amigó, València)",
    "2020/G01_01/124": "licitación posterior (962/2021) para sustituir la prestación sin "
    "contrato desde 2018 (Algueña)",
}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--almacen", required=True, help="copia del almacén (se abre read_only)")
    ap.add_argument("--semilla", default=str(SEMILLA))
    ap.add_argument("--detalle", action="store_true", help="lista los emparejamientos")
    a = ap.parse_args(argv)
    etiquetas = [json.loads(x) for x in Path(a.semilla).read_text().splitlines() if x.strip()]
    con = duckdb.connect(a.almacen, read_only=True)
    res = emparejar(con, etiquetas)
    n_org = sum(bool(claves_organo(e.get("organo"))) for e in etiquetas)
    print(f"etiquetas: {len(etiquetas)}; con órgano identificable: {n_org}; "
          f"con expediente de contratación: {sum(bool(e.get('expediente')) for e in etiquetas)}")  # fmt: skip
    c = Counter(r["criterio"] for r in res)
    print("emparejadas por criterio:", {k or "sin_emparejar": v for k, v in c.items()})
    fiables = [
        r
        for r in res
        if (r["criterio"] or "").startswith("expediente")
        and r["expediente_avaf"] not in REVISION_MANUAL
    ]
    descartados = [r for r in res if r["expediente_avaf"] in REVISION_MANUAL and r["criterio"]]
    if descartados:
        print(f"descartados en la revisión manual: {len(descartados)}")
    print(f"emparejadas por expediente: {len(fiables)} casos, "
          f"{sum(len(r['contratos']) for r in fiables)} contratos")  # fmt: skip
    print(f"emparejadas por objeto (aproximado): {c.get('objeto', 0)} casos")
    if a.detalle:
        for r in res:
            if not r["criterio"]:
                continue
            print(f"\n[{r['criterio']}] {r['expediente_avaf']} {r['organo']} | {r['titulo'][:90]}"
                  f" | {r['resultado']}")  # fmt: skip
            if r.get("tokens_comunes"):
                print("   tokens:", r["tokens_comunes"])
            for k in r["contratos"][:3]:
                print(f"   -> {k[1]} | {k[2][:50]} | {(k[3] or '')[:90]} | {k[4]}")


if __name__ == "__main__":
    main()
