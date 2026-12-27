---
title: Fondos y trazabilidad
toc: false
---

<div class="antetitulo">Subvenciones · Seguimiento documental</div>

# Fondos y trazabilidad

Sigue una ayuda desde el anexo que la asigna hasta los registros que publican su concesión y su pago. Abre una convocatoria para consultar sus bases o busca la ficha de un beneficiario.

```js
import {fondos} from "./components/fondos.js";
display(await fondos());
```

## Hasta dónde llega el cruce

El número BDNS identifica la convocatoria. El NIF identifica al beneficiario. Juntos permiten comparar lo que se declara para una entidad en la misma convocatoria, que puede incluir varias entregas.

Conceder una ayuda, contratar una obra y pagar sus facturas son actos diferentes. Si faltan los identificadores comunes, cada fase se muestra por separado. Un nombre parecido o la coincidencia del importe no bastan para afirmar que un pago liquida un contrato concreto.

La sección de revisiones muestra cuándo se observó una diferencia y si después han vuelto a coincidir las cifras. Es la fecha de comprobación en el portal. La fecha de efectos de una resolución o de una rectificación puede ser distinta. El [análisis del Fondo de Cooperación](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/fondo_cooperacion.md) detalla las verificaciones y los casos sin correspondencia.

## Qué aporta la Diputación de Valencia

La serie provincial recoge los repartos localizados en el Boletín Oficial de la Provincia. Los importes se mantienen separados de los de la Generalitat. Cada fila lleva a la página del anexo. Las rectificaciones sustituyen a las asignaciones anteriores y las órdenes de pago se muestran aparte. Las entidades locales menores conservan su propio importe.

La cobertura depende de los anuncios publicados e identificados. La ausencia de una fila puede indicar que falta el documento correspondiente. Cuando una cifra admite más de una lectura, se reproduce tal como se imprimió y queda fuera de las sumas.

## Cómo se buscan los movimientos del Fondo de la Generalitat

El importe de cada resolución se compara al céntimo con transferencias de Presidencia a ayuntamientos. Se toma el programa explícito en la resolución y se localiza el centro gestor en la ejecución de Hacienda de la Generalitat (NEFIS). El crédito del programa engloba otros gastos. Se muestra como contexto, sin atribuirlo a cada municipio.

En tesorería se exige coincidencia por nombre normalizado con un único NIF, el mismo ejercicio y centro, subconcepto 46001, una fecha desde el alta en BDNS y un apunte positivo sin endoso. Para una resolución general que admite dos pagos del 50 % también se comprueban dos días distintos, con mitades que difieran como máximo un euro y sumen exactamente el anexo. Se excluyen alternativas múltiples, apuntes compartidos y agrupaciones de varias líneas por día. La comparación no incluye pagos de ejercicios posteriores.

Una coincidencia indica dónde consultar el movimiento original. Si el mismo importe se repite en otro anexo, se muestran los demás códigos BDNS. Los movimientos carecen del identificador necesario para acreditar qué concesión se ha pagado.

[Proyectos financiados por la Unión Europea](./europa) · [Seguir una partida presupuestaria](./tesoreria#contraste) · [Consultar inversiones](./inversiones) · [Buscar beneficiarios](./explorar)
