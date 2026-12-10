---
title: Metodología y fuentes
---

# Metodología y fuentes

## Qué es y qué no es un indicador de riesgo

Los indicadores de esta web son **señales estadísticas o formales** inspiradas en la literatura
internacional sobre riesgos en la contratación pública (OCDE, Comisión Europea/OLAF, Government
Transparency Institute). Sirven para **priorizar qué revisar**, no para afirmar que haya habido una
irregularidad: muchas alertas tienen una explicación legítima que solo se conoce leyendo el expediente.

- Cada alerta enlaza al registro oficial (PLACSP o BDNS) y cita la norma en que se basa.
- Las puntuaciones suman pesos fijos por indicador; no son probabilidades.
- Las tasas por órgano solo se muestran con al menos 10 contratos.
- Los cruces con el Registro Mercantil (BORME) son **por denominación**, porque el BORME no publica
  el NIF: son coincidencias a revisar y se descartan los nombres que corresponden a más de una empresa.

## Periodos

| Periodo | Fechas | Uso |
|---|---|---|
| Línea base | 1-1-2019 → 30-6-2023 | Referencia para comparar |
| Estudio | desde 1-7-2023 | Gobierno de la Generalitat surgido de las elecciones del 28-5-2023 |

En presupuestos locales, 2023 se trata como año de **transición** (presupuesto aprobado por la
corporación anterior y ejecutado por la nueva tras las elecciones municipales de mayo de 2023).

## Indicadores

```js
const defs = FileAttachment("data/indicadores.parquet").parquet();
const NORMAS = {
  "BOE-A-2017-12902": "Ley 9/2017, de Contratos del Sector Público",
  "BOE-A-2003-20977": "Ley 38/2003, General de Subvenciones",
  "BOE-A-2006-13371": "RD 887/2006, Reglamento de la Ley General de Subvenciones",
  "BOE-A-2004-4214": "RDL 2/2004, Texto refundido de la Ley Reguladora de las Haciendas Locales"
};
```

```js
display(Inputs.table(defs, {
  columns: ["descripcion", "norma", "articulo", "peso"],
  header: {descripcion: "Indicador", norma: "Norma", articulo: "Artículo", peso: "Peso"},
  format: {
    norma: (d) => htl.html`<a href="https://www.boe.es/buscar/act.php?id=${d}" target=_blank rel=noopener>${NORMAS[d] ?? d}</a>`,
    peso: (d) => d.toFixed(1)
  },
  width: {descripcion: 480, norma: 300, articulo: 100, peso: 60},
  rows: 30, select: false
}));
```

Los indicadores presupuestarios comparan cada ayuntamiento con los de su mismo tramo de población
en el mismo año, y marcan los valores en el **percentil 95** o superior.

**Control de la DANA.** Desde 2024, los municipios afectados por la DANA de octubre de 2024 se excluyen
del grupo de comparación y sus alertas se muestran aparte, con contexto "DANA": la reconstrucción dispara
el gasto y no debe confundirse con una anomalía. Se consideran afectados los ayuntamientos que reciben
alguna ayuda registrada en la BDNS cuya convocatoria cita la DANA y se dirige a zonas afectadas, a la
recuperación o a paliar daños (144 municipios: 100 de la provincia de Valencia y 44 de la de Castellón).

## Fuentes

| Fuente | Contenido | Reutilización |
|---|---|---|
| [Plataforma de Contratación del Sector Público](https://contrataciondelsectorpublico.gob.es/) | Licitaciones, adjudicaciones y contratos menores (sindicación ATOM/CODICE) | Ley 37/2007 y RD 1495/2011, con cita de la fuente |
| [Base de Datos Nacional de Subvenciones](https://www.infosubvenciones.es/) | Convocatorias y concesiones | Aviso legal del SNPSAP |
| [Ministerio de Hacienda — CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL) | Presupuestos y liquidaciones de las entidades locales | Ley 37/2007 |
| [Dades obertes GVA](https://dadesobertes.gva.es/) | Ejecución presupuestaria de la Generalitat, pagos, periodo medio de pago | CC BY 4.0 |
| [BOE — BORME](https://www.boe.es/diario_borme/) | Actos inscritos en el Registro Mercantil (Alicante, Castellón, Valencia) | Condiciones de reutilización del BOE |
| [BOE — Legislación consolidada](https://www.boe.es/datosabiertos/) | Texto vigente de las normas citadas | Condiciones de reutilización del BOE |
| [INE](https://www.ine.es/) | Padrón municipal | Ley 37/2007 |

## Limitaciones conocidas

- **Contratos.** La fecha de publicación de PLACSP puede ser la del primer aviso disponible, lo que
  puede generar falsas alertas de plazo corto. Algunos lotes repiten el presupuesto total del expediente.
- **Subvenciones.** La BDNS no distingue explícitamente las subvenciones nominativas; se detectan por el
  texto. Desde finales de 2024 hay programas masivos con decenas de miles de concesiones (ayudas por la
  DANA de octubre de 2024, ayudas agrarias anuales, Bono Viaje, Bono Alquiler Joven…). Las
  convocatorias con 1.000 o más concesiones se marcan como **programa masivo** y se excluyen de los
  indicadores de concesión directa, porque son líneas regladas y no decisiones individuales; las
  ayudas de la DANA se identifican aparte para analizarlas por separado.
- **Presupuestos.** Hacienda publica las liquidaciones con uno o dos años de retraso y no incluye
  consorcios ni sociedades mercantiles.
- **BORME.** Solo se cubren las empresas inscritas en los registros de la Comunitat desde 2019: alrededor
  del 40 % de las sociedades adjudicatarias se encuentran en él.
- **Registro Oficial de Contratos de la Generalitat.** Desde 2024 los contratos basados en acuerdos marco
  se registran uno a uno, y el número de contratos menores de menos de 5.000 € registrados cae a menos de
  la mitad; las comparaciones excluyen los contratos derivados de acuerdos marco. La reestructuración de
  consellerias de 2023 impide comparar algunos órganos entre periodos.
- **Normativa excepcional.** El Decreto-ley 11/2024 declara de emergencia las actuaciones derivadas de la
  DANA, permite sustituir la fiscalización previa por control financiero posterior y exime a los
  beneficiarios de ayudas de estar al corriente de obligaciones tributarias. Las alertas de emergencia
  posteriores a octubre de 2024 tienen por tanto cobertura legal, aunque la relajación de controles es en sí
  un factor de riesgo que se documenta como contexto.
