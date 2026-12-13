"""Cada fichero de datos que usan las páginas del portal debe estar en site/src/data.

Si una página nueva usa una tabla que todavía no ha generado «Actualizar datos», el build de
«Publicar web» falla («Not found: /data/…»). Al añadir una tabla, súbela con la página
(``uv run python -m analysis.export_site`` y ``git add site/src/data/<tabla>.parquet``)."""

import re
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "site" / "src"
RE_ADJ = re.compile(r"""FileAttachment\(\s*["'](data/[^"']+)["']\s*\)""")


def test_ficheros_de_datos_del_portal_existen():
    faltan = sorted(
        {
            f"{md.name}: {m}"
            for md in SITE.glob("*.md")
            for m in RE_ADJ.findall(md.read_text(encoding="utf-8"))
            if not (SITE / m).exists()
        }
    )
    assert not faltan, "Ficheros de datos que faltan en site/src/data:\n" + "\n".join(faltan)
