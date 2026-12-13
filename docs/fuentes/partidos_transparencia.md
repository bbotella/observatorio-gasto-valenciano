# Webs de transparencia de los partidos y Registro de Partidos

- **Fecha:** 13-12-2026.
- **Módulo:** `ingest/partidos_transparencia.py` (`uv run python -m ingest.partidos_transparencia [--sin-descarga]`).
- **Contexto:** inventario general en `docs/fuentes/financiacion_partidos.md`. Los informes del Tribunal de Cuentas y de la Sindicatura los procesan `ingest/tcu_partidos.py` y `ingest/sindicatura_partidos.py`. Aquí solo se descargan las copias que publican los propios partidos, sin extraer nada de ellas.

## Reglas aplicadas

- Se lee el robots.txt de cada dominio antes de usarlo, incluidas las directivas para agentes de IA (`ClaudeBot`, `Claude-User`, `anthropic-ai`, `Content-Signal`). Si un dominio prohíbe a ClaudeBot o a los agentes de IA, no se automatiza, igual que se hizo con infoelectoral.
- No se salta ningún muro anti-bots (Cloudflare, Incapsula, reCAPTCHA).
- Se usa `ingest/http.py`, con su User-Agent genérico, y se deja al menos 1,2 s entre peticiones.
- Solo se descargan ejercicios desde 2017.
- **Personas físicas:** sus donaciones van únicamente a `data/raw/partidos/donaciones_pf.parquet`, que no va a git ni se publica. En la práctica, ninguna fila trae la identidad del donante.

## Dominios

| Dominio | robots.txt (13-12-2026) | Uso |
|---|---|---|
| `www.pp.es` | `User-agent: *` / `Disallow:` vacío | **Usado.** Cuentas anuales de 2017 a 2025, informes del Tribunal de Cuentas, deuda, ingresos y gasto por territorio. |
| `ppcv.com` | Solo excluye `/wp-admin/` | Revisado. La página `/transparencia/` no publica cuentas propias: remite a pp.es. |
| `compromis.net` (y `mes.`, `iniciativa.`) | Solo excluye `/wp-admin/` | **Usado.** `/transparencia/comptes` publica balance, cuenta de resultados y memoria consolidada, además de las cuentas de Bloc, Iniciativa, Verds-Equo y del grupo de Les Corts de 2017 y 2018. Las «Fonts d'ingressos» son imágenes PNG y no se procesan. |
| `www.mescompromis.net` | Solo excluye `/wp-admin/` | Sin sección de cuentas. Las de Més/Bloc están en compromis.net. |
| `www.ciudadanos-cs.org` | No hay robots.txt: `/robots.txt` redirige (302) a la portada, así que no hay restricciones | **Usado.** Cuentas de 2009 a 2025 (se usan desde 2017), cuentas de las entidades vinculadas (Fundación Tribuna Cívica, Cataluña Constitucional, Movimiento Ciudadano), informes de fiscalización (incluido el de la Sindicatura sobre Les Corts 2023) y las tablas HTML de préstamos y donaciones. |
| `eupv.org` | `User-agent: *` / `Disallow:` vacío | **Usado.** Balance, cuenta de resultados, «classes de deute» y financiación pública y privada de 2017 a 2020, memoria consolidada de IU y cuentas de la Fundació IEP de 2016 y 2017. **No hay nada publicado después de 2020.** |
| `www.voxespana.es` | Prohíbe a `Claude-User`, `Claude-SearchBot`, `ChatGPT-User`… y a `*` la carpeta `/wp-content/themes/voxespana/pdfs/`, donde están los PDF de cuentas | **No usado.** Además, la portada devuelve 403 de Cloudflare («Attention Required»). |
| `fundaciondisenso.org` (fundación de Vox) | Solo excluye `/wp-json/` | **No usado:** 403 de Cloudflare. |
| `www.psoe.es` | Muro de Incapsula (el robots.txt devuelve el script del reto) | **No usado.** |
| `pspv-psoe.org`, `www.pspv-psoe.org` | No responde (tiempo de espera agotado) | **No usado.** |
| `www.fpabloiglesias.es` (Fundación Pablo Iglesias, PSOE) | Devuelve un reto de reCAPTCHA | **No usado.** |
| `podemos.info` | Permisivo para `*`; solo bloquea Semrush y PetalBot | **No usado:** la portada devuelve 403 de Cloudflare («Just a moment…»). |
| `movimientosumar.es` (Sumar) | `Content-Signal: ai-train=no, use=reference` y `Disallow: /` para `ClaudeBot`, `Claude-Web`, `anthropic-ai`, GPTBot, etc. | **No usado**, con el mismo criterio que infoelectoral. `sumar.info` no es del partido: es un portal de proveedores. |
| `fundacionfaes.org` | `Disallow:` vacío | No se usa: FAES ya no es fundación vinculada al PP. Las vinculadas son la Fundación Proyecto Reformismo 21 y la Fundación Popular de Estudios Vascos (memoria del PP de 2025), y no tienen web con cuentas localizada. |

## Registro de Partidos Políticos

- **datos.gob.es** (robots.txt: no excluye `/apidata/` ni `/es/aplicaciones/<ficha>`):
  - «Consulta del registro de partidos políticos» **no es un conjunto de datos**, sino una ficha de *aplicación* que enlaza a `https://sede.mir.gob.es/nfrontal/webpartido_politico.html`.
  - El Ministerio del Interior solo publica en datos.gob.es los anuarios estadísticos (`e00003801-partidos-politicos-20XX-…`, de 2012 a 2021). Traen recuentos de inscripciones y cancelaciones, no la lista de partidos.
- **sede.mir.gob.es / servicio.mir.es:** no responden, ni siquiera el robots.txt.
- **interior.gob.es:** `Content-Signal: ai-train=no, use=reference` y `Disallow: /` para ClaudeBot. No se usa.
- **Resultado:** `registro_partidos.parquet` es una **tabla de referencia hecha a mano** con 16 formaciones (partidos, federaciones, coaliciones y organizaciones territoriales) de ámbito estatal o valenciano. Recoge las siglas y el NIF solo cuando consta en un documento público:
  - la BDNS (beneficiario de las subvenciones electorales de la Generalitat);
  - las cuentas que publica la propia formación (memoria de Compromís de 2025, cuentas de Cs de 2025).

  La columna `fuente_nif` indica el origen. Sin NIF documentado: PPCV, PSPV-PSOE y Movimiento Sumar. El NIF de Iniciativa del Poble Valencià figura en la memoria con letra B y se copia tal cual.

## Qué se extrae

### `data/semillas/partidos/cuentas_anuales.parquet` (formato largo, 2.063 filas)

**Columnas:** `partido, entidad, ambito, sede, territorio, ejercicio, tipo, concepto, entidad_financiera, plazo, tipo_operacion, electoral, importe, capital_concedido, interes, detalle, documento_url`.

**`tipo = partida`:** partidas principales del balance y de la cuenta de resultados según el plan contable de las formaciones políticas:
- activo total, tesorería, patrimonio neto, pasivo corriente y no corriente;
- deuda con entidades de crédito a largo y corto plazo (`deuda_entidades_credito`, que es la suma de ambas) y deuda con partes vinculadas;
- ingresos públicos y privados, subvenciones de funcionamiento y de seguridad, aportaciones de grupos institucionales, cuotas, aportaciones de cargos, donaciones y legados;
- gastos de personal, servicios exteriores, ingresos y gastos electorales, gastos financieros y resultado.

Los gastos se guardan en positivo. Cuando un balance presenta el pasivo en negativo (PP de 2017 y 2018), se corrige el signo.

**`tipo = deuda_entidad`:** saldo con cada entidad financiera.
- **PP:** anexos I y II de las cuentas, con sede, plazo, tipo de operación, si es electoral, interés y capital. La sede se traduce a territorio: los códigos `19x` son la Comunitat Valenciana (`ambito = autonomico_cv`).
- **EUPV:** «classes de deute».
- **Cs:** tabla HTML de préstamos de 2012 a 2019. Desde octubre de 2020 declara que no tiene deuda.
- **Compromís:** póliza citada en la memoria (`concepto = poliza_credito_limite`). Es el límite concedido, no el saldo.

**`tipo = partida_territorial` (solo PP):**
- subvención autonómica de funcionamiento;
- aportaciones del grupo parlamentario y de los grupos locales por provincia;
- subvenciones electorales por sede;
- gasto total por territorio (2025).

**Cobertura:**

| Partido | Entidades | Ejercicios con partidas |
|---|---|---|
| PP | Partido Popular (consolidado estatal) | 2017-2025 |
| Compromís | Coalició Compromís (consolidado) | 2017-2019 y 2021-2025 |
| Compromís | Bloc, Iniciativa y Verds-Equo | 2017-2018 |
| Compromís | Grup Parlamentari a Les Corts | 2017 |
| Cs | Ciudadanos | 2017-2025 (en 2024 no hay balance) |
| Cs | Fundación Tribuna Cívica | 2017-2023 |
| Cs | Cataluña Constitucional | 2017-2022 |
| Cs | Movimiento Ciudadano | 2020 |
| EUPV | EUPV | 2017-2020 |
| EUPV | Fundació IEP | 2017 |

**Deuda bancaria declarada a 31-12-2025:**
- **PP:** 12,88 M€ (10,95 M€ a largo plazo y 1,93 M€ a corto), con 48 operaciones. Las principales: Banco Santander 7,67 M€, Unicaja 1,58 M€, Caja Rural de Granada 1,40 M€ y La Caixa 0,91 M€.
- **PP en la CV (sede 191):** Caixalavall y Caixa Ontinyent, 0,15 M€. En 2023 eran 1,10 M€, incluidos los préstamos de las autonómicas: Abanca 0,25 M€ y Santander 0,12 M€.
- **Compromís:** 4.950 € a corto plazo, más una póliza de 50.000 € en Caixa Popular.
- **Cs:** sin deuda.
- **EUPV:** último dato de 2020, 185.603 € con el Santander (antiguo Banco Popular).

### Donaciones

- **`data/semillas/partidos/donaciones_pj.parquet`: 0 filas.** Las donaciones de personas jurídicas a partidos están prohibidas. Las fundaciones vinculadas que publican cuentas (Tribuna Cívica, Cataluña Constitucional, Movimiento Ciudadano y Fundació IEP) no detallan donantes y apenas tienen actividad.
- **`data/raw/partidos/donaciones_pf.parquet`: 426 filas, sin nombre ni NIF de donante.**
  - **Compromís:** 422 donaciones de la «relación de donaciones privadas» de la memoria de 2023 (63 de 2022 y 359 de 2023). Ninguna supera los 25.000 €: la mayor es de 5.000 €. El PDF no trae la columna de identidad en texto.
    - **Captura parcial:** las filas de 2022 suman 21.977 € de los 32.777 € del total del anexo.
    - Las de 2023 suman lo mismo que el total de la tabla (80.772 €), pero la cuenta de resultados da 87.545 €.
  - **Cs:** 4 donaciones ordinarias de 50.000 € en 2017. La web las declara sin identificar al donante.
- **Declaraciones de que no hubo donaciones de más de 25.000 €:**
  - PP: memorias de 2024 y 2025;
  - Cs: web, de 2021 a 2025.

  Ningún partido consultado publica la **identidad** de donantes de más de 25.000 € (art. 14.8 de la LO 8/2007) en los ejercicios revisados.

### `data/raw/partidos/documentos.parquet`

Inventario de los 137 documentos descargados: partido, entidad, ámbito, ejercicio, tipo, URL, fichero y si tiene texto extraíble. Los PDF ocupan unos 550 MB en `data/raw/partidos/<partido>/`, casi todo informes del Tribunal de Cuentas.

## Limitaciones conocidas

- **PDF escaneados sin texto:**
  - Compromís: balance y cuenta de resultados de 2020 y memoria de 2019;
  - EUPV: financiación pública y privada de 2017 y 2020, y memoria de IU de 2017;
  - Cs: informe de control interno de 2017.

  No hay OCR instalado (tesseract), así que Compromís 2020 queda sin partidas.
- **Primera aparición:** se toma la primera aparición de cada partida y el primer importe de la línea (el del ejercicio). Cs 2017 trae dos juegos de estados contables y se queda el primero; su excedente del balance (3,70 M€) no coincide con el resultado de la cuenta (4,90 M€).
- **PP, anexos de deuda frente al balance:** la suma de los anexos coincide con el balance en 2020, 2021 y de 2023 a 2025. En 2017, 2018, 2019 y 2022 la supera entre 0,07 y 2,3 M€, porque los anexos incluyen leasing (cuenta 174), intereses o reclasificaciones que el balance lleva a otras partidas. Para totales, mejor `tipo = partida`.
- **PP en la CV:** entre 2018 y 2022 los anexos no recogen deuda en sedes `19x`. En 2017 solo hay una póliza en Valencia (194).
- **Compromís, «Fonts d'ingressos»:** son gráficos en imagen. Las memorias de 2024 y 2025 anuncian la relación de donaciones como anexo, pero no está en el PDF publicado.
- **Partidos sin datos automatizables:** PSOE/PSPV, Vox, Podemos y Sumar (ver la tabla de dominios). Sus cuentas pueden obtenerse de los informes del Tribunal de Cuentas (`ingest/tcu_partidos.py`).
