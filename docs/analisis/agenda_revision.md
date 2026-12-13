# Agenda de altos cargos: revisión fila a fila de los contratos no competitivos

- **Código:** `analysis/agenda.py`, `analysis/revision_pesos/18_revision_agenda.py`.
- **Tabla publicada:** `agenda_no_competitivos` (página «Cargos y contexto político»).
- **Fecha:** 13 de diciembre de 2026.
- **Revisión:** `data/raw/revisiones/revision_agenda_no_competitivos.csv` (privada).

## Qué se revisó

Las 394 filas de la versión anterior: contratos negociados, de emergencia, directos o menores adjudicados por la misma conselleria en los 365 días siguientes a un acto de la agenda que menciona a la empresa. Para cada fila se valoró si la empresa estaba bien identificada, si el acto trataba del mismo asunto que el contrato y si había una explicación alternativa evidente.

## Resultados

- **Identificación:** 387 correctas, 3 dudosas y 4 erróneas. Las erróneas son «dragados» usado como sustantivo y «Viajes El Corte Inglés», una sociedad distinta de El Corte Inglés SA.
- **Relación entre acto y contrato:** 27 relacionadas, 19 inciertas y 348 no relacionadas.
- **Explicación alternativa:**
  - suministro recurrente: 258;
  - exclusividad de un medicamento o producto: 99;
  - emergencia: 10;
  - acto institucional: 8;
  - ninguna: 19.
- **Interés:** 15 alto, 23 medio y 356 bajo.

El 90 % de la tabla eran líneas de pedido de farmacia hospitalaria de un departamento de salud, casi todas de menos de 2.000 € y sin relación con el acto.

## Cambios aplicados

1. **Contratos de menos de 3.000 € y ayudas:** se quitan los contratos por debajo de 3.000 €, que son líneas de pedido de catálogo, y las ayudas, que son convocatorias regladas. Así se quitan 319 filas, de las que solo 1 era de interés medio y ninguna de interés alto.
2. **Menciones que no son la empresa:** se descartan cuando la denominación aparece en minúsculas (un sustantivo común) o detrás de «Viajes», «Fundación» o «Cátedra» (otra entidad).
3. **Columna «Posible explicación»:** es una etiqueta, no un filtro, así que no se pierden los casos de interés medio. Marca tres situaciones:
   - negociado de medicamentos o vacunas con un solo proveedor;
   - emergencia con el acto anterior a la DANA;
   - acto institucional (visita, inauguración, jornada…).
4. **Deduplicación determinista:** antes, cuando había dos actos el mismo día, el contrato se asignaba a un cargo al azar.

La tabla publicada queda en 69 filas.

## Opciones descartadas

- **Limitar Sanidad a las compras centrales:** se pierden 5 de los 15 casos de interés alto.
- **Reducir la ventana a 180 días:** se pierden 7.

## Casos de interés alto

Son 15. Casi todos son contratos menores de entre 4.000 y 40.000 € que siguen a una reunión sobre el mismo asunto, a veces repetidos justo por debajo de 15.000 €. Están en el CSV de la revisión, fuera del repositorio. Para pasar de indicio a caso, cada uno necesita la revisión del expediente.
