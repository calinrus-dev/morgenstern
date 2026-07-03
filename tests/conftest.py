import os
import sys
from pathlib import Path

# Asegurar que 'herramientas' sea importable desde tests.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MORGENSTERN_ROOT", str(ROOT))
