# Empresas vinculadas y reparto de contratos menores

- **Código:** `analysis/redes.py`.
- **Tablas:** `redes_grupos`, `redes_organos`, `fraccionamiento_vinculadas`, `lotes_vinculadas`, `subvenciones_vinculadas` y `conflictos_segundo_grado` (esta última no se publica).
- **Portal:** Indicadores de riesgo → Empresas vinculadas. Se muestran solo empresas, nunca las personas que las vinculan.

## Método
1. **Vínculos.** Dos empresas adjudicatarias (PLACSP o REGCON, emparejadas con su hoja registral por denominación) están vinculadas si comparten una persona, física o jurídica, con **cargo de control** en el BORME: administrador, consejero, presidente o socio fundador.
   - No cuentan los apoderados, que encadenaban empresas sin relación (abogados, representantes de bancos).
   - Se descartan las personas con cargo en más de 8 sociedades.
2. **Grupos.** Son las componentes conexas del grafo de vínculos. Los grupos de más de 30 empresas son cadenas de vínculos poco significativas y quedan fuera. Hoy solo hay uno, de 58 empresas.
3. **Reparto de menores.** Se buscan contratos menores del mismo órgano y tipo adjudicados en 12 meses a empresas de un mismo grupo que **juntas** superan el límite del contrato menor (15.000 € en servicios y suministros, 40.000 € en obras; el umbral del TRLCSP antes de marzo de 2018 y 50.000 € en los suministros y servicios de universidades, centros de investigación y del SNS) aunque ninguna lo supere por separado. Es la forma de fraccionamiento (LCSP art. 99 y 118) que no detecta el indicador por adjudicatario.

## Resultado (11-12-2026)
- **Grupos:** 1.472 empresas adjudicatarias forman parte de algún grupo.
- **Órganos que contratan con dos o más empresas del mismo grupo:** 1.054 casos, 1.575 M€ (al rellenar `organo_id` en los contratos sin id de plataforma, diciembre de 2026, se juntan órganos que antes iban por nombre). Están en el portal: Indicadores → «Órganos que contratan con varias empresas de un mismo grupo».
- **Reparto de menores entre empresas vinculadas:** 724 contratos, 5,6 M€, en 150 órganos (eran 910 antes de aplicar las reglas V1–V3 de `docs/analisis/revision_menores.md`: umbral de 50.000 € de la DA 54.ª para los agentes de ciencia y del SNS, sin emergencias y sin contar dos veces el mismo contrato de PLACSP y REGCON). El patrón más repetido son las **obras y el mantenimiento en departamentos de salud** (Requena, Alcoy, La Fe y otros): varias empresas de mantenimiento o construcción vinculadas entre sí reciben contratos menores que juntos superan el límite cada año.
- **Corrección:** una primera versión trataba como un solo órgano todos los contratos de PLACSP sin identificador de órgano, y mezclaba contratos de administraciones distintas. Ahora, si falta el identificador, se usa el nombre del órgano.

## Indicadores añadidos (14-12-2026)

### Lotes ganados por empresas vinculadas (`lotes_vinculadas`)
- **Método.** Se buscan licitaciones en las que dos o más empresas del mismo grupo ganan lotes distintos o son adjudicatarias a la vez:
  - en PLACSP, por contrato, con los resultados por lote; el NIF del adjudicatario se empareja con la hoja registral por su denominación más frecuente;
  - en el REGCON, por órgano y expediente.
- **Señal fuerte (`solo_ofertas_del_grupo`).** Ningún lote recibió más ofertas que empresas del grupo adjudicatarias, así que la competencia pudo ser solo aparente:
  - las ofertas de un mismo grupo tienen reglas propias (LCSP art. 149.3 y RGLCAP art. 86);
  - los indicios de colusión deben comunicarse a la CNMC (art. 132.3);
  - no se aplica a los contratos menores, que en PLACSP declaran casi siempre una oferta.
- **Resultado:** 70 licitaciones con 7,6 M€ adjudicados a empresas del mismo grupo (33 no son menores). Seis tienen la señal fuerte:
  - dos procedimientos de emergencia de Sanidad de 2020 con NISA y Vithas Alicante (COVID, una oferta por lote);
  - las obras del Hospital de Requena (julio de 2026): Plena Instalser y Acerta ganan 3 de los 4 lotes, con 2 ofertas como máximo por lote. Las mismas empresas aparecen en el reparto de menores de ese departamento;
  - el alojamiento del Patronato de Fiestas de Castellón (2024 y 2025): Nealis Hospitality y Hoteles Orange, con una oferta por lote;
  - la publicidad institucional de Ondara (2025), por procedimiento negociado.

### Ayudas a empresas vinculadas en la misma convocatoria (`subvenciones_vinculadas`)
- **Método.** Se usa un grafo propio con las empresas beneficiarias de la BDNS, con las mismas reglas de vínculo. Para cada convocatoria y grupo se calcula:
  - el importe y el número de empresas del grupo;
  - la cuota sobre el total de la convocatoria.
- **Por qué interesa.** Las bases suelen limitar la ayuda por beneficiario, y las reglas de ayudas de Estado (*minimis*, definición de pyme) cuentan como una sola empresa a las que tienen el mismo control.
- **Resultado:** 1.055 casos (531 grupos, 112 M€). 694 son de concurrencia; el resto son préstamos o concesiones directas.
  - En 18 casos el grupo se lleva el 20 % o más de la convocatoria.
  - Por ejemplo, en las ayudas a la renovación de flotas de autobuses (26 beneficiarios), dos grupos se llevan el 23 % y el 21 %.
  - Hay que leer las bases de cada convocatoria: muchas no tienen límite por grupo.

### Conflictos de segundo grado (`conflictos_segundo_grado`, interno)
- **Método.** Se parte de las empresas de una coincidencia cargo público–BORME (`coincidencias_borme`). Se buscan otras empresas vinculadas a ellas por **otra persona** con cargo de control que contratan con la Generalitat (REGCON) o reciben ayudas suyas durante el cargo o en los dos años siguientes.
  - Se excluyen las empresas públicas y mixtas, donde el cargo es consejero en representación de la administración.
  - Se excluyen los nombres repetidos en más de cinco hojas registrales.
- **Resultado:** 689 registros, 10 personas y 19 empresas vinculadas.
- **Límites.** Es una coincidencia de nombres con dos saltos en el grafo, así que hay muchos falsos positivos:
  - sociedades de capital riesgo que enlazan sus participadas;
  - grandes grupos con consejeros compartidos.
  - Sirve solo para elegir qué expedientes mirar. No se publica porque contiene nombres de personas.

## Límites
- El BORME solo cubre la Comunitat desde 2019, y el emparejamiento empresa–hoja es por denominación: se escapan vínculos.
- Dos personas distintas con el mismo nombre pueden crear un vínculo falso.
- Compartir administrador no implica actuar concertadamente. Las filiales de un grupo pueden especializarse legítimamente.
