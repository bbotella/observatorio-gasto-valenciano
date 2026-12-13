# Etiquetas externas a nivel de contrato: fuentes evaluadas

Estado: **evaluado y descartado por ahora** (2026-12-12). No hay módulo de ingesta ni semilla
en el repositorio.

## Para qué

La validación de la puntuación de contratos (`analysis/validacion_contratos.py`,
`docs/analisis/validacion_sindicatura.md`) se apoya en 340 contratos de informes de la
Sindicatura de Comptes emparejados con PLACSP. Son pocos y los intervalos salen anchos. Se
buscaron más etiquetas **por contrato** (expediente, órgano, adjudicatario, año) en fuentes
públicas. Un caso solo sirve si se puede atar a un contrato concreto de la tabla `contratos`.

Criterio fijado de antemano: si una fuente da menos de 20 casos emparejados con PLACSP, se
documenta y no se incorpora.

## Resumen

| Fuente | robots.txt / condiciones | Viable | Casos de contratación | Emparejados con PLACSP |
|---|---|---|---|---|
| Agència Valenciana Antifrau (antifraucv.es) | Permite el acceso salvo `/wp-admin/` y **`/*?`** (cualquier URL con parámetros) | Técnicamente sí | 121 (2020-2025) | **14 casos / 24 contratos** por expediente |
| CENDOJ (poderjudicial.es) | robots.txt permite `/search/` con `Crawl-delay: 5`, pero el **aviso legal prohíbe la descarga masiva y crear bases de datos** sin acuerdo con el CENDOJ | No | – | – |
| TACRC (hacienda.gob.es) | robots.txt no excluye el buscador, pero el **buscador de resoluciones exige captcha** | No (automatizado) | – | – |
| Tribunal de Cuentas (tcu.es) | Sin respuesta (ni `robots.txt`) desde este equipo | No comprobado | – | – |

Ninguna fuente supera el umbral. La AVAF se queda en 14 casos emparejados de forma fiable, y
además concentrados (un solo caso aporta 6 de los 24 contratos).

## Agència Valenciana Antifrau

### Qué publica

- **Listados anuales de resoluciones finales de investigación**,
  `https://www.antifraucv.es/informacion-de-relevancia-juridica/resoluciones-de-investigacion-AAAA/`,
  solo para **2022 a 2025** (78, 62, 64 y 16 PDF; 2026 todavía no existe). Cada entrada lleva
  la fecha y el título («DD.MM.AAAA – Resolución de conclusión de actuaciones. Ayuntamiento
  de X») y enlaza a un PDF en `/wp-content/uploads/`.
  - **2022**: casi todas son **escaneadas** (imagen sin capa de texto). Sin OCR en el equipo
    (no hay `tesseract`) no se pueden leer, pero la memoria de 2022 las resume.
  - **2023 y principios de 2024**: resolución completa con texto (antecedentes,
    requerimientos, conclusiones y parte dispositiva). Citan el **código de expediente de
    contratación** cuando la denuncia trata de un contrato concreto (p. ej.
    `04101/2021/103-SU` del Ajuntament de València). Los nombres de personas y empresas
    aparecen tachados.
  - **Desde mediados de 2024**: «fichas de investigación finalizada» **anonimizadas**. Ya no
    nombran la entidad (solo «Ayuntamiento.»), así que casi nunca se pueden emparejar.
- Los años **2018-2021** solo están en el portal de transparencia
  (`/transparencia/?pk=...`), con URLs que el robots.txt excluye (`Disallow: /*?`). No se
  usaron.
- **Memorias anuales** (`/memorias_avaf/`). Las de **2020, 2021, 2022 y 2023** traen una ficha
  por investigación finalizada: «N.N.N Denominación: Entidad. Asunto», «Expediente:
  AAAA/G01_0X/NNNNNN», «Descripción», «Se ha verificado…» y «Resultado». Avisan de que no
  incluyen datos que identifiquen a personas físicas. Las de 2024 y 2025 ya no tienen fichas.
- Otras publicaciones: recomendaciones y catálogos de riesgos. Son genéricas y no citan
  expedientes.

### Prototipo y resultados

Se probó un extractor (en el estilo de `ingest/sindicatura_contratacion.py`):

1. Descubrimiento de los 4 listados anuales y de las 6 memorias: 227 PDF, unos 720 MB.
2. `pdftotext -layout`. Resoluciones y fichas: título, «Denuncia:», antecedentes y
   conclusiones o parte dispositiva. Memorias: bloques entre cabeceras numeradas que preceden
   a «Expediente:».
3. Filtro de contratación: menciones a contrato, licitación, adjudicación, fraccionamiento o
   enriquecimiento injusto, y fuera los casos de personal (procesos selectivos, bolsas,
   productividades, incompatibilidades).
4. Resultado (`archivo` / `irregularidades` / `remision` a Fiscalía, Tribunal de Cuentas o
   juzgado) y categorías con las mismas claves que la Sindicatura (`fraccionamiento`,
   `enriquecimiento_injusto`, `modificaciones_prorrogas`…), más `conflicto_interes` y
   `sobrecoste`.
5. Deduplicación por número de expediente de la AVAF: la resolución prevalece sobre la ficha
   de la memoria.

Salida: **121 casos de contratación**. Por fuente, 63 de memorias y 58 de resoluciones o
fichas. Por año, 2020: 10, 2021: 32, 2022: 33, 2023: 23, 2024: 20 y 2025: 3. El órgano se
identifica en 107. Solo **30 citan algún código de expediente de contratación**. Por
resultado, 92 con irregularidades, 24 archivados y 5 remitidos. Las categorías más
frecuentes son documentación del expediente (58), enriquecimiento injusto (37),
fraccionamiento (31), ejecución y recepción (28) y modificaciones o prórrogas (28).

Emparejamiento con la copia del almacén (`contratos`, solo lectura). El órgano se compara por
el nombre normalizado («Ayuntamiento de X» / «Ajuntament de X», con alias
castellano/valenciano y palabra completa, para no confundir Albal con Albalat). La ventana va
de 8 años antes de la resolución a 2 después:

| Criterio | Casos | Contratos |
|---|---|---|
| Expediente exacto, mismo órgano | 12 | 22 |
| Código distintivo único en PLACSP (`TCV10/21NS`, `CNME21-SDGOC-211`) | 2 | 2 |
| **Total fiable** | **14** | **24** |
| Objeto parecido, mismo órgano (aproximado) | 30 | – |
| Sin emparejar | 77 | – |

Los 14 fiables: 9 con irregularidades, 4 archivados y 1 remitido a Fiscalía. Son de Orba, La
Yesa, Santa Pola, Torrevieja (2), Consorci de Museus, València (camión escenario Gran Fira
2021), Conselleria de Sanitat, Turisme CV, Chiva (2, ambos archivados, con 3 y 6 contratos),
Jalance, Oriola y Presidència de la Generalitat.

Revisados a mano, los emparejamientos por objeto **casi nunca son el contrato investigado**.
Son el contrato anterior o el posterior al periodo irregular: la licitación que regulariza un
servicio prestado sin contrato (catering de centros ocupacionales, ORA de València,
actividades escénicas del Teatre El Musical) o un contrato de nombre parecido en otro edificio
o servicio. Solo dos son claramente el mismo contrato: fiestas de la Virgen del Rosario de
Rojales y Bonica Fest 2019 de València. No valen como etiquetas.

### Por qué casa tan poco

- Buena parte de las investigaciones de contratación de la AVAF tratan de **gasto sin
  contrato**: enriquecimiento injusto, reconocimientos extrajudiciales, facturas sin
  expediente. Por definición, esos gastos no están en PLACSP.
- Muchas tratan de **contratos menores** de ayuntamientos pequeños. No siempre se publican en
  PLACSP y, cuando se publican, el expediente lo numera el gestor de expedientes municipal
  (`10695/2021`) y no coincide con el que cita la AVAF.
- Las resoluciones de 2022 están escaneadas y las fichas desde mediados de 2024 están
  anonimizadas, sin entidad.
- El periodo publicado sin parámetros (2022-2025) es corto, y en él se resuelven sobre todo
  denuncias de 2020-2022.

### Si se retoma

- Se ganarían algunos casos con **OCR** de las resoluciones escaneadas de 2022 (unos 50 PDF;
  la memoria de 2022 solo da el resumen, casi nunca el código de expediente). Ese año ya está
  cubierto en parte por las fichas de la memoria.
- La AVAF publica unas 60-80 resoluciones al año, pero las fichas anonimizadas actuales no
  sirven para emparejar. Habría que pedir a la AVAF que publique la entidad y el expediente de
  contratación.
- Usar los 14 casos solo como **comprobación cualitativa** (¿qué puntuación tienen esos 24
  contratos?), no como muestra de validación.
- El prototipo (extractor, script de emparejamiento y semilla de 121 casos) quedó fuera del
  repositorio: los ficheros temporales de esta sesión
  (`.../scratchpad/prototipo_antifraucv/`) se pueden perder. Rehacerlo cuesta unas pocas
  horas siguiendo esta descripción.

## CENDOJ (Poder Judicial)

- `https://www.poderjudicial.es/robots.txt`: `User-agent: *` con `Crawl-delay: 5`. Excluye
  `/search_old/`, las notas de prensa y documentos de interés, pero **no** `/search/`.
- El buscador (`/search/indexAN.jsp`) lleva un **aviso legal**: «El usuario de la base de
  datos podrá consultar los documentos siempre que lo haga para su uso particular. **No está
  permitida** la utilización de la base de datos para usos comerciales, **ni la descarga
  masiva de información. La reutilización de esta información para la elaboración de bases de
  datos** o con fines comerciales debe seguir el procedimiento y las condiciones establecidas
  por el CGPJ a través de su Centro de Documentación Judicial». El formulario además carga un
  captcha.
- **No se usó.** La vía sería pedir al CENDOJ la reutilización. Las sentencias penales de la
  Audiencia Provincial y del TSJCV sobre prevaricación o malversación en contratación existen,
  pero no se pueden recoger de forma sistemática sin ese acuerdo. Además, las resoluciones
  están anonimizadas y rara vez citan el código de expediente.

## TACRC (Tribunal Administrativo Central de Recursos Contractuales)

- `https://www.hacienda.gob.es/robots.txt` solo excluye ficheros concretos de RRHH y boletines.
- El buscador de resoluciones
  (`/es-es/areas tematicas/contratacion/tacrc/paginas/buscadorderesoluciones.aspx`) es una
  aplicación que llama a `/api/MinhacSearchController/GetResultsForFilter` sobre la biblioteca
  `/TACRC/Resoluciones`, con **`CaptchaSettings: { visible: true }`**. Saltarse el captcha o
  enumerar la biblioteca documental por otra vía iría contra la intención del sitio. **No se
  usó.**
- Interés, si se consiguiera por otra vía (petición de acceso o reutilización): resuelve
  recursos especiales de la Generalitat y de su sector público por convenio. Cada resolución
  cita órgano, expediente y licitador, y un recurso **estimado** es una etiqueta de
  irregularidad en la licitación (no de corrupción) bien atada al expediente.

## Tribunal de Cuentas

- `https://www.tcu.es/robots.txt` no respondió (conexión fallida, dos intentos). Además, la
  fiscalización externa de las entidades de la Comunitat Valenciana corresponde sobre todo a
  la Sindicatura de Comptes, que ya se usa. No se siguió.

## Reglas respetadas

- robots.txt leído antes de descargar de cada dominio. No se accedió a gvaoberta.gva.es ni a
  www.gva.es.
- User-Agent genérico de `ingest.http`, pausa ≥ 1,2 s entre descargas de la AVAF y unas pocas
  peticiones sueltas al resto.
- No se guardan datos de personas físicas. Los documentos de la AVAF ya vienen tachados, el
  prototipo pasaba los resúmenes por `anonimizar` y solo conservaba NIF de personas jurídicas
  (descartando el de la propia Agencia, `Q4601431B`, que sale en el pie).
- No se abrió `data/warehouse.duckdb`. El emparejamiento usó una copia en solo lectura.

## Prototipo y comprobación cualitativa (12-12-2026)

El prototipo se guarda para poder retomarlo:
- extractor: `analysis/revision_pesos/avaf/antifraucv_etiquetas.py`;
- emparejamiento: `analysis/revision_pesos/avaf/emparejar_etiquetas_externas.py`;
- los 121 casos extraídos: `data/raw/antifraucv/etiquetas_contratacion.jsonl` (fuera de git).

No forma parte del pipeline.

Con 14 casos no se puede validar, pero sí comparar la puntuación máxima de sus contratos con la de toda la población:

| Grupo | Casos | Puntuación > 0 | Puntuación ≥ 1 |
|---|---:|---:|---:|
| AVAF con irregularidades o remisión | 10 | 4 | 2 |
| AVAF archivados | 4 | 1 | 0 |
| Todos los contratos | — | 16 % | 3 % |

Los casos con irregularidades tienen alertas con más frecuencia que la media, aunque son sobre todo licitaciones y la población está dominada por los menores. Va en la misma dirección que la validación con la Sindicatura, pero es anecdótico.

### Lectura manual de las resoluciones escaneadas de 2022 (13-12-2026)

Sin `tesseract`, se leyeron a mano (herramienta de lectura de PDF sobre imágenes) las resoluciones de 2022 que son imagen, sin capa de texto.

- **Documentos**: 36 PDF escaneados (17 a 94 páginas, unas 1.500 en total). De cada uno se leyó la primera página (cabecera, número, fecha, expediente AVAF y asunto) y, en los de contratación, los antecedentes que citan expedientes y las 3-4 últimas páginas (conclusiones y parte dispositiva). No se leyó cada documento completo: el cuerpo de los que citan muchos expedientes puede tener códigos que no se recogieron.
- **No son de contratación (17, descartados)**: espectáculo «Els 40 València POP» (20220110), proceso selectivo de Sueca, conflicto de interés del diputado de Deportes (subvenciones), personal de Cortes de Pallás, Ibi y Font Roja (medio ambiente, 3 PDF), Paterna (personal), Albal (empleo público), Educación («La Monsina»), Benidorm (policía local y concurso de escaparates), Algemesí (oposiciones), AVSRE (vehículo oficial), San Antonio de Benagéber (función pública), Xàbia (licencias de locales) y Oropesa (ocupación de dominio público; se leyó solo la primera página).
- **De contratación: 19 resoluciones.** 13 completan casos que ya estaban en la semilla (solo con el resumen de la memoria, sin expedientes) y 6 son nuevos (Castelló de Rugat, Alcoi C.1137, València bus turístico, Junta Central Fallera, Xàtiva y València redes sociales de teatros). Una de las 19 (20220608, València, contratos menores de Medio Ambiente) es el duplicado escaneado de la resolución 522, ya extraída de otro PDF con texto como «archivo»: se corrigió a `irregularidades` con recomendaciones.
- **Registros**: 127 (antes 121). Marcados `fuente_texto: "ocr"`, con el fichero (`fichero`), el número de resolución, el adjudicatario persona jurídica y los importes cuando constan. No se transcribe ninguna persona física. La copia anterior está en `data/raw/antifraucv/etiquetas_contratacion_antes_ocr.jsonl`.
- **Expedientes**: los casos con al menos un código pasan de 30 a 36 (códigos de contratación leídos, p. ej. 228/2006 a 63/2010 de Torrevieja, E-02101-2016-000061/344/365 y E-04101-2020-000207 de València, 5/2020 y 106/2017 de Torrevieja, 44/AJ/2015 de Divalterra, 34487/2021 y C1137 de Alcoi, E-02901-2019-001170 y E-04101-2019-000123 de València, E-01905-2019/2020-xxxxxx de los teatros).
- **Emparejamiento fiable (por expediente)**: de **14 casos a 17** (12 → 13 por expediente exacto, 0 → 2 por prefijo, 2 por código único). Los nuevos: Alcoi C.1137 (exacto), y por prefijo València escuelas infantiles (04101/2020/207-O) y València Bonic/a Fest (04101/2019/123-ser).
- **Por qué no más**: la mayoría de las resoluciones de València citan códigos internos del gestor (`E-01801-…`, `E-08001-…`, `E-01905-…`) que no son los del Servicio de Contratación publicados en PLACSP (`04101/AAAA/N`). Solo emparejan cuando la AVAF cita también el código del Servicio de Contratación. Muchas resoluciones de enriquecimiento injusto (Torrevieja, Massamagrell, Algueña, Rugat, Xàtiva) tratan precisamente de servicios **sin contrato**, por lo que no existen en PLACSP: ahí la ausencia de emparejamiento es esperable.

Dudas de lectura:
- Los códigos `04101/2020/207` y `04101/2019/123` se **infirieron** del texto «E/04101/2020/207» y «E-04101-2019-000123 del Servicio de Contratación»; el formato PLACSP coincide, pero es una inferencia. Los códigos `E-08001-2018-000036-00` etc. (Medio Ambiente, València) se rellenaron a 6 dígitos a partir de «E 08001 2018 36» y no tienen contraparte en PLACSP.
- `2020/G01_02/27` (Massamagrell): la memoria lo daba como `2021/G01_02/27`; la cabecera de la resolución dice `2020 G01_02 000027`.
- Los PDF escaneados no están en `documentos.jsonl` y no se conoce el mes de subida; por eso `url` es `antifraucv:<fichero>` en los 6 casos nuevos.
- Las categorías de los casos solo leídos por primera página y conclusiones (Xàtiva, Torrevieja 2022-01, Rugat) son una apreciación a partir de las recomendaciones.
