---
title: Señales y contraste estadístico
toc: false
---

<div class="antetitulo">Investigaciones · Evaluación</div>

# Señales y contraste estadístico

```js
const revisandoLotes = !(await FileAttachment("data/resumen.json").json()).regcon?.reparto_lotes;
if (revisandoLotes) display(htl.html`<div class="warning"><strong>Proveedores de la Generalitat en revisión.</strong> En contratos de REGCON con varios adjudicatarios se ha podido asignar todo el importe a una sola empresa. Estamos recalculando el reparto. Evita usar por ahora los importes de REGCON por proveedor. Las cifras de PLACSP se calculan por separado.</div>`);
```

Compara las alertas del Observatorio con lo que documentan los informes de fiscalización. También puedes buscar discrepancias entre registros, proveedores que concentran sus contratos en un organismo y cambios tras unas elecciones.

```js
import {contraste} from "./components/contraste.js";
display(await contraste());
```

## Antes de interpretar un resultado

Una alerta apunta a expedientes que merece la pena leer. El tamaño de la muestra, la cobertura de cada registro y la posibilidad de que varias observaciones correspondan a una misma organización limitan las conclusiones.

[Indicadores por expediente](./indicadores) · [Criterios y validación](./metodologia) · [Cobertura por fuente](./estado)
