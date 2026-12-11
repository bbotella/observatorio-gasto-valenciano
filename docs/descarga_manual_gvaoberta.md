# Encargo: descarga manual de secciones de GVA Oberta

**Objetivo:** descargar de GVA Oberta (`https://gvaoberta.gva.es`), el portal de transparencia de la Generalitat Valenciana, las secciones que no se publican como datos abiertos en `dadesobertes.gva.es`. Servirán para analizar el gasto público valenciano desde 2019 (indicadores de riesgo, no acusaciones).

**Aviso:** el `robots.txt` de GVA Oberta prohíbe el acceso a agentes de IA (ClaudeBot, Claude-User, GPTBot y otros). Esta descarga debe hacerla una persona desde su navegador.

## Reglas generales

- **Periodo:** desde el 1-1-2019 hasta hoy, salvo que se indique otra cosa.
- **Formato:** guardar los ficheros tal como los ofrece el portal (XLSX, CSV o PDF). Si una sección solo muestra una tabla en la página, usar «Guardar como → página web completa» o copiar la tabla a una hoja de cálculo.
- **Buscadores con paginación:** guardar cada página de resultados o, si existe, usar la opción de exportar. Si el buscador filtra por fechas, descargar por años.
- **Destino:** `data/raw/manual/gvaoberta/<sección>/`, con la sección indicada en cada punto. La carpeta no se sube a GitHub.
- **Nombres:** que lleven el periodo, por ejemplo `encargos_2023-2024.xlsx` o `agenda_2024-03.html`.
- **Ritmo:** de forma pausada, sin descargas masivas en paralelo.
- **Registro:** al terminar, dejar en cada carpeta un `LEEME.txt` con la URL de origen, la fecha de descarga y lo que no se pudo descargar.

## Prioridad alta

1. **Encargos a medios propios y encomiendas de gestión** → `encargos/`
   - URLs:
     - `/es/encarrecs-a-mitjans-propis/` y sus subpáginas por legislatura: 2015-2019, 2019-2023, 2023-2024, 2024-2025 y `/es/encarrecs-a-mitjans-propis-de-la-xi-legislatura-2025-`;
     - `/es/comandes-de-gestio`.
   - Qué: todas las tablas y ficheros, desde 2019. Interesan el medio propio (TRAGSA, VAERSA, CIEGSA…), el objeto, el importe, la fecha y la conselleria que encarga.

2. **Pagos de la Generalitat** → `pagos/`
   - URLs: `/es/consulta-pagos-generalitat`, `/es/caja-fija` y `/es/movimientos-contables`.
   - Qué: todo lo exportable desde 2019; si es un buscador, por años. Interesan el acreedor, el importe, la fecha, la conselleria y el concepto.

3. **Convenios desde 2023** → `convenios/`
   - URLs: `/es/convenios` y `/es/acords-i-convenis`.
   - Qué: los convenios firmados desde el 1-1-2023 (los anteriores ya están en datos abiertos). Interesan las partes, el objeto, el importe, la fecha de firma y la vigencia.

4. **Agenda de altos cargos** → `agenda/`
   - URLs: `/es/agenda`. El buscador acepta fechas: `/agenda/buscador?fechaIni=2023-07-01&fechaFin=2023-07-31`.
   - Qué: desde el 1-7-2023, mes a mes. Interesan el cargo, la fecha, el asunto y las entidades o personas con las que se reúne.

## Prioridad media

5. **Retribuciones** → `retribuciones/`
   - URLs:
     - `/es/retribuciones`: altos cargos;
     - `/es/alta-direccio-sanitat`: directivos de sanidad;
     - `/es/alta-direccio-fons-europeus`: directivos de fondos europeos;
     - `/es/personal-eventual`: personal de confianza.
   - Qué: los PDF o tablas de cada año desde 2019.

6. **Declaraciones de bienes y actividades, y compatibilidades** → `declaraciones/`
   - URLs: `/es/bon-govern-i-incompatibilitats` y `/es/compatibilidades`.
   - Qué: los PDF. Si son muchos, en este orden: miembros del Consell, secretarios autonómicos, subsecretarios, directores generales y responsables de entidades públicas.

7. **Altos cargos y organigrama** → `altos_cargos/`
   - URLs: `/es/el-consell`, `/es/historic-consell` y `/es/organigrama`.
   - Qué: el histórico del Consell y el organigrama vigente. No hace falta guardar todas las fichas individuales.

## Prioridad baja

8. **Contratos de emergencia** → `emergencias/` · `/es/emergencias`
9. **Publicidad y promoción institucional** → `publicidad/` · `/es/publicidad-y-promocion-institucional`. Interesan las campañas, los medios adjudicatarios y los importes.
10. **Obsequios y viajes** → `obsequios_viajes/` · `/es/obsequios` y `/es/viajes`
11. **Contratos-programa** → `contratos_programa/` · `/es/contractes-programa`

## No descargar

Lo siguiente ya se obtiene de `dadesobertes.gva.es`:
- Registro Oficial de Contratos (REGCON);
- contratos DANA;
- subvenciones concedidas por la GVA;
- registro de grupos de interés (REGIA);
- convenios hasta 2022;
- ejecución presupuestaria (NEFIS).

Si una URL ha cambiado, buscar la sección por su nombre en el menú de la portada.
