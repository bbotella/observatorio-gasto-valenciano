# Revisión de los indicadores de subvenciones (BDNS)

- **Código:** `analysis/revision_subvenciones.py`. Se ejecuta con `uv run python -m analysis.revision_subvenciones`.
- **Salida** (en `data/raw/revisiones/`, fuera de git): `subvenciones_muestra.csv`, con las 270 concesiones de la muestra, su clase, causa, nota, evidencia (rasgos) y las reglas que las descartan. Las personas físicas van sin nombre ni NIF.
- **Tests:** `tests/test_revision_subvenciones.py`.

Indicadores revisados: `directa_no_nominativa`, `beneficiario_recurrente_directa`, `publicacion_tardia`, `beneficiario_tambien_contratista` (en `analysis/indicadores/subvenciones.py`), `empresa_reciente_subvencion` y `entidad_reciente_subvencion` (en `analysis/indicadores/empresas.py`).

## Resumen

**Casi ninguna alerta de subvenciones es, por sí sola, un indicio.** Las causas dominantes son tres:

- **El beneficiario es una persona física o una entidad pública.** Las transferencias a universidades y ayuntamientos y las ayudas individuales regladas suman más de dos tercios de las alertas de `directa_no_nominativa` (37,5 % personas físicas, 28,7 % entes públicos) y de `publicacion_tardia` (23 % y 23 %).
- **La concesión directa forma parte de una línea reglada**, aprobada por decreto u orden con decenas o cientos de beneficiarios, o es una nominativa del presupuesto que la marca `nominativa` no detecta.
- **Los registros de entidades no dan la fecha de constitución.** En `entidad_reciente_subvencion`, el 43 % de las alertas son ONG y fundaciones que existían desde hace años y solo se inscribieron (o inscribieron una delegación) en el registro autonómico.

**Señales plausibles estimadas:** las proporciones de la muestra, extrapoladas, son estas:

| Indicador | Alertas | Señal plausible | Legítimo explicable | Artefacto de datos | Indeterminado |
|---|---:|---:|---:|---:|---:|
| `directa_no_nominativa` | 67.191 | 6,0 % (1,6–20,1) | 76,0 % | 7,6 % | 10,4 % |
| `beneficiario_recurrente_directa` | 26.552 | 0 de 45 (0–11 %) | 97,0 % | 3,0 % | — |
| `publicacion_tardia` | 43.898 | 0 de 45 (0–11 %) | 77,6 % | 16,1 % | 6,3 % |
| `beneficiario_tambien_contratista` | 6.651 | 23,8 % (12,9–39,6) | 70,8 % | — | 5,5 % |
| `empresa_reciente_subvencion` | 2.710 | 0,1 % (0–11,4) | 94,1 % | 5,8 % | — |
| `entidad_reciente_subvencion` | 329 | 8,2 % (2,8–21,6) | 55,5 % | 36,3 % | — |

Entre paréntesis va el IC 95 %. Para las clases sin casos, el intervalo es el de Wilson con 0 casos sobre el tamaño efectivo.

**Con las reglas propuestas, las alertas bajan de 147.331 a 12.850** (un 91 % menos). Ninguna regla quita una señal plausible de la muestra.

| Indicador | Alertas | Quedan | Importe que queda |
|---|---:|---:|---:|
| `directa_no_nominativa` | 67.191 | 8.423 | 700 M€ (de 10.728) |
| `beneficiario_recurrente_directa` | 26.552 | 1.235 | 108 M€ (de 8.499) |
| `publicacion_tardia` | 43.898 | 1.330 | 73 M€ (de 1.398) |
| `beneficiario_tambien_contratista` | 6.651 | 1.809 | 373 M€ (de 6.929) |
| `empresa_reciente_subvencion` | 2.710 | 21 | 16,5 M€ (de 48,6) |
| `entidad_reciente_subvencion` | 329 | 32 | 6,3 M€ (de 18,1) |

**Errores de datos y de diseño (ver la sección final):**
- la marca `nominativa` de `ingest/bdns.py` solo lee el tipo y la descripción;
- `beneficiario_recurrente_directa` cuenta las nominativas anuales y mezcla órganos sin `nivel3`;
- `beneficiario_tambien_contratista` trata a toda la Generalitat como una sola administración;
- `entidad_reciente_subvencion` usa la fecha de inscripción como si fuera la de constitución;
- 5.796 concesiones en concurrencia tienen fecha anterior al alta de su convocatoria;
- hay 13 concesiones (130 M€) que son pagos de contratos registrados como subvención.

## Método

### Universo y rasgos

El universo son las 147.331 filas de `alertas_subvenciones` de los seis indicadores, unidas a `subvenciones`, `convocatorias` (título, descripción, bases reguladoras y fecha de alta de la convocatoria en la BDNS), `adjudicaciones` y `contratos`, `cruce_empresas` (BORME) y `cruce_sociales` (registros autonómicos).

Para cada alerta se calculan estos rasgos:

- **Tipo de beneficiario:**
  - `persona_fisica`;
  - `b_publica`: NIF P o S, NIF Q que no sea corporación de derecho público, o nombre de administración, universidad, consorcio, mancomunidad o empresa pública (VAERSA, Circuito del Motor, FGV…);
  - `b_corporacion`: colegios profesionales, cámaras, Cruz Roja, cofradías y regantes.
- **Texto de la convocatoria**, sin tildes, sobre tipo, título, descripción y bases reguladoras:
  - `t_nominativa`: «nominativ», «nominal», «nominad»…;
  - `t_presupuesto`: bases = ley de presupuestos de la Generalitat, bases de ejecución o presupuesto municipal;
  - `t_ley`: prevista en ley (Fondo de Cooperación Municipal, grupos políticos (art. 73.3 LBRL), justicia gratuita);
  - `t_contrato`: pago de un contrato (compensación a la concesionaria, liquidación o prórroga);
  - `t_emprende`: creación de empresas, empleo o jóvenes agricultores.
- **Programa:**
  - `n_conv`: concesiones de la convocatoria;
  - `financiero`: el instrumento es préstamo o garantía;
  - `lote_n` y `lote_meses`: altas del mismo órgano en la BDNS el mismo día, y meses de concesión que abarcan.
- **Recurrencia:**
  - concesiones del grupo (órgano, NIF, periodo);
  - `grp_max_anio`: máximo de concesiones del grupo en un mismo año natural.
- **Contratos del beneficiario con la misma administración:** número, importe, menores, órgano y objeto del mayor contrato, enlace PLACSP.
- **Antigüedad del beneficiario:**
  - fecha de constitución (BORME) o de inscripción (registro autonómico);
  - `nif_primera`: primera concesión o contrato del NIF;
  - `nif_anio`: año aproximado de asignación del NIF (ver el apartado siguiente).

### Antigüedad del NIF

**Desde 2019, la AEAT asigna los NIF de personas jurídicas en bloques de dos dígitos** (posiciones 2 y 3) que ya no indican la provincia y avanzan en el tiempo:
- el bloque 40 se usó en 2019–2020;
- el 56, en 2023–2024;
- el 75, en 2024–2025;
- el 26, en 2026.

**Calibración.** El año de cada prefijo de 4 dígitos se calibra con las 9.693 sociedades cuya constitución da el BORME (2019 en adelante): 873 prefijos con al menos 3 sociedades.

**Interpretación.** Un NIF de un bloque que no aparece desde 2019 (por ejemplo, G46…, G96…, G8…) es anterior a 2019.

**Utilidad.** Esto permite comprobar, sin red, si una entidad «inscrita hace menos de un año» existía antes. En la muestra, el bloque coincide con la fecha del BORME o del registro en todos los casos coherentes.

### Muestreo

Se toman **45 concesiones por indicador**, 270 en total:
- **Certeza:** las 8 de mayor importe de cada indicador entran con certeza (peso 1).
- **Estratos:** las 37 restantes se reparten de forma proporcional entre los estratos ámbito (autonómica, local, otros) × importe (sobre o bajo la mediana del indicador) × año (2022-23, 2024, 2025-26). Cada estrato no vacío recibe al menos una.
- **Selección:** dentro de cada estrato, aleatoria con la semilla `20261211`.
- **Pesos:** cada concesión pesa lo que su estrato en el universo dividido entre las muestreadas.
- **Intervalos de confianza:** Wilson sobre el tamaño efectivo de Kish (30–37 por indicador).

Al pesar 1, las 8 concesiones con certeza apenas cuentan en la extrapolación. Por eso **las causas ligadas a un rasgo se cuantifican mejor con el censo de las reglas** (tabla de reglas) que con la muestra.

### Clasificación

`clasificar()` propone una clase y una causa a partir de los rasgos. Después se leyó cada caso: título, bases, beneficiario, contratos y registro. Las 14 correcciones están en `MANUAL`, con su nota. La clasificación revisada coincide con la sugerida en el 94,8 % de los casos (entre el 91 % y el 98 % según el indicador).

Las clases son las del encargo:
- **`señal_plausible`:** el patrón es real y merece revisión humana;
- **`legitimo_explicable`:** el patrón es real, pero tiene una explicación normal y conocida;
- **`artefacto_datos`:** el patrón se debe a un error o una particularidad de la fuente o del cálculo;
- **`indeterminado`:** con los datos disponibles no se puede decidir.

Un criterio común: **una directa a una entidad privada sin rastro de nominativa, ley o línea reglada es `señal_plausible` desde 15.000 €** (umbral `UMBRAL_SINGULAR`). Por debajo de esa cantidad se clasifica como `indeterminado`: suele ser una nominativa municipal cuyo anexo presupuestario no tenemos.

## Causas por indicador

### `directa_no_nominativa` (67.191 alertas)

Las dos columnas de la derecha no miden lo mismo:
- **Muestra (extrapolación):** proporción en la muestra, con su IC 95 %;
- **Censo (`clasificar`):** clasificación automática de las 67.191 alertas.

| Causa | Clase | n | Muestra (extrapolación) | Censo (`clasificar`) |
|---|---|---:|---|---:|
| `persona_fisica` | legítimo | 14 | 40,8 % (25,4–58,2) | 25.183 (37,5 %) |
| `entidad_publica` | legítimo | 11 | 6,3 % (1,7–20,6) | 19.291 (28,7 %; 8.445 M€) |
| `linea_reglada` | legítimo | 8 | 19,2 % (9,0–36,1) | 6.678 (9,9 %) |
| `nominativa_no_detectada` | artefacto | 3 | 7,6 % (2,3–22,3) | 4.075 (6,1 %) |
| `instrumento_financiero` | legítimo | 3 | 9,7 % (3,4–25,0) | 2.416 (3,6 %) |
| `prevista_en_ley` | legítimo | 0 | — | 1.112 (1,7 %) |
| `pago_de_contrato` | artefacto | 0 | — | 13 (130 M€) |
| `directa_singular` (≥ 15.000 €, sin rastro de nominativa) | **señal** | 2 | 6,0 % (1,6–20,1) | 3.332 (5,0 %; 678 M€) |
| `directa_singular` (< 15.000 € o no verificable) | indeterminado | 4 | 10,4 % (3,7–25,8) | 5.091 (7,6 %) |

Notas sobre las causas:

- **Nominativas no detectadas.** La marca `nominativa` (`ingest/bdns.py:207`) busca «nominativ» solo en el tipo y la descripción. No lee las bases reguladoras ni contempla grafías como «NÓMINATIVA», «NOMINAIVA» o «nominal». Entre las alertas hay:
  - 2.725 directas autonómicas, sobre todo con la **ley de presupuestos de la Generalitat** como bases (art. 22.2.a LGS);
  - 3.138 locales, con las **bases de ejecución o el presupuesto municipal** como bases, o con «nominativa» en ellas.
- **Líneas regladas.** Son decretos del Consell de bases para la concesión directa, con decenas o cientos de beneficiarios. Por ejemplo:
  - centros especiales de empleo: Decretos 44/2022, 227/2022 y 54/2024, unas 240 concesiones cada uno;
  - fondos operativos de las organizaciones de productores de frutas y hortalizas;
  - ayudas DANA;
  - programa IMSERSO hotelero.

  Son concesiones directas del art. 22.2.c, pero con bases publicadas y muchos beneficiarios, no concesiones singulares.
- **Instrumentos financieros.** Préstamos del IVF y aportaciones al fondo de provisiones de AFIN SGR (garantías de 90 € a 3.000 €).

### `beneficiario_recurrente_directa` (26.552)

| Causa | Clase | n | Muestra | Censo |
|---|---|---:|---|---:|
| `entidad_publica` | legítimo | 23 | 45,6 % (29,4–62,7) | 11.602 (43,7 %; 7.203 M€) |
| `concesion_anual` (≤ 2 en el mismo año) | legítimo | 15 | 33,7 % (19,6–51,4) | 9.150 (34,5 %) |
| `linea_reglada` | legítimo | 4 | 12,2 % (4,7–28,1) | 3.333 (12,6 %) |
| `prevista_en_ley` | legítimo | 0 | — | 1.224 (4,6 %) |
| `nominativas_varias`, `pagos_fraccionados` | legítimo | 2 | 5,5 % | — |
| `tipo_convocatoria_erroneo` | artefacto | 1 | 3,0 % (0,5–16,0) | — |
| `varias_en_el_anio` (≥ 3 en el mismo año, privado) | señal | 0 | 0 (0–11) | 1.235 (4,7 %; 108 M€) |

El periodo «estudio» abarca 41 meses. Por eso **una nominativa anual a la banda de música, la comparsa o Cruz Roja local cumple el umbral de 3 concesiones solo con repetirse tres años**: es lo que ocurre en 15 de las 45 concesiones de la muestra. Las transferencias a entes públicos, sobre todo a universidades, suman 7.203 M€ de este indicador.

### `publicacion_tardia` (43.898)

| Causa | Clase | n | Muestra | Censo |
|---|---|---:|---|---:|
| `concurrencia_publicada` | legítimo | 12 | 24,4 % (12,6–41,8) | 12.532 (28,5 %) |
| `entidad_publica` | legítimo | 12 | 23,2 % (11,8–40,6) | 10.053 (22,9 %) |
| `persona_fisica` | legítimo | 8 | 21,1 % (10,3–38,3) | 10.292 (23,4 %) |
| `fecha_concesion_incoherente` | artefacto | 6 | 16,1 % (7,0–32,7) | 5.796 (13,2 %) |
| `nominativa_tardia` | legítimo | 3 | 9,0 % (3,0–24,1) | 1.895 (4,3 %) |
| `carga_en_bloque`, `linea_reglada`, `instrumento_financiero`, `directa_por_decreto` | legítimo | 2 | ≈ 0 | 1.997 (4,5 %) |
| `directa_tardia` < 15.000 € | indeterminado | 2 | 6,3 % (1,7–20,6) | 829 (1,9 %) |
| `directa_tardia` ≥ 15.000 € | señal | 0 | 0 (0–11) | 501 (1,1 %; 70 M€) |

**El retraso es normal en la BDNS.** En las concesiones no masivas, la mediana entre concesión y alta es de 38 días, el percentil 75 de 84 y el **percentil 90 de 198 días**. El umbral de 180 días marca, pues, el 12 % de todo lo que se concede.

**El retraso aparece en cargas en bloque.** Las mayores son regularizaciones:
- Educación: 922 altas el 9-2-2024;
- Diputación de Valencia: 879 altas el 30-11-2022;
- Alfafar: 961 ayudas DANA el 28-4-2026.

En concurrencia competitiva, la resolución se publica en el diario oficial: el retraso en la BDNS incumple la obligación del art. 20 LGS, pero no oculta la concesión.

**El plazo reglamentario de remisión** está en el RD 130/2019, que no está en el corpus local (`data/raw/legal`), así que no se ha podido contrastar el umbral con la norma.

### `beneficiario_tambien_contratista` (6.651)

| Causa | Clase | n | Muestra | Censo |
|---|---|---:|---|---:|
| `entidad_publica` | legítimo | 20 | 31,5 % (18,8–47,6) | 1.996 (30,0 %; 6.080 M€) |
| `linea_reglada` | legítimo | 10 | 28,2 % (16,3–44,2) | 1.867 (28,1 %) |
| `contratos_anecdoticos` (< 5.000 €) | legítimo | 3 | 8,6 % (3,0–21,9) | 975 (14,7 %) |
| `organos_distintos` | legítimo/indet. | 2 | 5,1 % (1,4–17,4) | — (requiere columna nueva) |
| `subvencion_y_contratos` (≥ 15.000 € en contratos) | **señal** | 9 | 23,8 % (12,9–39,6) | 1.244 (18,7 %; 342 M€) |
| `subvencion_y_contratos_menores` | indeterminado | 1 | 2,9 % | 565 (8,5 %) |
| `pago_de_contrato` | artefacto | 0 | — | 4 (126 M€) |

**Las universidades encabezan el indicador** porque son a la vez receptoras de las transferencias de la Conselleria y adjudicatarias de contratos de otras universidades y consellerias. Todas ellas cuentan como «GVA».

**Las bandas de música y las fallas** reciben una nominativa y además cobran contratos menores por actuaciones. Suele ser anecdótico, pero no siempre: en Manuel, una agrupación musical tiene una nominativa de 3.000 € y 18 contratos menores que suman 67.346 €.

### `empresa_reciente_subvencion` (2.710)

| Causa | Clase | n | Muestra | Censo |
|---|---|---:|---|---:|
| `linea_reglada` (programa masivo o ≥ 100 concesiones) | legítimo | 21 | 72,2 % (54,5–84,9) | 2.177 (80,3 %) |
| `ayuda_a_empresa_nueva` (emprendimiento, empleo) | legítimo | 10 | 15,9 % (6,9–32,6) | 137 (5,1 %) |
| `instrumento_financiero`, `concurrencia` | legítimo | 5 | 5,9 % | 340 (12,5 %) |
| `vehiculo_de_proyecto` (AIE o productora de un rodaje) | legítimo | 4 | 0,1 % | 5 |
| `cruce_incoherente` | artefacto | 2 | 5,8 % (1,5–20,0) | 43 (1,6 %) |
| `empresa_nueva_importe` | **señal** | 3 | 0,1 % (0–11,4) | 8 (16,3 M€) |

**El emparejamiento por denominación con el BORME es fiable.**
- **Coherencia del NIF:** en 2.667 de las 2.710 alertas, el NIF es coherente con la fecha de constitución. Solo 43 alertas tienen un NIF de un bloque anterior o concesiones o contratos más de 180 días antes de la constitución.
- **Cambios de denominación:** el cruce resuelve bien las denominaciones anteriores. Por ejemplo, DBC Collective Films Spain SL se llamaba antes «Good Film Collective II SL».

**Lo que falla es la premisa del indicador.** Una empresa nueva que recibe una ayuda de la PAC, de LABORA para contratar o de un programa «Emprende» es el caso normal, no un riesgo: el 80 % de las alertas son de programas con cientos o miles de beneficiarios.

### `entidad_reciente_subvencion` (329)

| Causa | Clase | n | Muestra | Censo |
|---|---|---:|---|---:|
| `asociacion_nueva_concurrencia` (< 50.000 €) | legítimo | 17 | 41,3 % (26,8–57,3) | 125 (38,0 %) |
| `registro_no_es_constitucion` | artefacto | 17 | 36,3 % (22,7–52,5) | 141 (42,9 %) |
| `nominativa_menor`, `entidad_creada_para_programa` | legítimo | 5 | 14,3 % | 31 |
| `entidad_nueva_directa` (≥ 15.000 €) | **señal** | 6 | 8,2 % (2,8–21,6) | 23 (7,0 %; 5,7 M€) |

Ejemplos de `registro_no_es_constitucion`. Todas estas entidades tienen NIF de bloques anteriores a 2019 y se inscribieron en el registro autonómico entre 2024 y 2026:

- Fundación Entreculturas (G82…), Asamblea de Cooperación por la Paz (G80…), Fundación Proclade y Justicia Alimentaria (G58…): ONGD estatales;
- Patronato de la Juventud Obrera (G46…), inscrita como fundación en 2025;
- Societat Musical Benirredrà (G96…).

Además, varias «Fundación …» se casan por nombre con el **registro de asociaciones**.

## Ejemplos

| Indicador | Clase / causa | Órgano | Beneficiario | Importe | Evidencia |
|---|---|---|---|---:|---|
| directa | artefacto / nominativa no detectada | Ayto. de Torrent | Federació d'Associacions Ciutadanes | 6.000 | Bases: «subvención directa nominativa por convenio». |
| directa | artefacto / nominativa no detectada | Ayto. de Moncada | Falla Les Eres | 7.000 | Título «SUBVENCION NOMINAIVA…»; bases = presupuesto 2025. |
| directa | legítimo / entidad pública | S. A. de Universidades | Universitat de València | 384,9 M€ | Transferencia para gastos de personal y funcionamiento (línea T0002). |
| directa | legítimo / línea reglada | DG Empleo | Ancasil SL | 252.734 | Decreto 44/2022, centros especiales de empleo, 236 concesiones. |
| directa | legítimo / financiero | IVF | (pyme) | 96 | Garantía AFIN SGR (Ucrania), 900 concesiones. |
| recurrente | legítimo / anual | Ayto. de Paiporta | Unió Musical de Paiporta | 35.000 | 3 concesiones en 41 meses, una por año; bases = presupuesto. |
| recurrente | artefacto / tipo erróneo | DG Empleo | Asoc. Labora para Formación e Inserción 2019 | 90.432 | La BDNS dice «directa canónica»; el título dice «concurrencia competitiva». |
| tardía | artefacto / fecha incoherente | Ayto. de Villena | APA C. P. El Grec | 2.549 | Concesión fechada el 2-10-2023; bases aprobadas el 13-5-2024. |
| tardía | artefacto / fecha incoherente | Ayto. de Vila-real | Club de Tenis Vila-real | 7.992 | Concesión fechada el 23-12-2024; convocatoria del 10-10-2025. |
| tardía | legítimo / decreto | S. A. Familia | Cruz Roja Española | 17,5 M€ | Decreto del Consell (DOGV); alta en la BDNS 451 días después. |
| contratista | legítimo / anecdótico | Ayto. de Llíria | Unió Musical de Llíria | 141.000 | Convenio; contratos con el Ayuntamiento por 3.800 €. |
| contratista | legítimo / órganos distintos | IVACE | Centro tecnológico | 2,46 M€ | Nominativa de la ley de presupuestos; contratos con la Fundación UJI-Empresa. |
| empresa | legítimo / línea | LABORA | Supermercado Marcos SL | 26.600 | Fomento de la contratación, 1.277 concesiones (programa masivo). |
| empresa | artefacto / cruce | AVFGA | Ruralgimia SL | 96 | BORME: constitución en 2024; NIF del bloque 97 (anterior a 2019). |
| entidad | artefacto / registro | S. A. Familia | Fundación Entreculturas | 868.786 | Inscripción autonómica en 2025; NIF G82…, anterior a 2019 (fundación estatal). |
| entidad | legítimo / programa | IVACE | Comunidad Energética Masía Traver | 74.973 | El programa de comunidades energéticas exige constituir la entidad. |

## Señales plausibles más claras

Proceden de la muestra y de la lectura de las alertas de mayor importe que quedan tras las reglas. **Son indicios que conviene revisar, no conclusiones.** Los enlaces son de los contratos en PLACSP; para la subvención se indica el número de convocatoria en la BDNS.

| # | Órgano | Beneficiario | Objeto | Importe | Indicio | Referencia |
|---|---|---|---|---:|---|---|
| 1 | Ayto. de Elche (y Ayto. de Alicante) | Otra Danza SL | Festival «Abril en Danza» | Convenio de 15.000 (2024) + nominativa de 13.500 (Alicante, 2023) | El mismo festival se financia por convenio-subvención y, además, por un contrato de 30.000 € por «servicios de organización del festival Abril en Danza de 2025». | BDNS conv. 752655; [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=OMNiE4Df2P96nTs9LZ9RhQ%3D%3D) |
| 2 | Gabinete del President (Decreto 113/2024) | Stadler Rail Valencia SAU | Plan de inversiones 2024-2033 | 45,1 M€ de subvención directa | Es el proveedor de FGV: tiene 33 contratos por 127 M€, entre ellos el suministro de los tranvías serie 4500 (84,3 M€). Hay que comprobar la separación entre la ayuda y los contratos. | BDNS conv. 786426; [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=%2BeylK0sSWBvnSoTX3z%2F7wA%3D%3D) |
| 3 | Ayto. de Almussafes | AMPA IES Almussafes | Convenio de gastos corrientes, transporte escolar y libros | 206.000 | Directa singular de importe muy alto para una AMPA; el objeto es propio de un contrato o de una convocatoria. | BDNS conv. 780934 |
| 4 | Conselleria de Universidades | Escola de Postgrau i Xarxa de Centres d'Investigació en IA (fundación) | Convenio | 2.000.000 | Fundación inscrita el 17-12-2021; recibe el convenio 4 meses después. El mismo patrón se da en el Centro de Investigación del Envejecimiento (1,25 M€, 9 meses). | BDNS conv. 623613 y 654327 |
| 5 | Ayto. de Dénia | ONG por la Salud Mental Marina Alta | Nominativa para actividades de bienestar social | 31.000 | Es además adjudicataria (215.721 €) del servicio de viviendas tuteladas del mismo ayuntamiento: hay que descartar la doble financiación. El mismo patrón se da en Pobla de Vallbona (ASDISP: 2.960 € de subvención y 618.765 € de contrato). | BDNS conv. 859676; [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=7fa8sDpyRLwuf4aBO%2BvQlQ%3D%3D) |
| 6 | Ayto. de Castelló | Summer of Music Festival Castelló AIE | Convenio para el SOM Festival | 2 × 60.000 (2023) | AIE constituida el 28-12-2022; dos convenios directos el mismo día. En Algemesí se repite el patrón: Semana Taurina de Algemesí SL (constituida el 21-6-2022) recibe 3 convenios por 115.000 € en 8 meses. | BDNS conv. 738784, 741405, 649753 y 696678 |
| 7 | Conselleria de Industria (decreto) | Campofrío SB SL | Nuevo centro de transformación (reindustrialización de la zona DANA) | 11.000.000 | Concesión directa a una sociedad de 5 meses. Es probablemente el vehículo de un grupo conocido, pero hay que verificar el decreto y la solvencia. | BDNS conv. 872514 |

Otras alertas que conviene revisar, con menos peso:

**Altas muy tardías de directas grandes a entidades privadas:**
- Federación de Sociedades Musicales de la CV: convenio del IVC de 1,59 M€, dado de alta 454 días después;
- F. C. V. Hospital Beneficencia de Ontinyent: 810.000 €, 312 días;
- Hosbec: 875.000 €, 190 días;
- Confecomerç: 800.000 € para gestionar bonos en Castelló, 191 días.

**Directas singulares sin rastro de nominativa:**
- Fundación Global Nature, en Torreblanca: 38.000 €;
- Fundación Valenciana Premios Rei Jaume I: según su NIF, es una persona jurídica nueva de 2023, y recibe 976.306 € del Ayuntamiento de València ese mismo año.

**Directas excepcionales por decreto de mayor importe**, públicas y conocidas, que son lo que el indicador pretende aislar:
- Power Holdco Spain: 90 M€;
- Stadler: 45,1 M€;
- Colegios Oficiales de Farmacéuticos de Valencia y Alicante: 15,7–23,8 M€ por colegio y año, por decretos anuales;
- Campofrío SB: 11 M€;
- Ford España: 6,9–8,7 M€ por concesión.

## Reglas propuestas

Cada regla es una expresión sobre columnas que ya existen o que se pueden calcular con facilidad. Están en `REGLAS` del módulo. Ninguna regla quita una señal plausible de la muestra.

| Regla | Indicador | Qué descarta | Muestra | Total | Quedan (acum.) | Importe que queda |
|---|---|---|---:|---:|---:|---:|
| D1 | directa | persona física | 14 | 25.183 | 42.008 | 10.680 M€ |
| D2 | directa | beneficiario público | 11 | 19.291 | 22.717 | 2.236 M€ |
| D3 | directa | nominativa o presupuesto según el texto (incluidas las bases) | 4 | 6.032 | 18.642 | 1.832 M€ |
| D4 | directa | prevista en ley (FCM, grupos políticos, justicia gratuita) | 0 | 5.084 | 17.530 | 1.826 M€ |
| D5 | directa | préstamo o garantía | 3 | 2.429 | 15.114 | 1.127 M€ |
| D6 | directa | línea reglada: ≥ 20 concesiones en la convocatoria | 24 | 50.008 | 8.436 | 830 M€ |
| D7 | directa | pago de un contrato | 0 | 13 | **8.423** | **700 M€** |
| R1 | recurrente | beneficiario público | 23 | 11.602 | 14.950 | 1.296 M€ |
| R2 | recurrente | prevista en ley | 1 | 2.368 | 13.726 | 1.014 M€ |
| R3 | recurrente | línea reglada o préstamo/garantía | 13 | 11.908 | 10.393 | 589 M€ |
| R4 | recurrente | menos de 3 concesiones en el mismo año natural | 26 | 17.968 | 1.243 | 112 M€ |
| R5 | recurrente | pago de un contrato | 0 | 8 | **1.235** | **108 M€** |
| T1 | tardía | concurrencia con fecha anterior al alta de la convocatoria | 6 | 5.796 | 38.102 | 1.235 M€ |
| T2 | tardía | persona física | 9 | 12.206 | 27.810 | 1.218 M€ |
| T3 | tardía | beneficiario público | 12 | 11.650 | 17.757 | 681 M€ |
| T4 | tardía | préstamo o garantía | 1 | 590 | 17.168 | 610 M€ |
| T5 | tardía | concurrencia competitiva (resolución en diario oficial) | 33 | 34.134 | 4.636 | 336 M€ |
| T6 | tardía | carga en bloque (≥ 50 altas el mismo día, ≥ 2 meses) | 20 | 25.499 | 3.809 | 255 M€ |
| T7 | tardía | directa nominativa, de presupuesto o de ley | 4 | 2.967 | 1.705 | 98,5 M€ |
| T8 | tardía | línea reglada (≥ 20) o pago de un contrato | 25 | 35.485 | **1.330** | **73 M€** |
| C1 | contratista | beneficiario público | 20 | 1.996 | 4.655 | 848 M€ |
| C2 | contratista | línea reglada o préstamo/garantía | 10 | 1.978 | 2.788 | 605 M€ |
| C3 | contratista | contratos por menos de 5.000 € | 5 | 1.697 | 1.813 | 499 M€ |
| C4 | contratista | pago de un contrato | 0 | 4 | **1.809** | **373 M€** |
| E1 | empresa | NIF anterior a la constitución (bloque de NIF, o concesión o contrato > 180 días antes) | 2 | 43 | 2.667 | 48,4 M€ |
| E2 | empresa | programa masivo, ≥ 100 concesiones o préstamo/garantía | 25 | 2.380 | 328 | 20,1 M€ |
| E3 | empresa | ayuda a la creación de empresas o al empleo | 18 | 1.103 | 191 | 19,7 M€ |
| E4 | empresa | concurrencia competitiva por menos de 500.000 € | 33 | 2.148 | **21** | **16,5 M€** |
| S1 | entidad | NIF anterior a la inscripción (delegación, readaptación o refundación) | 17 | 141 | 188 | 7,0 M€ |
| S2 | entidad | concurrencia competitiva por menos de 50.000 € | 27 | 225 | 63 | 6,4 M€ |
| S3 | entidad | directa por menos de 15.000 € | 3 | 40 | **32** | **6,3 M€** |

«Total» es lo que quita cada regla por sí sola. «Quedan» es lo que queda tras aplicar en orden todas las del indicador hasta esa.

Advertencias:

- **D6 y T8 (línea reglada).** Son las reglas que más quitan y las más discutibles. Una convocatoria instrumental con más de 20 concesiones puede ser:
  - un decreto de bases con beneficiarios abiertos, que es el caso normal;
  - un reparto entre entidades elegidas, que no lo es. Por ejemplo, S1083, el «3.er sector, itinerarios innovadores»: 30 entidades y 8,9 M€; o InnDIH: 19 entidades.

  Una variante más estricta: contar solo las convocatorias `canónicas`, o las que tengan al menos 50 beneficiarios distintos.
- **R4 (año natural).** Cambia la definición del indicador: pasa de «3 en el periodo» a «3 en un mismo año». Es lo que separa una nominativa anual de un posible fraccionamiento.
- **T5 (concurrencia).** Supone que la publicidad en el diario oficial basta para el riesgo. El incumplimiento del art. 20 LGS sigue existiendo y podría medirse aparte, por órgano.
- **Columna que falta en el contratista.** El órgano concedente y el de contratación se pueden mapear a la misma conselleria u organismo (por ejemplo, IVACE frente a Fundación UJI-Empresa). Hoy `administracion = 'GVA'` lo junta todo.
- **E4 y S2 (umbrales de importe).** Son umbrales de gravedad, no de error. Se pueden sustituir por un menor peso.

### Integración en `analysis/indicadores/` (propuesta)

Las reglas necesitan columnas nuevas en `subvenciones`, que se calcularían en `warehouse/build.py`:

- **`nominativa`:** recalcularla sobre `strip_accents(lower(tipo || descripcion || convocatoria || bases_reguladoras))` con los patrones de `RE_NOMINATIVA` y `RE_PRESUPUESTO`;
- **`prevista_en_ley`:** según `RE_LEY` y `RE_JUSTICIA_GRATUITA`;
- **`beneficiario_publico`:** según `RE_PUBLICA_NOMBRE` y la letra del NIF;
- **`pago_contrato`:** según `RE_CONTRATO`;
- **`n_conv`:** concesiones por `num_convocatoria`;
- **tabla `nif_bloques`:** prefijo → año, con `_SQL_BLOQUES`.

Con esas columnas, los indicadores quedarían así:

```sql
-- directa_no_nominativa
WHERE concesion_directa AND NOT persona_fisica AND NOT beneficiario_publico
  AND NOT nominativa AND NOT prevista_en_ley AND NOT pago_contrato
  AND instrumento NOT IN ('PRÉSTAMO', 'GARANTÍA') AND n_conv < 20

-- beneficiario_recurrente_directa: mismo año natural y órgano no nulo
count(*) OVER (PARTITION BY coalesce(nivel3, nivel2), beneficiario_nif, year(fecha_concesion))
-- … con los mismos filtros (sin exigir NOT nominativa: varias nominativas en un año sí cuentan)

-- publicacion_tardia: solo directas a personas jurídicas privadas fuera de líneas
WHERE concesion_directa AND NOT persona_fisica AND NOT beneficiario_publico
  AND NOT nominativa AND NOT prevista_en_ley AND n_conv < 20
  AND fecha_alta - fecha_concesion > 180

-- beneficiario_tambien_contratista: excluir públicos, líneas y contratos < 5.000 €
-- (agregar importe por NIF y administración en el CTE «contratistas»)

-- empresa_reciente_subvencion / entidad_reciente_subvencion
AND NOT (nif_anio(beneficiario_nif) < year(fecha_ref) - 1
         OR primera_aparicion_nif < fecha_ref - 180)
AND (concesion_directa OR importe >= 500000)   -- empresa
AND (concesion_directa AND importe >= 15000 OR importe >= 50000)  -- entidad
```

## Errores de datos y de diseño encontrados

1. **La marca `nominativa` es incompleta** (`ingest/bdns.py:207`). Solo lee `tipoConvocatoria` y `descripcion`, en minúsculas y sin quitar tildes:
   - 534 concesiones directas tienen «nominativ» en las **bases reguladoras** y no están marcadas;
   - 6.032 alertas de `directa_no_nominativa` (el 9 %) tienen en el texto la ley de presupuestos, las bases de ejecución o la palabra nominativa;
   - hay grafías que se escapan: «NÓMINATIVA» (4 casos) y erratas como «NOMINAIVA».

   **Arreglo:** calcular la marca en el almacén con `strip_accents` y sobre las bases.
2. **`beneficiario_recurrente_directa` tiene dos defectos.**
   - **Particiona por `nivel3`, que es NULL en los órganos de nivel «OTROS»**: universidades y Cámara de Comercio de Valencia, que suman 106.905 concesiones. Con `PARTITION BY nivel3`, todas las universidades y la Cámara forman un solo órgano: hay 70 alertas afectadas. **Arreglo:** `coalesce(nivel3, nivel2)`.
   - **Cuenta en un periodo de 41 meses**, así que cualquier nominativa anual que se repita tres años salta. El 68 % de las alertas desaparece al contar por año natural (R4).
3. **`beneficiario_tambien_contratista` iguala «misma administración» con `administracion = 'GVA'`.** Esto mete en el mismo saco a universidades, fundaciones sanitarias, FGV y consellerias. Además, en 112 contratos el NIF del adjudicatario es el del propio órgano (por ejemplo, Ayto. de Alzira, «Alzira face»), un error de registro de PLACSP de poco peso.
4. **`entidad_reciente_subvencion` toma la fecha de inscripción como fecha de creación.** 141 de las 329 alertas (43 %) son de entidades con NIF anterior a la inscripción, o con concesiones o contratos más de 180 días antes. Son de tres tipos:
   - delegaciones de ONG estatales;
   - fundaciones que se readaptan o se reinscriben;
   - asociaciones antiguas que se inscriben tarde.

   Además, el registro de asociaciones contiene entidades llamadas «Fundación …» que se casan por nombre.
5. **Fechas de concesión incoherentes.** 5.796 concesiones en concurrencia competitiva tienen fecha anterior al alta de su convocatoria en la BDNS. En concurrencia eso es imposible: o la fecha de concesión no es la de la resolución (ejemplos de Villena y Vila-real), o la convocatoria se dio de alta a posteriori. En ambos casos, el retraso medido no es fiable.
6. **Pagos de contratos registrados como subvención.** Son 13 concesiones a personas jurídicas privadas, que suman 130 M€:
   - la mayor: «Subvención de explotación del contrato de servicio público de transporte urbano 2022-2032» del Ayto. de Alicante a una UTE, con 123,4 M€ en una sola concesión;
   - prórrogas y liquidaciones del contrato de autobuses de Alcoi.

   Inflan los importes de subvenciones y de los indicadores.
7. **Tipo de convocatoria erróneo.** Hay 30 alertas de directas cuyo título dice «concurrencia competitiva».
8. **Los programas masivos solo se excluyen a partir de 1.000 concesiones** (`PROGRAMA_MASIVO_MIN`). Las líneas de 20 a 999 concesiones quedan dentro: son el grueso de D6 (50.008 alertas).
9. **Personas físicas.** `directa_no_nominativa` y `publicacion_tardia` no las excluyen, aunque `beneficiario_recurrente_directa` y `beneficiario_tambien_contratista` sí. Son 25.183 y 12.206 alertas que no se pueden mostrar ni cruzar. Además, en 59 concesiones el nombre del beneficiario es su NIF.

## Integración (diciembre de 2026)

**Almacén** (`warehouse/build.py`, `_SUBVENCIONES_MARCAS_SQL`, y `ingest/bdns.py`):
- **`nominativa`** se recalcula en las concesiones directas sobre el tipo, el título, la descripción y las bases, sin tildes, con `RE_NOMINATIVA` y `RE_PRESUPUESTO`: pasa de 11.657 a 19.183 concesiones. `ingest/bdns.py` lee también las bases y quita tildes.
- Columnas nuevas: `prevista_en_ley`, `beneficiario_publico`, `pago_contrato`, `financiero`, `emprende` y `n_beneficiarios_conv` (beneficiarios distintos de la convocatoria).
- **Pagos de contratos:** las 13 concesiones (130 M€) quedan marcadas con `pago_contrato`; no cuentan en los indicadores y el portal no las suma como subvenciones (19.896 → 19.765 M€).

**Indicadores** (`analysis/indicadores/subvenciones.py` y `empresas.py`):
- `directa_no_nominativa`: D1–D7. **Cambio respecto a la propuesta:** la línea reglada (D6, T8, R3, C2) es la variante estricta que proponía la advertencia: 50 o más beneficiarios distintos en la convocatoria, no 20 concesiones, para no perder repartos entre pocas entidades elegidas.
- `beneficiario_recurrente_directa`: R1–R5, por año natural (R4) y por `coalesce(nivel3, nivel2)`. `alertas_concedentes` también agrupa por `coalesce(nivel3, nivel2)`.
- `publicacion_tardia`: solo directas a personas jurídicas privadas (T1, T2, T3, T5), sin préstamos, nominativas, previstas en ley, líneas, pagos de contratos (T4, T7, T8) ni cargas en bloque (T6).
- `beneficiario_tambien_contratista`: C1–C4, con contratos de al menos 5.000 € por NIF y administración. Para no agregar tanto a la Generalitat, los contratos de las universidades cuentan como una administración aparte, y se descartan los contratos cuyo adjudicatario es el propio órgano. Una separación más fina (conselleria u organismo) queda pendiente: exige casar los nombres de los órganos de la BDNS y de PLACSP, y uno de los casos destacados (Stadler: subvención de Presidencia y contratos de FGV) cruza organismos.
- `empresa_reciente_subvencion`: E1–E3 (E1 con la tabla `nif_bloques`). E4 es un umbral de gravedad: no se aplica y el peso baja de 0,4 a 0,3.
- `entidad_reciente_subvencion`: S1. S2 y S3 no se aplican y el peso baja a 0,3.

**Efecto real:**

| Indicador | Antes | Después | Importe antes | Importe después | Previsto |
|---|---:|---:|---:|---:|---:|
| `directa_no_nominativa` | 67.191 | **10.034** | 10.728 M€ | 734 M€ | 8.423 |
| `beneficiario_recurrente_directa` | 26.552 | **1.502** | 8.499 M€ | 76 M€ | 1.235 |
| `publicacion_tardia` | 43.898 | **1.432** | 1.398 M€ | 74 M€ | 1.330 |
| `beneficiario_tambien_contratista` | 6.651 | **1.859** | 6.929 M€ | 368 M€ | 1.809 |
| `empresa_reciente_subvencion` | 2.710 | **216** | 49 M€ | 20 M€ | 191 (sin E4) |
| `entidad_reciente_subvencion` | 329 | **188** | 18 M€ | 7 M€ | 188 (sin S2–S3) |

Las alertas de subvenciones bajan de 147.331 a 15.231. Las diferencias con lo previsto se deben sobre todo a la línea reglada estricta.

### Contratista del mismo organismo (diciembre de 2026)

`beneficiario_tambien_contratista` ya no trata a la Generalitat como una sola administración. `analysis/organismos_gva.py` asigna a cada concedente de la BDNS (`coalesce(nivel3, nivel2)`) y a cada órgano de contratación de PLACSP (nombre y NIF) y de REGCON (nombre, sin la unidad) un conjunto de claves de organismo, y la tabla `organismos_gva` (fuente, nombre, nif, clave) del almacén guarda la correspondencia:

- **Entidades con personalidad propia** (FGV, IVACE, Labora, Turisme, IVF, AVFGA, AVI, IVC, IVAJ, AVSRE, ATMV, IVAM, EVHA, EPSAR, IVIA, IVASS, INVASSAT, ICV, CVC, CACV, ATV, À Punt, IVCR+I, Consorci de l'Horta): clave propia, por el NIF del órgano en PLACSP o por el nombre en castellano o valenciano. La «Dirección General de Empleo y Formación» y la de «Planificación y Servicios» de la BDNS son de Labora (su NIF en PLACSP es el de Labora). Las demás entidades con NIF propio (fundaciones, sociedades, consorcios) tienen la clave `NIF:<nif>` y en REGCON `NOM:<nombre>`: nunca coinciden con una consellería.
- **Administración de la Generalitat** (NIF S4611001A): claves por área de gobierno según las palabras del nombre (presidencia, hacienda, economía, administración pública, justicia, interior, educación, universidades, cultura, deporte, sanidad, servicios sociales, vivienda, territorio, medio ambiente, agricultura, industria, innovación, turismo, empleo, participación, juventud). Un nombre compuesto («Conselleria de Educación, Cultura y Deporte») tiene varias claves y basta con compartir una. Así se absorben los cambios de denominación entre legislaturas, a costa de tratar como un mismo organismo dos consellerias de legislaturas distintas con un área en común. «Vicepresidencia segunda y Conselleria de…» no cuenta como Presidencia, y «eficiencia» no es «ciencia».
- Todos los concedentes de la BDNS de la Generalitat tienen al menos una clave; en PLACSP quedan sin área 221 contratos (direcciones territoriales sin materia, fondos europeos…) y en REGCON 18.

La condición es ahora: mismo NIF, misma administración y, en la Generalitat, alguna clave común, con al menos 5.000 € de contratos de ese organismo (PLACSP y REGCON se suman por separado y se toma el mayor, para no contar dos veces un contrato). Los contratos de REGCON se añaden porque cubren órganos de la Generalitat que publican poco en PLACSP.

El cruce entre organismos distintos de la Generalitat pasa al subindicador **`beneficiario_contratista_otro_organismo`** (peso 0,2): concesión directa a una entidad privada de al menos 500.000 €, cuyo beneficiario tiene al menos 500.000 € en contratos de otros organismos de la Generalitat y ninguno del concedente. Es el caso de Stadler Rail Valencia (45,1 M€ por el Decreto 113/2024 de Presidencia y 4 M€ de Industria; 127 M€ en contratos de FGV y VAERSA), Ford España (Industria; 2,8 M€ en vehículos para la Sociedad Valenciana de Gestión Integral de Servicios de Emergencia y otros organismos), BP Energía, Cruz Roja y FEMEVAL. El importe de los contratos de otros organismos cuenta cada contrato una vez y toma el mayor de PLACSP y REGCON.

| Indicador | Antes | Después | Importe antes | Importe después |
|---|---:|---:|---:|---:|
| `beneficiario_tambien_contratista` | 1.859 | **1.504** | 368 M€ | 235 M€ |
| — de ellas, Generalitat | 599 | **244** | | |
| `beneficiario_contratista_otro_organismo` (nuevo, 0,2) | — | 12 | — | 86 M€ |

Las 1.260 alertas de entidades locales no cambian. Entre las de la Generalitat, el IVACE concentra el importe (45 concesiones, 150 M€ a empresas que también le venden).

**Dato a revisar:** la fundación ISSLAFE (investigación del Hospital La Fe) aparece como beneficiaria privada de una directa de 800.000 € de la Secretaría Autonómica de Universidades; `beneficiario_publico` no reconoce por el nombre las fundaciones del sector público sanitario.

### Forma jurídica y NIF (diciembre de 2026)

`empresa_reciente_subvencion` descarta también, como en contratos (E3 de `revision_ejecucion.md`), el cruce cuya forma jurídica del BORME no casa con la letra del NIF del beneficiario (SL↔B, SA↔A, cooperativa↔F, SC↔J, CB↔E). En los datos actuales no cambia nada (216 alertas): las reglas E1 (primera aparición del NIF) y la numeración del NIF ya descartaban esos cruces. De paso se corrige `build_nif_bloques`, que fallaba cuando solo había subvenciones (sin contratos).

### Matices y sector público local (12-12-2026)

- **Matices** (`subvenciones.build_matices`, tabla `matices_subvenciones`). Son umbrales de gravedad y reglas opcionales que no quitan la alerta; se muestran en la lista de concesiones con alertas del portal (solo personas jurídicas):
  - D6/T8: convocatoria de 20 a 49 beneficiarios (441 y 19);
  - N4b: menos de tres convocatorias distintas en el año (660 de 997 recurrentes);
  - E5: directa por menos de 15.000 € (premios, bonos). E4 pasó a regla básica: ver abajo;
  - S2: concurrencia por menos de 50.000 € (125);
  - S3: directa por menos de 15.000 € (31).
- **`beneficiario_publico`** reconoce además las sociedades, fundaciones y consorcios del Inventario de Entes del Sector Público Local de Hacienda (`ingest/bdgel.py`, copia en `data/semillas/bdgel/`): 264 entes de las tres provincias, con 960 concesiones (235 M€). Para el sector público autonómico, el inventario INVENTE no se usa porque su `robots.txt` prohíbe el acceso automatizado. Siguen valiendo la lista de fundaciones sanitarias y la regla N2 (órgano de contratación en PLACSP).

### Empresa beneficiaria reciente: E4 como regla básica (12-12-2026)

El matiz E4 (concurrencia competitiva por menos de 500.000 €) aparecía en 195 de las 216 alertas: no distinguía nada. En la muestra de la reevaluación (`data/raw/revisiones/reevaluacion_subvenciones.csv`), las 24 alertas que cumplen E4 son legítimas y ninguna señal la cumple. Por eso pasa a ser una regla básica (`empresas.sql_subvenciones`).

- Quedan 21 alertas (16,5 M€). En la muestra quedan 7 casos: 4 señales (Campofrío SB, Skyflare, Greene W2H2 y Summer of Music Festival AIE) y 3 legítimos (dos productoras de cine en concurrencia y una ayuda de fachadas de 314 €).
- La precisión ponderada es del 49 % (n efectiva 3). La fórmula de pesos da 0,7; se fija 0,5 por la muestra pequeña.
- Las ayudas directas por menos de 15.000 € (premios, bonos) llevan el matiz E5.

### Otras entidades locales (12-12-2026)

Las subvenciones de mancomunidades, consorcios, entidades metropolitanas y entidades locales menores tienen `administracion = 'EL:<NIF>'`. Se asignan cuando el nombre del concedente en la BDNS coincide con el de la entidad en PLACSP (tabla `entidades_supramunicipales`): 1.407 concesiones. Así, `beneficiario_tambien_contratista` también cruza sus contratos.

## Revisión de la línea directa recurrente (12-12-2026)

`linea_directa_recurrente` pesaba 0,1 de forma provisional, sin medir. Esta revisión mide su precisión con el criterio del propio indicador: la Sindicatura y la IGG consideran irregular repetir cada año una línea de concesión directa en lugar de convocarla en concurrencia, salvo que haya justificación (razones humanitarias, beneficiario único por naturaleza, catástrofes) o que la agrupación por títulos junte objetos distintos.

- **Script:** `analysis/revision_pesos/13_revision_linea_recurrente.py`, con los modos `lineas`, `muestra`, `contexto` y `csv`. Acepta `REV_DB` para trabajar sobre una copia del almacén.
- **Clasificación:** `data/raw/revisiones/revision_linea_recurrente.csv`.

### Universo

El universo es mucho menor de lo previsto, así que **no se pudo sacar una muestra de 30 convocatorias distintas**:
- 41 decretos autonómicos de concesión directa son candidatos;
- `lineas_recurrentes` marca 9 como repetición de una línea anterior;
- solo **4 convocatorias** generan alertas: **727 alertas (95,8 M€)**.

Las 4 convocatorias son de **una sola línea**: LABORA (D. G. de Empleo y Formación), subvenciones a centros especiales de empleo (CEE), la S0456 que señala la Sindicatura. Tiene dos ejes en cada decreto:
- el principal, de coste salarial (mediana de unos 75.000 € por concesión);
- uno complementario de 15.000 € como máximo (mediana de unos 2.800 €).

| Ejercicio | Norma | Procedimiento | Concesiones | Importe | Alertas |
|---|---|---|---:|---:|---:|
| 2022 | Decreto 44/2022 | directa | 361 | 43,9 M€ | 0 (primer año) |
| 2023 | Decreto 227/2022 | directa | 392 | 49,1 M€ | 376 |
| 2024 | Decreto 54/2024 | directa | 366 | 49,4 M€ | 351 |
| 2025 | Resolución de 7-5-2025 | **concurrencia** | 416 | 54,1 M€ | — |
| 2026 | Resolución de 8-5-2026 | **concurrencia** | 240 | 57,0 M€ | — |

Desde 2025 la línea se convoca en concurrencia y la reciben los mismos CEE. Las otras 5 repeticiones detectadas son de la Secretaría Autonómica de Salud Pública: compensaciones a familias monoparentales y a otros colectivos. Sus beneficiarios son personas físicas, así que no generan alertas.

### Método

- **Muestra:** 30 alertas con semilla 2026, estratificadas por convocatoria con asignación proporcional: 10, 6, 4 y 10. El órgano es único, así que no se pudo estratificar por órgano.
- **Contexto de cada caso:**
  - la línea completa de 2022 a 2026, con el procedimiento, el número de beneficiarios y los importes;
  - el historial del beneficiario en la línea;
  - si la concesión es nominativa o está prevista en una ley (ninguna lo es);
  - si el beneficiario es del sector público o intermediario (ninguno lo es).
- **Unidad de análisis:** las 727 alertas salen de dos decisiones, los Decretos 227/2022 y 54/2024. Por eso la precisión se calcula a tres niveles: por alerta, por convocatoria y por decreto.

### Resultado

| Clase | Subcausa | Casos |
|---|---|---:|
| señal plausible | `cee_coste_salarial_anual`: eje principal repetido por decreto | 20 |
| señal plausible | `cee_eje_complementario_anual`: eje de 15.000 € como máximo repetido por decreto | 10 |
| legítimo explicable | — | 0 |

**Los 30 casos son señales plausibles con el criterio del indicador:**
- se repite cada año por decreto una línea reglada, y la Sindicatura (LABORA 2024) y la IGG piden convocarla en concurrencia;
- el propio órgano la convoca así desde 2025, lo que demuestra que la concurrencia era viable;
- no hay razones humanitarias, beneficiario único ni catástrofe;
- la agrupación de los tres decretos es correcta: es el mismo objeto.

Es una **irregularidad de procedimiento del concedente, no un indicio sobre el beneficiario**. Todos los CEE de la muestra (sociedades limitadas y anónimas, cooperativas, una asociación y una federación deportiva) siguen recibiendo la ayuda en concurrencia en 2025 y 2026.

| Nivel | Precisión | Wilson 95 % | Jeffreys 95 % | Peso (`peso_de`) | Cota prudente (límite inferior) |
|---|---:|---|---|---:|---:|
| Alertas (n = 30; ponderada por estrato, igual) | 100 % | 88,6–100 % | 92,0–100 % | 1,0 | 0,95 |
| Convocatorias (n = 4) | 100 % | 51,0–100 % | 55,5–100 % | 1,0 | 0,5–0,55 |
| Decretos (n = 2) | 100 % | 34,2–100 % | 33,3–100 % | 0,85 | **0,35** |

La escala es la de contratos (10 % → 0, 90 % → 1), con la precisión encogida con medio caso de cada clase (`peso_de` de `reevaluacion_contratos.py`). La cota prudente es el peso del límite inferior del intervalo, como en el contratista (0,55).

### Peso propuesto: 0,35

Es la cota prudente al nivel de decreto (Jeffreys y Wilson coinciden en 0,35). No se toma el peso por alerta (1,0), por tres razones:
- **No hay independencia.** Las 30 alertas, igual que las 727, dependen de dos decretos de una misma línea. La n efectiva es 2, no 30.
- **Hay circularidad.** El indicador se diseñó a partir de este mismo caso de la Sindicatura. Que acierte en él no dice cuánto acertará en otras líneas.
- **La gravedad es de procedimiento.** No hay selección discrecional del beneficiario: la reciben todos los CEE que cumplen los requisitos, y la siguen recibiendo en concurrencia. Una alerta así no debe pesar como la del contratista, que sí apunta al beneficiario.

Hasta que aparezcan otras líneas repetidas con beneficiarios privados, no hay forma de medir mejor el peso. Si aparecen, habría que revisarlas por línea, no por alerta.

### Agrupación por títulos

- **No hay falsos positivos que afecten a las alertas.** El único error de agrupación es inocuo:
  - Salud Pública une en una línea las compensaciones a «familias monoparentales» (Decretos 220/2022, 224/2023 y 188/2024) con las de «diferentes colectivos» (221/2022, 225/2023, 189/2024 y 206/2025). La similitud es justo 0,50, porque comparten las palabras de trámite «directas», «convocatoria», «compensar», «gastos», «protección» y «salud»;
  - cada una se repite cada año por sí sola, así que el resultado no cambia;
  - además son personas físicas y no generan alertas.
- **Las dos líneas están en el límite del umbral.** El par de CEE 2022–2024 también da 0,50 (y se une por el decreto de 2023, con 0,55). Además, los títulos están cortados a unos 250 caracteres y dejan fragmentos («emple», «labor») que cuentan como palabras.
- **Propuesta para `lineas_recurrentes`**, preventiva, sin efecto en los datos actuales:
  1. Añadir a `_STOP_LINEA` las palabras de trámite «directas», «directos», «directes», «convocatoria», «convocatories», «convocan», «establecen», «durante», «durant» y «ejercicio».
  2. Descartar la última palabra del título cuando mida 250 caracteres o más (corte de la BDNS).
  3. **Exigir enlace directo con un ejercicio anterior**, en vez de la clausura transitiva de la unión de conjuntos. Una convocatoria cuenta como repetición solo si alguna convocatoria de un año anterior del mismo órgano cumple el umbral con ella directamente. Así se evita el encadenamiento A~B~C entre objetos distintos.

  Con estas tres reglas, las 4 convocatorias con alerta se mantienen: 2023 enlaza con 2022 a 0,89 y 2024 con 2023 a 0,55.

### Actualización: segunda revisión a ciegas (diciembre de 2026)

Un segundo revisor, a ciegas, clasificó las 30 alertas como **legítimas** (`docs/analisis/segunda_revision_ciega.md`):
- el preámbulo del Decreto 54/2024 invoca el **Real Decreto 357/2006**, que autoriza la concesión directa a los centros especiales de empleo (art. 22.2.c LGS);
- la convocatoria «en concurrencia» de 2025 reparte con el mismo criterio de orden de presentación de solicitudes que el decreto, así que el cambio es de forma.

Con un desacuerdo total entre revisores y una sola línea detectada, el indicador pasa a **informativo (peso 0)**. Para volver a darle peso hay que precisar qué mide: una irregularidad formal del concedente o un riesgo de favorecer al beneficiario.
