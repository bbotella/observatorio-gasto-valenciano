# GVA Oberta y sus documentos de origen

La [guía de descarga](../descarga_manual_gvaoberta.md) describe la consulta en el navegador. Las descargas quedan en `data/raw/manual/gvaoberta/`, fuera del repositorio. La primera edición se organizó con la siguiente orden.

```
uv run python -m ingest.ordenar_manual ~/Downloads/gvaoberta_direct_links
```

Estructura resultante:
- `agenda/`;
- `convenios/`, con los anexos en `convenios/documentos/regc_doc_<id>.<ext>`;
- `compatibilidades/<año>/T<trimestre>_…`;
- `retribuciones/<tipo>/`;
- `encargos/<año>/`;
- `_descarga/`, con las notas y la lista de enlaces de la descarga;
- `indice.csv`: nombre original, tipo, bytes, sha256 y duplicados (1.622 ficheros son copias idénticas de otro, sobre todo anexos de convenios repetidos).

La extensión se deduce del contenido cuando falta. `ingest/gvaoberta_manual.py` lee estos ficheros sin acceder a la red.

## Actualización del 29 de diciembre de 2026

Los originales de esta revisión se obtuvieron en el navegador. Los lectores de GVA Oberta trabajan sobre archivos locales. El [estado del portal](https://bbotella.github.io/observatorio-gasto-valenciano/estado) publica los enlaces, huellas y fechas de los documentos utilizados. Las tablas de [datos de entrada](../../data/semillas) permiten repetir el análisis sin subir las páginas guardadas, sus sesiones, las firmas ni los datos personales de los PDF.

### Convenios y encomiendas

El [buscador de convenios](https://gvaoberta.gva.es/es/convenios) limita el tamaño de las páginas. Se guardó un control anual con importe desde 1 € y se dividió esa consulta en intervalos de importe disjuntos. El [lector](../../ingest/convenios.py) comprueba las cifras de cada tramo, el total de la búsqueda y la posible repetición de fichas.

| Firma | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Fichas únicas | 369 | 451 | 625 | 599 | 600 | 711 | 571 | 74 |

En los 4.003 resultados se repiten tres fichas. Las **4.000 distintas** suman 3.616.875.461,13 € de importe nominal. Pueden abarcar varios ejercicios y repartir la financiación entre distintas partes. Esta selección excluye los acuerdos sin importe positivo. Se han añadido 137 fichas por 21.807.918,80 € frente a la selección comparable de la descarga anterior. En tres se recuperó documentación alternativa. En las otras 134 se pudo leer el detalle, con 97 repartos que cuadran, 12 parciales, 24 sin desglose y una diferencia en [Fontilles](https://gvaoberta.gva.es/es/convenios?verDetalle=56957). Los 300.000 € de esta última ficha aparecen también en la [cláusula tercera](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1173072#page=6).

En la tabla y en la descarga CSV del buscador se recupera la puntuación y el símbolo del euro que algunas fichas codifican con bytes de Windows-1252 en posiciones de control. El signo � se conserva si ya figura así en origen. El 29 de diciembre se identificaron 358 fichas con signos recuperables y 119 con alguna pérdida de texto, una de ellas en ambos grupos. La corrección de presentación no modifica la identidad de la ficha ni la evidencia archivada.

El filtro específico de [encomiendas](encargos.md) devuelve 54 acuerdos, 49 de ellos con importe positivo ya incluido en el registro. Se conservan las cinco encomiendas de importe cero. Otras 33 fichas mencionan una encomienda en el título. Se distinguen de las clasificadas por el buscador.

En el [archivo de convenios y firmantes](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones#archivo-convenios), los diez CSV de Dades Obertes contienen 7.125 convenios y 14.233 registros de firmantes. La última fecha es el 22 de noviembre de 2021. Se identificaron 1.637 coincidencias por código y fecha, con 1.606 importes iguales al céntimo, 30 compatibles con un redondeo a cinco cifras significativas y una diferencia. El CSV indica cero en el código 7224, pero el [convenio con la Universidad de Alicante](https://gvaoberta.gva.es/auto/WSCONV/2021/Convenio%20UA_7224.odt) fija en su cláusula quinta un máximo de 30.000 €. Los 638 registros positivos desde 2019 sin esa coincidencia requieren revisión individual antes de ampliar el total.

### Del convenio a la concesión

En [33 casos documentados](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones#ayudas-convenios) se identifican el beneficiario, el concedente, el objeto, el importe y la convocatoria. Se conservan 32 convocatorias y 97 documentos de referencia. La comprobación de BDNS usa 24 textos de convenio y nueve fichas presupuestarias. Para identificar la ayuda en GVA se exige una única fila por NIF, convocatoria e identificador, con el mismo importe y fecha de concesión. Dos universidades pueden compartir convocatoria e identificador autonómico.

- En 31 casos coinciden las fechas de firma y concesión. En los otros dos se verificó la línea de financiación en el documento de [Iniciatives Solidàries](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1532651#page=4) y en el de la [Cátedra Maderamen](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=745019#page=4).
- GVA recoge pagos por 2.244.490,79 € en 16 de las 33 concesiones que suman 6.921.600 €. Las devoluciones se conservan aparte. La diferencia entre lo concedido y lo pagado no permite concluir que exista una deuda vencida.
- Cuando no se pudo abrir la ficha se cotejaron [REDIT](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=912443#page=5), [CSIC](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=941582#page=5) y el [acta del pleno de Sagunt](https://aytosagunto.es/media/dp1f3wia/pl231205_anonimizada.pdf#page=9). Esta última establece un máximo de 2.030 € y no forma parte del cruce de concesiones.
- La [ficha 62306](https://gvaoberta.gva.es/es/convenios?verDetalle=62306) etiqueta varios ficheros como convenio. Uno contiene los estatutos de la asociación. En la [página 4 del documento correcto](https://gvaoberta.gva.es/auto/WSRCNV/regconvenios/regc_doc_265076.pdf#page=4) se lee la misma línea S0975 y el mismo importe de 100.000 € que en la BDNS. El único adjunto de la [ficha 8186D](https://gvaoberta.gva.es/es/convenios?verDetalle=8186D) se refiere a un acuerdo con Abbott, aunque la ficha cita a Sanofi. Ese archivo no acredita la cuantía registrada.

### Fisabio

El [portal de transparencia de la fundación](https://fisabio.san.gva.es/es/fisabio/fisabio-abierta-portal-de-transparencia/cifras/convenios/) ofrece libros anuales desde 2019. El [contraste de obligaciones](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones#fisabio) localiza cada una de las 546 filas por libro y posición, incluidas las 36 sin cifra y las siete con una fecha de firma mal formada. Son 358 importes positivos, 152 ceros y 36 datos no cuantificados. La serie indica cuándo la propia fundación califica el texto de confidencial. El portal no extrae firmantes ni el objeto de los libros.

Se exige un número de inscripción completo y único en cada fuente, una mención a la fundación y la misma fecha de firma. La inscripción puede ser de un año posterior al de la firma. Los números repetidos no se resuelven por cercanía de importes. Hay 127 coincidencias exactas con la consulta desde 1 € por un importe registrado de 2.253.707,05 €. Otras [47 entradas positivas por 1.504.936,75 €](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones?fuentesFisabio=Coincide%20solo%20con%20el%20CSV#fisabio) coinciden con el CSV histórico y carecen de enlace con el corte actual. Se excluyen del total del registro y no se interpretan como gasto nuevo.

En las [seis diferencias de importe](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones?contrasteFisabio=Importes%20distintos#fisabio) se revisó el texto enlazado desde la propia fundación.

| Acuerdo | Qué permite comprobar el documento |
|---|---|
| [ViiV, cláusula segunda](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2021/31-viihealthcare.doc) | La aportación es de 24.000 € como en la ficha 8095D. El [libro de 2021](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2021/def-transparencia-2021-defweb.xls) consigna 240.000 € en la fila 31. |
| [Universidades, 2023](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2023/30-bil-convenio-unisalut2023-def-anon.doc) y [2024, páginas 6 y 7](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2024/21-marc/convenio-numero-49.pdf#page=6) | En cada convenio las universidades suman 130.000 € y Fisabio aporta otros 130.000 €. |
| [Cinco entidades, página 7](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2024/21-marc/convenio-numero-6.pdf#page=7) | Cada entidad financia un quinto de los 22.000 €. |
| [Medtronic, página 2](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2024/21-marc/convenio-numero-25.pdf#page=2) | El documento y GVA recogen 2.496,25 €. La fila 38 del libro de 2024 recoge 1.980 €. |
| [Universidades, 2026](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2026/envio-1/convenio-139.docx) | La cláusula tercera suma 185.500 € entre cuatro universidades y otros 185.500 € de la fundación. |

La [adenda de Sanofi](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2021/39-adenda-i-sanofi-ucv.docx) confirma en su apartado tercero 40.000 € anuales en 2021 y 2022. El importe de la ficha 8186D coincide con una anualidad. El contraste usa el documento de Fisabio junto con la fila 39 del libro de 2021.

En el [contraste con el CSV histórico](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones?archivoFisabio=Importes%20distintos#fisabio) se detectaron tres diferencias. Se revisó el documento que enlazan dos de los libros. La cláusula 2.1 de la fila 71 del [libro de 2019](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2019/def-transparencia-2019-def.xls) confirma 5.000 € y la cláusula cuarta de la fila 20 del [libro de 2020](https://fisabio.san.gva.es/media/upload/arxius/fisabio/fisabio-abierta/cifras/convenios/2020/def-transparencia-2020-2-def.xls) confirma 2.000 €. Los CSV 5798 y 6204 registran cero. Son aportaciones pactadas. El texto de la tercera inscripción, con 10 € de diferencia, figura como confidencial y queda sin comprobar.

La nota y la huella SHA-256 del adjunto se muestran solo si coinciden la inscripción, la fecha, la posición, la URL del libro, la disponibilidad pública y los importes de ambas fuentes. Se enlaza al libro de origen y se omiten los datos bancarios.

### Consultorios

El [modelo de Sanidad](https://gvaoberta.gva.es/auto/WSRCNV/regconvenios/regc_doc_246443.pdf#page=7) incluye 411 líneas numeradas por un total de **19.496.408 €**. El [lector local](../../ingest/ambulatoria.py) reproduce los números y las cuantías de las páginas 7 a 18. Se revisan visualmente los nombres y los centros. La cláusula de la página 3 permite que el último trimestre se liquide al año siguiente. Es una previsión plurianual.

En la [comparación con el registro](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones#sanidad) se enlazan 410 líneas. En 408 cuadra la aportación prevista, incluidas 14 fichas en las que el importe total incluye a ambas partes. Se mantiene la identificación impresa de Alcoi y, por separado, la del inventario oficial. Una ficha adicional corresponde a Bonalba, en Mutxamel. Meliana sigue sin un enlace confirmado en la consulta.

- El [convenio municipal de Quatretondeta](https://transparencia.quatretondeta.es/wp-content/uploads/2025/09/Convenio-colaboracion-entre-la-Generalitat-Valencia-y-el-Ayuntamiento-para-la-prestacion-de-asistencia-sanitaria-ambulatoria-2025-2029-1.pdf#page=3) señala 8.800 €, la cifra del modelo. La ficha del registro indica 52.680 €. Se conservan ambas lecturas.
- En Gandia el registro indica 197.472 € y el modelo 276.960 €. El [acuerdo de la Junta de Gobierno](https://gandia.sedelectronica.es/preview-document/54c3fbfc-6d0f-4788-980b-58baf50dad1b) permite comprobar la aprobación. Falta el desglose firmado para determinar el alcance de la diferencia.

#### Movimientos de Atención Primaria

[Comparación con las anotaciones de tesorería](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones#primaria) · [Modelo de Sanidad, páginas 3 y 4](https://gvaoberta.gva.es/auto/WSRCNV/regconvenios/regc_doc_246443.pdf#page=3)

La cláusula segunda remite al capítulo II y al programa 412B21. La tercera fija pagos trimestrales con justificación del gasto y posibilidad de acumular cuantías. Para contrastar la pauta se seleccionan los apuntes positivos de la Dirección General de Atención Primaria (ente G001, sección G0110, centro G01100204) en el concepto 22699, «Otros gastos diversos». Se exige una fecha, ausencia de endoso, denominación explícita de entidad local y un único NIF de corporación local en el directorio por esa denominación. El fichero de movimientos carece de programa e identificador de convenio.

La referencia de cada línea se calcula en céntimos dividiendo la previsión entre los trimestres del periodo completo. No se asigna un apunte a un centro por su importe. Si hay varias líneas, falta la ficha, difieren el NIF o la fecha final o se necesita redondear, se conserva la anotación sin calcular la referencia. Solo se comparan los ejercicios comprendidos en la vigencia del modelo. La imputación del último trimestre al ejercicio siguiente queda fuera de esta comparación.

Los movimientos se agrupan por fecha, ejercicio, mes, NIF e importe, conservando el número de apuntes. El enlace lleva al fichero mensual. No se exportan los nombres del campo de terceros, números de factura ni datos de endosatarios. Una coincidencia de cuantía no acredita la causa del pago. Varias anotaciones el mismo día pueden incluir liquidaciones de distintos periodos.

### Servicios sociales

Se comprobaron los seis índices provinciales enlazados desde [Contratos programa](https://gvaoberta.gva.es/es/contractes-programa). Son 220 contratos, 20 adendas, una extinción y una subsanación. El [lector](../../ingest/contratos_programa.py) verifica las anualidades en los dos idiomas. Las [fichas económicas](https://bbotella.github.io/observatorio-gasto-valenciano/sociales) distinguen la aportación de la Generalitat de la local. El NIF permite resolver referencias repetidas.

- En 219 de los 220 contratos el total de la cláusula sexta coincide con las fichas. En Xixona difieren en 10.000 € anuales. Se conservan ambas cifras y se usa la que permite reconstruir las líneas y anualidades.
- Las adendas añaden 6.838.000,13 € en 2026. Tras la extinción de La Baronia y la subsanación de Manises, la variación neta es de 6.722.680,13 €. La aportación revisada de la Generalitat para 2026 es de 317.216.625,67 €.
- Se cotejan 434 concesiones de BDNS, de las que 413 coinciden con la aportación original del bloque y 433 coinciden con el importe en GVA. En Ayora la ficha estatal indica 597.287,50 € y la autonómica 260.787,50 €. Se muestran los 126.187,50 € de pagos registrados por la Generalitat aparte de los pagos con cuantía concedida coincidente.

### Publicidad, agenda y viajes

- Los [62 documentos de publicidad](https://gvaoberta.gva.es/es/publicidad-y-promocion-institucional) incluyen un catálogo histórico de 34 archivos de 2015 a 2018. De 2019 a 2025 hay 9.441 líneas por medio y 1.733 por campaña. Las dos perspectivas sobre el mismo gasto se consultan por separado. [En 2025](https://bbotella.github.io/observatorio-gasto-valenciano/medios?ejercicioPI=2025#acciones) las campañas suman 18.336.707,22 € y los medios 18.192.130,01 €. La diferencia de 144.577,21 € queda visible.
- El [resumen de actividad](https://bbotella.github.io/observatorio-gasto-valenciano/cargos#viajes) recoge 247.254 actos de agenda de las legislaturas X y XI y 15.502 obsequios de las legislaturas IX a XI. El CSV de viajes de la XI incluye 2.041 registros y carece de importes. Los totales económicos se limitan a las ediciones con cuantías. Se publican agregados, sin nombres ni descripciones individuales. El cruce de empresas con agendas mantiene la muestra del 11 de diciembre.
- La [consulta individual de pagos](https://gvaoberta.gva.es/es/consulta-pagos-generalitat) pide identificación o información privada del proveedor. Para la [tesorería](https://bbotella.github.io/observatorio-gasto-valenciano/tesoreria?vista=expedientes) se usan los movimientos y la caja fija de Dades Obertes.

## Archivo del 11 de diciembre de 2026

| Sección | Contenido | Uso |
|---|---|---|
| Agenda de altos cargos (`agenda/agenda.jsonl`) | 107.537 actos de 281 titulares, de jul. 2023 a dic. 2026: fecha, titular, cargo, conselleria, título y lugar | `agenda_altos_cargos`; cruce con empresas en `analysis/agenda.py` |
| Registro de convenios (`convenios/detalle.jsonl` y anexos) | 10.198 convenios (2014–2026), 4.225 M€; ficha en texto con fechas, objeto, importe, materias y entidades firmantes | `convenios_gva` y `convenios_gva_partes` |
| Compatibilidades (`compatibilidades/`) | 43 listados trimestrales (RTF, XLS, DOCX, ODT y PDF) | `ingest/compatibilidades.py` → `compatibilidades` (1.397 autorizaciones); cruce interno con contratistas en `analysis/compatibilidades.py` (no se publica: identificaría a empleados) |
| Retribuciones (`retribuciones/`) | 299 documentos (alta dirección de sanidad y otros) | `ingest/retribuciones.py` → `retribuciones_puestos` y `retribuciones_nombramientos`; en el portal: Contexto político → Retribuciones (sin nombres) |
| Encargos a medios propios (`encargos/`) | 26 PDF de 2019–2023 | `data/raw/gvaoberta_proc/encargos.parquet` (`ingest/encargos.py`); ver `encargos.md` |

**Pendiente el 11 de diciembre** · pagos de la Generalitat, organigrama, publicidad institucional, obsequios y viajes, contratos-programa. Hay 2.572 convenios sin número de registro en la ficha y unos cientos de anexos que daban error 404 (`convenios/fallidos.txt`).

## Agenda ↔ empresas (`analysis/agenda.py`)

1. **Empresas:** se buscan en los títulos de los actos las sociedades anónimas y limitadas (NIF A o B) que han contratado o recibido ayudas de la Generalitat por al menos 50.000 €.
   - Se compara su denominación sin forma jurídica con los grupos de 1 a 6 palabras del título.
   - Se descartan las sociedades públicas y las denominaciones sin ninguna palabra distintiva: no cuentan las palabras que aparecen en más del 0,2 % de los títulos, los apellidos frecuentes en el BORME ni los nombres de municipios.
   - Resultado: 920 actos con 315 empresas.
2. **Gasto posterior:** contratos del REGCON y ayudas de GVA Oberta de la **misma conselleria** en los 365 días siguientes.
   - Se marcan los no competitivos: negociado, emergencia, adjudicación directa o menor.
   - 57 empresas tienen contratos posteriores.
   - Los grandes proveedores sanitarios dominan por número de contratos, sin que eso implique relación con la reunión.
3. **Portal:** Contexto político → «Agenda de los altos cargos y empresas».
