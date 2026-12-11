# Posibles conflictos de interés: cargos públicos, empresas y contratos

- **Código:** `analysis/conflictos.py`.
- **Tablas:** `coincidencias_borme`, `conflictos_contratos`, `conflictos_declaraciones`.
- **Uso:** solo para investigar. **No se publica en el portal ni se sube al repositorio.** Son coincidencias de nombre: señalar a alguien sin verificarlo puede atribuir a un homónimo algo que no le corresponde.

## Datos
- **Altos cargos de la Generalitat**, 2019–2026: 751 periodos de 523 personas, a partir de los nombramientos y ceses en el DOGV y el BOE (`ingest/altos_cargos.py`).
- **Diputados de Les Corts**: declaraciones de actividades y bienes publicadas en el BOCV (`ingest/declaraciones_bienes.py`). Hay declaraciones escaneadas en transcripción.
- **BORME**: nombramientos y ceses de administradores y apoderados en sociedades de la Comunitat desde 2019.
- **Gasto**: contratos de la Generalitat (REGCON) y subvenciones de GVA Oberta.
- **Hueco**: no hay declaraciones de bienes de los altos cargos. Desde 2019 solo se publican en GVA Oberta y participacio.gva.es, que no se descargan automáticamente (ver `docs/descarga_manual_gvaoberta.md`).

## Método
1. **Persona ↔ BORME.** El nombre completo se compara como conjunto de palabras, sin tildes ni partículas, porque el BORME pone los apellidos delante. Se exigen al menos tres palabras.
   - `nombre_repetido`: el nombre aparece en más de 5 hojas registrales, lo que hace probable un homónimo.
   - `momento`: el acto del BORME es anterior, simultáneo o posterior al cargo.
2. **Empresa ↔ gasto.** Por denominación normalizada (`cruce_empresas`), durante el cargo o en los dos años siguientes al cese («puertas giratorias»).
3. **Exclusiones:**
   - sociedades con 3 o más altos cargos en su consejo: empresas públicas y participadas, donde son consejeros por razón del cargo;
   - entidades públicas por denominación: municipales, consorcios, universidades, hospitales…
4. **Declaraciones de diputados.** Las sociedades en que declaran participación o actividad privada se cruzan con adjudicatarios y beneficiarios, por NIF si consta y por denominación si no.

## Resultado (11-12-2026, cifras agregadas)
- **Coincidencias de nombre con el BORME:** 2.374 filas, de 255 altos cargos y 36 diputados.
- **Con gasto de la Generalitat:** sin contar los nombres repetidos ni las empresas públicas, quedan 17 personas y 17 empresas, con 77 contratos o subvenciones y 23 M€ en total.
  - Un único caso concentra 13,9 M€, en contratos de transporte.
  - Varios casos tienen nombres muy comunes y probablemente son homónimos.
- **Declaraciones de diputados:** 2 sociedades en las que un diputado declara una actividad privada son beneficiarias de subvenciones de la Generalitat, por 39.100 € y 2.900 €.

## Cómo verificar un caso
Antes de afirmar nada, hay que pasar por estos pasos:
1. Buscar la inscripción en el BORME y comprobar que el administrador es la misma persona: segundo apellido, otras inscripciones, trayectoria pública.
2. Revisar si el órgano que adjudica o concede depende del cargo de la persona.
3. Consultar la declaración de actividades y las autorizaciones de compatibilidad.
