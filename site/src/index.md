---
title: Inicio
toc: false
---

```js
import {meur, num} from "./components/fmt.js";
import {dia} from "./components/modelo.js";
import {buscadorGeneral, ejemplos} from "./components/buscador.js";
import {avanceMapa} from "./components/mapa.js";
const r = await FileAttachment("data/resumen.json").json();
const portada = await FileAttachment("data/portada.json").json();
const avisos = portada.avisos;
```

<div class="apertura">
  <div class="entrada">
    <div class="antetitulo">Observatorio ciudadano</div>
    <h1>El gasto público <br>de la <em>Comunitat <br>Valenciana</em></h1>
    <p>Consulta qué gastan la Generalitat, las tres diputaciones y los ayuntamientos. Sigue los contratos, las ayudas y los pagos hasta su fuente.</p>
    ${buscadorGeneral()}
    ${ejemplos()}
  </div>
  <div class="territorio">${avanceMapa(portada)}</div>
</div>

<div class="ogv franja-datos">
  <div><span>Presupuesto de la Generalitat</span><strong>${meur(r.presupuesto_gva?.inicial)}</strong><small>Crédito inicial de ${r.presupuesto_gva?.anio} · Administración general</small></div>
  <div><span>Contratos de la Generalitat</span><strong>${num(r.regcon?.n)}</strong><small>REGCON · Desde ${dia(r.regcon?.desde)}</small></div>
  <div><span>Subvenciones concedidas</span><strong>${meur(r.bdns?.importe)}</strong><small>BDNS · Desde ${dia(r.bdns?.desde)}</small></div>
  <div><span>Municipios cubiertos</span><strong>${num(portada.municipios.length)}</strong><small>Alicante, Castellón y Valencia</small></div>
</div>

<div class="ogv pie-cifras">
  <span>Datos actualizados el ${dia(r.actualizado)} · Cada serie tiene su propio corte.</span>
  <a href="./estado">${avisos?`${avisos} fuentes con avisos · `:""}Estado y novedades →</a>
</div>

<div class="ogv apertura-titulo">
  <div><div class="antetitulo">Explorar los datos</div><h2>¿Adónde va el dinero?</h2></div>
  <a href="./explorar">Buscar un expediente →</a>
</div>

<div class="ogv secciones">
  <div><span>01</span><h3>Cuentas municipales</h3>
    <a href="./mapa">Mapa de los municipios</a>
    <a href="./entidad">Ficha de ayuntamiento o diputación</a>
    <a href="./servicios">Coste de los servicios locales</a>
    <a href="./inversiones">Inversiones y reconstrucción</a>
    <a href="./local">Registros locales y encargos</a>
  </div>
  <div><span>02</span><h3>Presupuestos y pagos</h3>
    <a href="./presupuestos">Presupuesto y ejecución</a>
    <a href="./cuentas">Cuentas municipales y entes</a>
    <a href="./sociales">Contratos programa de servicios sociales</a>
    <a href="./tesoreria">Pagos y caja fija</a>
    <a href="./contratos">Contratos y adjudicatarios</a>
    <a href="./subvenciones">Subvenciones y beneficiarios</a>
  </div>
  <div><span>03</span><h3>Seguimiento y control</h3>
    <a href="./fondos">Trazabilidad de las ayudas</a>
    <a href="./europa">Fondos europeos y proyectos de investigación</a>
    <a href="./indicadores">Indicadores de riesgo</a>
    <a href="./contraste">Señales y contraste estadístico</a>
    <a href="./comparacion">Antes y después de julio de 2023</a>
  </div>
</div>

<div class="ogv apertura-titulo">
  <div><div class="antetitulo">Investigaciones</div><h2>El gasto por sectores</h2></div>
  <a href="./investigaciones">Ver todos los dossiers →</a>
</div>

<div class="ogv portadas">
  <a href="./investigaciones#dana"><span>Reconstrucción</span><strong>Tras la DANA</strong><p>De las ayudas para obras a los contratos de emergencia y los pagos identificados.</p></a>
  <a href="./investigaciones#sanidad"><span>Sanidad</span><strong>Conciertos y compras</strong><p>Servicios concertados, suministros, proyectos de investigación y fondos FEDER.</p></a>
  <a href="./investigaciones#medios"><span>Comunicación</span><strong>Publicidad institucional</strong><p>Campañas, cabeceras, agencias y diferencias entre resúmenes y desgloses.</p></a>
</div>

<div class="ogv enlaces adicionales">
  <a href="./investigaciones#educacion">Educación</a>
  <a href="./investigaciones#deporte">Deporte</a>
  <a href="./medios">Medios de comunicación</a>
  <a href="./partidos">Financiación de partidos</a>
  <a href="./cargos">Cargos y grupos de interés</a>
</div>

<div class="ogv alcance">
  <h2>Cómo leer los datos</h2>
  <p>El periodo de comparación del Consell comienza en julio de 2023. Las series anteriores permiten comparar el gasto con la etapa previa. Cada sección indica los años que cubre y el origen de sus cifras.</p>
  <p>Un contrato, una subvención y un pago pueden corresponder a la misma operación. Sumarlos como si fueran gastos independientes podría inflar el total. Las alertas sirven para seleccionar expedientes que conviene revisar.</p>
  <div class="enlaces"><a href="./metodologia">Método y fuentes →</a><a href="./normativa">Consultar ${num(r.articulos?.normas)} normas →</a><a href="./estado">Comprobar la cobertura →</a></div>
</div>
