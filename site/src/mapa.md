---
title: Mapa municipal
toc: false
---

<div class="antetitulo">Territorio · Comunitat Valenciana</div>

# Mapa municipal

[Consultar la cobertura, las cuentas rendidas y los boletines municipales →](./cuentas)

Elige una cifra y pulsa en el mapa para consultar la evolución de un ayuntamiento. El selector y la tabla permiten localizar también los municipios más pequeños.

```js
import {mapaMunicipal} from "./components/mapa.js";
display(await mapaMunicipal());
```

Los límites y las comarcas proceden del [Institut Cartogràfic Valencià](https://terramapas.icv.gva.es/17_RiesgoDespoblamiento?request=GetCapabilities&service=WFS). Se han simplificado para visualizar el conjunto de la Comunitat. La población de referencia en la tabla sirve para identificar el tamaño del municipio. Las ratios se calculan con la población del ejercicio correspondiente cuando está disponible.

[Ver las fuentes y sus fechas de corte](./estado) · [Comparar servicios locales](./servicios) · [Consultar inversiones](./inversiones)
