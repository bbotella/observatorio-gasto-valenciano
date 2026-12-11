# Ayudas de la Generalitat por la DANA (oct. 2024 – oct. 2026)

- **Código:** `analysis/dana.py`.
- **Tablas:** `dana_decretos`, `dana_programas`, `dana_comarcas`, `dana_beneficiarios` y `gva_pago_superior`.
- **Fuente principal:** ayudas concedidas por la Generalitat en GVA Oberta (`subvenciones_gva`), que incluye importe pagado y reintegros.
- **Fecha:** diciembre de 2026.

## Identificación de los programas
Muchos programas grandes no dicen "DANA" en el nombre. El Decreto 163/2024, por ejemplo, habla del "temporal de viento y lluvias iniciado el 29 de octubre". Por eso los programas se identifican así:

1. Se descargan del DOGV los decretos del Consell publicados desde el 29-10-2024 y se seleccionan los que se refieren a la DANA por el título: 74 decretos, en `data/raw/legal/dogv_decretos_dana.json`.
2. Una concesión es DANA si su convocatoria cita uno de esos decretos o menciona la DANA, inundaciones o riadas.

**Resultado:** 58 programas, 268.474 concesiones, 1.057 M€ concedidos y 988 M€ pagados (93 %).
- 709 M€ son de programas dirigidos solo a personas físicas. Los mayores son el Decreto 5/2025 (vehículos, 311 M€) y el Decreto 163/2024 (bienes de primera necesidad, 203 M€).
- 348 M€ son de programas con personas jurídicas.
- **Rapidez:** 334 M€ corresponden a programas con una mediana de 60 días o menos desde la DANA hasta la concesión. El Decreto 163/2024 empezó a conceder a los 8 días.
- **Geografía:** L'Horta Sud concentra 557 M€ (53 %), seguida de la Ribera Alta (191 M€) y València (122 M€).

Este análisis **no incluye** las ayudas del Estado (Consorcio de Compensación de Seguros, ministerios), que son la mayor parte del total.

## Marcas sobre personas jurídicas beneficiarias
Hay 7.376 personas jurídicas beneficiarias. Nunca se analizan personas físicas.

| Marca | Beneficiarios | Lectura |
|---|---|---|
| `constituida_tras_dana`: sociedad constituida (BORME) después del 29-10-2024 | 38 | La mayor es Campofrío SB SL (11 M€, constituida el 27-06-2025), una subvención nominativa (Decreto 184/2025) para la reconstrucción de la planta. Las demás son pymes con 14–34 k€. Puede tratarse de sucesoras de empresas afectadas, pero hay que verificar la elegibilidad. |
| `fuera_zona`: todas sus concesiones son de comarcas sin municipios afectados | 49 | Sobre todo L'Alacantí y el Baix Vinalopó. La comarca suele ser la del domicilio social, no la del establecimiento dañado. En las ONG es esperable: actúan en la zona desde su sede. |
| `importe_atipico`: alguna concesión supera 5 veces la mediana de su programa | 47 | Incluye ayuntamientos como València y Massanassa, y empresas que concentran varias ayudas. |
| `multiprograma`: 4 o más programas DANA | 105 | Hay acumulación legal de ayudas, pero conviene comprobar la compatibilidad y los límites de minimis. |
| `contratista_dana`: también es adjudicataria de contratos DANA de la Generalitat | 53 | La SA Agricultores de la Vega de Valencia (Mercavalencia) tiene 16,5 M€ en contratos DANA y 258 k€ en ayudas. Es la coincidencia más relevante, pero tiene explicación institucional. |

**Contexto legal.**
- El Decreto Ley 11/2024 (art. 7) exime a los beneficiarios de estar al corriente con Hacienda y la Seguridad Social.
- Los decretos de bases (163/2024, 164/2024…) sustituyen la justificación por la acreditación de la afectación.
- El control de campo se hace sobre una muestra mínima del 5 %.

Estas marcas sirven para orientar ese control; no indican fraude.

## Pagos superiores a lo concedido (todas las ayudas de la GVA)
La tabla `gva_pago_superior` recoge las convocatorias en las que más de 100 concesiones tienen un pago superior a lo concedido:

| Convocatoria | Concesiones con exceso | Concedido (M€) | Pagado (M€) | Exceso (M€) |
|---|---|---|---|---|
| 769415 – Orden de la Conselleria de Educación, Universidades y Empleo | 740 | 163,0 | 221,2 | 77,7 |
| **855894 – Decreto 130/2025, plan «Endavant» (autónomos DANA)** | **14.328** | **48,2** | **91,2** | **43,0** |
| 689815 – ayudas directas a personas físicas | 82.941 | 9,0 | 16,5 | 7,5 |

En el Decreto 130/2025 hay 16.059 concesiones, todas de 3.000 €. En 14.328 de ellas consta un pago de 6.000 €.

Explicaciones posibles, en orden de verosimilitud:
1. Un segundo pago o una ampliación (p. ej., una ayuda complementaria) que se registra como pago sin actualizar el importe concedido.
2. Un error del dataset.
3. Pagos duplicados.

**Hay que verificarlo con las resoluciones de concesión y pago antes de sacar conclusiones.** Es una pregunta concreta para una solicitud de acceso a la información pública (Ley 1/2022) o para la Sindicatura.

## Límites
- Las comarcas de GVA Oberta y del ICV tienen nombres distintos; se ha hecho una tabla de equivalencias (Los Serranos = La Serranía…).
- `municipios_dana` es el listado oficial de la Generalitat (capas del ICV, `ingest/dana_municipios.py`): los 103 municipios del Decreto 164/2024 y sus ampliaciones, todos de la provincia de Valencia, con el nivel de riesgo de inundación; 85 de ellos están también en el Decreto 163/2024. Hasta el 11-12-2026 se usaba una aproximación de la BDNS (144 ayuntamientos con alguna ayuda DANA, incluidos 44 de Castellón con daños menores), que se conserva en `municipios_dana_bdns`.
- El cruce con el BORME es por denominación, y solo con claves no ambiguas.
- GVA Oberta no recoge las ayudas tramitadas por entidades del sector público instrumental que no publican en ella.

## Contratos de la Generalitat por la DANA (`dana_contratos`, `dana_contratistas`)

Son los contratos del REGCON marcados como DANA: 815 contratos por 607 M€, de los que 596 son de tramitación de emergencia (LCSP art. 120: sin licitación ni publicidad previa). A 11 de diciembre de 2026:

- **Concentración:** los tres primeros adjudicatarios se llevan el 27 %. Son PreZero (54,5 M€), Paprec (54,2 M€) y Urbaser (55,3 M€), todos de recogida de residuos y enseres.
- **Sin contratos previos con la Generalitat** desde 2019: 97 empresas (80,7 M€) más 9 UTE (20,5 M€). Las UTE se constituyen para cada obra y son «nuevas» por definición. Entre las empresas, la mayor es Paprec Servicio Ambiental (54,2 M€).
- **Constituidas menos de un año antes del contrato** (BORME): 3, todas por importes pequeños; la mayor, IKN Reformas (0,46 M€).
- **Reunión previa con altos cargos** (REGIA, 365 días antes): 41 contratos. Entre ellos PreZero, CHM, Eiffage, Agricultores de la Vega, Vías y Construcciones, Valoriza y PwC (1,8 M€, sin contratos previos).
- **Fecha incoherente:** 3 contratos fechados antes de la DANA, errores de tecleo del año en origen.

Ninguna de estas marcas indica irregularidad por sí misma. En una emergencia es lógico acudir a empresas con medios disponibles, y es frecuente que no hubieran contratado antes con la Generalitat. Las marcas sirven para priorizar la revisión de los expedientes de emergencia, que deben justificarse y comunicarse al Consell después (LCSP art. 120.1).
