# Financiación pública de los medios de comunicación

- **Código:** `analysis/medios.py`.
- **Tablas:** `medios_contratos`, `medios_ayudas`, `medios_receptores_anual`, `medios_cambio_gobierno`, `medios_ayudas_convocatorias`, `medios_mensual`, `medios_periodo_electoral` y `medios_concentracion`.
- **Portal:** Financiación de medios (`site/src/medios.md`).
- **Tests:** `tests/test_medios.py`.

## Vías de financiación
1. **Publicidad institucional, difusión y patrocinios** mediante contratos:
   - PLACSP para todas las administraciones;
   - el REGCON para la Generalitat. Recoge más del doble de publicidad autonómica que PLACSP. Los contratos que están en ambas fuentes se cuentan una vez: mismo NIF, mismo importe redondeado y menos de 90 días de diferencia.
2. **Ayudas** (BDNS, desde 2022):
   - la línea de fomento del valenciano en los medios;
   - las nominativas y los convenios con la Corporació Valenciana de Mitjans de Comunicació y su sociedad;
   - los convenios con RTVE para el Benidorm Fest, de 1,5 M€ al año;
   - las ayudas a medios en otras convocatorias.

## Clasificación
- **Qué contratos cuentan.** Los que tienen un CPV de publicidad (79340, 79341, 793422) o de radio y televisión (9221, 9222), y los que tienen un objeto de publicidad: inserciones, cuñas, campañas, compra de medios, plan de medios, etc.
  - Antes de buscar en el objeto se quita la expresión «sin publicidad» (procedimiento negociado).
  - Se excluyen las vacunas («cuñas» dentro de «vacunas») y las empresas de inserción.
- **Tipo de receptor.** Se deduce de la denominación:
  - agencias de medios conocidas;
  - publicidad exterior;
  - medios (editoras, radios, televisiones, digitales), con una lista de falsos amigos como radiología, radiotaxi o telecomunicaciones;
  - patrocinios, cuando el objeto lo es;
  - otros.
  - La agencia que no está en la lista se reconoce por el objeto (compra de espacios o planificación de medios).
- **Contratos con medios sin CPV de publicidad.** Se suman a los medios cuando su objeto es difusión pagada: suscripciones, coberturas, espacios, patrocinios.
- **Receptor.** Se identifica por el NIF. Se corrigen los NIF con la letra cambiada y las denominaciones sin NIF se juntan por su forma normalizada.

## Resultados (14-12-2026, adjudicado sin IVA, 2019–2026)
- **Generalitat y sector público autonómico:**
  - 82 M€ en agencias de medios;
  - 12 M€ en publicidad exterior;
  - 10,7 M€ en patrocinios;
  - 3,3 M€ directamente a medios;
  - 66 M€ en otros: creatividad, eventos, marketing digital y campañas con aerolíneas del aeropuerto de Castellón.
  - El reparto por medio de lo que pagan las agencias no es público.
  - El informe de 2023 de la Ley 12/2018 (17,4 M€ según Valencia Plaza, 30-12-2024) se publicó en GVA Oberta, que este proyecto no consulta.
- **Entidades locales:** 38 M€ en agencias, 8,5 M€ directamente a medios (más de 4.100 contratos, casi todos menores) y 14,5 M€ en patrocinios.
- **Cambio de gobierno (Generalitat):**
  - Zenith BR Media sigue siendo la primera agencia, con el 17 % antes y el 16 % después.
  - Havas Media baja del 14 % al 4 %.
  - Entran Media Diamond, T2O Admedia y NF Agencia de Medios.
  - Lo que reciben directamente los medios cae (la SER pasa de 152.000 €/año a 5.000 €/año), salvo Información (Editorial Prensa Alicantina).
- **Ayudas en valenciano:**
  - 2022: 2,7 M€ a 57 medios;
  - 2023: 2,15 M€ a 46;
  - 2024: 2,08 M€ a 51, más 0,6 M€ en marzo a 32. La Corporació Valenciana de Mitjans de Comunicació deja de recibir las nominativas de 250.000–350.000 €;
  - **2025: sin convocatoria.**
  - La convocatoria 879718 de 2026 cubre los gastos del 20-7-2024 al 31-12-2025. La [comprobación documental del 27-12-2026](../fuentes/ampliacion.md#ayudas-al-valenciano-en-medios) confirma el aumento del máximo de 1,75 a 2,5 M€, la anulación de la propuesta inicial y la publicación de la resolución de concesión. A esa fecha la consulta de concesiones de BDNS aún devolvía cero filas.
- **Periodo electoral:**
  - Turisme Comunitat Valenciana adjudicó el 26-4-2023, en plena convocatoria de las autonómicas, cuatro compras de medios (Havas, Zenith y Mediterránea de Medios, 1,2 M€) para difundir sus «valores» y cursos.
  - En agregado, el peso de abril–mayo de 2023 no destaca: en 2021 y 2025 fue mayor.
  - El análisis municipal está en `ciclo_electoral.py`: la categoría de publicidad no sube de forma significativa en 2023.
- **Fraccionamiento con medios locales:** 830 contratos con medios tienen la alerta de fraccionamiento. Los casos con más importe:
  - Vila-real, con Mediterráneo y Radio Castellón;
  - Borriana, con 81 menores a Mediterráneo;
  - Alzira, con 224 cuñas a Onda Cero;
  - Mislata y Torrent, con Levante-EMV.

## Límites y pendientes
- **No se sabe a qué medio va el dinero que pagan las agencias.** Falta el informe anual de la Ley 12/2018 y las facturas de las agencias por medio y campaña. La solicitud de acceso está en `data/raw/solicitudes/10_publicidad_institucional.md`.
- **Faltan las audiencias** (EGM y OJD) para comparar el dinero con la difusión.
- **Fechas de los contratos.** Son las de adjudicación o formalización, no las de emisión.
- **Clasificación por denominación.** Puede fallar; la tabla de receptores del portal permite revisarla.
- **Ayudas.** La BDNS solo cubre desde 2022.

## Dinero frente a audiencia (`analysis/medios_audiencias.py`, 14-12-2026)

### Datos de audiencia
- **Origen.** Las audiencias se recogieron a mano de fuentes públicas en `data/raw/audiencias/`:
  - `audiencias.csv`: 280 cifras, cada una con su URL;
  - `empresas_medios.csv`: la empresa titular de cada cabecera o emisora;
  - `fuentes.md`: las fuentes, los sitios excluidos por robots.txt y los huecos;
  - `build_audiencias.py`: el script que genera los dos CSV.
- **Cobertura en la CV:**
  - prensa: lectores del EGM en 2022–2023 (Levante-EMV, Las Provincias, Información, Mediterráneo, Superdeporte);
  - radio: oyentes del EGM en 2023–2025 (SER, COPE, Onda Cero, RNE, À Punt Ràdio);
  - digitales: GfK DAM en 2025–2026;
  - À Punt TV: cuota de pantalla de 2019–2025.
- **Huecos.**
  - Faltan los diarios en 2019–2021 y 2024–2026, y la radio en 2019–2022.
  - Avante Medios publica un informe del EGM de la CV para cada ola, pero pide nombre y correo para descargarlo. Si lo descarga una persona, se cubren casi todos los huecos.

### Método
- **Qué dinero cuenta.** Los contratos directos con medios (`medios_contratos`, tipo `medio`), sin suscripciones ni compra de ejemplares.
  - Se excluyen las ayudas, que no buscan audiencia.
  - Se excluyen los medios públicos (À Punt y RTVE).
- **Periodos.** El dinero se mide como media anual de 2020–2022 y de 2024–2026; 2023 queda fuera por mezclar los dos gobiernos. La audiencia es la media de los años con dato.
- **Comparación.** Solo entre medios del mismo tipo. Cada empresa se compara una sola vez, con su tipo principal: prensa, si no radio, si no digital.
- **Medidas:**
  - razón = parte del dinero / parte de la audiencia;
  - euros al año por cada 1.000 lectores u oyentes.
- **Ámbito.** Solo se publica la comparación de la Generalitat. Los ayuntamientos anuncian en medios de su zona, y la audiencia de toda la CV no sirve para ellos.

### Resultados
- **Radio, 2020–2022.**
  - La SER recibió el 83 % del dinero directo de la Generalitat a radios (189.000 € al año), con el 46 % de la audiencia (razón 1,8).
  - La mayor parte son **patrocinios del «Congreso del Bienestar» de la Cadena SER**: Presidencia de la Generalitat, 300.000 € en dos contratos; Turisme, 175.000 €.
  - COPE, con el 34 % de la audiencia, recibió el 3 % (razón 0,1).
- **Radio, 2024–2026.** El reparto es proporcional (SER 0,7; COPE 1,05; Onda Cero 1,7), pero solo son unos 14.000 € al año entre las tres.
- **Prensa.** El reparto es proporcional en ambos periodos (razón 0,5–1,6), con unos 125.000 € al año antes y 30.000 € después.
  - El aparente aumento de Información era la compra de ejemplares y suscripciones de la Universidad de Alicante (86.000 € en 2024 y en 2026), que ya no cuenta.
- **Digitales.** Las cantidades directas son insignificantes.
- **Conclusión.** Lo que la Generalitat contrata directamente con medios no muestra un reparto desproporcionado después de 2023. Antes de 2023 destaca la SER por los patrocinios de su congreso. Para saber si la publicidad por agencia se reparte en proporción a la audiencia hace falta el desglose por medio (solicitudes 10 y 11).

## Reparto por medio de la publicidad institucional (`ingest/publicidad_institucional.py`, `analysis/publicidad_institucional.py`, 14-12-2026)

### Fuente
Los informes anuales de la Ley 12/2018 publicados en GVA Oberta. Cada año hay cuatro PDF:
- desglose por departamento, tipo de medio, medio e importe sin IVA;
- el mismo desglose para el sector público instrumental;
- coste por campaña de departamentos;
- coste por campaña del sector público.

Se descargaron a mano los de 2019 a 2024. Están en `data/raw/publicidad_institucional/`, fuera de git.

### Lectura de los PDF
- Se usa `pdfplumber`, por franjas:
  - las columnas salen de los bordes verticales de cada página;
  - las filas, de los bordes horizontales que cruzan la columna del medio. Si un borde está dibujado en varios trozos, se unen; si aun así una franja tiene varios importes, se divide entre ellos.
- Así no importa que falte el borde entre el medio y el importe. Leído celda a celda, `find_tables` juntaba esas dos celdas y perdía un tercio de las filas.
- Cada celda se queda con los caracteres cuyo centro cae dentro. En algunos PDF (las campañas de 2019) las letras sobresalen de su fila y un recorte normal las mezclaba con la vecina.
- Si el nombre del medio invade la columna del importe («… VALENCIA**N** 81.799,84 €»), se separa el importe del final y el resto vuelve al nombre.
- El organismo sale del título de cada sección («… EXPEDIENTS DE PUBLICITAT TRAMITATS PER X - EXERCICI …»), con sus variantes («PEL», «TRAMITAT», «TRAMITAS», «DEL PALAU DE LES ARTS», títulos cortados). Después se unifica el nombre: las entidades del sector público por su nombre común (IVC, L'IVC, INSTITUT VALENCIÀ DE CULTURA -(IVC)…) y las consellerias corrigiendo solo la escritura (no los cambios de nombre reales). El nombre tal como figura queda en `organismo_informe`.
- El tipo de medio es una celda combinada: su etiqueta se busca en el tramo que delimitan las líneas de esa columna. Si la celda empieza al final de una página y su etiqueta está en la siguiente, se toma de allí.

### Comprobación
- El total de medios cuadra con el de las campañas (M€):

  | Año | Departamentos: medios / campañas | Sector público: medios / campañas |
  |---|---|---|
  | 2019 | 5,18 / 5,28 | 7,47 / 7,60 |
  | 2020 | 10,73 / 11,39 | 3,28 / 3,69 |
  | 2021 | 8,57 / 8,57 | 5,80 / 4,77 |
  | 2022 | 8,39 / 8,39 | 10,84 / 10,84 |
  | 2023 | 7,34 / 7,45 | 10,10 / 10,36 |
  | 2024 | 7,55 / 7,57 | 9,08 / 9,11 |

  Las campañas pueden incluir costes que no van a ningún medio (producción). Las diferencias mayores están en los propios informes, no en la lectura: Turisme 2021 declara 3,39 M€ en medios y 2,36 M€ en campañas; Educació 2020, 1,13 frente a 1,73.
- 2023 suma 17,4 M€, igual que la cifra publicada por Valencia Plaza.
- Comprobación página a página de los importes del texto frente a las filas leídas: lo que queda sin leer son unos pocos miles de euros (filas al pie de página sin borde inferior).
- 55 filas (0,7 M€) no tienen tipo de medio, casi todas de Turisme 2024, cuya tabla deja esa columna en blanco. Para ellas se usa el tipo de la cabecera.

### Normalización
- Los nombres de medio se agrupan por cabecera y grupo de comunicación (lista `CABECERAS`), por ejemplo `LEVANTE`, `LEVANTE.COM` → Levante-EMV, del grupo Prensa Ibérica.
- «Otros» reúne el 21–39 % de cada año: prensa comarcal, televisiones locales, revistas y medios extranjeros de las campañas de turismo.

### Totales
| Año | Importe |
|---|---|
| 2019 | 12,6 M€ |
| 2020 | 14,0 M€ |
| 2021 | 14,4 M€ |
| 2022 | 19,2 M€ |
| 2023 | 17,4 M€ (año de transición: el informe no separa por fechas) |
| 2024 | 16,6 M€ |

### Dinero frente a audiencia (`pi_audiencia`)
Cada audiencia se compara con el dinero del mismo soporte según el informe:
- lectores del EGM en la CV (2022–2023) con prensa escrita;
- oyentes del EGM (2023–2025) con radio;
- usuarios de GfK DAM en la CV (2025–2026) con prensa digital.

Resultados:
- **Grandes medios:** reparto en general proporcional (razón 0,7–1,5).
- **Radio en 2024:** la SER baja a 0,8 (antes 0,9–1,25), Onda Cero sube a 1,4 y COPE se queda en 1,0.
- **Prensa en papel en 2024:** Las Provincias sube a 1,8 (antes 1,0–1,4). Mediterráneo (0,7) e Información (0,7) bajan.
- **Digitales:**
  - ESdiario recibe entre 3 y 5 veces su parte de audiencia en 2020–2023, y 11 veces en 2024 (172.000 €).
  - OKDiario pasa de 0 € en 2022 a 171.000 € en 2024 (razón 0,9).
  - elDiario.es baja de 151.000 € en 2022 a 20.000 € en 2024 (razón 0,1).
  - El Grupo Plaza está entre 3 y 4 en 2019–2023 y baja a 1,8 en 2024.

Límites:
- Las audiencias son de años concretos y no siempre coinciden con los del dinero.
- Una razón alta no prueba favoritismo.
- Los informes no explican los criterios de reparto, aunque el art. 8 de la Ley 12/2018 exige que sean objetivos. Esto se pide en la solicitud 10.
