---
title: Coste de los servicios locales
toc: false
---

<div class="antetitulo">Cuentas municipales · CESEL</div>

# ¿Cuánto cuesta prestar un servicio?

Compara el coste que declara cada ayuntamiento con el de municipios de tamaño y gestión similares. Para el alumbrado puedes consultar el coste por punto de luz. Otros servicios incluyen toneladas, red de agua, viviendas o viajeros.

```js
import {servicios} from "./components/municipio.js";
import {fuente} from "./components/estado.js";
display(await servicios());
```

## Cómo se comparan los costes

Las cifras son las declaradas por el ente principal en CESEL. El coste efectivo incluye costes directos e indirectos. Si la prestación recae en otro ente, un cero en la ficha del ayuntamiento puede corresponder a esa forma de gestión.

El grupo de referencia reúne al menos 15 observaciones del mismo año, programa, servicio, forma de gestión, tramo de población y, cuando procede, unidad física. Incluye al municipio observado. Se excluyen costes nulos o negativos y servicios que el ayuntamiento declara que no presta.

Se señala para revisión un coste que al menos duplica la mediana y supera en 3,5 desviaciones robustas el valor central. La desviación se calcula como 1,4826 veces la mediana de las distancias absolutas a la mediana. Con dispersión nula no se asigna esta señal. Las diferencias pueden deberse a la extensión, la estacionalidad, el nivel de servicio o la forma de declarar sus unidades.

```js
display(fuente(await FileAttachment("data/estado.json").json(),"cesel","eell"));
```
