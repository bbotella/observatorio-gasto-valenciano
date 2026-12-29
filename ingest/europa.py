"""Listados europeos y nacionales en formatos abiertos. Periodos de programación cerrados."""

from urllib.parse import urlencode

from ingest import municipal
from ingest.publicos import Descargas

FEDER = "2014ES16RFOP013"
FSE = "2014ES05SFOP020"
KOHESIO = "https://cohesiondata.ec.europa.eu/d/557j-pmg8"
FEDER14 = (
    "https://www.dgfc.sepg.hacienda.gob.es/sitios/dgfc/es-ES/loFEDER1420/porFEDER/"
    "Documents/LO-CV.xlsx"
)
FSE14 = (
    "https://www.mites.gob.es/UAFSE/ficheros/FSE14_20/listado-op/xls/listado_op_cvalenciana.xlsx"
)
FSE21 = "https://www.mites.gob.es/UAFSE/ficheros/FSE21_27/listado_op/regionales/listado_op_cva.xlsx"
# El visor «Operaciones seleccionadas» enlazado desde Programas FEDER ofrece
# esta hoja nacional en «Articulo 49» → «Descargar datos».
INDICE_FEDER = "https://fondoseuropeos.gob.es/es-es/fondosprogramas/feder/progfeder/Paginas/programasfeder.aspx"
FEDER21 = (
    "https://www.oficinavirtual.pap.hacienda.gob.es/sitios/oficinavirtual/es-ES/"
    "CatalogoSistemasInformacion/CoFFEE/ANALITGICA/Datos%20Art%2049.xlsx"
)
ICV = "https://dadesobertes.gva.es/es/dataset/38fa97fa-512c-4222-a698-adc93431d190"
CORDIS = "https://cordis.europa.eu/projects"
MARCOS = {"H2020": "h2020", "HORIZON": "HORIZON"}


def cohesion(d: Descargas):
    def consulta(**opciones):
        where = f"programme_code in ('{FEDER}','{FSE}')"
        parametros = {"$where": where} | {"$" + k: v for k, v in opciones.items()}
        return "https://cohesiondata.ec.europa.eu/resource/557j-pmg8.csv?" + urlencode(parametros)

    datos = consulta(
        select=(
            "programme_code, operation_unique_identifier, operation_name_programme_language, "
            "operation_start_date, operation_end_date, cofinancing_rate, "
            "total_eligible_expenditure_amount, total_eligible_expenditure_currency, "
            "project_eu_budget, category_of_intervention, nuts3_code"
        ),
        order="programme_code,operation_unique_identifier",
        limit=20000,
    )
    cuenta = consulta(
        select=(
            "programme_code,count(*) as filas,"
            "count(distinct operation_unique_identifier) as operaciones"
        ),
        group="programme_code",
    )
    return [
        d.archivo("europa-feder14.xlsx", FEDER14, dias=28),
        d.archivo("europa-fse14.xlsx", FSE14, dias=28),
        d.archivo("europa-kohesio.csv", datos, dias=28),
        d.archivo("europa-control.csv", cuenta, dias=28),
    ]


def capa(d: Descargas):
    wfs = (
        "https://terramapas.icv.gva.es/20_FondosUE_wfs?service=WFS&request=GetFeature"
        "&version=2.0.0&typenames=ms:ProyectosFEDERFSE.Todos"
    )
    (riesgo,) = [p for p in municipal.icv(d) if p.name == "icv-despoblamiento.csv"]
    return [
        d.archivo("ue-icv.csv", wfs + "&outputformat=text%2Fcsv", dias=14),
        d.archivo("ue-icv.xml", wfs + "&resulttype=hits", dias=14),
        riesgo,
    ]


def cordis(d: Descargas):
    return [
        d.archivo(
            f"cordis-{marco}.zip",
            f"https://cordis.europa.eu/data/cordis-{nombre}projects-csv.zip",
            dias=14,
        )
        for marco, nombre in MARCOS.items()
    ]


# Programas regionales, sin atribuir una parte de los plurirregionales a la Comunitat.
REGIONALES = {"2021ES16RFPR012": "FEDER", "2021ES05SFPR015": "FSE+"}
EJECUCION = "https://cohesiondata.ec.europa.eu/d/3git-md5z"
COSTE = "total_eligiblecost_of_selectedoperations"
GASTO = "totalspendeligibleexpenditure_declared"
# En cada informe se consulta por separado el número de filas y las sumas por corte.
INFORMES = {
    "ejecucion": (
        "3git-md5z",
        "cci,tod_cycle",
        "ms,fund,programme_version,programme_adoption_date,tod_reference_version,"
        "tod_status_short_name,dimension_type,priority_code,priority_name,spec_obj_code,"
        "category_code,category_short_title",
        ("total_amount", "eu_amount", COSTE, GASTO),
    ),
    "plan": (
        "hgyj-gyin",
        "cci,programme_version",
        "ms,fund,programme_adoption_date,dimension_type,priority_code,priority_name,"
        "specific_objective_code,category_code,category_title_short",
        ("total_amount", "eu_amount"),
    ),
    "territorio": (
        "7twf-r3rc",
        "cci,tod_cycle",
        "ms,fund,tod_url,priority,pri_description,objective,interv_field_code,location_code",
        ("total_eligible_cost", "total_eligible_expend"),
    ),
}


def programas(d: Descargas):
    archivos = []
    condicion = "cci in (" + ",".join(f"'{c}'" for c in REGIONALES) + ")"
    for nombre, (tabla, claves, campos, importes) in INFORMES.items():
        where = condicion
        if nombre != "territorio":
            # Las distintas dimensiones describen el mismo dinero.
            where += " and dimension_type='Intervention Field'"
        base = f"https://cohesiondata.ec.europa.eu/resource/{tabla}.json?"
        columnas = ",".join((claves, campos, *importes))
        sumas = ",".join(f"sum({k}) as {k}" for k in importes)
        for sufijo, opciones in (
            ("", {"$select": columnas, "$limit": 50000, "$order": claves}),
            (
                "-control",
                {"$select": f"{claves},count(*) as filas,{sumas}", "$group": claves},
            ),
        ):
            url = base + urlencode({"$where": where, **opciones})
            archivos.append(d.archivo(f"cohesion-ue-{nombre}{sufijo}.json", url, dias=7))
    return archivos
