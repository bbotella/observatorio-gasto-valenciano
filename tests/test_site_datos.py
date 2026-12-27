"""Cada fichero de datos que usan las páginas del portal debe estar en site/src/data.

Si una página nueva usa una tabla que todavía no ha generado «Actualizar datos», el build de
«Publicar web» falla («Not found: /data/…»). Al añadir una tabla, súbela con la página
(``uv run python -m analysis.export_site`` y ``git add site/src/data/<tabla>.parquet``)."""

import re
from pathlib import Path

from analysis.portal.control import comprobar_manifiesto

SITE = Path(__file__).resolve().parents[1] / "site" / "src"
RE_ADJ = re.compile(r"""FileAttachment\(\s*["']((?:\.\./|\./)?data/[^"']+)["']\s*\)""")


def test_ficheros_de_datos_del_portal_existen():
    faltan = sorted(
        {
            f"{archivo.name}: {m}"
            for archivo in [*SITE.glob("*.md"), *SITE.glob("components/**/*.js")]
            for m in RE_ADJ.findall(archivo.read_text(encoding="utf-8"))
            if not (archivo.parent / m).is_file()
        }
    )
    assert not faltan, "Ficheros de datos que faltan en site/src/data:\n" + "\n".join(faltan)


def test_estado_y_portada_concuerdan_con_los_datos_servidos():
    comprobar_manifiesto(SITE / "data")
