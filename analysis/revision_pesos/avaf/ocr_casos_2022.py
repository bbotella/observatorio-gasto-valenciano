import json, sys
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[3]
P = RAIZ / 'data/raw/antifraucv/etiquetas_contratacion.jsonl'
orig=[json.loads(l) for l in open(RAIZ / 'data/raw/antifraucv/etiquetas_contratacion_antes_ocr.jsonl')]
C=[]
def c(fichero,fecha,nres,avaf,organo,exps,cats,res,titulo,resumen,nif=None,adj=None,imp=None,clave_prev=None):
    C.append(dict(fichero=fichero,fecha=fecha,nres=nres,avaf=avaf,organo=organo,exps=exps,cats=cats,res=res,titulo=titulo,resumen=resumen,nif=nif,adj=adj,imp=imp,prev=clave_prev or avaf))
c('20220114_AYUNTAMIENTO_DE_TORREVIEJA.pdf','2022-01-14',18,'2020/G01_01/151','Ayuntamiento de Torrevieja',
 ['228/2006','82/2009','163/2009','118/2008','209/2008','212/2008','122/2009','249/2009','63/2010'],
 ['procedimiento_inadecuado','documentacion_expediente'],'irregularidades',
 'Ayuntamiento de Torrevieja. Contratos adjudicados durante los mandatos 2007-2015 y asfaltado de una calle',
 'Alerta por asfaltado de una calle en 2011 y por contratos repetidos a un mismo proveedor vinculado por parentesco con dos concejales. La Agencia revisa los expedientes de contratación 228/2006 a 63/2010 y recomienda iniciar la revisión de oficio por nulidad de pleno derecho de varios expedientes en los que se prescindió del procedimiento legal de contratación.')
c('20220211_AYUNTAMIENTO_DE_VALENCIA.pdf','2022-02-11',88,'2020/G01_01/332','Ayuntamiento de València',[],
 ['enriquecimiento_injusto','procedimiento_inadecuado','documentacion_expediente'],'irregularidades',
 'Ayuntamiento de València. Gastos del servicio de atención integral a familias de protección internacional sin procedimiento de contratación',
 'Gastos del servicio de atención integral a familias de protección internacional (2018-2021) sin cobertura contractual, tramitados por enriquecimiento injusto con informes de omisión de fiscalización. Total 912.352,96 euros (292.288,26 en 2018-2019, 527.307,25 en 2020 y 92.757,45 en 2021). Recomienda planificar la contratación del servicio y valorar responsabilidades internas.',
 imp=['912352,96'])
c('20220216_AYUNTAMIENTO_DE_VALENCIA.pdf','2022-02-16',98,'2021/G01_02/12','Ayuntamiento de València',
 ['E-02101-2016-000061-00','E-02101-2016-000344-00','E-02101-2016-000365-00','E-04101-2020-000207','04101/2020/207'],
 ['enriquecimiento_injusto','sobrecoste','procedimiento_inadecuado','fraccionamiento'],'irregularidades',
 'Ayuntamiento de València. Vigilancia de las obras de las escuelas infantiles Clara Campoamor y Masarrochos',
 'Dos contratos menores de vigilancia de 97 días (18.309,72 euros cada uno, 2016) se siguieron prestando sin contrato hasta 2018 y 2020 y se pagaron por enriquecimiento injusto: 100.797,84 euros (Masarrochos) y 348.876,01 euros (Campoamor). Además el precio/hora subió un 23,76 % en 2018 sin justificación. Recomienda revisión de oficio, plan anual de contratación y depuración de responsabilidades.',
 imp=['18309,72','100797,84','348876,01'])
c('20220222_AYUNTAMIENTO_DE_CASTELLO_DE_RUGAT.pdf','2022-02-22',117,'2020/G01_01/313','Ayuntamiento de Castelló de Rugat',[],
 ['procedimiento_inadecuado','ejecucion_recepcion'],'irregularidades',
 'Ayuntamiento de Castelló de Rugat. Explotación del bar-restaurante del polideportivo municipal',
 'Contrato de explotación del bar del polideportivo (canon 10.000 euros anuales más IVA, 2016) con impago de cánones e incumplimiento de limpieza, y nueva adjudicación en 2020 por procedimiento abierto simplificado, no permitido para concesiones de servicios. Recomienda reclamar los cánones y revisar de oficio la adjudicación de 2020 por posible nulidad.',
 imp=['10000'])
c('20220311_AYUNTAMIENTO_DE_MASSAMAGRELL.pdf','2022-03-11',178,'2020/G01_02/27','Ayuntamiento de Massamagrell',
 ['68/2007','239/2016','1977/2021'],['enriquecimiento_injusto','procedimiento_inadecuado','modificaciones_prorrogas'],'irregularidades',
 'Ayuntamiento de Massamagrell. Servicio de transporte urbano colectivo sin contrato desde 2012',
 'El servicio de transporte público se presta sin contrato desde el 1 de enero de 2012, tras el vencimiento del contrato 68/2007; un nuevo expediente (239/2016) no se llevó a término. Se pagaron sin cobertura contractual 1.035.553,94 euros entre 2012 y 2021. Recomienda revisión de oficio por nulidad, plan anual de contratación y valorar responsabilidades; sigue en trámite el expediente 1977/2021.',
 imp=['1035553,94'],clave_prev='2021/G01_02/27')
c('20220328_AYUNTAMIENTO_DE_ALCOI.pdf','2022-03-28',239,'2020/G01_02/16','Ayuntamiento de Alcoi',['34487/2021','C1137'],
 ['criterios_adjudicacion','procedimiento_inadecuado'],'irregularidades',
 'Ayuntamiento de Alcoi. Contrato de gestión, inserción y seguimiento de campañas de publicidad institucional (C1137, lote 1)',
 'En la adjudicación del lote 1 del contrato C1137 el informe de criterios subjetivos fue emitido por personal eventual y declarado nulo, y el informe válido (1 de junio de 2020) se emitió después de abrir el sobre 3 de criterios cuantificables, con efectos retroactivos sin cobertura legal, lo que contraviene el artículo 146 de la LCSP. Recomienda iniciar el procedimiento de anulabilidad del acto de adjudicación.')
c('20220328_AYUNTAMIENTO_DE_TORREVIEJA.pdf','2022-03-28',241,'2020/G01_01/374','Ayuntamiento de Torrevieja',['106/2011','106/2017','5/2020'],
 ['enriquecimiento_injusto','sobrecoste','procedimiento_inadecuado','documentacion_expediente'],'irregularidades',
 'Ayuntamiento de Torrevieja. Servicio de desinsectación, desratización y plan de choque contra los mosquitos sin contrato',
 'Entre el 27 de agosto de 2017 y septiembre de 2020 se pagaron servicios de desinsectación y control de plagas a la mercantil CTL (Compañía de Tratamientos Levante, S.L.) sin contrato por 275.646,95 euros, más facturas pendientes de 39.748,50 euros (plan mosquitos 2020, sin expediente ni justificación de emergencia) y 79.838,56 euros (control de plagas). Los precios sin contrato fueron superiores a los con contrato. Recomienda revisión de oficio y plan anual de contratación.',
 adj='Compañía de Tratamientos Levante, S.L.',imp=['275646,95','39748,50','79838,56'])
c('20220330_AYUNTAMIENTO_DE_ALCOI.pdf','2022-03-30',244,'2020/G01_01/76','Ayuntamiento de Alcoi',[],
 ['sobrecoste','ejecucion_recepcion','modificaciones_prorrogas','documentacion_expediente'],'irregularidades',
 'Ayuntamiento de Alcoi. Concesión del servicio municipal de abastecimiento de agua potable (FCC Aqualia)',
 'Irregularidades en la ejecución de la concesión del agua: el Ayuntamiento asumió gastos eléctricos de bombeo que correspondían al concesionario, éste se apropió de la indemnización por el canon de saneamiento y hubo un sobrecoste en las obras del sector Eixample. Recomienda regularizar costes e ingresos, aprobar las liquidaciones anuales y fijar mejor el objeto en la futura licitación.',
 nif='A26019992',adj='FCC Aqualia, S.A.')
c('20220331_AYUNTAMIENTO_DE_ALGUENYA.pdf','2022-03-31',250,'2020/G01_01/124','Ayuntamiento de Algueña',[],
 ['enriquecimiento_injusto','modificaciones_prorrogas','conflicto_interes','publicidad_transparencia'],'irregularidades',
 'Ayuntamiento de Algueña. Servicio de recogida de residuos sólidos urbanos y limpieza del mercado sin contrato',
 'Tras vencer el contrato el 31/12/2017 el servicio de recogida de residuos y limpieza del mercado sigue prestándose por la misma empresa (Servicios y Limpiezas Carrasco y Gomáriz, S.L.) por concatenación de prestaciones sin contrato (246.700,73 euros hasta 2021), y el servicio del Ecoparque sin contrato desde 2008 (62.683,65 euros). Recomienda revisión de oficio, omisión de fiscalización previa y corregir el portal de transparencia.',
 adj='Servicios y Limpiezas Carrasco y Gomáriz, S.L.',imp=['246700,73','62683,65'])
c('20220407_DIPUTACION_DE_ALICANTE.pdf','2022-04-07',281,'2020/G01_02/46','Patronato Provincial de Turismo Costa Blanca',[],
 ['procedimiento_inadecuado','criterios_adjudicacion','documentacion_expediente'],'irregularidades',
 'Patronato Provincial de Turismo Costa Blanca. Subvención nominativa a HOSBEC para campaña de promoción post-COVID',
 'Subvención de 360.000 euros (campaña de 363.000) a la asociación HOSBEC, que subcontrató casi toda la ejecución, lo que incumple el artículo 29 de la Ley General de Subvenciones, sin justificar la elección de la oferta más ventajosa ni la puntuación asignada. Se modificó la resolución de concesión sin informe de Intervención. Recomienda instrucciones sobre subcontratación y justificar los baremos.',
 adj='HOSBEC (asociación empresarial hostelera)',imp=['360000','363000'])
c('20220425_DIVALTERRA-II.pdf','2022-04-25',331,'2020/G01_01/361','Divalterra, S.A.',['44/AJ/2015'],
 ['fraccionamiento','conflicto_interes','documentacion_expediente'],'irregularidades',
 'Divalterra, S.A. Contratación de servicios de asistencia letrada',
 'Contratos de asistencia letrada de la empresa pública Divalterra a una profesional vinculada con el director de los servicios jurídicos, que no comunicó el conflicto de interés ni se abstuvo. Importe analizado 65.480 euros, importe recuperable 0 al acreditarse los servicios. Recomienda regular los conflictos de interés en las mesas, evitar el fraccionamiento, pedir tres ofertas en menores y exigir responsabilidades.',
 imp=['65480'])
c('20220510_CONCORCIO_DE_MUSEOS_CV.pdf','2022-05-10',386,'2021/G01_02/73','Consorcio de Museos de la Comunitat Valenciana',
 ['21CMCV/GEN/2022799A00/042','22CMCV/GEN/001'],['necesidad_no_justificada','fraccionamiento','criterios_adjudicacion','documentacion_expediente'],'irregularidades',
 'Consorcio de Museos de la Comunitat Valenciana. Contrato de apoyo y colaboración con el departamento de administración',
 'Servicio de asistencia administrativa tramitado como urgente en 2021 y repetido en 2022 con la misma empresa, con más horas y mayor importe, sin motivar la urgencia ni planificar una necesidad recurrente que debía licitarse como un único contrato. La valoración de ofertas no se justifica y el informe de buena ejecución no detalla el trabajo. Recomienda convalidar el informe omitido y planificar la contratación anual.')
c('20220524_AYUNTAMIENTO_DE_VALENCIA.pdf','2022-05-24',451,'2021/G01_02/158','Ayuntamiento de València',[],
 ['concurrencia','procedimiento_inadecuado','modificaciones_prorrogas'],'irregularidades',
 'Ayuntamiento de València. Servicio de bus turístico por autorización de dominio público sin concurrencia',
 'El servicio de autobús turístico se presta por autorización de ocupación del dominio público, fórmula que menos ingresos reporta al Ayuntamiento y sin concurrencia competitiva previa, y se autorizó una prórroga irregular por solicitarse fuera de plazo. Recomienda pasar a un régimen de concesión con concurrencia competitiva, según el estudio contratado en 2017.')
c('20220608_AYUNTAMIENTO_DE_VALENCIA.pdf','2022-06-14',522,'2021/G01_02/172','Ayuntamiento de València',
 ['E-08001-2018-000036-00','E-08001-2019-000029-00','E-08001-2020-000004-00','E-08001-2021-000040-00','E-08001-2022-000027-00'],
 ['fraccionamiento','concurrencia','documentacion_expediente'],'irregularidades',
 'Ayuntamiento de València. Contratos menores de la campaña València Canvia pel Clima',
 'Cuatro contratos menores repetidos entre 2018 y 2021 con el mismo objeto (diseño y comunicación de la campaña València Canvia pel Clima), con fraccionamiento no permitido, sin fiscalización previa y con ofertas de empresas vinculadas entre sí sin concurrencia real. Recomienda revisión de oficio de los expedientes E 08001 2018 36, 2019 29, 2020 4 y 2021 40 y planificar la contratación; en 2022 se licitó por procedimiento abierto (E 08001 2022 27). Duplicado del PDF 20220614 ya leído, que figuraba como archivo.')
c('20220629_AYUNTAMIENTO_DE_ELCHE.pdf','2022-06-29',572,'2022/G01_02/58','Ayuntamiento de Elche',[],
 ['enriquecimiento_injusto','procedimiento_inadecuado','documentacion_expediente'],'remision',
 'Ayuntamiento de Elche. Gastos aprobados con reparos y sin expediente de contratación',
 'A partir de unas diligencias de la Fiscalía Provincial de Alicante (105/2021), la Agencia analiza gastos aprobados por la Junta de Gobierno Local pese a informes de reparo, sin expediente de contratación: suministro e instalación de cuatro marquesinas (43.201,60 euros), asistencia técnica de retransmisión en redes y compras de ferretería. Recomienda revisión de oficio por nulidad y licitar el suministro, y notifica la resolución a la Fiscalía.',
 imp=['43201,60'])
c('20221027_AYUNTAMIENTO_DE_VALENCIA_JCF.pdf','2022-10-17',827,'2021/G01_02/313','Junta Central Fallera (Ayuntamiento de València)',[],
 ['documentacion_expediente','fraccionamiento','publicidad_transparencia'],'irregularidades',
 'Junta Central Fallera. Trece contratos menores sin informe de necesidad',
 'Trece contratos menores de suministros y servicios (camisetas, vídeo, teléfonos, material pirotécnico, seguridad, ticketing, etc.) tramitados sin el informe del artículo 118 de la LCSP que justifique la necesidad y que no se altera el objeto para eludir umbrales. Ninguno supera el límite del menor, por lo que no se aprecia ánimo defraudatorio. Recomienda dictar instrucciones internas y publicar el plan anual de contratación.')
c('20221031_AYUNTAMIENTO_DE_XATIVA.pdf','2022-10-31',876,'2020/G01_01/346','Ayuntamiento de Xàtiva',[],
 ['conflicto_interes'],'irregularidades',
 'Ayuntamiento de Xàtiva. Posible conflicto de interés en el contrato del servicio de ORA y productividades',
 'Alerta por posible conflicto de interés al estar contratado por la empresa concesionaria del servicio de vigilancia y estacionamiento regulado (O.R.A.) un familiar del responsable del contrato designado por el Ayuntamiento, y por productividades de la Policía Local. Recomienda aprobar un código ético, nombrar de forma definitiva al nuevo responsable del contrato y verificar la compatibilidad de un funcionario.')
c('20222601_AYUNTAMIENTO_DE_VALENCIA.pdf','2022-01-26',48,'2021/G01_02/18','Ayuntamiento de València',
 ['E-02901-2019-001170-00','E-04101-2019-000123-00','04101/2019/123'],['ejecucion_recepcion','documentacion_expediente','sobrecoste'],'irregularidades',
 'Ayuntamiento de València. Lote 3 del contrato de servicios de la campaña Bonic/a Fest 2019 (stand en la plaza del Ayuntamiento)',
 'Lote 3 (stand en la plaza del Ayuntamiento) adjudicado por 35.090 euros (IVA incluido) en agosto de 2019 y pagado íntegramente sin penalizar los incumplimientos: no se contrataron cinco personas con discapacidad, no se acreditó el diseño, la rotulación ni 19.000 unidades de material promocional. Se incumplió además la normativa de facturación. Recomienda instrucciones sobre ejecución y una guía de acreditación del cumplimiento.',
 imp=['35090'])
c('20223101_AYUNTAMIENTO_DE_VALENCIA.pdf','2022-01-31',61,'2020/G01_01/378','Ayuntamiento de València',
 ['E-01905-2020-000295','E-01905-2019-000191-00','E-01905-2019-000323-00'],
 ['enriquecimiento_injusto','procedimiento_inadecuado','presupuesto_valor_estimado','documentacion_expediente'],'irregularidades',
 'Ayuntamiento de València. Servicios de comunicación y redes sociales de los teatros municipales (TEM y La Mutant)',
 'Pagos por enriquecimiento injusto de servicios de comunicación y redes sociales del Teatro El Musical y La Mutant (6.045,96 euros mensuales en abril y mayo de 2020, y 34.755,22 euros pagados sin contrato entre 2018 y 2020) con omisión total de fiscalización, servicios cuestionados durante el cierre por la pandemia y facturación repetida sin detalle. El precio del contrato 191/2019 no se justifica (art. 102 LCSP). Recomienda plan anual de contratación y depurar responsabilidades.',
 imp=['6045,96','34755,22']) 

# ---------------------------------------------------------------------------
# Lectura completa (13-12-2026): todas las páginas de las 19 resoluciones, leídas con OCR del
# sistema (Vision de macOS, ver docs/fuentes/etiquetas_externas.md) y contrastadas a mano en las
# páginas con códigos dudosos. Por cada fichero: expedientes nuevos citados en el cuerpo
# (``exps``), códigos que no son de contratación (``no_contr``: subvención, autorizaciones),
# personas jurídicas adjudicatarias o contratistas con NIF cuando consta (``adjs``), objetos de
# contrato (``objetos``) y fechas/importes de adjudicación (``adjudicaciones``). Los nombres de
# personas físicas no se transcriben; los nombres tachados en el original no constan.
# ---------------------------------------------------------------------------
def A(nombre,nif=None,**kw): return dict(nombre=nombre,nif=nif,**kw)
def J(exp,fecha=None,importe=None,objeto=None,adjudicatario=None):
    return {k:v for k,v in dict(expediente=exp,fecha=fecha,importe_eur=importe,objeto=objeto,adjudicatario=adjudicatario).items() if v is not None}
EXTRA={
'20220114_AYUNTAMIENTO_DE_TORREVIEJA.pdf':dict(exps=['207/2009'],
  objetos=['Elaboración de memoria sobre la supervisión de las obras de urbanización (228/2006)','Redacción de proyectos y direcciones de obra de asfaltado, calzadas, peatonalización y saneamiento (82/2009, 163/2009, 207/2009, 118/2008, 209/2008, 212/2008, 122/2009, 249/2009, 63/2010)'],
  adjudicaciones=[J('228/2006','2007-04-03',51446.49),J('118/2008','2008-10-31',17990.0),J('209/2008',None,17900.0),J('212/2008','2008-10-17',17800.0),J('249/2009','2009-09-04',13920.0),J('122/2009','2009-12-30',6948.40),J('63/2010','2010-03-01',11149.0),J('82/2009',None,69588.0),J('163/2009',None,69128.13),J('207/2009',None,69484.0)],
  nota='Adjudicatario único persona física (arquitecto asesor vinculado a concejales): no se transcribe.'),
'20220211_AYUNTAMIENTO_DE_VALENCIA.pdf':dict(exps=['04101/2020/82','04101/2020/44','04101/2015/154','E-02250-2018-000336-00','E-02250-2019-000047-00','E-02250-2020-000022-00','E-02250-2021-000127-00','E-02250-2020-000911-00'],
  no_contr=['02250/2020/6','02250/2020/36'],
  adjs=[A('Fundación Amigó',None,rol='adjudicatario y proveedor sin contrato')],
  objetos=['Servicio de 20 plazas en viviendas semituteladas para inmigrantes (04101/2015/154, formalizado 28-09-2016, prorrogado hasta 16-09-2020)','Gestión e intervención social integral de personas inmigrantes usuarias de recursos propios (04101/2020/44, formalizado 13-10-2021)','Gestión del proyecto València Inclou (04101/2020/82, formalizado 16-08-2021)'],
  nota='02250/2020/6 y 02250/2020/36 son códigos internos del Servicio de Cooperación (equivalen a 04101/2020/44 y 04101/2020/82); se dejan fuera de los expedientes porque, como prefijo, casan por error con 02250-2020-60, 67, 68… de PLACSP.',
  adjudicaciones=[J('04101/2020/44','2021-10-13',None,None,'Fundación Amigó'),J('04101/2020/82','2021-08-16',None,None,'Fundación Amigó'),J('04101/2015/154','2016-09-28',None,None,'Fundación Amigó')]),
'20220216_AYUNTAMIENTO_DE_VALENCIA.pdf':dict(
  adjs=[A('Seguritat Vigilància i Protecció Safor, S.L.',None,rol='proveedor de vigilancia por contratos menores y sin contrato')],
  objetos=['Vigilancia de dos escuelas infantiles en obras (contrato menor E-02101-2016-000061 y E-02101-2016-000365; reconocimiento de obligación E-02101-2016-000344)'],
  adjudicaciones=[J('E-02101-2016-000365-00','2016-03-11',18309.72),J('E-02101-2016-000061-00','2016-07-14',18309.72)],
  nota='Importe pagado sin contrato: 100.797,84 euros (2016-2018) y 348.876,01 euros (2016-2020).'),
'20220222_AYUNTAMIENTO_DE_CASTELLO_DE_RUGAT.pdf':dict(
  objetos=['Servicio de bar-restaurante l\'Almud (concesión formalizada 01-07-2016; canon 10.000 euros/año más IVA, 35.000 euros adeudados)','Explotación del bar del polideportivo municipal (concesión de servicios licitada por procedimiento abierto simplificado; adjudicada 29-06-2020; 7.200 euros/año)'],
  adjudicaciones=[J(None,'2016-07-01',10000.0,'Bar-restaurante l\'Almud (canon anual)'),J(None,'2020-06-29',7200.0,'Bar del polideportivo (canon anual)')],
  nota='Sin códigos de expediente en el texto; adjudicatarios anonimizados.'),
'20220311_AYUNTAMIENTO_DE_MASSAMAGRELL.pdf':dict(exps=['67/2007','51/2013','1867/2018'],
  adjs=[A('Autos Valduxense, S.A. (AVSA)',None,rol='concesionaria del transporte urbano')],
  objetos=['Gestión del servicio público de transporte colectivo urbano de viajeros (68/2007; el pliego decía 67/2007, corregido a mano)','Redacción del proyecto de servicio público de transporte (contrato menor 51/2013)','Adhesión a la autoridad de transporte metropolitano (1867/2018)'],
  adjudicaciones=[J('68/2007','2008-11-28',103424.38,'Adjudicación definitiva (decreto 1282/2008); provisional 14-10-2008; importe anual previsto con IVA','Autos Valduxense, S.A.'),J('51/2013','2013-10-31')]),
'20220328_AYUNTAMIENTO_DE_ALCOI.pdf':dict(
  adjs=[A('Proximia Havas, S.L.','B63968267',rol='adjudicataria de los lotes 2 y 3'),A('Difusión Comunicación Integral, S.L.','B54394960',rol='adjudicataria del lote 1')],
  objetos=['Servicios de gestión, inserción, asesoramiento, planificación y seguimiento de la difusión publicitaria de campañas de comunicación del Ayuntamiento (C.1137; lote 1 publicidad institucional, lote 2 turismo, lote 3 cultura)'],
  adjudicaciones=[J('C1137','2020-09-30',None,'Acuerdo JGL de adjudicación (lectura OCR de la fecha: 30.09.2020)'),J('C1137','2020-10-23',None,'Formalización lote 1','Difusión Comunicación Integral, S.L.'),J('C1137','2020-10-04',None,'Formalización lote 3','Proximia Havas, S.L.')],
  nota='La ficha remitida a la AVAF lleva el código 34487/2021 (referencia adicional 1137).'),
'20220328_AYUNTAMIENTO_DE_TORREVIEJA.pdf':dict(exps=['1035/2020','8525/2020'],
  adjs=[A('Compañía de Tratamientos Levante, S.L.','B46850137',rol='adjudicataria y proveedora sin contrato')],
  objetos=['Desinsectación, desratización y desparasitación del término municipal (106/2011, contrato de 27-08-2012 a 26-08-2017; nuevo contrato 106/2017, expediente electrónico 1035/2020, firmado 23-09-2020)','Plan de choque contra el mosquito tigre, mayo-junio de 2020 (EXP 8525/2020)'],
  adjudicaciones=[J('106/2011','2012-08-27',None,None,'Compañía de Tratamientos Levante, S.L.'),J('106/2017','2020-09-23',None,None,'Compañía de Tratamientos Levante, S.L.')],
  nota='Las cifras 220/2017, 163/2019, 164/2019, 210/2015, 243/2019, 35/2020… del listado de Intervención son expedientes de pago, no de contratación. Bioteknia Servicios Ambientales, S.L. y Evania Sistemas de Lucha Antivectorial, S.L. solo dieron presupuestos.'),
'20220330_AYUNTAMIENTO_DE_ALCOI.pdf':dict(
  adjs=[A('FCC Aqualia, S.A.','A26019992',rol='concesionaria (antes Seragua, S.A.)')],
  objetos=['Concesión de la gestión del servicio de suministro de agua potable de Alcoi (contrato de concesión de 2000; sin código de expediente en el texto)'],
  nota='No cita códigos de expediente de contratación.'),
'20220331_AYUNTAMIENTO_DE_ALGUENYA.pdf':dict(exps=['B1/2005','B1/2008','962/2021'],
  adjs=[A('Servicios y Limpiezas Carrasco y Gomáriz, S.L.','B73233819',rol='adjudicataria 2005 y 2008, proveedora sin contrato desde 2018')],
  objetos=['Servicio público de recogida de residuos sólidos urbanos y limpieza del mercado (B1/2005, contrato de 28-12-2005 hasta 31-12-2017)','Mantenimiento del ecoparque municipal (B1/2008)','Nueva licitación de la recogida (962/2021, abierto en 30-12-2021)'],
  adjudicaciones=[J('B1/2005','2005-12-28',None,None,'Servicios y Limpiezas Carrasco y Gomáriz, S.L.')],
  nota='Facturado sin contrato 01-01-2018 a 31-01-2021: 208.398,62 euros.'),
'20220407_DIPUTACION_DE_ALICANTE.pdf':dict(no_contr=['543/2020'],
  adjs=[A('HOSBEC (Asociación Empresarial Hostelera)','G03270014',rol='beneficiaria de subvención',tipo='subvencion'),A('Grupo IDEX',None,rol='subcontratada por la beneficiaria (99.220 euros)',tipo='subcontrata')],
  objetos=['Subvención nominativa de 363.000 euros para la campaña de promoción turística (expediente de subvención 543/2020, 14-08-2020); la beneficiaria contrató por 329.195,88 euros a dos agencias (90,68 % de la subvención)'],
  nota='543/2020 es un expediente de subvención, no de contratación.'),
'20220425_DIVALTERRA-II.pdf':dict(exps=['38/AJ/2015','39/AJ/2015','182/AJ/2016','5/AJ/2015'],
  adjs=[A('Garrigues (despacho)',None,rol='contratista inicial por adjudicación directa, 5/AJ/2015')],
  objetos=['Asistencia letrada en diligencias previas 531/2015, 707/2015 y 881/2015 (38, 39 y 44/AJ/2015)','Mapa de riesgos de compliance (182/AJ/2016)','Defensa penal contra el anterior gerente de Imelsa (5/AJ/2015, 40.000 euros sin IVA, 26-02-2015)'],
  adjudicaciones=[J('38/AJ/2015','2015-09-21'),J('39/AJ/2015','2015-09-21'),J('44/AJ/2015','2015-12-02'),J('182/AJ/2016','2016-06-17'),J('5/AJ/2015','2015-02-26',40000.0)],
  nota='Las cuatro adjudicaciones de 2015-2016 recayeron en una abogada persona física, que no se transcribe.'),
'20220510_CONCORCIO_DE_MUSEOS_CV.pdf':dict(
  adjs=[A('GESTCULTGEST, S.L.',None,rol='adjudicataria de dos contratos consecutivos')],
  objetos=['Apoyo y colaboración con el departamento de administración del CMCV (servicios, procedimiento abierto urgente, valor estimado 15.000 euros)'],
  adjudicaciones=[J(None,'2021-02-18',13200.0,'Primer contrato, sin IVA (15.972 con IVA)','GESTCULTGEST, S.L.'),J(None,None,32310.63,'Segundo contrato, con IVA, mismas tareas y plazo','GESTCULTGEST, S.L.')],
  nota='Los códigos de expediente aparecen tachados en el PDF (solo constan los ya recogidos de la memoria).'),
'20220524_AYUNTAMIENTO_DE_VALENCIA.pdf':dict(no_contr=['01801 2019 2404','01801 2019 2448','E-01801-2009-001848-00','E-010801-2010-002448-00'],
  adjs=[A('Transvía Tours, S.L.',None,rol='autorización demanial bus turístico (sin contrato)',tipo='autorizacion'),A('Viajes Privilege, S.L.',None,rol='autorización demanial bus turístico (sin contrato)',tipo='autorizacion')],
  objetos=['Servicio de bus turístico explotado por autorización de paradas, prorrogada cada seis meses, sin canon ni contrato'],
  nota='Son expedientes de autorización de paradas, no de contratación.'),
'20220608_AYUNTAMIENTO_DE_VALENCIA.pdf':dict(exps=['E-08001-2020-000030-00','E-08001-2021-000015-00','E-08001-2022-000024-00'],
  objetos=['Contratos menores de diseño, coordinación, organización y comunicación de actividades de cambio climático y transición energética (2019-2022), de 10.300 a 18.029 euros más IVA; adjudicatarios con CIF anonimizado'],
  nota='E-08001-2022-000024 (certificado del Servicio de Emergencia Climática) y E-08001-2021-000015 (comunicación y divulgación) se rellenaron a 6 dígitos.'),
'20220629_AYUNTAMIENTO_DE_ELCHE.pdf':dict(exps=['8/11/V/A','10/16/V/A','72/16/V/A','26/18R/V7A'],
  adjs=[A('Versión Radio, S.L.',None,rol='proveedora de redes sociales sin contrato')],
  objetos=['Servicio de comedor social (8/11/V/A, abierto 11-03-2011, adjudicado 23-12-2011, 89.467,20 euros/año hasta enero de 2016; 10/16/V/A desierto 14-10-2016; 72/16/V/A negociado desierto 04-01-2017; 26/18R/V7A abierto 12-12-2018, 162.514,18 euros/año, prorrogado 04-05-2021)','Asistencia técnica para retransmisión en redes sociales y Cabalgata de Reyes 2019 por contratos menores (117.939,85 euros pagados desde 2017)'],
  adjudicaciones=[J('8/11/V/A','2011-12-23',89467.20),J('26/18R/V7A',None,162514.18)],
  nota='Código literal del último: 26/18R/V7A (probable errata de 26/18/V/A). Adjudicatarios del comedor tachados en el PDF.'),
'20221027_AYUNTAMIENTO_DE_VALENCIA_JCF.pdf':dict(
  objetos=['Once contratos menores de la Junta Central Fallera en 2021-2022 (camisetas, vídeo de la Crida, teléfonos móviles, material pirotécnico, seguro de vestidores, repetidores, blusones, esculturas, estrellas de luz, seguridad y ticketing, alquiler de instalaciones, lona decorativa), de menos de 3.000 euros'],
  nota='Sin códigos de expediente ni adjudicatarios identificables.'),
'20221031_AYUNTAMIENTO_DE_XATIVA.pdf':dict(
  objetos=['Concesión del servicio público de vigilancia y regulación del aparcamiento (ORA) de Xàtiva; contratista tachado'],
  nota='Los códigos 686/2020, 5195/2017, 6474/2018, 5530/2019, 3255/2020, 6244/2020, 851/2021, 5833/2018 son expedientes de personal (productividades), no de contratación.'),
'20222601_AYUNTAMIENTO_DE_VALENCIA.pdf':dict(exps=['02901/2019/1170'],
  adjs=[A('Espectáculos y Producciones Artísticas Más, S.L.',None,rol='adjudicataria del lote 3'),A('CAPS Colaboradores de las Administraciones Públicas, S.L.U.',None,rol='colaboradora en la ejecución del lote 3')],
  objetos=['Servicios de instalación de infraestructuras, personal y servicios para la campaña Bonic/a Fest 2019, tres lotes; lote 3, stand en la plaza del Ayuntamiento (E-02901-2019-001170-00)'],
  adjudicaciones=[J('02901/2019/1170','2019-08-16',35090.0,'Lote 3, 29.000 euros más IVA (resolución NV-301); obligación reconocida 26-12-2019','Espectáculos y Producciones Artísticas Más, S.L.')]),
'20223101_AYUNTAMIENTO_DE_VALENCIA.pdf':dict(exps=['E-01905-2017-000005-00','E-01905-2017-000057-00','E-01905-2017-000065-00','E-01905-2017-000072-00','E-01905-2017-000165-00','E-01905-2017-000197-00','E-01905-2018-000038-00','E-01905-2018-000053-00','E-01905-2018-000091-00','E-01905-2019-000010-00','E-01905-2019-000135','E-01905-2019-000190','E-01905-2019-000341','E-01905-2019-000505-00','E/01905/191/2019','E-04103-2018-000020','E-04101-2018-000197'],
  objetos=['Servicios de comunicación y redes sociales de teatros y bibliotecas municipales por contratos menores sucesivos a un único proveedor (persona física, no transcrito)','Contrato 191/2019 de comunicación de espectáculos de los teatros (abierto simplificado, dos lotes, 10-06-2020 a 09-06-2022)','Contrato general de redes sociales del Ayuntamiento (E-04103-2018-000020, agrupado a E-04101-2018-000197), adjudicado 09-05-2019 por 67.396,40 euros a dos años'],
  adjudicaciones=[J('E-04101-2018-000197','2019-05-09',67396.40,'Contrato general de redes sociales (adjudicatario tachado)'),J('E/01905/191/2019','2020-06-10')]),
}
out=[dict(x) for x in orig]
idx={}
for i,x in enumerate(out): idx.setdefault(x['expediente_avaf'],[]).append(i)
nuevos=comp=0
for k in C:
    cats=k['cats']; exps=k['exps']
    base=dict(fuente='antifraucv_resolucion',fecha=k['fecha'],expediente_avaf=k['avaf'],organo=k['organo'],
      expediente=exps[0] if exps else None,expedientes=exps,adjudicatario_nif=k['nif'],resultado=k['res'],
      con_irregularidad=k['res']!='archivo',categoria=cats[0] if cats else None,categorias=cats,
      titulo=k['titulo'],resumen=k['resumen'],fuente_texto='ocr',fichero=k['fichero'],n_resolucion=k['nres'])
    if k['adj']: base['adjudicatario']=k['adj']
    if k['imp']: base['importes_eur']=k['imp']
    X=EXTRA.get(k['fichero'],{})
    exps=list(dict.fromkeys(exps+X.get('exps',[])))
    base['expedientes']=exps; base['expediente']=exps[0] if exps else None
    base['lectura']='completa'
    if X.get('no_contr'): base['codigos_no_contratacion']=X['no_contr']
    if X.get('adjs'):
        base['adjudicatarios']=X['adjs']
        if not base.get('adjudicatario_nif'):
            con_nif=[a for a in X['adjs'] if a['nif'] and a.get('tipo') not in ('subvencion','subcontrata')]
            if con_nif: base['adjudicatario_nif']=con_nif[0]['nif']
        if not base.get('adjudicatario'): base['adjudicatario']=X['adjs'][0]['nombre']
    if X.get('objetos'): base['objetos_contrato']=X['objetos']
    if X.get('adjudicaciones'): base['adjudicaciones']=X['adjudicaciones']
    if X.get('nota'): base['nota_lectura']=X['nota']
    pos=idx.get(k['prev'])
    if pos:
        i=pos[0]; o=out[i]
        base['url']=o['url'] if o['fuente']=='antifraucv_resolucion' else 'antifraucv:'+k['fichero']
        if o['fuente']!='antifraucv_resolucion': base['url_memoria']=o['url']
        # une códigos previos (de la memoria) con los leídos
        e=list(dict.fromkeys(exps+list(o.get('expedientes') or [])))
        base['expedientes']=e; base['expediente']=e[0] if e else None
        out[i]=base; comp+=1
    else:
        base['url']='antifraucv:'+k['fichero']; out.append(base); nuevos+=1
with open(P,'w') as f:
    for x in out: f.write(json.dumps(x,ensure_ascii=False)+'\n')
print(len(C),'leídos relevantes',nuevos,'nuevos',comp,'completados',len(out))
