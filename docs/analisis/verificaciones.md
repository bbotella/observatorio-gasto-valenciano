# Verificación automática de las listas de cruces y de pagos

- **Código:** `analysis/verificaciones.py`, `analysis/pagos.py` y `seguimiento()` en `analysis/politica.py`.
- **Ejecución:** en cada actualización, dentro del pipeline.
- **Tablas:** `verificacion_sara_ted`, `verificacion_regcon_placsp`, `gva_pago_superior_diagnostico` y `seguimiento_cambio_gobierno`.

## 1. Contratos SARA sin anuncio en TED

Los contratos que no aparecen en la descarga de TED de la Comunitat se buscan en la **API de TED sin filtro territorial**, en tres pasos:
1. por expediente exacto (`internal-identifier-proc`);
2. por expediente en el texto completo, con una ventana de −120 a +400 días sobre la publicación en PLACSP;
3. por las tres palabras más distintivas del objeto, en la misma ventana y con comprador español.

Un candidato se acepta si el nombre del comprador se parece al del órgano (similitud ≥ 75) o si el anuncio es de la Comunitat. Las consultas se guardan en `data/raw/ted/verificacion.jsonl`, así que cada contrato se consulta una sola vez.

**Resultado:** `encontrado` significa que el anuncio existe pero la descarga no lo recogió (NUTS mal declarado, expediente distinto). `no_encontrado` es una omisión probable del anuncio en el DOUE.

## 2. Contratos del REGCON sin PLACSP

Cada contrato del REGCON sin el mismo expediente en los órganos autonómicos de PLACSP se busca en **todo PLACSP**, en dos pasos:
- **Expediente contenido en el otro** (≥ 6 caracteres) con objeto parecido (similitud ≥ 70). Recoge sufijos de lote, anotaciones y órganos de otro ámbito. Sin la condición del objeto aparecían falsos positivos, como «635/2020» dentro de «35/2020» de otra administración.
- **Mismo objeto** (≥ 80), importe a ±5 % y fecha a ±180 días.

**Resultado (11-12-2026):**
- De 1.311 contratos, 940 aparecen: 775 por expediente y el resto por objeto, importe y fecha.
- **371 no aparecen** en PLACSP.

## 3. Convocatorias con más pagado que concedido (GVA Oberta)

El diagnóstico de cada convocatoria combina:
- **Patrón:** «múltiplo exacto» si el pagado es el doble o el triple de lo concedido en al menos el 80 % de las concesiones con exceso; «variable» en otro caso.
- **Decreto:** si la convocatoria cita un decreto del DOGV, se leen del texto la dotación total y el importe unitario. Si el pagado supera la dotación, se marca `error_probable_datos`.
- **Ejecución (NEFIS):** pagos de la entidad gestora en el mismo ejercicio y capítulo. Solo detecta errores gruesos, porque NEFIS no baja a línea de subvención.

**Caso principal:**
- **El decreto:** el Decreto 130/2025 (Plan Endavant, LABORA) fija una ayuda de 3.000 € y una dotación de 55,16 M€.
- **GVA Oberta:** constan 14.328 beneficiarios con 6.000 € pagados, 91,2 M€ en total.
- **NEFIS:** el subconcepto 47090 «Transferencias a empresas privadas. DANA24» de LABORA, que recoge todas sus ayudas DANA a empresas y autónomos, se pagaron en 2025 **69,7 M€** en total.
- **Conclusión:** es casi seguro un pago duplicado en los datos publicados, no un pago real doble. Conviene comunicarlo a la Generalitat para que corrija el conjunto de datos.

Los demás casos (orden 769415 de escolarización de 0 a 3 años, ayudas de 2023 a personas físicas, auxiliares de conversación) quedan como «revisar». Su patrón es variable, compatible con pagos de varios cursos imputados a una sola concesión.

## 4. Vigilancia del estudio de cambio de gobierno

`seguimiento_cambio_gobierno` recoge, para cada resultado y grupo, los años posteriores a 2023 con efecto significativo. Marca `persistente` cuando hay dos años seguidos significativos con el mismo signo. Un año suelto es esperable por azar: por ejemplo, el +4,6 de fraccionamiento en 2025 en los ayuntamientos que pasan al PP. El portal lista automáticamente los efectos persistentes, si aparecen.
