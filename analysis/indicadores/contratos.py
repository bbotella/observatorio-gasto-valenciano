"""Indicadores de riesgo sobre contratos (PLACSP).

Genera la tabla ``alertas_contratos`` (una fila por contrato e indicador) y
``alertas_organos`` (indicadores agregados por órgano de contratación).

Los indicadores señalan patrones a revisar; no prueban ninguna irregularidad. Cada
alerta lleva el valor observado, el umbral aplicado y la norma de referencia
(``config/umbrales_legales.yaml``).
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import yaml

from analysis.indicadores import festivos
from analysis.indicadores import modificaciones as M
from analysis.indicadores import reglas as R
from analysis.reparto import adjudicaciones as repartir_importes

ROOT = Path(__file__).resolve().parents[2]
U = yaml.safe_load((ROOT / "config" / "umbrales_legales.yaml").read_text())
P = yaml.safe_load((ROOT / "config" / "periodos.yaml").read_text())

LCSP = U["contrato_menor"]["norma"]
MENOR_OBRAS = U["contrato_menor"]["valor_estimado_max"]["obras"]
MENOR_OTROS = U["contrato_menor"]["valor_estimado_max"]["servicios"]
CERCA_UMBRAL = 0.90  # importes en el 10 % inmediatamente inferior al umbral
MOD_LIMITE = U["modificaciones"]["limite_total_pct"]
# Licitaciones «al alza» (el presupuesto es un canon o precio mínimo): ver la revisión manual
# en docs/analisis/revision_sobre_presupuesto.md.
TIPOS_AL_ALZA = (
    "Patrimonial", "Concesión de Servicios", "Gestión de Servicios Públicos",
    "Administrativo especial",
)  # fmt: skip
RE_AL_ALZA_SQL = (
    r"\b(canon|enajenaci|alienaci|subasta|subhasta|venta de|chatarra|aprovechamiento|"
    r"aprofitament|(?:explotaci[oó]n?|gesti[oó]n)\b(?:\W+\w+){0,6}?\W+(?:bar|barras?|"
    r"cafeter[ií]a|quiosco|kiosco|kiosko|m[aáà]quinas|cantina|restaurante|chiringuito|"
    r"feria|puntos de venta)\b|barras? de bar|barras? (?:en|durante)|"
    r"autorizaci[oó]n(?:es)? (?:demanial|de uso|administrativa|para la ocupaci)|"
    r"concesi[oó]n (?:demanial|administrativa)|uso (?:com[uú]n )?especial|uso privativo|"
    r"dominio p[uú]blico|licencia de uso|publicidad (?:exterior|en)|"
    r"descontaminaci[oó]n|veh[ií]culos abandonados)"
)

# Fechas de los umbrales de la LCSP (docs/analisis/revision_menores.md, «Marco legal usado»).
FECHA_LCSP = "2018-03-09"  # antes, TRLCSP: menores de 50.000 (obras) y 18.000 (resto)
FECHA_DA54 = "2019-02-09"  # DA 54.ª (RDL 3/2019): 50.000 para los agentes públicos de ciencia
UMBRAL_DA54 = 50_000
INICIO_DANA, INICIO_COVID, FIN_COVID = "2024-10-29", "2020-03-01", "2022-06-30"
INICIO_ALARMA, FIN_ALARMA = "2020-03-14", "2020-06-21"
DIAS_DANA = 180  # emergencias DANA adjudicadas después: «DANA tardía»
MATERIALIDAD = 15_000  # importe a partir del cual una empresa reciente merece revisión
DESFASE_DOUE = 5  # días entre el envío del anuncio al DOUE y su publicación en el perfil
# Umbrales armonizados mínimos de 2018 a 2026 (servicios y suministros de la AGE; obras): por
# debajo, ningún contrato es armonizado aunque PLACSP lo marque (reevaluacion_contratos.md, P7).
SARA_MIN_SERV, SARA_MIN_OBRAS = 139_000, 5_350_000

_AL_ALZA = ", ".join(f"'{t}'" for t in TIPOS_AL_ALZA)
_re = R.sql

# Tabla de trabajo ``_cx``: contratos con los campos derivados que usan las reglas.
# - ``umbral_menor``: umbral legal del contrato menor según la fecha (TRLCSP antes del
#   9-3-2018) y, para suministros y servicios no generales de los agentes de ciencia y del
#   SNS, la DA 54.ª (50.000 € desde el 9-2-2019).
# - ``emergencia_menor``: tramitación de emergencia u objeto de emergencia o DANA (sin los
#   planes de autoprotección ni el alumbrado de emergencia).
# - ``dana``: el objeto o el motivo nombran la DANA, REGCON la marca o el municipio está en la
#   lista oficial de afectados.
# - ``dana_texto``: lo mismo sin el municipio (docs/analisis/reevaluacion_contratos.md,
#   error 6: la marca del municipio alcanza a contratos sin relación con la DANA).
_CX_SQL = f"""
CREATE OR REPLACE TEMP TABLE _cx AS
SELECT c.*,
       coalesce(c.objeto, '') || ' ' || coalesce(c.motivo_resultado, '') AS texto,
       coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva) AS importe_ref,
       CASE WHEN c.tipo_contrato = 'Obras'
                 THEN CASE WHEN c.fecha_ref < DATE '{FECHA_LCSP}' THEN 50000 ELSE {MENOR_OBRAS} END
            WHEN c.fecha_ref < DATE '{FECHA_LCSP}' THEN 18000
            WHEN c.fecha_ref >= DATE '{FECHA_DA54}'
                 AND regexp_matches(coalesce(c.organo_nombre, ''), {_re(R.RE_AGENTE_CIENCIA)})
                 AND NOT regexp_matches(coalesce(c.objeto, ''), {_re(R.RE_SERV_GENERALES)})
                 THEN {UMBRAL_DA54}
            ELSE {MENOR_OTROS} END AS umbral_menor,
       coalesce(c.tramitacion_code = '3', FALSE)
         OR (regexp_matches(coalesce(c.objeto, ''), {_re(R.RE_EMERGENCIA_MENOR)})
             AND NOT regexp_matches(coalesce(c.objeto, ''), {_re(R.RE_NO_EMERGENCIA)}))
         AS emergencia_menor,
       coalesce(x.regcon_dana, FALSE) OR coalesce(x.municipio_dana, FALSE)
         OR regexp_matches(coalesce(c.objeto, '') || ' ' || coalesce(c.motivo_resultado, ''),
                           {_re(R.RE_DANA)}) AS dana,
       -- sin la marca del municipio (que alcanza a contratos sin relación con la DANA)
       coalesce(x.regcon_dana, FALSE)
         OR regexp_matches(coalesce(c.objeto, '') || ' ' || coalesce(c.motivo_resultado, ''),
                           {_re(R.RE_DANA)}) AS dana_texto,
       coalesce(x.regcon_acuerdo_marco, FALSE) AS regcon_acuerdo_marco
FROM contratos c LEFT JOIN _contexto x ON x.id = c.id
"""

# Palabras de 4 o más letras del objeto (para comparar objetos parecidos).
_MACROS_SQL = r"""
CREATE OR REPLACE TEMP MACRO palabras(s) AS list_distinct(list_filter(
    regexp_extract_all(lower(coalesce(s, '')), '[\pL\pN_]+'),
    lambda w: length(w) >= 4 AND NOT regexp_matches(w, '^[0-9]+$')));
CREATE OR REPLACE TEMP MACRO cerca1(x, iva) AS x IS NOT NULL AND (abs(x - 1) < 0.001
    OR coalesce(iva > 1 AND abs(x / iva - 1) < 0.001, FALSE));
"""

_OU_BASE = f"""
    feed = 'licitaciones' AND n_ofertas_max = 1
    AND procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
    -- OU1: basados en un acuerdo marco (no SDA): una sola empresa posible
    AND NOT ((coalesce(sistema_contratacion_code, '') = '3'
              OR regexp_matches(coalesce(objeto, ''), {_re(R.RE_BASADO_AM)}))
             AND coalesce(sistema_contratacion_code, '') <> '4'
             AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_SDA)}))
    -- OU2: licitaciones al alza (patrimoniales, especiales, cánones, bares...)
    AND coalesce(tipo_contrato, '') NOT IN ('Patrimonial', 'Administrativo especial')
    AND NOT regexp_matches(coalesce(objeto, ''), '{RE_AL_ALZA_SQL}', 'i')
    -- OU3: prórrogas y continuidades publicadas como licitación nueva
    AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_PRORROGA_OBJETO)})
    AND NOT regexp_matches(coalesce(motivo_resultado, ''), {_re(R.RE_PRORROGA_OBJETO)})
    -- OU4: medicamentos (un lote por principio activo: solo puede ofertar el titular)
    AND len(list_filter(coalesce(cpv, []), lambda x: x LIKE '336%')) = 0"""
_SDA = f"""(coalesce(sistema_contratacion_code, '') = '4'
            OR regexp_matches(coalesce(objeto, ''), {_re(R.RE_SDA)}))"""

# Emergencia «impropia»: para dar continuidad a un servicio ordinario mientras se licita,
# reversiones, concesiones caducadas, transporte de viajeros, socorrismo, campañas...
_EMERG_IMPROPIA = f"""((regexp_matches(texto, {_re(R.RE_EMERGENCIA_CONTINUIDAD)})
      -- la COVID (2020-2022) o una avería explican la emergencia aunque el texto hable de
      -- «servicio esencial» o de la empresa que «actualmente presta» el servicio
      AND NOT regexp_matches(texto, {_re(R.RE_AVERIA)})
      AND NOT (fecha_ref BETWEEN DATE '{INICIO_COVID}' AND DATE '{FIN_COVID}'
               AND regexp_matches(texto, {_re(R.RE_COVID)})))
    OR regexp_matches(coalesce(objeto, ''), {_re(R.RE_SERVICIO_RECURRENTE)})
    OR coalesce(tipo_contrato, '') IN ('Concesión de Servicios',
                                       'Gestión de Servicios Públicos'))"""

# Fuera de la LCSP o licitado al alza (préstamos, inmuebles, patrimoniales, cánones).
_EXCLUIDO_LCSP = f"""(coalesce(tipo_contrato, '') IN ({_AL_ALZA})
    OR regexp_matches(coalesce(objeto, ''), {_re(R.RE_FINANCIERO)})
    OR regexp_matches(coalesce(objeto, ''), {_re(R.RE_INMUEBLE)})
    OR regexp_matches(coalesce(objeto, ''), '{RE_AL_ALZA_SQL}', 'i'))"""

# Oferta sin baja: rasgos de las ofertas registradas (O1–O7 de revision_ejecucion).
_OSB_SQL = f"""
    WITH b AS (
        SELECT id, n_ofertas_max, sistema_contratacion_code AS sis,
               oferta_minima / presupuesto_sin_iva AS mn,
               oferta_maxima / presupuesto_sin_iva AS mx,
               presupuesto_con_iva / presupuesto_sin_iva AS iva,
               regexp_matches(coalesce(motivo_resultado, ''), {_re(R.RE_MOTIVO_UNICA)}) AS unica,
               regexp_matches(coalesce(motivo_resultado, ''), {_re(R.RE_MOTIVO_BAJA)})
                 OR regexp_matches(coalesce(motivo_resultado, ''), {_re(R.RE_MOTIVO_MEJORAS)})
                 AS motivo_precio,
               {_EXCLUIDO_LCSP} AS excluido, tramitacion_code AS tram,
               regexp_matches(coalesce(objeto, ''), {_re(R.RE_PRECIOS_UNITARIOS)}) AS unitarios
        FROM _cx
        WHERE feed = 'licitaciones' AND n_ofertas_max >= 2
          AND procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
          AND presupuesto_sin_iva > 0 AND coalesce(n_lotes, 0) <= 1
          AND abs(importe_adjudicacion_sin_iva / presupuesto_sin_iva - 1) < 0.001),
    f AS (
        SELECT *, unica AND (mx IS NULL OR mx >= 0.999) AS unica_en_presupuesto FROM b)
    SELECT * FROM f
    WHERE NOT (cerca1(mn, iva) AND cerca1(mx, iva))               -- O1 precio fijado
      AND coalesce(sis, '') NOT IN ('3', '4')                     -- O2 basado en AM o SDA
      AND NOT (coalesce(mn < 0.999, FALSE) AND NOT unica_en_presupuesto)  -- O3 ofertas más bajas
      AND NOT excluido                                            -- O4 fuera de la LCSP
      AND NOT (motivo_precio AND NOT unica_en_presupuesto)        -- O7 el motivo lo explica
      AND NOT coalesce(mx > 3 OR mx < 0.01, FALSE)                -- O10 otras unidades
"""

# Plazo de presentación de ofertas (P1–P5 de revision_ejecucion): desde el primer anuncio de
# licitación (DOC_CN) de todas las versiones, con los mínimos de la LCSP.
_PLAZO_SQL = f"""
    WITH b0 AS (
        SELECT *,
               -- P8: el fin de ofertas más tardío de todas las versiones (la última a veces
               -- adelanta el del anuncio de licitación)
               greatest(fecha_fin_ofertas, fecha_fin_ofertas_max) AS fin_ofertas
        FROM _cx),
    b AS (
        SELECT id, tipo_contrato AS tipo, procedimiento,
               fecha_anuncio_licitacion AS pub, fin_ofertas AS fin,
               coalesce(nullif(valor_estimado, 0), nullif(presupuesto_sin_iva, 0), 0) AS ve,
               (coalesce(sujeto_regulacion_armonizada, '') = 'true'
                OR coalesce(publicado_doue, FALSE))
                 -- P7: marca de armonizado con un valor estimado bajo cualquier umbral
                 -- armonizado de 2018-2026: se exige el mínimo no armonizado
                 AND NOT coalesce(nullif(valor_estimado, 0), presupuesto_sin_iva, 0)
                         < CASE WHEN tipo_contrato = 'Obras' THEN {SARA_MIN_OBRAS}
                                ELSE {SARA_MIN_SERV} END AS sara,
               coalesce(con_anuncio_previo, FALSE) AS pin,
               -- urgencia declarada o fondos PRTR (urgentes por ley: art. 50 RDL 36/2020)
               coalesce(tramitacion_code, '') = '2'
                 OR regexp_matches(coalesce(objeto, ''), {_re(R.RE_PRTR)}) AS urgente
        FROM b0
        WHERE procedimiento IN ('Abierto', 'Abierto simplificado')
          -- P1: con anuncio de licitación y plazo de ofertas posterior
          AND fecha_anuncio_licitacion IS NOT NULL AND fin_ofertas > fecha_anuncio_licitacion
          AND coalesce(estado, '') <> 'Anuncio previo'
          -- P3: basados en AM o SDA (art. 221.4.c), emergencias, anteriores a la LCSP y fuera
          -- de la LCSP (patrimoniales, préstamos, inmuebles)
          AND coalesce(sistema_contratacion_code, '') NOT IN ('3', '4')
          AND tramitacion_code IS DISTINCT FROM '3'
          AND fecha_anuncio_licitacion >= DATE '{FECHA_LCSP}'
          AND coalesce(tipo_contrato, '') <> 'Patrimonial'
          AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_FINANCIERO)})
          AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_INMUEBLE)})
          AND NOT (coalesce(tipo_contrato, '') IN ('', 'Privado')
                   AND regexp_matches(coalesce(objeto, ''), '{RE_AL_ALZA_SQL}', 'i'))
          -- P10: Correos, Aena y puertos por debajo del umbral de los sectores especiales
          -- (instrucciones propias: art. 318 y RDL 3/2020)
          AND NOT (regexp_matches(coalesce(organo_nombre, ''), {_re(R.RE_SECTORES_ESPECIALES)})
                   AND coalesce(nullif(valor_estimado, 0), presupuesto_sin_iva, 0) < 431000)),
    m AS (
        SELECT *,
               procedimiento <> 'Abierto'
                 AND ve < CASE WHEN tipo = 'Obras' THEN 80000 ELSE 60000 END AS sumario,
               CAST(ceil(CASE
                 -- abierto armonizado: 30 días desde el envío al DOUE (presentación
                 -- electrónica); 15 con anuncio previo o urgencia (art. 156.3). El perfil
                 -- no puede publicarlo antes que el DOUE, que tarda hasta 5 días (art. 135):
                 -- medido desde PLACSP, se exigen 5 días menos.
                 WHEN procedimiento = 'Abierto' AND sara
                   THEN CASE WHEN urgente OR pin THEN 15 ELSE 30 END - {DESFASE_DOUE}
                 -- abierto: 26 en obras y concesiones, 15 en el resto (art. 156.6)
                 WHEN procedimiento = 'Abierto'
                   THEN CASE WHEN tipo IN ('Obras', 'Concesión de Servicios', 'Concesión de Obras',
                                           'Concesión de Obras Públicas') THEN 26 ELSE 15 END
                        / CASE WHEN urgente THEN 2 ELSE 1 END  -- urgencia: la mitad (119.2.b)
                 -- simplificado sumario: 5 días hábiles en suministros, 10 en el resto (159.6)
                 WHEN ve < CASE WHEN tipo = 'Obras' THEN 80000 ELSE 60000 END
                   THEN CASE WHEN tipo = 'Suministros' THEN 5 ELSE 10 END
                 -- simplificado: 20 días en obras, 15 en el resto (159.3)
                 ELSE CASE WHEN tipo = 'Obras' THEN 20 ELSE 15 END
                      / CASE WHEN urgente THEN 2 ELSE 1 END
               END) AS INTEGER) AS minimo
        FROM b),
    h AS (  -- días hábiles (lunes a viernes sin festivos de la Comunitat Valenciana:
            -- config/festivos_cv.yaml, tabla ``_festivos``), solo en el sumario
        SELECT m.id, count(*) AS habiles
        FROM m, range(m.pub::TIMESTAMP + INTERVAL 1 DAY, m.fin::TIMESTAMP + INTERVAL 1 DAY,
                      INTERVAL 1 DAY) t(d)
        WHERE m.sumario AND dayofweek(d) NOT IN (0, 6)
          AND d::DATE NOT IN (SELECT fecha FROM _festivos)
        GROUP BY m.id)
    SELECT m.id, CASE WHEN sumario THEN coalesce(h.habiles, 0) ELSE fin - pub END AS plazo,
           minimo
    FROM m LEFT JOIN h USING (id)
"""

_MOD_SQL = f"""
    WITH c AS (SELECT id, importe_adjudicacion_sin_iva AS adj, presupuesto_sin_iva AS pres
               FROM _cx WHERE importe_adjudicacion_sin_iva > 0),
    m AS (
        SELECT m.contrato_id, sum(m.importe_modificacion_sin_iva) AS s
        FROM modificaciones m JOIN c ON c.id = m.contrato_id
        WHERE NOT coalesce(m.es_prorroga, FALSE)                 -- M2: sin prórrogas (art. 29)
          AND NOT coalesce(m.es_revision_precios, FALSE)         --     ni revisiones de precio
          -- M3: el registro repite el importe adjudicado con un importe final incoherente
          AND NOT coalesce(abs(m.importe_modificacion_sin_iva - c.adj) < 1
                           AND abs(m.importe_final_sin_iva
                                   - (c.adj + m.importe_modificacion_sin_iva)) > 0.01 * c.adj,
                           FALSE)
        GROUP BY 1)
    -- M1: sobre el importe adjudicado (registros ya sin duplicados en el almacén) o, si
    -- todos los registros se asignan a un lote, sobre el importe del lote más modificado
    -- (``_mod_lote``, analysis/indicadores/modificaciones.py).
    , r AS (
        SELECT m.contrato_id,
               CASE WHEN l.n_asignados > 0 AND l.n_sin_asignar = 0 THEN l.pct_lote
                    ELSE 100 * m.s / c.adj END AS pct,
               -- M3: solo parte encadena y lo encadenado no pasa del límite
               coalesce(l.n_asignados > 0 AND l.n_sin_asignar > 0
                        AND l.pct_lote_total <= {MOD_LIMITE}, FALSE) AS incoherente
        FROM m JOIN c ON c.id = m.contrato_id
        LEFT JOIN _mod_lote l ON l.contrato_id = m.contrato_id
        -- M3: adjudicado simbólico (precio unitario)
        WHERE c.adj >= greatest(100, 0.1 * coalesce(c.pres, 0))
          -- M7: algún registro con un importe final menor que la modificación (registro
          -- erróneo que el almacén no ha podido corregir)
          AND m.contrato_id NOT IN (SELECT contrato_id FROM modificaciones
                                    WHERE importe_final_sin_iva < importe_modificacion_sin_iva))
    -- M6: el 50 % exacto cumple el límite (50,0000006 % por redondeo)
    SELECT contrato_id, pct, {MOD_LIMITE} FROM r
    WHERE pct > {MOD_LIMITE} + 0.01 AND NOT incoherente
"""

# Fraccionamiento (F1–F6 de revision_menores): ventanas de 12 meses por órgano (``organo_id``
# ya rellenado en el almacén: F1), adjudicatario y tipo, sin los contratos que por sí solos
# alcanzan el umbral (F2), sin republicaciones (F3) ni emergencias (F4) y con el umbral legal
# de su fecha y de la DA 54.ª (F5, F6).
_FRAC_FILAS_SQL = """
    WITH m0 AS (
        SELECT c.id, c.organo_id AS org, a.adjudicatario_nif AS nif, c.tipo_contrato AS tipo,
               c.fecha_ref AS f, c.objeto, c.expediente, c.updated, c.umbral_menor AS umbral,
               c.importe_ref AS importe, c.emergencia_menor, c.administracion AS adm
        FROM _cx c
        JOIN (SELECT DISTINCT contrato_id, adjudicatario_nif FROM adjudicaciones) a
          ON a.contrato_id = c.id
        WHERE c.feed = 'menores' AND a.adjudicatario_nif IS NOT NULL
          AND c.tipo_contrato IN ('Obras', 'Servicios', 'Suministros')),
    -- Republicaciones: mismo órgano, adjudicatario, importe y fecha; expediente igual o con
    -- sufijo. Se conserva la versión más reciente.
    d AS (
        SELECT DISTINCT a.id
        FROM m0 a JOIN m0 b
          ON a.org = b.org AND a.nif = b.nif AND a.importe = b.importe AND a.f = b.f
         AND a.id <> b.id
        WHERE (starts_with(b.expediente, a.expediente) OR starts_with(a.expediente, b.expediente))
          AND (b.updated > a.updated OR (b.updated = a.updated AND b.id > a.id)))
    SELECT m0.* FROM m0
    WHERE NOT emergencia_menor AND importe < umbral
      AND id NOT IN (SELECT id FROM d)
"""

# Cada indicador: (código, descripción, norma, artículo, peso, SQL que devuelve
# contrato_id, valor, umbral). Cada SQL aplica las reglas de depuración «básicas» de su
# revisión (las que no quitan ninguna señal plausible de la muestra); las «opcionales» no se
# aplican, pero algunas se convierten en subindicadores o matices.
#
# Pesos (docs/analisis/reevaluacion_contratos.md, «Pesos propuestos»): log-odds de la
# precisión medida en la reevaluación, ponderada por gravedad y encogida hacia 0,5, escalada
# para que un 10 % valga 0 y un 90 % valga 1, con 0,10 más si el indicador coincide con las
# incidencias de la Sindicatura. Los subindicadores llevan el incremento sobre su padre (una
# emergencia impropia suma 0,2 + 0,4). Con peso 0, la alerta se muestra como informativa.
INDICADORES: list[tuple[str, str, str, str, float, str]] = [
    (
        "oferta_unica",
        "Procedimiento competitivo adjudicado con una sola oferta (sin contratos basados en "
        "acuerdos marco, licitaciones al alza, prórrogas ni medicamentos)",
        LCSP,
        "Artículo 156",
        1.0,
        f"SELECT id, n_ofertas_max, 1 FROM _cx WHERE {_OU_BASE} AND NOT {_SDA}",
    ),
    (
        "oferta_unica_sda",
        "Contrato específico de un sistema dinámico de adquisición con una sola oferta",
        LCSP,
        "Artículo 226",
        0.5,
        f"SELECT id, n_ofertas_max, 1 FROM _cx WHERE {_OU_BASE} AND {_SDA}",
    ),
    (
        "adjudicacion_sobre_presupuesto",
        "Adjudicado por encima del presupuesto base de licitación (depurado de IVA, lotes, "
        "licitaciones al alza y emergencias)",
        LCSP,
        "Artículo 100",
        0.3,
        # Las ofertas que superan el presupuesto deben rechazarse (RGLCAP art. 84). Reglas
        # de la revisión manual de 100 casos (docs/analisis/revision_sobre_presupuesto.md):
        # ~95 % eran artefactos de datos o licitaciones al alza.
        f"""SELECT id, importe_adjudicacion_sin_iva / presupuesto_sin_iva, 1 FROM _cx
           WHERE feed = 'licitaciones' AND presupuesto_sin_iva > 0
             AND coalesce(n_lotes, 0) <= 1
             AND importe_adjudicacion_sin_iva > presupuesto_sin_iva * 1.01
             -- ×9,5 o más: casi siempre un cero de más en la fuente
             AND importe_adjudicacion_sin_iva < presupuesto_sin_iva * 9.5
             AND NOT (importe_adjudicacion_sin_iva / presupuesto_sin_iva BETWEEN 1.205 AND 1.215)
             AND NOT (importe_adjudicacion_sin_iva / presupuesto_sin_iva BETWEEN 1.095 AND 1.105)
             AND NOT coalesce(valor_estimado > 0
                      AND importe_adjudicacion_sin_iva <= valor_estimado * 1.01, FALSE)
             -- R1/R2: varios resultados y ninguno por encima del presupuesto
             AND NOT coalesce(coalesce(n_resultados, 1) > 1
                      AND max_importe_resultado_sin_iva <= presupuesto_sin_iva * 1.01, FALSE)
             -- R3: licitaciones al alza (el presupuesto es un canon o precio mínimo)
             AND coalesce(tipo_contrato, '') NOT IN ({_AL_ALZA})
             AND NOT regexp_matches(coalesce(objeto, ''), '{RE_AL_ALZA_SQL}', 'i')
             -- R4: emergencias
             AND tramitacion_code IS DISTINCT FROM '3'
             -- R5: IVA mal registrado
             AND NOT coalesce(presupuesto_con_iva > 0 AND (
                      importe_adjudicacion_sin_iva <= presupuesto_con_iva / 1.21 * 1.005
                      OR abs(importe_adjudicacion_sin_iva / presupuesto_con_iva - 1) < 0.001
                      OR coalesce(importe_adjudicacion_con_iva <= presupuesto_con_iva * 1.005,
                                  FALSE)), FALSE)
             -- R6: la oferta más alta registrada cabe en el presupuesto
             AND NOT coalesce(oferta_maxima > 0 AND oferta_maxima <= presupuesto_sin_iva * 1.01,
                              FALSE)
             -- R7: dentro del valor estimado con IVA
             AND NOT coalesce(valor_estimado > presupuesto_sin_iva * 1.01
                      AND importe_adjudicacion_sin_iva <= valor_estimado * 1.21 * 1.005, FALSE)
             -- R10: basados en un acuerdo marco o un SDA
             AND coalesce(sistema_contratacion_code, '') NOT IN ('3', '4')
             -- R11: prórrogas y cánones de bares y restauración
             AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_PRORROGA)})
             AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_RESTAURACION)})""",
    ),
    (
        "oferta_sin_baja",
        "Licitación con varias ofertas adjudicada exactamente al presupuesto (sin precio "
        "fijado, acuerdo marco, ofertas más bajas registradas ni mejoras como criterio)",
        LCSP,
        "Artículo 132",
        # 0, como proponía la reevaluación (74 % indeterminado). Se dejó en 0,2 por la
        # Sindicatura (+0,007 de AUC), pero con bootstrap por informe es ruido (−0,020 a
        # +0,004) y sus subindicadores, calculados como incremento sobre 0, sumaban 0,9 en
        # vez de 0,7 (docs/analisis/revision_pesos_fable.md).
        0.0,
        # Con competencia real lo esperable es alguna rebaja. Que la oferta ganadora iguale
        # el presupuesto habiendo varias es una señal clásica de colusión (OCDE, 2009),
        # aunque también ocurre con precios fijados por la Administración. Sin datos de las
        # ofertas no se distingue una cosa de otra: peso bajo; los dos patrones concretos
        # van en indicadores propios.
        f"SELECT id, n_ofertas_max, 2 FROM ({_OSB_SQL})",
    ),
    (
        "oferta_sin_baja_ofertas_encima",
        "Adjudicada al presupuesto y las demás ofertas por encima (posibles ofertas de "
        "acompañamiento)",
        LCSP,
        "Artículo 132",
        0.7,
        f"""SELECT id, mx, 1 FROM ({_OSB_SQL})
            WHERE cerca1(mn, iva) AND mx > 1.001 AND NOT unica_en_presupuesto
              -- O9: emergencia (el presupuesto se fija con la oferta elegida)
              AND tram IS DISTINCT FROM '3'""",
    ),
    (
        "oferta_sin_baja_unica_admitida",
        "Única oferta admitida, por el importe del presupuesto",
        LCSP,
        "Artículo 132",
        0.7,
        # O8: precios unitarios (el importe es un techo de consumo)
        f"""SELECT id, n_ofertas_max, 1 FROM ({_OSB_SQL})
            WHERE unica_en_presupuesto AND NOT unitarios""",
    ),
    (
        "negociado_sin_publicidad",
        "Adjudicación por procedimiento negociado sin publicidad (sin emergencias, contratos "
        "basados en acuerdos marco, exclusividades artísticas o técnicas ni negociados tras "
        "una licitación desierta)",
        LCSP,
        "Artículo 168",
        0.25,
        f"""WITH n AS (
              SELECT id, organo_id, fecha_ref, objeto, texto FROM _cx
              WHERE procedimiento = 'Negociado sin publicidad'
                -- NSP1: emergencias (ya las cuenta el indicador emergencia)
                AND tramitacion_code IS DISTINCT FROM '3'
                -- NSP2: basados en acuerdo marco (objeto o REGCON)
                AND coalesce(sistema_contratacion_code, '') <> '3'
                AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_BASADO_AM)})
                AND NOT regcon_acuerdo_marco
                -- NSP3: exclusividad artística (art. 168.a.2)
                AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_ARTISTICO)})
                AND NOT len(list_filter(coalesce(cpv, []), lambda x: x LIKE '92311%'
                            OR x LIKE '92312%' OR x LIKE '9236%')) > 0
                -- NSP4: exclusividad técnica, licencias y medicamentos
                AND NOT regexp_matches(texto, {_re(R.RE_EXCLUSIVIDAD)})
                AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_LICENCIA)})
                AND len(list_filter(coalesce(cpv, []), lambda x: x LIKE '336%')) = 0
                -- NSP5: tras una licitación desierta (texto)
                AND NOT regexp_matches(texto, {_re(R.RE_DESIERTA)})
                -- NSP10: servicios artísticos (CPV 92310) y emergencias con tramitación
                -- urgente (la emergencia está en el motivo)
                AND coalesce(cpv_principal, '') NOT LIKE '92310%'
                AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_ARTISTICO_EXTRA)})
                AND NOT regexp_matches(coalesce(motivo_resultado, ''), '(?i)emergen')
                -- NSP8b: prórrogas publicadas como contrato (objeto o motivo)
                AND NOT regexp_matches(texto, {_re(R.RE_PRORROGA)})),
            p AS (
              SELECT id, organo_id, coalesce(fecha_publicacion, fecha_ref) AS f,
                     palabras(objeto) AS pal
              FROM _cx
              WHERE feed = 'licitaciones'
                AND procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido',
                                      'Negociado con publicidad', 'Licitación con negociación')
                AND (coalesce(resultado_desierto, FALSE) OR importe_adjudicacion_sin_iva IS NULL)),
            -- NSP5: licitación del mismo órgano en los 15 meses anteriores, desierta o sin
            -- adjudicar, con objeto parecido (3 palabras en común que cubran el 60 % del
            -- objeto más corto): art. 168.a.1
            previa AS (
              SELECT DISTINCT n.id
              FROM (SELECT *, palabras(objeto) AS pal FROM n) n
              JOIN p ON p.organo_id = n.organo_id AND p.id <> n.id
               AND n.fecha_ref - p.f BETWEEN 0 AND 455
              WHERE len(n.pal) >= 2
                AND len(list_intersect(n.pal, p.pal)) >= 3
                AND len(list_intersect(n.pal, p.pal))
                    >= 0.6 * greatest(1, least(len(n.pal), len(p.pal))))
            SELECT id, NULL, NULL FROM n WHERE id NOT IN (SELECT id FROM previa)""",
    ),
    (
        "emergencia",
        "Tramitación de emergencia (sin las de la DANA en sus primeros 6 meses, las de la "
        "COVID-19 ni los menores que no mencionan ninguna emergencia)",
        LCSP,
        "Artículo 120",
        # Sin el +0,10 de la Sindicatura: hoy coinciden 0 de 6 emergencias (p = 1).
        0.1,
        f"""SELECT id, NULL, NULL FROM _cx
            WHERE tramitacion_code = '3'
              -- EM1: DANA en los 180 días siguientes al 29-10-2024 (salvo uso impropio)
              AND NOT coalesce(NOT {_EMERG_IMPROPIA} AND dana
                       AND fecha_ref BETWEEN DATE '{INICIO_DANA}'
                                         AND DATE '{INICIO_DANA}' + {DIAS_DANA}, FALSE)
              -- EM2: COVID-19 (texto entre mar. 2020 y jun. 2022, o primer estado de alarma)
              AND NOT coalesce(NOT {_EMERG_IMPROPIA}
                       AND (fecha_ref BETWEEN DATE '{INICIO_ALARMA}' AND DATE '{FIN_ALARMA}'
                            OR (fecha_ref BETWEEN DATE '{INICIO_COVID}' AND DATE '{FIN_COVID}'
                                AND regexp_matches(texto, {_re(R.RE_COVID)}))), FALSE)
              -- EM3: contrato menor sin ninguna mención de emergencia
              AND NOT (feed = 'menores'
                       AND NOT regexp_matches(texto, {_re(R.RE_MENCIONA_EMERGENCIA)}))
              -- EM5: DANA de órganos estatales (daños o reconstrucción en los 180 días
              -- siguientes, aunque no nombren la DANA ni el municipio)
              AND NOT (ambito = 'estatal_en_cv'
                       AND fecha_ref BETWEEN DATE '{INICIO_DANA}'
                                         AND DATE '{INICIO_DANA}' + {DIAS_DANA}
                       AND regexp_matches(coalesce(objeto, ''),
                                          '(?i)da[ñn]os|reconstrucci|reparaci|reposici'))""",
    ),
    (
        "emergencia_impropia",
        "Emergencia para dar continuidad a un servicio ordinario o previsible (mientras se "
        "licita, reversiones, concesiones caducadas, transporte de viajeros, campañas)",
        LCSP,
        "Artículo 120",
        0.5,  # incremento sobre emergencia (0,1): total 0,6, sin cambios
        f"SELECT id, NULL, NULL FROM _cx WHERE tramitacion_code = '3' AND {_EMERG_IMPROPIA}",
    ),
    (
        "emergencia_dana_tardia",
        f"Emergencia de la DANA adjudicada más de {DIAS_DANA} días después del 29-10-2024",
        LCSP,
        "Artículo 120",
        0.45,  # incremento sobre emergencia (0,1): total 0,55, sin cambios
        f"""SELECT id, fecha_ref - DATE '{INICIO_DANA}', {DIAS_DANA} FROM _cx
            WHERE tramitacion_code = '3'
              -- EM6: el objeto, el motivo o REGCON nombran la DANA (no basta el municipio)
              AND dana_texto
              AND fecha_ref > DATE '{INICIO_DANA}' + {DIAS_DANA}
              -- EM7: otra DANA posterior («DANA Adam»): los días no cuentan desde el 29-10-2024
              AND NOT regexp_matches(texto, {_re(R.RE_OTRA_DANA)})
              -- EM4: licitación abierta o restringida con 3 o más ofertas: no es una emergencia
              AND NOT (procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
                       AND coalesce(n_ofertas_max, 0) >= 3)""",
    ),
    (
        "plazo_corto",
        "Plazo de presentación de ofertas inferior al mínimo legal (desde el primer anuncio "
        "de licitación)",
        LCSP,
        "Artículo 156 y 159",
        # Sin el +0,10 de la Sindicatura (p = 0,077 en la tabla actual).
        0.7,
        f"SELECT id, plazo, minimo FROM ({_PLAZO_SQL}) WHERE plazo < minimo - 1",
    ),
    (
        "plazo_corto_un_dia",
        "Plazo de presentación de ofertas un día inferior al mínimo legal (probable cómputo "
        "del día de publicación)",
        LCSP,
        "Artículo 156 y 159",
        # Sin el +0,10 de la Sindicatura: la coincidencia (7 de 7) no resiste la corrección
        # por comparaciones múltiples (revision_pesos_fable.md).
        0.4,
        f"SELECT id, plazo, minimo FROM ({_PLAZO_SQL}) WHERE plazo = minimo - 1",
    ),
    (
        "menor_cerca_umbral",
        "Contrato menor con importe en el 10 % inmediatamente inferior al umbral legal (sin "
        "emergencias; umbral del TRLCSP y de la DA 54.ª cuando corresponde)",
        LCSP,
        "Artículo 118",
        # Menor aislado (matiz C4): 0,4. La revisión anterior le daba 1 señal de 15, pero 14
        # se habían clasificado por defecto; revisados a fondo 30 nuevos, 13 son señal (9
        # claras y 4 moderadas: precisión ponderada 37 %; docs/analisis/revision_pesos_fable.md).
        # El acompañado suma el subindicador menor_cerca_umbral_acompanado (+0,35; total 0,75).
        # El reparto entre empresas (C4b) separa la muestra, pero la Sindicatura no lo confirma:
        # se muestra como informativo (revision_menores.md, C4b).
        0.4,
        # Un importe a 1 € del umbral es legal: peso bajo (revision_menores.md, C4).
        f"""SELECT id, importe_ref, umbral_menor FROM _cx
            WHERE feed = 'menores' AND tipo_contrato IN ('Obras', 'Servicios', 'Suministros')
              AND NOT emergencia_menor
              AND importe_ref >= {CERCA_UMBRAL} * umbral_menor AND importe_ref < umbral_menor""",
    ),
    (
        "menor_supera_umbral",
        "Contrato menor por importe superior al umbral legal (sin emergencias, errores de "
        "magnitud ni IVA incluido por error; umbral del TRLCSP y de la DA 54.ª)",
        LCSP,
        "Artículo 118",
        0.65,
        f"""SELECT id, importe_ref, umbral_menor FROM _cx
            WHERE feed = 'menores' AND tipo_contrato IN ('Obras', 'Servicios', 'Suministros')
              AND importe_ref > umbral_menor + 0.005
              AND NOT emergencia_menor                                     -- S1
              AND importe_ref < 10 * umbral_menor                          -- S2 magnitud
              AND NOT coalesce(importe_ref <= umbral_menor * 1.21 AND (    -- S3 IVA
                    (presupuesto_sin_iva > 0 AND importe_ref > presupuesto_sin_iva * 1.05
                     AND importe_ref <= presupuesto_con_iva * 1.005)
                    OR (abs(importe_adjudicacion_con_iva - importe_ref) < 0.01
                        AND presupuesto_con_iva / presupuesto_sin_iva > 1.05)), FALSE)
              AND NOT (tipo_contrato <> 'Obras' AND importe_ref < {MENOR_OBRAS}  -- S4
                       AND regexp_matches(coalesce(objeto, ''), {_re(R.RE_OBRA_INICIO)}))
              -- S8: adjudicado ≈ 10 o 100 veces el presupuesto (decimales o un cero de más)
              AND NOT coalesce(presupuesto_sin_iva > 0
                       AND (importe_ref / presupuesto_sin_iva BETWEEN 9.5 AND 10.5
                            OR importe_ref / presupuesto_sin_iva BETWEEN 95 AND 105), FALSE)
              -- S9: varios resultados sumados (ofertas o contratos agrupados)
              AND NOT coalesce(n_resultados > 1 AND presupuesto_sin_iva > 0
                               AND importe_ref > 1.5 * presupuesto_sin_iva, FALSE)
              -- S10: prórroga publicada como menor
              AND NOT regexp_matches(coalesce(objeto, ''), {_re(R.RE_PRORROGA)})""",
    ),
    (
        "menor_igual_umbral",
        "Contrato menor por importe exactamente igual al umbral legal (infracción formal)",
        LCSP,
        "Artículo 118",
        0.05,
        """SELECT id, importe_ref, umbral_menor FROM _cx
            WHERE feed = 'menores' AND tipo_contrato IN ('Obras', 'Servicios', 'Suministros')
              AND abs(importe_ref - umbral_menor) <= 0.005 AND NOT emergencia_menor""",
    ),
    (
        "fraccionamiento",
        "Menores del mismo órgano al mismo adjudicatario y tipo que en 12 meses superan el "
        "umbral (sin emergencias ni republicaciones; umbral del TRLCSP y de la DA 54.ª)",
        LCSP,
        "Artículo 99",
        # Revisión independiente (docs/analisis/revision_pesos_fable.md): 0,53–0,56 por fórmula.
        0.55,
        # Patrón débil por sí solo: un tercio son objetos distintos y un 20 % necesidades
        # recurrentes (revision_menores.md). La señal fuerte es fraccionamiento_concentrado.
        f"""SELECT id, max(acumulado), max(umbral) FROM (
              SELECT id, umbral, sum(importe) OVER w AS acumulado, count(*) OVER w AS n
              FROM ({_FRAC_FILAS_SQL})
              WINDOW w AS (PARTITION BY org, nif, tipo ORDER BY f
                           RANGE BETWEEN INTERVAL 365 DAYS PRECEDING AND CURRENT ROW))
            WHERE n >= 2 AND acumulado >= umbral
              -- F8: billetes, alojamientos y desplazamientos (objetos distintos)
              AND id NOT IN (SELECT id FROM _cx
                             WHERE regexp_matches(coalesce(objeto, ''), {_re(R.RE_VIAJES)}))
            GROUP BY id""",
    ),
    (
        "modificacion_excesiva",
        f"Modificaciones (sin prórrogas ni revisiones de precio) que suman más del "
        f"{MOD_LIMITE} % del importe adjudicado del contrato o del lote",
        LCSP,
        "Artículo 205",
        0.2,
        _MOD_SQL,
    ),
    (
        "prorroga_excesiva",
        f"Servicio o suministro cuya duración con prórrogas supera los "
        f"{M.LIMITE_MESES // 12} años más {M.CONTINUIDAD_MESES} meses de continuidad "
        "(al menos dos de tres estimaciones: duraciones, duración final e importes)",
        LCSP,
        "Artículo 29",
        0.4,
        M.sql_prorroga(),
    ),
]

# Subindicador que se calcula en Python (similitud de objetos): ver ``concentrado``.
FRACCIONAMIENTO_CONCENTRADO = (
    "fraccionamiento_concentrado",
    "Fraccionamiento concentrado: menores al mismo adjudicatario que alcanzan el umbral en 30 "
    "días, dos o más al 80 % del umbral en 12 meses, u objetos parecidos que lo alcanzan",
    LCSP,
    "Artículo 99",
    0.0,
)


# Subindicador del menor cerca del umbral con compañía (no cumple C4): en la muestra, 14 de
# 15 señales (docs/analisis/revision_pesos_fable.md). Incremento sobre el padre (0,4).
MENOR_CERCA_ACOMPANADO = (
    "menor_cerca_umbral_acompanado",
    "Menor cerca del umbral acompañado: el adjudicatario suma el umbral con otros menores "
    "del órgano en ±12 meses, objetos parecidos lo suman o el objeto es un tramo temporal",
    LCSP,
    "Artículo 118",
    0.35,
)
# Subindicador del menor aislado con reparto entre empresas (C4b, ``reparto``).
MENOR_CERCA_REPARTO = (
    "menor_cerca_umbral_reparto",
    "Menor cerca del umbral sin compañía del mismo adjudicatario, pero con menores de otras "
    "empresas de objeto parecido en la misma administración (±12 meses) que suman al menos "
    "su importe: posible reparto de una misma necesidad",
    LCSP,
    "Artículo 118",
    # En la muestra de 30 aislados, 11 señales de 17 con reparto y 2 de 13 sin él (con el
    # umbral elegido sobre esa muestra). En los contratos de la Sindicatura va al revés: 0
    # incidencias objetivo de 7 con reparto y 4 de 4 sin él. Informativo hasta tener más
    # etiquetas (revision_menores.md, C4b).
    0.0,
)
# Familia de los menores (cerca del umbral y fraccionamiento): sus pesos no se suman sin
# límite. Cerca del umbral + fraccionamiento tiene una precisión del 83 % (0,82 por
# fórmula), no la de 1,3 que daría la suma (revision_pesos_fable.md).
FAMILIA_MENORES = (
    "menor_cerca_umbral",
    "menor_cerca_umbral_acompanado",
    "menor_cerca_umbral_reparto",
    "fraccionamiento",
    "fraccionamiento_concentrado",
)
TOPE_FAMILIA_MENORES = 0.85


def _existe(con: duckdb.DuckDBPyConnection, tabla: str) -> bool:
    q = "SELECT count(*) FROM duckdb_tables() WHERE table_name = ?"
    return bool(con.execute(q, [tabla]).fetchone()[0])


# Columnas que añadieron las revisiones: si faltan (tablas de prueba), se crean vacías.
_COLUMNAS_OPCIONALES = {
    "contratos": {
        "sistema_contratacion_code": "VARCHAR", "motivo_resultado": "VARCHAR",
        "oferta_minima": "DOUBLE", "fecha_anuncio_licitacion": "DATE",
        "con_anuncio_previo": "BOOLEAN", "publicado_doue": "BOOLEAN",
        "resultado_desierto": "BOOLEAN", "sujeto_regulacion_armonizada": "VARCHAR",
        "cpv": "VARCHAR[]", "estado": "VARCHAR", "expediente": "VARCHAR",
        "updated": "TIMESTAMPTZ", "organo_dir3": "VARCHAR", "duracion_meses": "DOUBLE",
        "fechas_corregidas": "VARCHAR[]", "fecha_adjudicacion": "DATE",
        "fecha_formalizacion": "DATE", "tramitacion_code": "VARCHAR",
        "cpv_principal": "VARCHAR", "fecha_fin_ofertas_max": "DATE",
        "administracion": "VARCHAR",
    },
    "modificaciones": {
        "es_prorroga": "BOOLEAN", "es_revision_precios": "BOOLEAN", "id": "VARCHAR",
        "numero_contrato": "VARCHAR", "duracion_modificacion_meses": "DOUBLE", "nota": "VARCHAR",
        "duracion_final_meses": "DOUBLE",
    },
}  # fmt: skip


def _completar_columnas(con: duckdb.DuckDBPyConnection) -> None:
    for tabla, cols in _COLUMNAS_OPCIONALES.items():
        if not _existe(con, tabla):
            continue
        for col, tipo in cols.items():
            con.execute(f"ALTER TABLE {tabla} ADD COLUMN IF NOT EXISTS {col} {tipo}")


# Errores de datos que los indicadores descartan (tabla ``calidad_datos``, se publica en la
# metodología del portal): un contrato puede aparecer con varios tipos.
MAGNITUD_MENOR = 10  # S2 (revision_menores.md): un menor de 10 veces el umbral es un error
MAGNITUD_PRESUPUESTO = 9.5  # revision_sobre_presupuesto.md: casi siempre un cero de más
_CALIDAD_SQL = f"""
CREATE OR REPLACE TABLE calidad_datos AS
SELECT id AS contrato_id, 'Menor de más de {MAGNITUD_MENOR} veces el umbral' AS tipo,
       importe_ref / umbral_menor AS valor,
       'importe ' || round(importe_ref)::BIGINT || ' € con umbral ' || umbral_menor || ' €'
         AS detalle
FROM _cx
WHERE feed = 'menores' AND tipo_contrato IN ('Obras', 'Servicios', 'Suministros')
  AND importe_ref >= {MAGNITUD_MENOR} * umbral_menor
UNION ALL
SELECT id, 'Adjudicado {str(MAGNITUD_PRESUPUESTO).replace(".", ",")} veces el presupuesto o más',
       importe_adjudicacion_sin_iva / presupuesto_sin_iva,
       'adjudicado ' || round(importe_adjudicacion_sin_iva)::BIGINT || ' € sobre '
         || round(presupuesto_sin_iva)::BIGINT || ' € de presupuesto'
FROM _cx
WHERE feed = 'licitaciones' AND presupuesto_sin_iva > 0 AND coalesce(n_lotes, 0) <= 1
  AND importe_adjudicacion_sin_iva >= {MAGNITUD_PRESUPUESTO} * presupuesto_sin_iva
UNION ALL
SELECT id, 'Fecha imposible en origen', NULL,
       'fechas anuladas o corregidas: ' || array_to_string(fechas_corregidas, ', ')
FROM _cx WHERE len(fechas_corregidas) > 0
UNION ALL
SELECT id, 'Fin de ofertas antes del anuncio', fecha_fin_ofertas - fecha_anuncio_licitacion,
       'anuncio ' || fecha_anuncio_licitacion || ', fin de ofertas ' || fecha_fin_ofertas
FROM _cx WHERE feed = 'licitaciones' AND fecha_fin_ofertas < fecha_anuncio_licitacion
  AND coalesce(sistema_contratacion_code, '') NOT IN ('3', '4')  -- basados
UNION ALL
SELECT id, 'Adjudicación antes del anuncio', fecha_adjudicacion - fecha_anuncio_licitacion,
       'anuncio ' || fecha_anuncio_licitacion || ', adjudicación ' || fecha_adjudicacion
FROM _cx WHERE feed = 'licitaciones' AND fecha_adjudicacion < fecha_anuncio_licitacion
  AND coalesce(sistema_contratacion_code, '') NOT IN ('3', '4')  -- basados
UNION ALL
SELECT id, 'Formalización antes de la adjudicación', fecha_formalizacion - fecha_adjudicacion,
       'adjudicación ' || fecha_adjudicacion || ', formalización ' || fecha_formalizacion
FROM _cx WHERE fecha_formalizacion < fecha_adjudicacion - 1
"""


def build_calidad(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(_CALIDAD_SQL)


# Matices: reglas opcionales de las revisiones que no excluyen la alerta pero la explican
# (docs/analisis/revision_*.md). Una fila por contrato, indicador y regla cumplida. C4
# (menor aislado) compara objetos en Python (``aislados``); V4 (vinculadas no
# concentradas) lo calcula ``analysis.redes`` en la columna ``concentrado``.
_MATICES = [
    ("negociado_sin_publicidad", "NSP6",
     "Patrimonial, arrendamiento o licitación al alza: fuera de la LCSP",
     f"""tipo_contrato = 'Patrimonial' OR regexp_matches(coalesce(objeto, ''), {_re(R.RE_INMUEBLE)})
         OR regexp_matches(coalesce(objeto, ''), '{RE_AL_ALZA_SQL}', 'i')"""),
    ("negociado_sin_publicidad", "NSP7",
     "El motivo de adjudicación alega razones técnicas o exclusividad",
     f"regexp_matches(coalesce(motivo_resultado, ''), {_re(R.RE_MOTIVO_TECNICO)})"),
    ("negociado_sin_publicidad", "NSP8", "El objeto parece una prórroga de un contrato anterior",
     f"regexp_matches(coalesce(objeto, ''), {_re(R.RE_PRORROGA_OBJETO)})"),
    ("emergencia", "EM4",
     "Hubo licitación con 3 o más ofertas: la emergencia puede estar mal codificada",
     """procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
        AND coalesce(n_ofertas_max, 0) >= 3"""),
    ("oferta_sin_baja", "O5",
     "Suministro por precios unitarios o de consumo: el importe adjudicado es un techo",
     f"regexp_matches(coalesce(objeto, ''), {_re(R.RE_PRECIOS_UNITARIOS)})"),
    ("oferta_sin_baja", "O6",
     "Sin oferta mínima registrada: no se distingue un precio fijado de la falta de competencia",
     "oferta_minima IS NULL"),
    ("modificacion_excesiva", "M4", "Alguna modificación dice estar prevista en el pliego",
     f"""id IN (SELECT contrato_id FROM modificaciones
                WHERE regexp_matches(coalesce(nota, ''), {_re(R.RE_MOD_PREVISTA)})
                  AND NOT regexp_matches(coalesce(nota, ''), '(?i)no previst'))"""),
    ("modificacion_excesiva", "M5", "Contrato de emergencia o de la DANA",
     "coalesce(tramitacion_code = '3', FALSE) OR dana"),
    # Umbrales de gravedad de la reevaluación (docs/analisis/reevaluacion_contratos.md): no
    # quitan la alerta, la matizan.
    ("negociado_sin_publicidad", "NSP9",
     "Importe de contrato menor: podía adjudicarse directamente sin negociar",
     "importe_ref < CASE WHEN tipo_contrato = 'Obras' THEN 40000 ELSE 15000 END"),
    ("plazo_corto", "P9",
     "Valor estimado de contrato menor: podía adjudicarse sin licitación",
     """coalesce(nullif(valor_estimado, 0), presupuesto_sin_iva, 0)
        < CASE WHEN tipo_contrato = 'Obras' THEN 40000 ELSE 15000 END"""),
    ("plazo_corto_un_dia", "P9",
     "Valor estimado de contrato menor: podía adjudicarse sin licitación",
     """coalesce(nullif(valor_estimado, 0), presupuesto_sin_iva, 0)
        < CASE WHEN tipo_contrato = 'Obras' THEN 40000 ELSE 15000 END"""),
    ("menor_cerca_umbral", "C4",
     "Menor aislado: el adjudicatario no suma el umbral con otros menores del órgano en ±12 "
     "meses ni hay objetos parecidos que lo sumen; un importe junto al umbral es legal",
     "id IN (SELECT id FROM _c4_aislado)"),
    ("empresa_reciente_sin_concurrencia", "E6",
     "Contrato menor con tres o más ofertas registradas: hubo cierta concurrencia",
     "feed = 'menores' AND coalesce(n_ofertas_max, 0) >= 3"),
]  # fmt: skip


MATIZ_INFORMATIVO = "indicador informativo, no suma a la puntuación"
# Nombre corto de los indicadores que pueden quedar con peso 0 (para el matiz).
ETIQUETAS = {
    "empresa_reciente": "Empresa de menos de un año",
    "oferta_sin_baja": "Varias ofertas, sin rebaja",
    "fraccionamiento_concentrado": "Fraccionamiento concentrado",
}


def build_matices(con: duckdb.DuckDBPyConnection) -> None:
    """Tabla ``matices_contratos`` (contrato_id, indicador, regla, matiz)."""
    con.execute("CREATE TEMP TABLE IF NOT EXISTS _c4_aislado (id VARCHAR)")
    partes = [
        f"""SELECT c.id AS contrato_id, '{ind}' AS indicador, '{regla}' AS regla,
                   {R.sql(texto)} AS matiz
            FROM _cx c JOIN alertas_contratos a ON a.contrato_id = c.id AND a.indicador = '{ind}'
            WHERE {cond}"""
        for ind, regla, texto, cond in _MATICES
    ]
    # Indicadores con peso 0: la alerta se muestra, pero no suma a la puntuación.
    etiqueta = " ".join(f"WHEN '{k}' THEN {R.sql(v)}" for k, v in ETIQUETAS.items())
    partes.append(
        f"""SELECT a.contrato_id, a.indicador, 'INF',
                   CASE a.indicador {etiqueta} ELSE a.indicador END
                     || ': ' || {R.sql(MATIZ_INFORMATIVO)}
            FROM alertas_contratos a JOIN indicadores_def d USING (indicador)
            WHERE d.peso = 0"""
    )
    con.execute("CREATE OR REPLACE TABLE matices_contratos AS " + " UNION ALL ".join(partes))
    matiz_vinculadas(con)


MATIZ_V4 = (
    "Patrón débil: las compras del grupo no se concentran (ni 30 días, ni dos cerca del "
    "umbral, ni objetos parecidos); pueden ser objetos distintos o necesidades recurrentes"
)


def matiz_vinculadas(con: duckdb.DuckDBPyConnection) -> None:
    """Matiz V4 de ``fraccionamiento_vinculadas`` (columna ``concentrado`` de redes)."""
    con.execute(
        "DELETE FROM matices_contratos WHERE indicador = 'fraccionamiento_vinculadas' "
        "AND regla = 'V4'"
    )
    if (
        not _existe(con, "fraccionamiento_vinculadas")
        or not con.execute(
            """SELECT count(*) FROM duckdb_columns()
           WHERE table_name = 'fraccionamiento_vinculadas' AND column_name = 'concentrado'"""
        ).fetchall()[0][0]
    ):
        return
    con.execute(
        f"""INSERT INTO matices_contratos
            SELECT a.contrato_id, a.indicador, 'V4', {R.sql(MATIZ_V4)}
            FROM alertas_contratos a
            JOIN fraccionamiento_vinculadas f
              ON f.contrato_id = a.contrato_id AND f.fuente = 'placsp'
            WHERE a.indicador = 'fraccionamiento_vinculadas'
            GROUP BY a.contrato_id, a.indicador HAVING NOT bool_or(f.concentrado)"""
    )


def _contexto(con: duckdb.DuckDBPyConnection) -> None:
    """``_contexto``: marcas externas por contrato. REGCON (enlazado por la URL de PLACSP):
    contrato de la DANA o basado en un acuerdo marco; municipio afectado por la DANA."""
    partes = ["SELECT id, FALSE AS regcon_dana, FALSE AS regcon_acuerdo_marco, "
              "FALSE AS municipio_dana FROM contratos WHERE FALSE"]  # fmt: skip
    if _existe(con, "regcon"):
        partes.append(
            """SELECT c.id, bool_or(coalesce(r.dana, FALSE)),
                      bool_or(regexp_matches(coalesce(r.procedimiento, ''),
                                             '(?i)acuerdo marco|sistema din')), FALSE
               FROM contratos c JOIN regcon r ON r.url_placsp = c.link
               WHERE c.link IS NOT NULL GROUP BY c.id"""
        )
    if _existe(con, "municipios_dana"):
        partes.append(
            """SELECT id, FALSE, FALSE, TRUE FROM contratos
               WHERE codigo_ine IN (SELECT codigo_ine FROM municipios_dana)"""
        )
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _contexto AS
            SELECT id, bool_or(regcon_dana) AS regcon_dana,
                   bool_or(regcon_acuerdo_marco) AS regcon_acuerdo_marco,
                   bool_or(municipio_dana) AS municipio_dana
            FROM ({" UNION ALL ".join(partes)}) GROUP BY id"""
    )


# Fraccionamiento concentrado (F7 de revision_menores, opcional: se calcula como
# subindicador). Palabras vacías para comparar objetos.
SIM_OBJETO = 0.5  # Jaccard de palabras significativas: objetos «parecidos»
_STOP = set(
    """de del la las el los y e o u a al en con para por sin sobre per i amb dels les els
    d l un una uno unos unas contrato contracte menor menores contratacion contractacio
    servicio servicios servei serveis suministro suministros subministrament subministraments
    obra obras adquisicion adquisicio compra material materiales diverso diversos diversas
    varios varias otros cm expediente exp num n no ayuntamiento ajuntament municipal""".split()
)


def _tokens(objeto) -> frozenset[str]:
    import re
    import unicodedata

    if not isinstance(objeto, str):
        return frozenset()
    s = "".join(
        c for c in unicodedata.normalize("NFKD", objeto) if not unicodedata.combining(c)
    ).lower()
    return frozenset(w for w in re.findall(r"[a-z]{3,}", s) if w not in _STOP)


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def concentrado(filas: pd.DataFrame) -> set[str]:
    """Contratos que completan, en su ventana de órgano, adjudicatario y tipo: (a) dos o más
    menores que en 30 días alcanzan el umbral, (b) dos o más menores de al menos el 80 % del
    umbral en 12 meses, o (c) menores de objeto parecido (Jaccard ≥ ``SIM_OBJETO``) que en
    12 meses alcanzan el umbral. Separa el reparto de un mismo proyecto de la relación
    habitual con un proveedor (docs/analisis/revision_menores.md, F7)."""
    df = filas.assign(importe=filas["importe"].fillna(0.0)).sort_values(
        ["org", "nif", "tipo", "f", "id"]
    )
    out: set[str] = set()
    d365, d30 = np.timedelta64(365, "D"), np.timedelta64(30, "D")
    for _, g in df.groupby(["org", "nif", "tipo"], sort=False):
        if len(g) < 2 or g["importe"].sum() < g["umbral"].min():
            continue
        f = g["f"].to_numpy().astype("datetime64[D]")
        imp, um, ids = g["importe"].to_numpy(), g["umbral"].to_numpy(), g["id"].to_numpy()
        toks = [_tokens(o) for o in g["objeto"]]
        # Como RANGE en SQL, la ventana incluye los contratos de la misma fecha.
        hi_de = np.searchsorted(f, f, side="right") - 1
        lo = lo30 = 0
        for i in range(len(g)):
            hi = hi_de[i]
            while f[lo] < f[i] - d365:
                lo += 1
            while f[lo30] < f[i] - d30:
                lo30 += 1
            if hi > lo30 and imp[lo30 : hi + 1].sum() >= um[i]:
                out.add(ids[i])
                continue
            if (imp[lo : hi + 1] >= 0.8 * um[i]).sum() >= 2:
                out.add(ids[i])
                continue
            if hi == lo or imp[lo : hi + 1].sum() < um[i]:
                continue
            acc = imp[i]
            for j in range(lo, hi + 1):
                if j != i and _jaccard(toks[i], toks[j]) >= SIM_OBJETO:
                    acc += imp[j]
                    if acc >= um[i]:
                        out.add(ids[i])
                        break
    return out


# C4 de revision_menores (opcional): un menor cerca del umbral está «acompañado» si el mismo
# adjudicatario suma el umbral con otros menores del órgano y tipo en ±12 meses, si objetos
# parecidos del órgano lo suman, o si el objeto es un tramo temporal de un servicio continuo.
# Si no, es un menor aislado: un importe a 1 € del umbral es legal. Se muestra como matiz.
RE_FRACCION_TEMPORAL = (
    r"(?i)trimestre|durante \d+ mes|\bmes(?:es)? de\b|ejercicio 20\d\d|anualidad 20\d\d|"
    r"temporada 20\d\d|\bdel? \d{1,2}(?: de)? \w+ al \d{1,2}"
)


def aislados(filas: pd.DataFrame, ids: set[str]) -> set[str]:
    """Contratos de ``ids`` (alertas de ``menor_cerca_umbral``) sin compañía (C4)."""
    import re

    rt = re.compile(RE_FRACCION_TEMPORAL)
    df = filas.assign(importe=filas["importe"].fillna(0.0))
    df["f"] = pd.to_datetime(df["f"])
    out: set[str] = set()
    d365 = pd.Timedelta(days=365)
    alertas = df[df["id"].isin(ids)]
    por_org = dict(tuple(df.groupby(["org", "tipo"])))
    for _, a in alertas.iterrows():
        if rt.search(a["objeto"] if isinstance(a["objeto"], str) else ""):
            continue
        v = por_org[(a["org"], a["tipo"])]
        v = v[(v["f"] >= a["f"] - d365) & (v["f"] <= a["f"] + d365)]
        if v.loc[v["nif"] == a["nif"], "importe"].sum() >= a["umbral"]:
            continue
        t0 = _tokens(a["objeto"])
        sim = v[[_jaccard(t0, _tokens(o)) >= SIM_OBJETO for o in v["objeto"]]]
        if len(sim) >= 2 and sim["importe"].sum() >= a["umbral"]:
            continue
        out.add(a["id"])
    return out


# C4b (revision_pesos/12, 30 aislados revisados a fondo): la mayoría de las señales entre los
# aislados eran repartos de una misma necesidad entre varias empresas o encadenamientos que
# C4 no ve, porque solo mira al mismo adjudicatario y al mismo órgano con palabras idénticas.
# Un aislado «con reparto» tiene, en la misma administración y tipo y en ±12 meses, menores de
# OTRAS empresas con objeto parecido (coseno TF-IDF de n-gramas de 4-5 caracteres ≥
# ``SIM_REPARTO``: tolera plurales, flexiones y castellano/valenciano) que suman al menos su
# propio importe. En la muestra: 11 señales de 17 con reparto y 2 de 13 sin él.
SIM_REPARTO = 0.3
CRITERIOS_SUBJ_MIN = 0.5  # art. 146.2.a LCSP: más peso que los automáticos
# Cuota de juicio de valor por lote: los criterios sin lote (del expediente) se suman a los de
# cada lote, y no cuentan como subjetivos los que la descripción declara automáticos
# (errores de codificación vistos en la revisión manual).
_CRITERIOS_SUBJ_SQL = f"""
    WITH c AS (
        SELECT contrato_id, lote, peso,
               tipo = 'SUBJ' AND NOT regexp_matches(lower(coalesce(descripcion, '')),
                   'autom[aá]tic|f[oó]rmula|precio|econ[oó]mic|baja|experiencia|titulaci'
                   '|doctorad') AS subj,
               tipo IS NULL AS sin_tipo
        FROM criterios_adjudicacion WHERE peso > 0),
    lotes AS (SELECT DISTINCT contrato_id, lote FROM c WHERE lote IS NOT NULL),
    por_lote AS (
        SELECT l.contrato_id, l.lote, c.peso, c.subj, c.sin_tipo
        FROM lotes l JOIN c ON c.contrato_id = l.contrato_id
                           AND (c.lote = l.lote OR c.lote IS NULL)
        UNION ALL
        SELECT contrato_id, NULL, peso, subj, sin_tipo FROM c
        WHERE contrato_id NOT IN (SELECT contrato_id FROM lotes)),
    cuotas AS (
        SELECT contrato_id, lote, sum(peso) FILTER (WHERE subj) / sum(peso) AS cuota
        FROM por_lote GROUP BY ALL
        -- pesos que no suman 100 (± 5): criterios incompletos en la sindicación
        HAVING NOT bool_or(sin_tipo) AND sum(peso) BETWEEN 95 AND 105)
    SELECT contrato_id, max(cuota), {CRITERIOS_SUBJ_MIN} FROM cuotas
    WHERE cuota > {CRITERIOS_SUBJ_MIN} GROUP BY contrato_id"""


def _normaliza_objeto(s) -> str:
    import unicodedata

    if not isinstance(s, str):
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    ).lower()


def reparto(filas: pd.DataFrame, ids: set[str]) -> set[str]:
    """Contratos de ``ids`` (menores aislados) con menores parecidos de otras empresas en la
    misma administración y tipo (±12 meses) que suman al menos su importe (C4b)."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    if not ids or filas.empty:
        return set()
    df = filas.assign(importe=filas["importe"].fillna(0.0)).reset_index(drop=True)
    df["f"] = pd.to_datetime(df["f"])
    df["adm"] = df["adm"].fillna(df["org"].astype(str))
    grupos = set(map(tuple, df.loc[df["id"].isin(ids), ["adm", "tipo"]].to_numpy()))
    df = df[[(a, t) in grupos for a, t in zip(df["adm"], df["tipo"], strict=True)]]
    df = df.reset_index(drop=True)
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(4, 5), sublinear_tf=True,
                          preprocessor=_normaliza_objeto)  # fmt: skip
    x = vec.fit_transform(df["objeto"].fillna(""))
    out: set[str] = set()
    d365 = pd.Timedelta(days=365)
    for _, g in df.groupby(["adm", "tipo"], sort=False):
        alertas = g[g["id"].isin(ids)]
        if alertas.empty or len(g) < 2:
            continue
        xg = x[g.index.to_numpy()]
        for i, a in alertas.iterrows():
            v = (xg @ x[i].T).toarray().ravel()
            m = ((g["nif"] != a["nif"]) & ((g["f"] - a["f"]).abs() <= d365)
                 & (v >= SIM_REPARTO)).to_numpy()  # fmt: skip
            if m.any() and g["importe"].to_numpy()[m].sum() >= a["importe"]:
                out.add(a["id"])
    return out


def _insertar(con, cod, desc, norma, art, peso, sql) -> None:
    """Registra el indicador y sus alertas: una fila por contrato (si el SQL devuelve varias,
    p. ej. una por adjudicatario, se conserva el valor máximo)."""
    con.execute("DELETE FROM indicadores_def WHERE indicador = ?", [cod])
    con.execute("INSERT INTO indicadores_def VALUES (?, ?, ?, ?, ?)", [cod, desc, norma, art, peso])
    con.execute(
        f"""INSERT INTO alertas_contratos
            SELECT t.c0, '{cod}', max(t.c1::DOUBLE), max(t.c2::DOUBLE)
            FROM ({sql}) AS t(c0, c1, c2) WHERE t.c0 IS NOT NULL GROUP BY t.c0"""
    )


def build(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """CREATE OR REPLACE TABLE indicadores_def (
             indicador VARCHAR PRIMARY KEY, descripcion VARCHAR, norma VARCHAR,
             articulo VARCHAR, peso DOUBLE)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE alertas_contratos (
             contrato_id VARCHAR, indicador VARCHAR, valor DOUBLE, umbral DOUBLE)"""
    )
    _completar_columnas(con)
    _contexto(con)
    for stmt in con.extract_statements(_MACROS_SQL):
        con.execute(stmt)
    con.execute(_CX_SQL)
    con.execute("CREATE OR REPLACE TEMP TABLE _festivos (fecha DATE)")
    con.executemany("INSERT INTO _festivos VALUES (?)", [[f] for f in festivos.fechas()])
    M.build_lotes(con)
    indicadores = list(INDICADORES)
    if _existe(con, "cruce_empresas"):
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        indicadores.append(
            (
                "empresa_reciente",
                "Adjudicatario constituido menos de un año antes de la adjudicación "
                "(cruce con el BORME por denominación, con el NIF verificado; sin "
                "compraventas, concesiones ni préstamos)",
                LCSP,
                "Artículo 65",
                0.0,
                empresas.sql_contratos(),
            )
        )
        indicadores.append(
            (
                "empresa_reciente_sin_concurrencia",
                f"Empresa constituida menos de un año antes que obtiene sin concurrencia "
                f"(negociado, una sola oferta o menores) {MATERIALIDAD:_} € o más del mismo "
                "órgano en su primer año".replace("_", "."),
                LCSP,
                "Artículo 65",
                0.6,
                empresas.sql_contratos(sin_concurrencia=MATERIALIDAD),
            )
        )
    if _existe(con, "criterios_adjudicacion"):
        indicadores += [
            (
                "criterios_subjetivos",
                f"Licitación en la que los criterios de juicio de valor pesan más del "
                f"{CRITERIOS_SUBJ_MIN:.0%} del total (en algún lote): la adjudicación depende "
                "sobre todo de la valoración técnica, que la ley encarga a un comité de "
                "expertos. Solo expedientes con el tipo de criterio informado (desde 2022)",
                LCSP,
                "Artículo 146.2",
                # 7 señales de 30 (23 %; cota prudente 0,05): informativo
                # (reevaluacion_contratos.md, criterios de juicio de valor)
                0.0,
                _CRITERIOS_SUBJ_SQL,
            ),
            (
                "criterios_subjetivos_depurado",
                "Criterios de juicio de valor mayoritarios fuera de los casos en que es "
                "habitual: sin negociados sin publicidad, concursos de proyectos ni contratos "
                "patrimoniales, privados o administrativos especiales",
                LCSP,
                "Artículo 146.2",
                # 7 señales de 15 en la muestra depurada (47 %); muestra nueva de 45: 41 %
                # (Wilson 27-58 %): cota prudente 0,25. Que el adjudicatario repita en el
                # órgano no separa (43 % frente a 40 %): sin subindicador
                # (reevaluacion_contratos.md, «Validación: adjudicatario que repite»).
                # Segunda revisión a ciegas: 20-30 %, kappa 0,44. Doble revisión ciega de 30
                # casos nuevos: 6 señales para los dos revisores (20 %, kappa 0,79), 5 datos
                # mal codificados (excluidos arriba): ~24 % -> 0,15
                # (segunda_revision_ciega.md, «Doble revisión ciega»)
                0.15,
                f"""SELECT s.* FROM ({_CRITERIOS_SUBJ_SQL}) s(contrato_id, cuota, umbral)
                    JOIN _cx c ON c.id = s.contrato_id
                    WHERE coalesce(c.procedimiento, '') NOT IN
                            ('Negociado sin publicidad', 'Concurso de proyectos')
                      AND coalesce(c.tipo_contrato, '') NOT IN
                            ('Patrimonial', 'Privado', 'Administrativo especial')""",
            ),
        ]
    for cod, desc, norma, art, peso, sql in indicadores:
        _insertar(con, cod, desc, norma, art, peso, sql)
    # Subindicador de fraccionamiento concentrado (similitud de objetos en Python).
    filas = con.sql(_FRAC_FILAS_SQL).df()
    frac = {r[0] for r in con.execute(
        "SELECT contrato_id FROM alertas_contratos WHERE indicador = 'fraccionamiento'"
    ).fetchall()}  # fmt: skip
    ids = sorted(concentrado(filas) & frac)
    con.register("_conc", pd.DataFrame({"id": pd.Series(ids, dtype="string")}))
    _insertar(
        con,
        *FRACCIONAMIENTO_CONCENTRADO,
        """SELECT a.contrato_id, a.valor, a.umbral
           FROM alertas_contratos a JOIN _conc c ON c.id = a.contrato_id
           WHERE a.indicador = 'fraccionamiento'""",
    )
    con.unregister("_conc")

    # C4: menores cerca del umbral sin compañía (matiz).
    cerca = {r[0] for r in con.execute(
        "SELECT contrato_id FROM alertas_contratos WHERE indicador = 'menor_cerca_umbral'"
    ).fetchall()}  # fmt: skip
    ais0 = aislados(filas, cerca)
    rep = sorted(reparto(filas, ais0))
    ais = sorted(ais0 - set(rep))
    con.register("_ais", pd.DataFrame({"id": pd.Series(ais, dtype="string")}))
    con.execute("CREATE OR REPLACE TEMP TABLE _c4_aislado AS SELECT id FROM _ais")
    con.unregister("_ais")
    # Subindicador: el menor cerca del umbral evaluado por C4 que no está aislado.
    evaluados = sorted((set(filas["id"]) & cerca) - ais0)
    con.register("_ev", pd.DataFrame({"id": pd.Series(evaluados, dtype="string")}))
    _insertar(
        con,
        *MENOR_CERCA_ACOMPANADO,
        """SELECT a.contrato_id, a.valor, a.umbral
           FROM alertas_contratos a JOIN _ev e ON e.id = a.contrato_id
           WHERE a.indicador = 'menor_cerca_umbral'""",
    )
    con.unregister("_ev")
    # Subindicador: el aislado con reparto entre empresas (C4b).
    con.register("_rep", pd.DataFrame({"id": pd.Series(rep, dtype="string")}))
    _insertar(
        con,
        *MENOR_CERCA_REPARTO,
        """SELECT a.contrato_id, a.valor, a.umbral
           FROM alertas_contratos a JOIN _rep r ON r.id = a.contrato_id
           WHERE a.indicador = 'menor_cerca_umbral'""",
    )
    con.unregister("_rep")

    # Fraccionamiento entre empresas vinculadas (``analysis.redes``): si la tabla ya existe,
    # sus alertas de PLACSP entran en la puntuación; redes las actualiza al recalcularla.
    if _existe(con, "fraccionamiento_vinculadas"):
        _insertar(con, *FRACCIONAMIENTO_VINCULADAS, _VINCULADAS_SQL)

    build_calidad(con)
    build_matices(con)
    build_puntuacion(con)


# Fraccionamiento entre empresas del mismo grupo (tabla de ``analysis.redes``): reevaluación,
# 58 % de precisión (peso 0,55).
FRACCIONAMIENTO_VINCULADAS = (
    "fraccionamiento_vinculadas",
    "Menores del mismo órgano y tipo a empresas del mismo grupo (cargos de control comunes en "
    "el BORME) que juntas superan el umbral en 12 meses aunque ninguna por separado lo haga",
    LCSP,
    "Artículo 99",
    0.55,
)
_VINCULADAS_SQL = """SELECT contrato_id, acumulado_grupo, umbral FROM fraccionamiento_vinculadas
                     WHERE fuente = 'placsp'"""


def actualizar_vinculadas(con: duckdb.DuckDBPyConnection) -> None:
    """Recalcula las alertas de ``fraccionamiento_vinculadas`` y la puntuación (tras
    ``analysis.redes``)."""
    con.execute(
        "DELETE FROM alertas_contratos WHERE indicador = ?", [FRACCIONAMIENTO_VINCULADAS[0]]
    )
    _insertar(con, *FRACCIONAMIENTO_VINCULADAS, _VINCULADAS_SQL)
    if _existe(con, "matices_contratos"):
        matiz_vinculadas(con)
    build_puntuacion(con)


def build_puntuacion(con: duckdb.DuckDBPyConnection) -> None:
    """``riesgo_contratos`` (suma de pesos por contrato) y ``alertas_organos``."""
    estudio = P["estudio"]["inicio"]
    fam = ", ".join(f"'{i}'" for i in FAMILIA_MENORES)
    # Puntuación por contrato: suma de pesos de sus indicadores (distintos), con la familia
    # de los menores limitada a TOPE_FAMILIA_MENORES.
    con.execute(
        f"""CREATE OR REPLACE TABLE riesgo_contratos AS
            SELECT c.id AS contrato_id, c.feed, c.organo_id, c.organo_nombre, c.ambito,
                   c.provincia, c.codigo_ine, c.objeto, c.tipo_contrato, c.procedimiento,
                   c.importe_adjudicacion_sin_iva, c.fecha_ref, c.link,
                   CASE WHEN c.fecha_ref >= DATE '{estudio}' THEN 'estudio' ELSE 'linea_base'
                   END AS periodo,
                   coalesce(sum(d.peso) FILTER (WHERE a.indicador NOT IN ({fam})), 0)
                     + least(coalesce(sum(d.peso) FILTER (WHERE a.indicador IN ({fam})), 0),
                             {TOPE_FAMILIA_MENORES}) AS puntuacion,
                   list(DISTINCT a.indicador ORDER BY a.indicador)
                     FILTER (WHERE a.indicador IS NOT NULL) AS indicadores
            FROM contratos c
            LEFT JOIN (SELECT DISTINCT contrato_id, indicador FROM alertas_contratos) a
                   ON a.contrato_id = c.id
            LEFT JOIN indicadores_def d USING (indicador)
            WHERE c.fecha_ref BETWEEN DATE '{P["linea_base"]["inicio"]}' AND current_date
            GROUP BY ALL"""
    )

    # Recalcular cocientes y cuotas en cada conjunto de expedientes. En el año
    # de cambio de periodo se puede consultar el año entero o solo una de sus partes.
    repartir_importes(con)
    con.execute(
        """CREATE OR REPLACE TABLE alertas_organos_filtros AS
        WITH r AS (
            SELECT x.contrato_id, x.feed, x.organo_id, x.organo_nombre, x.ambito,
                   x.provincia, x.codigo_ine, x.importe_adjudicacion_sin_iva, x.puntuacion,
                   x.indicadores IS NOT NULL AS alerta, f.periodo, f.anio
            FROM riesgo_contratos x,
                 LATERAL (VALUES (x.periodo,0), ('todos',0),
                                 (x.periodo,year(x.fecha_ref)), ('todos',year(x.fecha_ref)))
                   AS f(periodo,anio)
        ), lic AS (
            -- Excluir contratos basados en acuerdos marco o SDA de las tasas de oferta única.
            SELECT r.organo_id,r.ambito,r.periodo,r.anio,
                   count(*) FILTER (WHERE c.n_ofertas_max IS NOT NULL) AS n_competitivos,
                   count(*) FILTER (WHERE c.n_ofertas_max=1) AS n_oferta_unica
            FROM r JOIN contratos c ON c.id = r.contrato_id
            WHERE coalesce(c.sistema_contratacion_code, '') NOT IN ('3', '4')
              AND c.procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
            GROUP BY ALL),
        imp AS (
            SELECT r.organo_id,r.ambito,r.periodo,r.anio,a.nif,sum(a.importe) AS importe
            FROM r JOIN _reparto a ON a.contrato_id=r.contrato_id
            WHERE a.importe>0 AND a.nif IS NOT NULL
              AND right(a.nif,8) NOT IN ('00000000','99999999')
            GROUP BY ALL),
        cuotas AS (
            SELECT organo_id,ambito,periodo,anio,importe,
                   importe / sum(importe) OVER (PARTITION BY organo_id,ambito,periodo,anio)
                     AS cuota
            FROM imp),
        conc AS (
            SELECT organo_id,ambito,periodo,anio,count(*) AS n_adjudicatarios,
                   sum(cuota * cuota) AS hhi, max(cuota) AS cuota_mayor,
                   sum(importe) AS atribuido
            FROM cuotas GROUP BY ALL),
        base AS (
            SELECT organo_id,mode(organo_nombre ORDER BY organo_nombre) AS organo_nombre,
                   ambito,mode(provincia ORDER BY provincia) AS provincia,
                   mode(codigo_ine ORDER BY codigo_ine) AS codigo_ine,periodo,anio,
                   count(*) AS n_contratos,
                   count(*) FILTER (WHERE feed = 'menores') AS n_menores,
                   sum(coalesce(importe_adjudicacion_sin_iva, 0)) AS importe,
                   sum(importe_adjudicacion_sin_iva)
                     FILTER (WHERE importe_adjudicacion_sin_iva>0) AS positivo,
                   sum(CASE WHEN feed='menores' THEN coalesce(importe_adjudicacion_sin_iva,0)
                            ELSE 0 END) AS importe_menores,
                   avg(puntuacion) AS puntuacion_media,
                   count(*) FILTER (WHERE alerta) AS n_con_alertas
            FROM r GROUP BY ALL)
        SELECT b.* EXCLUDE(positivo),
               coalesce(l.n_competitivos,0) AS n_competitivos,
               coalesce(l.n_oferta_unica,0) AS n_oferta_unica,
               l.n_oferta_unica / nullif(l.n_competitivos, 0) AS tasa_oferta_unica,
               b.importe_menores / nullif(b.importe, 0) AS cuota_menores,
               c.n_adjudicatarios,c.hhi,c.cuota_mayor,
               coalesce(c.atribuido,0) / b.positivo AS cobertura_importe
        FROM base b
        LEFT JOIN lic l USING (organo_id,ambito,periodo,anio)
        LEFT JOIN conc c USING (organo_id,ambito,periodo,anio)"""
    )
    con.execute("""
        CREATE OR REPLACE TABLE alertas_organos AS
        SELECT * EXCLUDE(anio) FROM alertas_organos_filtros
        WHERE anio=0 AND periodo<>'todos'
    """)
