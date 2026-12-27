---
title: Buscador de datos
toc: false
---

<div class="antetitulo">Explorador</div>

# Buscador de datos

```js
const revisandoLotes = !(await FileAttachment("data/resumen.json").json()).regcon?.reparto_lotes;
if (revisandoLotes) display(htl.html`<div class="warning"><strong>Proveedores de la Generalitat en revisión.</strong> En contratos de REGCON con varios adjudicatarios se ha podido asignar todo el importe a una sola empresa. Estamos recalculando el reparto. Evita usar por ahora los importes de REGCON por proveedor. Las cifras de PLACSP se calculan por separado.</div>`);
```

Busca por municipio, órgano, código DIR3, identificador de perfil de PLACSP, nombre o NIF de empresa o asociación. Para consultar un expediente, una convocatoria BDNS o una concesión, escribe su referencia completa. También puedes buscar las ayudas estatales de la DANA por convocatoria, referencia de concesión o NIF de la entidad local.

```js
import {explorador} from "./components/buscador.js";
import {fichaJuridica, fichaOrgano} from "./components/ficha.js";
display(explorador(fichaJuridica,fichaOrgano));
```

<div class="ogv alcance">
  <h2>Cobertura del buscador</h2>
  <p>Las fichas reúnen adjudicaciones y ayudas con un identificador de persona jurídica publicado. Las referencias públicas permiten acceder también a expedientes sin un adjudicatario identificable. Se excluyen del directorio las personas físicas y se omiten los pagos contractuales detectados entre las subvenciones de la BDNS.</p>
  <p>Los enlaces a expedientes apuntan a la Plataforma de Contratación cuando el registro facilita un enlace directo. En los demás casos se conserva la referencia para poder buscarla en el organismo de origen.</p>
  <div class="enlaces"><a href="./estado">Fuentes y periodos</a><a href="./mapa">Mapa municipal</a><a href="./local">Registros locales</a><a href="./fondos">Trazabilidad</a></div>
</div>
