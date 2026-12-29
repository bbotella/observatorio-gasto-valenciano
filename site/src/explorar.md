---
title: Buscador de datos
toc: false
---

<div class="antetitulo">Explorador</div>

# Buscador de datos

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
  <p>Si la plataforma publica varias versiones de un expediente, se usa la última actualización para el estado, el importe y el proveedor. En caso de empate se da prioridad a la anulación y después a la fase más avanzada. Una rectificación posterior prevalece siempre.</p>
  <div class="enlaces"><a href="./estado">Fuentes y periodos</a><a href="./mapa">Mapa municipal</a><a href="./local">Registros locales</a><a href="./fondos">Trazabilidad</a></div>
</div>
