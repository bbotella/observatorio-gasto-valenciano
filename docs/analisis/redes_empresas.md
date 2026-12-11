# Empresas vinculadas y reparto de contratos menores

- **Código:** `analysis/redes.py`.
- **Tablas:** `redes_grupos`, `redes_organos`, `fraccionamiento_vinculadas`.
- **Portal:** Indicadores de riesgo → Empresas vinculadas. Se muestran solo empresas, nunca las personas que las vinculan.

## Método
1. **Vínculos.** Dos empresas adjudicatarias (PLACSP o REGCON, emparejadas con su hoja registral por denominación) están vinculadas si comparten una persona, física o jurídica, con **cargo de control** en el BORME: administrador, consejero, presidente o socio fundador.
   - No cuentan los apoderados, que encadenaban empresas sin relación (abogados, representantes de bancos).
   - Se descartan las personas con cargo en más de 8 sociedades.
2. **Grupos.** Son las componentes conexas del grafo de vínculos. Los grupos de más de 30 empresas son cadenas de vínculos poco significativas y quedan fuera. Hoy solo hay uno, de 58 empresas.
3. **Reparto de menores.** Se buscan contratos menores del mismo órgano y tipo adjudicados en 12 meses a empresas de un mismo grupo que **juntas** superan el límite del contrato menor (15.000 € en servicios y suministros, 40.000 € en obras) aunque ninguna lo supere por separado. Es la forma de fraccionamiento (LCSP art. 99 y 118) que no detecta el indicador por adjudicatario.

## Resultado (11-12-2026)
- **Grupos:** 1.472 empresas adjudicatarias forman parte de algún grupo.
- **Órganos que contratan con dos o más empresas del mismo grupo:** 1.077 casos, 1.430 M€. Están en el portal: Indicadores → «Órganos que contratan con varias empresas de un mismo grupo».
- **Reparto de menores entre empresas vinculadas:** 910 contratos, 7,0 M€, en 204 órganos. El patrón más repetido son las **obras y el mantenimiento en departamentos de salud** (Requena, Alcoy, La Fe y otros): varias empresas de mantenimiento o construcción vinculadas entre sí reciben contratos menores que juntos superan el límite cada año.
- **Corrección:** una primera versión trataba como un solo órgano todos los contratos de PLACSP sin identificador de órgano, y mezclaba contratos de administraciones distintas. Ahora, si falta el identificador, se usa el nombre del órgano.

## Límites
- El BORME solo cubre la Comunitat desde 2019, y el emparejamiento empresa–hoja es por denominación: se escapan vínculos.
- Dos personas distintas con el mismo nombre pueden crear un vínculo falso.
- Compartir administrador no implica actuar concertadamente. Las filiales de un grupo pueden especializarse legítimamente.
