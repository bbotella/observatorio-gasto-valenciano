# Los cien mayores perceptores finales del Plan de Recuperación

[Consulta](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=mrr) · [Índice oficial](https://planderecuperacion.gob.es/ejecucion/lista-de-100-mayores-perceptores) · [Nota metodológica](https://planderecuperacion.gob.es/sites/default/files/2023-12/01122023_Nota_metodol%C3%B3gica_100_%20mayores_%20perceptores.pdf) · [Descarga](../../ingest/perceptores_mrr.py) · [Lectura y contraste](../../analysis/portal/perceptores_mrr.py)

El Estado identifica a los principales perceptores finales del Mecanismo de Recuperación y Resiliencia (MRR) en España. Una administración puede ser la beneficiaria final de una inversión y licitar su ejecución. Esto explica por qué la empresa contratista y el perceptor de la lista pueden ser entidades distintas.

Cada edición recoge un acumulado nacional. Sumar dos fechas contaría dos veces parte de la inversión. El enlace a las fichas del Observatorio exige el mismo NIF de persona jurídica. Esa coincidencia permite investigar la entidad, pero no acredita dónde ha ejecutado cada proyecto. Se excluyen del cruce los identificadores internacionales. Cuando una entidad ya no aparece entre las cien primeras, su importe queda desconocido.

## Comprobación del 27 de diciembre de 2026

Los once documentos permiten reconstruir 600 posiciones y 2.782 líneas de financiación. El importe de cada fila de la tabla es la suma de las cien posiciones de esa edición en toda España. El encabezado de los tres primeros libros no especifica el tratamiento del IVA. Los tres últimos indican «sin IVA».

| Fecha del listado | Líneas | Importe de los cien (€) | Contraste del desglose |
|---|---:|---:|---|
| 01/12/2023 | 133 | 5.112.141.797,34 | PDF |
| 30/04/2024 | 134 | 5.660.791.746,31 | PDF |
| 14/02/2025 | 185 | 9.846.017.896,70 | PDF |
| 31/10/2025 | 1.041 | 26.049.003.800,08 | Hoja de clasificación |
| 15/06/2026 | 644 | 28.359.482.231,56 | [PDF](https://planderecuperacion.gob.es/sites/default/files/2026-06/20261506_listado_100_mayores_perceptores.pdf) |
| 23/12/2026 | 645 | 66.220.098.791,88 | [PDF](https://planderecuperacion.gob.es/sites/default/files/2026-12/261211_Listado_100_Principales_beneficiacios.pdf) y hoja de clasificación |

Ejemplos del 23 de diciembre de 2026, consultables desde la clasificación y la ficha de cada organismo.

- [Generalitat Valenciana](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=mrr&corte=2026-12-23&nif=S4611001A), puesto 14, 902.955.620,46 € en la [página 1](https://planderecuperacion.gob.es/sites/default/files/2026-12/261211_Listado_100_Principales_beneficiacios.pdf#page=1).
- [Ajuntament de València](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=mrr&corte=2026-12-23&nif=P4625200C), puesto 83, 105.198.416,87 €, y [Ferrocarrils de la Generalitat Valenciana](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=mrr&corte=2026-12-23&nif=Q9650001B), puesto 95, 90.488.214,72 €, en la [página 7](https://planderecuperacion.gob.es/sites/default/files/2026-12/261211_Listado_100_Principales_beneficiacios.pdf#page=7).

## Cómo se valida una edición nueva

1. La fecha se lee junto al enlace del índice. Los nombres de los ficheros pueden contener una fecha de preparación distinta. Para el enlace del editor de junio se usa la misma ruta bajo el dominio público del Plan. Se conserva la URL y la huella SHA-256 de cada descarga.
2. Se reconstruyen las celdas combinadas por perceptor y se conserva la fila original. Se exige una sola entrada por componente o medida dentro de cada puesto. Las cantidades se redondean a céntimos en decimal antes de sumar. Las cien posiciones han de tener un importe positivo y descender por cuantía.
3. En los cinco PDF se comprueban la secuencia de NIF españoles, los códigos, los importes de las 1.741 líneas, las páginas y el total. Cuando hay una hoja de clasificación, se comprueba cada puesto por NIF e importe, incluidas las cien posiciones de octubre de 2025, edición que carece de PDF en el índice.
4. El [control de publicación](../../analysis/portal/control.py) vuelve a sumar las líneas de `perceptores_detalle` y las compara con `perceptores_mrr`. También exige los documentos de origen y que cada página corresponda a una edición con PDF. Las [pruebas](../../tests/test_perceptores_mrr.py) incluyen cambios de un céntimo, ediciones futuras, filas duplicadas y enlaces incorrectos.

Si la estructura deja de ser reconocible o los importes dejan de coincidir, se conserva la última serie validada. Las [fuentes del portal](https://bbotella.github.io/observatorio-gasto-valenciano/estado) indican la cobertura y los avisos.
