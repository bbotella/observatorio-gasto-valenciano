# Declaraciones de actividades y bienes de cargos públicos

Objetivo: extraer **actividades, cargos y participaciones en sociedades** declarados por
altos cargos de la Generalitat y diputados de Les Corts, para cruzarlos después con
adjudicaciones de contratos y BORME (conflictos de interés).

Módulo: `ingest/declaraciones_bienes.py` · tests: `tests/test_declaraciones_bienes.py` ·
salida: `data/raw/declaraciones/declaraciones.jsonl` (gitignored).

## Fuentes encontradas

### Diputados de Les Corts Valencianes (cubierto)

* Registro de Intereses (art. 21 del Reglamento; Resolución de carácter general 3/VII). El
  art. 5 obliga a **publicar en el Butlletí Oficial de Les Corts (BOCV)**: declaración
  inicial a los 15 días de tomar posesión, modificaciones cada enero y declaraciones finales
  de quienes cesan.
* El portal `cortsvalencianes.es` (robots.txt sin restricciones para estas rutas) consume
  una API JSON pública bajo `/publicaciones-CV/` (descubierta en
  `/arxius/publicaciones/bocv/js/imc-configuracio.js`):
  `obtenerListaNumerosBO` (búsqueda de inserciones por título/legislatura),
  `obtenerSumarioBO`, `obtenerInsercionBO` y `obtenerPdfBO?f_id_bocv=XI00003000&idioma=es_ES`
  (PDF íntegro del número).
* Las declaraciones van **como anexo escaneado/rellenable dentro del PDF del número**
  (formulario MD3 «Registre d'activitats, béns i interessos»): ~6 páginas por declaración
  (1: datos y cargos públicos; 2: actividades públicas y privadas; 3: bienes inmuebles y no
  inmobiliarios; 4-6: pasivo y protección de datos). Parte del formulario tiene capa de
  texto (rellenables, la mayoría en la primera publicación de la XI legislatura) y parte son
  imágenes escaneadas (hay que leerlas visualmente).
* La web también ofrece por diputado la **declaración anual de rentas** (IRPF, PDF con
  texto en `/es/external-data/pdf/{legislatura}/{hash}`) y el BOCV publica cada octubre la
  «Relación de declaraciones de renta». No se procesan: no contienen actividades ni
  sociedades concretas (solo importes por origen) y quedan fuera del alcance.
* La ficha de cada diputado (`/es/composicion/diputados/xi/...`) incluye «Formación y
  actividad profesional» (currículum libre); no se ha extraído.

### Altos cargos de la Generalitat (NO accesible con las reglas del proyecto)

* Ley 8/2016 y Decreto 56/2016 (Código de Buen Gobierno): el DOGV publicó (art. 48) una
  resolución anual que «ordena la publicación de las declaraciones...» (2017/1583,
  2018/1827, 2019/1799 y su corrección 2019/2133). El texto HTML de la API solo contiene la
  resolución (`contieneAnexo: false`); **el listado de declaraciones es un anexo PDF bajo
  `dogv.gva.es/datos/`, que `robots.txt` prohíbe**, así que no se descarga.
* Desde 2019 el Registro lo gestiona la Oficina de Control de Conflictos de Intereses y la
  publicación pasó a GVA Oberta / `participacio.gva.es`, cuyos robots.txt vetan a los
  agentes de Claude. Tampoco se accede. La Ley 4/2024 (DOGV 2024/7828) prevé publicar un
  extracto de las declaraciones, pero no se localizaron resoluciones DOGV posteriores a 2019.
* `python -m ingest.declaraciones_bienes dogv` lista esas resoluciones (solo metadatos).
* **Pendiente:** si el proyecto autoriza otra vía (solicitud de acceso a la información
  pública / Portal de Transparencia GVA con permiso explícito), hay que añadir un lector
  del anexo. Mientras tanto no hay datos de Consell, secretarios autonómicos ni directores
  generales.

### BOE
Sin información relevante para esta cuestión (el BOE solo publica los registros estatales).

## Método

1. `listar`: consulta `obtenerListaNumerosBO` (legislaturas X y XI, títulos «actividades y
   bienes», «bienes patrimoniales», «declaraciones»), filtra por título y clasifica el
   `tipo`: `inicial` (declaración/relación inicial), `actividades` (modificaciones de enero)
   y `cese` (declaraciones finales). Índice en `data/raw/declaraciones/boc_inserciones.json`.
2. `descargar`: PDF de cada número (caché en `data/raw/declaraciones/pdf/`, ≥1 s entre
   peticiones, User-Agent genérico de `ingest.http`).
3. `parsear`: `pdftotext -layout`; las páginas se agrupan por el **sello de registro de
   entrada** (código `XI000130` y fecha), que identifica una declaración. Con capa de texto
   se parsea el formulario por columnas (cargos públicos, actividades públicas y privadas,
   totales de bienes y participaciones). Sin capa de texto el grupo va a
   `pendientes_ocr.json` (con páginas y código de registro). Los números antiguos
   (legislatura X) no tienen sello legible y se listan por rango de páginas de la inserción.
4. OCR: `render <BOCV> <pág> [dpi]` genera el PNG; la transcripción se hizo leyendo la
   imagen y se guarda con `ocr-add fichero.json` (valida campos y elimina cualquier campo
   sensible) con `metodo: "ocr"`. Re-ejecutar `parsear` conserva las filas OCR.

### Formato de cada fila del JSONL
`persona`, `cargo`, `organismo`, `partido`, `circunscripcion`, `cargo_publico_previo`,
`fecha_declaracion` (sello de registro), `tipo`, `actividades` (`categoria`:
`cargo_publico | actividad_publica | actividad_privada`, `entidad`, `cargo`, `periodo`,
`sector_publico`), `participaciones` (`sociedad`, `nif?`, `porcentaje?`), `bienes_totales`
(solo agregados), `fuente_url`, `bocv`, `fecha_publicacion`, `pagina`, `metodo`
(`texto|ocr`), `confianza` (`alta|media|baja`).

## Cobertura (a 2026-12-11)

* 39 inserciones del BOCV de las legislaturas X y XI (2019-2026) con declaraciones (24
  iniciales, 8 finales, 7 de modificaciones; más 18 de rentas usadas solo como delimitador);
  32 números descargados.
* **148 declaraciones** en el JSONL (105 personas distintas): 137 con capa de texto
  (63 iniciales, 44 de modificaciones, 30 finales) y **11 por OCR** (declaraciones iniciales
  individuales de la XI legislatura publicadas entre oct-2023 y mar-2026).
* La publicación inicial de la XI legislatura (BOCV 3, 21-07-2023) trae 98 declaraciones: 54
  con texto y 44 escaneadas.
* Calidad del parser de texto: `confianza: alta` (formulario sin actividades legible, o
  filas completas) y `media` (celdas partidas por saltos de línea: se fusionan por
  heurística; revisar `entidad` larga o con texto de cabecera). Los nombres de sociedades
  vienen en texto libre; el NIF solo aparece si el declarante lo escribió.
* El campo «participaciones» solo recoge descripciones de bienes no inmobiliarios que
  mencionan acciones/participaciones/SL/SA con nombre de sociedad. Declaraciones del tipo
  «ACCIONES» o «participaciones en empresas 1» (sin identificar) no generan fila (se anota
  en `notas` en las OCR).

## Pendiente

* **243 declaraciones escaneadas (~1 390 páginas)** sin transcribir (`pendientes`):
  44 de la publicación inicial XI, 73 declaraciones finales de la X legislatura (BOCV 9),
  16 del BOCV 19, 25 del BOCV 40, 18 del BOCV 120, 65 de la legislatura X (2019-2023).
  Prioridad sugerida: página 2 (actividades) y 3 (bienes no inmobiliarios) de cada una.
* Altos cargos de la Generalitat (ver arriba: fuentes vetadas).
* Cruce con BORME/contratos: usar `actividades[].entidad` y `participaciones[].sociedad`
  normalizados (rapidfuzz) contra razón social; el NIF casi nunca viene.
* Mejorar el parser para formularios con cabeceras fusionadas con los datos (algunos
  rellenables) y para los modelos MD3 anteriores a 2023.

## Privacidad

Las declaraciones son públicas por ley, pero solo se recoge lo necesario para el análisis
de conflictos de interés: cargos y actividades, sociedades participadas y totales
agregados de bienes (valor catastral conjunto, valor global no inmobiliario, pasivo). **No** se
guardan DNI, domicilios, situación de inmuebles, cuentas bancarias, matrículas ni datos
familiares; los vehículos y cuentas se excluyen del texto extraído y `normaliza_ocr`
descarta los campos `dni/domicilio/cuenta/matricula`. El PDF del BOCV y las imágenes
renderizadas quedan solo en `data/raw` (gitignored).
