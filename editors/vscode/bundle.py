"""Build a self-contained copy of the standard-library CLI for the VSIX."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

here = Path(__file__).resolve().parent
with ZipFile(here / "suitedrift.pyz", "w", compression=ZIP_DEFLATED) as out:
    for filename in ("suitedrift.py", "suitedrift_config.py", "suitedrift_select.py", "suitedrift_js.py", "suitedrift_coverage.py"):
        out.write(here.parents[1] / filename, filename)
    out.writestr("__main__.py", """import sys
if sys.version_info < (3, 11):
    sys.exit('SuiteDrift requires Python 3.11+')
from suitedrift import cli
sys.exit(cli())
""")
