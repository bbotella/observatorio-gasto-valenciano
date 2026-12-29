# Cómo actualizar las secciones de GVA Oberta

Consultar en el navegador los datos del [portal de transparencia](https://gvaoberta.gva.es) que carecen de un equivalente en [Dades Obertes](https://dadesobertes.gva.es). La descarga desde GVA Oberta se mantiene fuera de los procesos automáticos. Usar sus funciones de exportación y acceder solo a documentación pública. La [ficha de fuentes](fuentes/gvaoberta_manual.md) recoge los resultados, las lagunas y el alcance de cada serie.

## Archivos que leen los procesos locales

Las rutas de esta sección parten de `data/raw/manual/gvaoberta/`. Los ficheros originales y los HTML quedan fuera de Git. Conservar su URL pública y la fecha de consulta. Cuando se incorpora una edición, examinar el cambio en las tablas de `data/semillas/` antes de publicar.

| Sección | Cómo guardar y contrastar la fuente |
|---|---|
| [Convenios](https://gvaoberta.gva.es/es/convenios) | Buscar por año con importe desde 1 €. Guardar `convenios_busqueda/AAAA-control.html` y los listados `AAAA-tramo-IMPORTE_INICIAL.html`. Fijar 75 resultados por página y dividir en intervalos consecutivos sin solaparlos hasta que cada tramo quepa en una sola página. Guardar cada nuevo detalle como `ficha-ID.html` y los anexos en `ficha-ID/`. Comprobar la identidad del documento, las partes y las cantidades. |
| [Encomiendas](https://gvaoberta.gva.es/es/comandes-de-gestio) | Seguir el enlace al buscador de convenios y usar el filtro específico sin límite inferior de importe. Guardar el resultado completo en `encomiendas.html`. |
| [Contratos programa](https://gvaoberta.gva.es/es/contractes-programa) | En `contratos_programa/contratos/PROVINCIA/` y, cuando se publiquen, en `contratos_programa/adendas/AAAA/PROVINCIA/` guardar `indice.html` y todos los PDF con sus nombres originales. Conservar los índices de las tres provincias de cada entrega, el contrato inicial y todas las modificaciones. También se admite la primera carpeta de adendas sin año. El ejercicio se lee en el título del índice oficial. |
| [Agenda](https://gvaoberta.gva.es/es/agenda/buscador), [viajes](https://gvaoberta.gva.es/es/viajes/buscador) y [obsequios](https://gvaoberta.gva.es/es/obsequios/buscador) | Exportar el CSV de cada buscador desde el inicio de la legislatura y contrastar el recuento de resultados. Para las legislaturas cerradas, usar los libros publicados. Guardar los originales en `adac/` y anotar tema, legislatura, URL, nombre de archivo, fecha y recuento en `adac/edicion.json`. |
| [Publicidad institucional](https://gvaoberta.gva.es/es/publicidad-y-promocion-institucional) | Separar campañas y medios, y consellerias y sector público. Pasar los cuatro PDF de la misma edición con sus URL originales y la fecha ISO a `ingest.publicidad_institucional.preparar_edicion`. Conservar por separado el catálogo de ejercicios con otros formatos. |

En una edición descargada hoy se pueden reproducir las comprobaciones con estas órdenes. Para revisar una descarga previa, usar su fecha real en `FECHA`.

```sh
FECHA=$(date +%F)
ANIO=$(date +%Y)
uv run python -m ingest.convenios --fecha "$FECHA" "$ANIO"
uv run python -m ingest.ambulatoria
uv run python -m ingest.contratos_programa --fecha "$FECHA"
uv run python -m ingest.adac
```

Definir `ANIO` con el ejercicio de firma recién descargado. Para procesar varios años, indicar todos tras la fecha solo si se consultaron ese día. `ingest.ambulatoria` necesita el anexo de Sanidad que identifica el archivo en `data/semillas/convenios/sanidad/`. Cuando cambia la maquetación se revisan de nuevo los importes y los centros antes de admitir el modelo.

## Reglas generales

- **Periodo:** desde el 1-1-2019 hasta hoy, salvo que se indique otra cosa.
- **Formato:** guardar los ficheros tal como los ofrece el portal (XLSX, CSV o PDF). Si una sección solo muestra una tabla en la página, usar «Guardar como → página web completa» o copiar la tabla a una hoja de cálculo.
- **Buscadores con paginación:** guardar cada página de resultados o, si existe, usar la opción de exportar. Si el buscador filtra por fechas, descargar por años.
- **Destino:** `data/raw/manual/gvaoberta/<sección>/`, con la sección indicada en cada punto. La carpeta no se sube a GitHub.
- **Nombres:** que lleven el periodo, por ejemplo `encargos_2023-2024.xlsx` o `agenda_2024-03.html`.
- **Ritmo:** de forma pausada, sin descargas masivas en paralelo.
- **Registro:** al terminar, dejar en cada carpeta un `LEEME.txt` con la URL de origen, la fecha de descarga y lo que no se pudo descargar.

## Otras consultas

- [Encargos a medios propios](https://gvaoberta.gva.es/es/encarrecs-a-mitjans-propis) remite a la Plataforma de Contratación del Sector Público para los encargos recientes. Consultar el archivo de GVA para los documentos anteriores. Ver [encargos y encomiendas](fuentes/encargos.md).
- [Consulta de pagos](https://gvaoberta.gva.es/es/consulta-pagos-generalitat) pide identificación o información privada de proveedores. Los movimientos contables públicos y la caja fija se descargan desde Dades Obertes.
- La sección de emergencias describe protocolos y planes. Para contratos de emergencia se usan REGCON y PLACSP.

## Contexto institucional

1. **Retribuciones** → `retribuciones/`
   - URLs:
     - `/es/retribuciones`: altos cargos;
     - `/es/alta-direccio-sanitat`: directivos de sanidad;
     - `/es/alta-direccio-fons-europeus`: directivos de fondos europeos;
     - `/es/personal-eventual`: personal de confianza.
   - Qué: los PDF o tablas de cada año desde 2019.

2. **Declaraciones de bienes y actividades, y compatibilidades** → `declaraciones/`
   - URLs: `/es/bon-govern-i-incompatibilitats` y `/es/compatibilidades`.
   - Qué: los PDF. Si son muchos, en este orden: miembros del Consell, secretarios autonómicos, subsecretarios, directores generales y responsables de entidades públicas.

3. **Altos cargos y organigrama** → `altos_cargos/`
   - URLs: `/es/el-consell`, `/es/historic-consell` y `/es/organigrama`.
   - Qué: el histórico del Consell y el organigrama vigente. No hace falta guardar todas las fichas individuales.

## Series de actualización automática

Lo siguiente ya se obtiene de `dadesobertes.gva.es`:
- Registro Oficial de Contratos (REGCON);
- contratos DANA;
- subvenciones concedidas por la GVA;
- registro de grupos de interés (REGIA);
- archivo histórico de convenios y firmantes, con un último corte parcial en 2021;
- ejecución presupuestaria (NEFIS).

Si una URL ha cambiado, buscar la sección por su nombre en el menú de la portada.
