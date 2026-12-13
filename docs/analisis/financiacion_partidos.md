# Financiación de los partidos: primeros cruces

- **Código:** `analysis/partidos.py`, más `analysis/ciclo_electoral.py`.
- **Tablas:** `partidos_*` y `ciclo_electoral_*`.
- **Portal:** página «Financiación de los partidos».
- **Fecha:** diciembre de 2026.
- **Fuentes:** `docs/fuentes/financiacion_partidos.md`, `sindicatura_partidos.md`, `tcu_partidos.md`, `partidos_transparencia.md` y `financiacion_publica_partidos.md`.

## 1. Subvenciones electorales de Les Corts

Para 2023 se compara, por partido:
- lo que corresponde por escaños y votos;
- lo subvencionable tras la fiscalización de la Sindicatura;
- lo concedido en la BDNS (anticipo más liquidación).

**Resultados:**
- En **PP, PSOE, Compromís y Vox** lo concedido coincide al euro con lo subvencionable. El PP se queda por debajo de lo que le correspondería por resultado (0,84 M€ frente a 1,17 M€), porque la subvención no puede superar los gastos justificados.
- **Ciudadanos cobró un anticipo de 174.026 € y no tenía derecho a subvención.** No obtuvo escaños ni el 3 % de los votos; la Sindicatura lo confirma.
- **Unides Podem-EUPV** cobró 78.648 € de anticipo para una subvención de 61.706 €: **16.941 € a devolver**.

**Comprobado (13-12-2026): los dos lo han reintegrado.** La BDNS no publica reintegros, pero los datos de ayudas de la Generalitat (dadesobertes.gva.es, `eco-gvo-subv-2023`, columna de reintegros) sí:
- Ciudadanos: 174.026,16 €, el anticipo íntegro.
- Unides Podem-EUPV: 19.641,12 €. Son 2.700 € más de lo calculado, que pueden ser intereses de demora o un ajuste de la liquidación.

El fichero no indica la fecha del reintegro.

La Sindicatura no ha propuesto reducir ninguna subvención electoral en ninguna elección entre 1999 y 2023.

## 2. Subvención anual de funcionamiento

Lo concedido de 2024 a 2026 por la Subsecretaría de Justicia e Interior se ajusta a **5.943 € por escaño y 0,52 € por voto** al año (resultados de 2023), con diferencias de menos de 50 €. No hay ningún partido fuera de la fórmula.

## 3. Dotaciones de grupos municipales pagadas al NIF del partido

Nueve combinaciones de ayuntamiento y partido figuran en la BDNS con el NIF del partido como beneficiario (2022-2024), por unos 65.000 € en total:
- Calp, Almoradí, Ibi, Nules, Pinoso y Callosa d'en Sarrià;
- con el PSOE en seis casos y el PP y EUPV en el resto.

El Tribunal de Cuentas (informe n.º 1.554) pide NIF y cuenta propios del grupo para que la dotación no financie al partido. Puede ser un error de registro en la BDNS. Para confirmarlo, hay que consultar los decretos de pago.

## 4. Proveedores de campaña que contratan con la administración

Solo se conocen los proveedores y bancos que **no informaron** a la Sindicatura o al Tribunal de Cuentas: 1999, 2003 y 2007 en Les Corts, y las generales y europeas de 2023-2024. Coincidiendo por nombre con adjudicatarios de PLACSP y REGCON salen 13. La mayoría son medios y bancos con muchos clientes públicos: Ediciones El País, Prisa, COPE, Unicaja, Sabadell.

El caso documentado judicialmente, Orange Market (PP, 2007), no tiene contratos en el periodo cubierto. Sin la lista completa de proveedores del art. 133 de la LOREG, que no se publica, el cruce es muy limitado. Haría falta pedirla por transparencia a la Sindicatura.

## 5. Grupos de Les Corts y dotaciones locales
- **Les Corts:** unos 3,5 M€ al año, con una parte fija por grupo y otra por diputado. La Sindicatura detalla justificación, reintegros e incidencias por grupo desde 2018.
- **València:** entre 4.400 y 6.900 € por concejal y año. Vox recibe más por concejal porque la parte fija se reparte entre menos concejales. Hay reintegros notables: 114.575 € del PP en 2015 y 16.874 € de Vox en 2023.
- **Diputación de Alicante:** se publica lo presupuestado, solicitado, renunciado, reintegrado y abonado por grupo (2015-2023).

## 6. Gasto municipal antes de las elecciones
Ver `docs/analisis/ciclo_electoral.md`:
- las obras visibles se adelantan a los meses previos a las elecciones de 2023 (+13 pp);
- publicidad y fiestas no cambian;
- los acuerdos contrarios a reparos no aumentan en los años electorales.

## Pendiente
- ~~Verificar los reintegros de Ciudadanos y de Unides Podem-EUPV.~~ Hecho: reintegrados (ver sección 1).
- Pedir por transparencia la relación de proveedores de campaña de más de 10.000 € (art. 133 de la LOREG) a la Sindicatura (Les Corts) y al Tribunal de Cuentas (locales).
- Comprobar en los decretos de pago las dotaciones pagadas al NIF del partido.

## 7. Indicios de financiación irregular (diciembre de 2026)

Son cuatro indicadores basados en las vías de los casos juzgados en la CV (Gürtel, Taula, Erial, Brugal, Imelsa). Se publican en la página «Financiación de los partidos».

1. **Transferencias de los grupos de Les Corts al partido** (`partidos_transferencias_grupos`, Sindicatura). En 2023:
   - el grupo socialista pasó al partido 658.000 €, el 61 % de su subvención;
   - Compromís, el 37 %;
   - Vox, el 29 %;
   - en el grupo del PP la aportación «no consta» en 2022 ni en 2023.

   Es el patrón investigado en la Diputación de Alicante: 446.000 € del grupo del PP al partido.
2. **Bancos acreedores de partidos que contratan con sus gobiernos** (`partidos_bancos_acreedores`). Compara la cuota de los contratos del banco con administraciones gobernadas por el partido deudor con la cuota de todo el gasto contratado de esas administraciones:
   - **Sabadell:** acreedor del PP (4 M€); el 85 % de lo que contrata en la CV es con gobiernos del PP, frente a una referencia del 47 %.
   - **CaixaBank:** el 70 %.
   - **Caja Rural de Granada:** el 100 %, con pocos contratos.

   Cautelas: los préstamos a las administraciones siguen la deuda de cada una, el periodo del PP en la Generalitat coincide con los años de más contratos registrados y el banco se identifica por el nombre.
3. **Proveedores que ganan cuota tras julio de 2023 y se reúnen con cargos (REGIA)** (`partidos_proveedores_cambio_gobierno`): 42 casos. La mayoría son concesiones grandes (residuos, transporte) que se licitan cada muchos años.
4. **Entes instrumentales que contratan comunicación y publicidad** (`partidos_instrumentales_comunicacion`): menores encadenados con el mismo proveedor, o un proveedor con la mitad o más de ese gasto del ente. Son 106 pares ente-proveedor.

Los cruces con personas (administradores de esas empresas que coinciden con cargos públicos) solo están en el informe privado. Para pasar de indicio a caso, cada fila necesita la revisión del expediente.
