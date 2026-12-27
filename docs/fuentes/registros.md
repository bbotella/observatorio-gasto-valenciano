# Registros de fundaciones, asociaciones y cooperativas (GVA)

El BORME solo cubre sociedades mercantiles. Muchos beneficiarios de subvenciones, y algunos adjudicatarios, son fundaciones, asociaciones o cooperativas inscritas en los registros autonómicos. Para ellos, estos registros dan la fecha de alta.

| Registro | Dataset CKAN (dadesobertes.gva.es) | Entidades | NIF | Fecha de inscripción |
|---|---|---|---|---|
| Fundaciones | `soc-fundaciones-AAAA` (el más reciente) | ~990 | 71 % | sí, con año de 2 dígitos |
| Asociaciones | `soc-asociaciones-v2` (se actualiza a diario) | ~69.000 | **no** | sí |
| Cooperativas | `soc-cooperativas-AAAA` (último CSV) | ~8.300 | 68 % | **no** |

- **Licencia:** CC BY 4.0.
- **Ingesta:** `uv run python -m ingest.registros` descarga los CSV y los guarda como `data/raw/registros/entidades_sociales.parquet`.
- **Almacén:** la etapa `warehouse.build --solo registros` crea la tabla `entidades_sociales`.

## Detalles de formato
- **Fundaciones:** el año viene con dos dígitos (`13/05/43`). Se lee como 20aa salvo que la fecha quede en el futuro; entonces se lee como 19aa.
- **Cooperativas:** el CSV trae comillas sin escapar dentro de algunas denominaciones (`"COPSERTEL" SDAD. COOP.`), así que se lee sin carácter de comillas.
- **Código de municipio:** INE de 5 dígitos, provincia más municipio.
- **Actualización:** se elige el último ejercicio con CSV y, dentro de él, el fichero de fecha más reciente por nombre y metadatos. La carga mensual vuelve a leerlo aunque la URL se conserve. Véase el [contraste de cooperativas y los directorios adicionales](ampliacion.md#nuevos-registros-autonómicos-para-identificar-beneficiarios-y-proveedores).

## Uso en los indicadores
El indicador es `entidad_reciente_subvencion`: fundación o asociación inscrita menos de un año antes de la concesión. Fundamento: art. 13 de la LGS (requisitos para ser beneficiario).

- **Fundaciones:** cruce por NIF.
- **Asociaciones:** el registro no publica el NIF, así que el cruce es por denominación normalizada, con dos condiciones:
  - la denominación debe ser única en el registro;
  - el NIF del beneficiario debe empezar por G.

  Es una coincidencia a revisar.
- **Cooperativas:** no tienen fechas. Sirven para identificar la forma jurídica.

## Límites
- Solo cubren entidades inscritas en la Comunitat Valenciana. Las de ámbito estatal están en los registros del Ministerio del Interior (asociaciones) y del Ministerio de Cultura (fundaciones), que no se han integrado.
- Una entidad nueva que recibe una ayuda no es por sí misma irregular. Muchas convocatorias se dirigen precisamente a entidades de nueva creación.
