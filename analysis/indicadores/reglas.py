"""Patrones de texto de las reglas de depuración de los indicadores de contratos.

Proceden de las revisiones manuales de muestras de alertas (``docs/analisis/revision_*.md``;
los módulos ``analysis/revision_*.py`` conservan la versión de Python con la que se midió
su efecto). Aquí están adaptados a las expresiones regulares de DuckDB (RE2: sin
*lookbehind*; ``\\w`` solo ASCII) y todos llevan ``(?i)``.

``sql(p)`` devuelve el patrón como literal SQL (comillas simples escapadas).
"""

from __future__ import annotations


def sql(patron: str) -> str:
    return "'" + patron.replace("'", "''") + "'"


# ---------------------------------------------------------------------------
# Procedimientos (docs/analisis/revision_procedimientos.md)
# ---------------------------------------------------------------------------
# Contratos basados en un acuerdo marco (o adhesiones) que PLACSP publica con el procedimiento
# del acuerdo (abierto) o como negociado sin publicidad.
RE_BASADO_AM = (
    r"(?i)basad[oa]s? en (?:el |un |l.|)(?:acuerdo marco|acord marc|a\.\s?m\.|am\b)|"
    r"contrato basado|derivado del? (?:acuerdo marco|am\b)|acord marc|"
    r"adhesi[oó]n (?:espec[ií]fica )?al acuerdo marco|\bAM\s?\d|\bAMS\s?\d|central de compras|"
    r"central de contrataci[oó]n"
)
RE_SDA = r"(?i)sistema din[aá]mico|\bSDA\b"
# Prórrogas y continuidades publicadas como licitaciones nuevas.
RE_PRORROGA_OBJETO = (
    r"(?i)^\W*pr[oòó]rr?[oòó]ga|pr[oòó]rroga (?:primera|segunda|tercera|cuarta|[uú]nica|"
    r"del contrato|n\.?[ºo°])|\.\s*pr[oòó]rroga|continuidad del servicio|"
    r"resoluci[oó]n de continuidad"
)
RE_ARTISTICO = (
    r"(?i)actuaci[oó]n(?:es)? (?:musical|art[ií]stic|del grupo|de la orquesta|de)|"
    r"\bconcierto de\b|espect[aá]culo|orquesta|grupo musical|\bartista|obra de arte|"
    r"representaci[oó]n (?:teatral|de)|actuaci[oó]|\bgira\b|festival|cantante|\bmusical\b|"
    r"teatro|\bdj\b|disco m[oó]vil|charanga|banda de m[uú]sica|cachet|exposici[oó]n|escultura|"
    r"exhibici[oó]n|esc[eé]nic"
)
RE_EXCLUSIVIDAD = (
    r"(?i)exclusiv|[uú]nic[oa] (proveedor|fabricante|distribuidor)|derechos? exclusiv|"
    r"propiedad intelectual|propiedad industrial|patente|168\.?\s*a\)?\.?\s*2|"
    r"razones t[eé]cnicas|fabricante|distribuidor oficial|titular de los derechos"
)
RE_LICENCIA = (
    r"(?i)licencia|derechos? de uso|suscripci[oó]n|"
    r"mantenimiento\b(?:\W+\w+){0,6}?\W+(?:aplicaci|app\b|programa|software|m[oó]dulo|"
    r"plataforma|sistema de (?:informaci|gesti)|soluci[oó]n)"
)
RE_DESIERTA = (
    r"(?i)desiert|desert|sin ofertas|ninguna oferta|no se present|sin licitadores|"
    r"ofertas? (?:inadecuad|irregular|inaceptabl)|168\.?\s*a\)?\.?\s*1"
)
RE_DANA = (
    r"(?i)\bdana\b|riada|inundaci|inundad|\bavenida|\btemporal de lluvia|29 de octubre|"
    r"29 d.octubre|depresi[oó]n aislada|barranc|crecida|\bdesbord|lluvias torrenciales|"
    r"pluges|episodio de lluvias|fenómenos meteorol|tempestad"
)
# Otra DANA posterior a la de octubre de 2024 (docs/analisis/reevaluacion_contratos.md, EM7).
RE_OTRA_DANA = (
    r"(?i)dana adam|dana (?:de|del) (?:septiembre|marzo|abril|mayo) de 20(?:2[5-9]|[3-9][0-9])"
)
RE_COVID = (
    r"(?i)covid|coronavirus|sars.?cov|pandemia|mascarilla|\bepi'?s\b|equipos? de protecci[oó]n|"
    r"hidroalcoh|respirador|\bpcr\b|ant[ií]geno|vacun|estado de alarma|papeal|"
    r"material sanitario de protecci|guantes de nitrilo|batas|hospital de campaña"
)
RE_MENCIONA_EMERGENCIA = (
    r"(?i)emerg|urgen|covid|coronav|\bdana\b|riada|cat[aá]strof|estado de alarma|pandemia|"
    r"art(?:[íi]culo|\.)?\s*120|ciberataque|incendi|inundaci|derrumb|temporal|plaga"
)
# Emergencia usada para dar continuidad a un servicio ordinario o para servicios previsibles.
RE_EMERGENCIA_CONTINUIDAD = (
    r"(?i)en tr[aá]mite (?:la |el )?(?:adjudicaci|licitaci|nuevo)|no (?:poder|puede|se puede) "
    r"suspender|continuidad|hasta la (?:nueva )?adjudicaci|finalizaci[oó]n del contrato|"
    r"vencimiento|servicio esencial|expirad|caducad|reversi[oó]n|actualmente presta"
)
RE_SERVICIO_RECURRENTE = (
    r"(?i)transporte (?:regular )?de viajeros|servicio p[uú]blico de transporte|socorrismo|"
    r"salvamento|transporte p[uú]blico|campa[ñn]a (?:de )?(?:publicidad|informativa|"
    r"institucional|divulgativa|\d{4})|publicidad|difusi[oó]n|desratizaci"
)

# Reglas adicionales de la reevaluación (docs/analisis/reevaluacion_contratos.md).
# NSP10: servicios artísticos con otras palabras (la CPV 92310 se mira aparte).
RE_ARTISTICO_EXTRA = r"(?i)servicios? art[ií]stic|servei art[ií]stic|servicis art[ií]stic"
# NSP8b, S10, R11: prórroga en el objeto o el motivo.
RE_PRORROGA = r"(?i)pr[oòó]rrog"
# Emergencia impropia: una avería o la COVID explican la emergencia aunque el texto hable de
# «servicio esencial» o de «la empresa que actualmente presta» el servicio.
RE_AVERIA = r"(?i)aver[ií]a|rotura|impulsi[oó]n|reventón|fuga de agua|colapso"
# P10: sectores especiales y entidades del art. 318 con instrucciones propias.
RE_SECTORES_ESPECIALES = r"(?i)correos|aena|autoridad portuaria|puertos del estado"
# F8: billetes, alojamientos y desplazamientos (objetos distintos por naturaleza).
RE_VIAJES = r"(?i)billete|alojamiento|allotjament|hotel|bitllet|desplazamiento|viaje"
# R11: canon de bares y restauración.
RE_RESTAURACION = r"(?i)\bbar\b|cafeter|restauraci[oó]n|quiosc|kiosco|chiringuito"

# ---------------------------------------------------------------------------
# Contratos menores (docs/analisis/revision_menores.md)
# ---------------------------------------------------------------------------
# Agentes públicos de ciencia de la DA 54.ª LCSP: universidades, fundaciones de
# investigación biomédica, OPI y centros del SNS.
RE_AGENTE_CIENCIA = (
    r"(?i)universi|fundaci[oó]n[^|]*investigaci|investigaciones agrarias|fisabio|incliva|"
    r"\bIVIA\b|biom[eé]dic|departamento de salud|departament de salut|hospital|"
    r"centro de transfusi|CSIC|instituto de investigaci|institut d.investigaci|isabial|"
    r"consorci[oa]? espacial valenci"
)
# Servicios generales o de infraestructura (excluidos de la DA 54.ª).
RE_SERV_GENERALES = (
    r"(?i)limpieza|neteja|vigilancia|seguridad|mantenimiento|manteniment|reparaci|"
    r"obras?\b|reforma|instalaci[oó]n el[eé]ctric|climatizaci|jardiner|mudanza|"
    r"desinsectaci|desratizaci|recogida de residuos|redacci[oó]n (?:del? )?proyecto|"
    r"direcci[oó]n (?:de (?:la )?)?(?:obra|ejecuci)|coordinaci[oó]n de seguridad|"
    r"levantamiento|informe pericial|viabilidad estructural"
)
RE_EMERGENCIA_MENOR = r"(?i)emergen|\bDANA\b|riada|inundaci"
# «Emergencia» que no es la tramitación del art. 120 (planes de autoprotección, alumbrado de
# emergencia, servicios de emergencias sanitarias...).
RE_NO_EMERGENCIA = (
    r"(?i)plan(?:es)? de (?:autoprotecci|emergen)|documentos de emergen|simulacro|"
    r"(?:salidas?|puertas?|alumbrado|luz|luces|iluminaci[oó]n|duchas?|lavaojos|bot[oó]n|"
    r"pulsador|tel[eé]fono|kit|se[nñ]al\w*|veh[ií]culos?|equipos?|material) de emergen|"
    r"emergencias sanitarias|llamadas de emergen|\b112\b"
)
# Objeto que empieza por «obra(s)»: contrato de obras registrado con otro tipo.
RE_OBRA_INICIO = (
    r"(?i)^\W*(?:contrato menor (?:de )?|contracte menor (?:d')?|cm\W+)?(?:obras?|obres?)\b"
)

# ---------------------------------------------------------------------------
# Plazos, modificaciones, empresas y ofertas (docs/analisis/revision_ejecucion.md)
# ---------------------------------------------------------------------------
RE_PRTR = (
    r"(?i)PRTR|next ?generation|plan de recuperaci|pla de recuperaci|mecanismo de recuperaci|"
    r"\bMRR\b|recuperaci[oó]n,? transformaci|fondos europeos|fons europeus"
)
# Servicios financieros excluidos de la LCSP (art. 10): préstamos y operaciones de tesorería.
RE_FINANCIERO = (
    r"(?i)pr[eé]stec|pr[eé]stamo|operaci[oó]n(?:es)? de (?:tesorer|cr[eé]dit|endeudamiento)|"
    r"operaci[oó] de tresoreria|p[oó]liza de cr[eé]dito|concertaci[oó]n de (?:una )?"
    r"operaci[oó]n"
)
# Compraventa y arrendamiento de inmuebles: excluidos de la LCSP (art. 9.2).
RE_INMUEBLE = (
    r"(?i)(?:compra|adquisici[oó]n|arrendamiento|alquiler|permuta)\W+(?:\w+\W+){0,3}?"
    r"(?:inmuebles?|locale?s?|edificios?|solar|solares|parcelas?|fincas?|viviendas?|naves?)\b"
)
RE_MOTIVO_MEJORAS = (
    r"(?i)\bmejoras?\b|ampliaci[oó]n (?:del? )?(?:plazo de )?garant[ií]a|reducci[oó]n "
    r"(?:en |del )?(?:el )?plazo|sin coste adicional|incremento (?:de )?garant"
)
RE_MOTIVO_BAJA = (
    r"(?i)\bbaja\b|descuento|porcentaje|precios? unitari|preus unitaris|% (?:sobre|respecto)"
)
RE_MOTIVO_UNICA = (
    r"(?i)[uú]nic[ao] (?:oferta |licitador |empresa )?(?:admitid|clasificad|v[aá]lid|present)|"
    r"(?:resto|dem[aá]s) (?:de )?(?:ofertas|licitadores) (?:han sido )?exclu"
)

# ---------------------------------------------------------------------------
# Reglas opcionales (no excluyen: se muestran como matiz de la alerta)
# ---------------------------------------------------------------------------
# NSP7: el motivo de adjudicación alega razones técnicas o exclusividad.
RE_MOTIVO_TECNICO = (
    r"(?i)propiedad tecnol|especificidad t[eé]cnica|raz[oó]n(?:es)? t[eé]cnicas|"
    r"compatib|servicio t[eé]cnico oficial|exclusiv"
)
# O5: suministros por precios unitarios, energía, combustible, reactivos...
RE_PRECIOS_UNITARIOS = (
    r"(?i)precios? unitari|preus unitaris|a demanda|seg[uú]n necesidades|por consumo|sucesiv|"
    r"energ[ií]a el[eé]ctrica|combustible|carburante|gas natural|propano|acuerdo marco|"
    r"acord marc|suministro de (?:material|productos|reactivos|medicamentos|vacunas|"
    r"alimentos|vestuario|repuestos|consumibles)|reactivos|medicamentos|vacunas"
)
# M4: la nota de la modificación dice que estaba prevista en el pliego (art. 204).
RE_MOD_PREVISTA = (
    r"(?i)modificaci[oó]n(?:es)? previstas?|previst[ao] en (?:el|los) (?:PCAP|pliego|contrato)|"
    r"seg[uú]n (?:el )?PCA|(?:contemplad|estipulad)[ao]s? en (?:el|los) (?:pliegos?|PCAP)|"
    r"art(?:[ií]culo|\.)? ?204"
)
