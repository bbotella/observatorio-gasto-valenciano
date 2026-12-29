# Financiación de los partidos: primeros cruces

- **Código:** `analysis/partidos.py`, más `analysis/ciclo_electoral.py`.
- **Tablas:** `partidos_*` y `ciclo_electoral_*`.
- **Portal:** página «Financiación de los partidos».
- **Fecha:** diciembre de 2026.
- **Fuentes:** `docs/fuentes/financiacion_partidos.md`, `sindicatura_partidos.md`, `tcu_partidos.md`, `partidos_transparencia.md` y `financiacion_publica_partidos.md`.

## 1. Subvenciones electorales de Les Corts

Para 2023 se compara, por partido:
- lo que corresponde por escaños y votos;
- lo subvencionable tras la fiscalización de la Sindicatura;
- lo concedido en la BDNS (anticipo más liquidación).

**Resultados:**
- En **PP, PSOE, Compromís y Vox** lo concedido coincide al euro con lo subvencionable. El PP se queda por debajo de lo que le correspondería por resultado (0,84 M€ frente a 1,17 M€), porque la subvención no puede superar los gastos justificados.
- **Ciudadanos cobró un anticipo de 174.026 € y no tenía derecho a subvención.** No obtuvo escaños ni el 3 % de los votos; la Sindicatura lo confirma.
- **Unides Podem-EUPV** cobró 78.648 € de anticipo para una subvención de 61.706 €: **16.941 € a devolver**.

**Comprobado (13-12-2026): los dos lo han reintegrado.** La BDNS no publica reintegros, pero los datos de ayudas de la Generalitat (dadesobertes.gva.es, `eco-gvo-subv-2023`, columna de reintegros) sí:
- Ciudadanos: 174.026,16 €, el anticipo íntegro.
- Unides Podem-EUPV: 19.641,12 €. Son 2.700 € más de lo calculado, que pueden ser intereses de demora o un ajuste de la liquidación.

El fichero no indica la fecha del reintegro.

La Sindicatura no ha propuesto reducir ninguna subvención electoral en ninguna elección entre 1999 y 2023.

## 2. Subvención anual de funcionamiento

Lo concedido de 2024 a 2026 por la Subsecretaría de Justicia e Interior se ajusta a **5.943 € por escaño y 0,52 € por voto** al año (resultados de 2023), con diferencias de menos de 50 €. No hay ningún partido fuera de la fórmula.

## 3. Dotaciones de grupos municipales pagadas al NIF del partido

Nueve combinaciones de ayuntamiento y partido figuran en la BDNS con el NIF del partido como beneficiario (2022-2024), por unos 65.000 € en total:
- Calp, Almoradí, Ibi, Nules, Pinoso y Callosa d'en Sarrià;
- con el PSOE en seis casos y el PP y EUPV en el resto.

El Tribunal de Cuentas (informe n.º 1.554 y moción n.º 1.620) pide NIF y cuenta propios del grupo para que la dotación no financie al partido.

**Comprobación (13-12-2026).** Fuentes: los decretos y acuerdos que los ayuntamientos adjuntan a las convocatorias en la BDNS (API pública) y el informe de la Sindicatura de Comptes sobre los grupos municipales de 2022. Las sedes electrónicas (`*.sedelectronica.es`) y el BOP de Alicante las prohíben a los agentes automáticos en su robots.txt, así que no se han consultado.

| Ayuntamiento y partido | Resultado |
|---|---|
| Calp, PSOE | **Confirmado.** Cinco decretos de autorización, disposición y reconocimiento de la obligación (2022-2023) tienen como tercero el NIF G28477727. Los demás grupos cobran con NIF propio. La Sindicatura confirma que no se exigió el NIF de grupo en el mandato 2019-2023. Desde 2024, el grupo cobra con NIF propio. |
| Nules, PSOE | **Confirmado** para el 1.er trimestre de 2023: el decreto 2023-0891 tiene como tercero el NIF del partido, y los demás grupos tienen NIF propio. Una concesión de la convocatoria «Ejercicio 2025» sigue con el NIF del partido. |
| Almoradí, PSOE y EUPV | Sin decreto de pago accesible. La Sindicatura dice que no se exigía NIF ni cuenta propios. Tras la modificación de las bases (BOP n.º 73, de 17-4-2024), los dos grupos cobran con NIF propio. |
| Ibi, PP y PSOE | Sin decreto de pago accesible. La Sindicatura dice que no se exigía NIF propio. El beneficiario del PSOE es la agrupación local del partido. |
| Pinoso, PP | Probable **error de registro**: la BDNS duplica la dotación (NIF del partido y NIF del grupo), y el decreto la concede una sola vez. |
| Pinoso, PSOE, y Callosa d'en Sarrià, PSOE | No verificable: los decretos y acuerdos no citan el NIF. |

No se ha podido ver ninguna orden de pago ni el titular de la cuenta. Las cuentas de los partidos solo están fiscalizadas por el Tribunal de Cuentas hasta 2020, así que no cubren estos años. Para cerrar los casos habría que pedir a cada ayuntamiento, por transparencia, las órdenes de pago y la ficha del tercero. La documentación descargada está en `data/raw/decretos_dotaciones/`, que es privado.

## 4. Proveedores de campaña que contratan con la administración

El [cruce de la web](https://bbotella.github.io/observatorio-gasto-valenciano/partidos#proveedores-de-campana-que-tambien-contratan-con-la-administracion) parte de los proveedores y bancos mencionados por la Sindicatura y el Tribunal de Cuentas por falta de comunicación. Estos informes solo nombran una parte de los proveedores de campaña. Cada fila corresponde a una formación y unos comicios. El ejercicio del filtro es el del contrato. Un mismo expediente puede aparecer en varios comicios. Los resultados incluyen contratos anteriores y posteriores a la elección.

La versión inicial solo leía tablas físicas de DuckDB y omitía las vistas de REGCON. El [cálculo actual](../../analysis/partidos.py) consulta PLACSP y REGCON por separado a partir del primer año de cobertura. Quita tildes y puntuación, unifica espacios y retira ciertas formas societarias al final del nombre. Exige una coincidencia completa de al menos cinco caracteres y un NIF de persona jurídica en la contratación. La coincidencia de nombre por sí sola no acredita la identidad.

Cuando hay varios NIF para un mismo nombre, cada uno aparece en una fila del informe y conserva sus contratos. Se excluye esa coincidencia de la selección sectorial incluso si solo un NIF aparece en el ejercicio elegido. [El reparto por adjudicatario](../../analysis/reparto.py) exige que los lotes sumen el total del expediente. Sin importe atribuible, el expediente solo se cuenta. Sumar registros o menciones puede duplicar importes.

El enlace de un NIF conserva el registro y el ejercicio. La tabla cuenta únicamente las adjudicaciones que coinciden con la denominación del informe. La ficha incluye también otras denominaciones del mismo NIF. Antes de publicar se [contrastan ambas cifras](../../analysis/portal/control.py). Por cada mención y año, los contratos con y sin importe tienen que caber en los de esa ficha. Si hay tantos importes atribuibles como en la ficha, las dos sumas deben coincidir al céntimo.

El caso documentado judicialmente, Orange Market (PP, 2007), no tiene contratos en el periodo cubierto. Sin la lista completa de proveedores del art. 133 de la LOREG, que no se publica, el cruce es muy limitado. Haría falta pedirla por transparencia a la Sindicatura.

## 5. Grupos de Les Corts y dotaciones locales
- **Les Corts:** unos 3,5 M€ al año, con una parte fija por grupo y otra por diputado. La Sindicatura detalla justificación, reintegros e incidencias por grupo desde 2018.
- **València:** entre 4.400 y 6.900 € por concejal y año. Vox recibe más por concejal porque la parte fija se reparte entre menos concejales. Hay reintegros notables: 114.575 € del PP en 2015 y 16.874 € de Vox en 2023.
- **Diputación de Alicante:** se publica lo presupuestado, solicitado, renunciado, reintegrado y abonado por grupo (2015-2023).

## 6. Gasto municipal antes de las elecciones
Ver `docs/analisis/ciclo_electoral.md`:
- las obras visibles se adelantan a los meses previos a las elecciones de 2023 (+13 pp);
- publicidad y fiestas no cambian;
- los acuerdos contrarios a reparos no aumentan en los años electorales.

## Pendiente
- ~~Verificar los reintegros de Ciudadanos y de Unides Podem-EUPV.~~ Hecho: reintegrados (ver sección 1).
- Pedir por transparencia la relación de proveedores de campaña de más de 10.000 € (art. 133 de la LOREG) a la Sindicatura (Les Corts) y al Tribunal de Cuentas (locales).
- ~~Comprobar en los decretos de pago las dotaciones pagadas al NIF del partido.~~ Hecho en parte (ver sección 3). Faltan las órdenes de pago y el titular de la cuenta.

## 7. Indicios de financiación irregular (diciembre de 2026)

Son cuatro indicadores basados en las vías de los casos juzgados en la CV (Gürtel, Taula, Erial, Brugal, Imelsa). Se publican en la página «Financiación de los partidos».

1. **Transferencias de los grupos de Les Corts al partido** (`partidos_transferencias_grupos`, Sindicatura). En 2023:
   - el grupo socialista pasó al partido 658.000 €, el 61 % de su subvención;
   - Compromís, el 37 %;
   - Vox, el 29 %;
   - en el grupo del PP la aportación «no consta» en 2022 ni en 2023.

   Es el patrón investigado en la Diputación de Alicante: 446.000 € del grupo del PP al partido.
2. **Contratos con entidades financieras** ([consulta](https://bbotella.github.io/observatorio-gasto-valenciano/partidos#bancos)).
   Los informes contables y electorales citan bancos por nombre. Los contratos de la plataforma
   estatal se identifican por NIF. El [directorio de 15 entidades](../../data/semillas/entidades_credito.json)
   conserva las páginas y huellas del registro del Banco de España de [2017](https://www.bde.es/f/webbde/SGE/regis/ficheros/es/LIBRO_31122017..pdf#page=18)
   para Banco Popular y de [2021](https://www.bde.es/f/webbde/SGE/regis/ficheros/es/LIBRO_31122021.pdf#page=15)
   para las demás. Es una selección histórica. La identificación por nombre en las cuentas
   puede ser incompleta, sobre todo ante fusiones o denominaciones abreviadas.

   Un ejemplo es el [acuerdo marco 04101/2021/212-SER de València](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=kSTZl4YoBv57h85%2Fpmmsfw%3D%3D).
   En la versión de PLACSP del 18 de enero de 2023, los importes de los cinco resultados coinciden
   con los saldos medios exentos de comisión de cada oferta, según el [informe de valoración, páginas 1 y 4](https://contrataciondelestado.es/wps/wcm/connect/PLACE_es/Site/area/docAccCmpnt?DocumentIdParam=74bb57b8-b41d-47e0-968e-a6edf8556718&cmpntname=GetDocumentsById&source=library&srv=cmpnt#page=4).
   El almacén conserva el máximo de 100 millones para el expediente. Los cinco resultados suman
   145,34 millones, por lo que el reparto no cuadra. Ninguna de las dos cifras demuestra un pago.

   El [reparto por adjudicatario](../../analysis/reparto.py) exige que los lotes con un único
   adjudicatario por lote cuadren con el total cuando intervienen varias entidades.
   Se apartan las participaciones sin importe individual y, a continuación, las que carecen
   de un gobierno identificable. En los municipios se aplica el calendario ordinario de
   elección y constitución previsto en los [artículos 42](https://www.boe.es/buscar/act.php?id=BOE-A-1985-11672#a42)
   y [195 de la LOREG](https://www.boe.es/buscar/act.php?id=BOE-A-1985-11672#a195). Es una
   aproximación que no recoge recursos electorales, cambios de alcaldía durante el mandato
   ni pactos posteriores. Los intervalos de Generalitat y diputaciones proceden del
   [histórico de gobiernos](../../config/gobiernos.yaml).

   El [primer ejercicio de cobertura](../../pipeline/periodos.py) y la fecha de consulta limitan el
   cruce y la referencia al mismo periodo que las fichas de PLACSP. El control de publicación reproduce
   por NIF el número de contratos y los casos sin reparto, incluidos los bancos sin adjudicaciones.
   Si se conoce el gobierno de todas las adjudicaciones con importe, comprueba también el total al céntimo.

   La referencia es la parte de los importes atribuibles con gobierno identificado que corresponde
   a cada familia política. La cuota del banco aplica ese cálculo a sus propios contratos.
   Cuando un banco figura en varias filas, se repite su contratación. La cifra de un préstamo
   puede corresponder al principal. No debe interpretarse como gasto financiero. La revisión del
   29 de diciembre de 2026 sustituye las antiguas cuotas, que podían asignar el total de una
   adjudicación a uno solo de los bancos participantes.

3. **Proveedores que ganan cuota tras julio de 2023 y se reúnen con cargos (REGIA)** (`partidos_proveedores_cambio_gobierno`): 42 casos. La mayoría son concesiones grandes (residuos, transporte) que se licitan cada muchos años.
4. **Entes instrumentales que contratan comunicación y publicidad** (`partidos_instrumentales_comunicacion`).
   Se agrupan las adjudicaciones por NIF del ente y del proveedor. Se incluyen las parejas con
   al menos tres menores en 365 días o que reúnen tres condiciones, un mínimo de tres contratos,
   50.000 euros y al menos la mitad del importe atribuible a empresas y entidades en estas
   actividades. El intervalo preelectoral comienza en diciembre y termina la víspera de las
   elecciones municipales ordinarias. Se recalcula para cada ciclo.

Los cruces con personas (administradores de esas empresas que coinciden con cargos públicos) solo están en el informe privado. Para pasar de indicio a caso, cada fila necesita la revisión del expediente.
