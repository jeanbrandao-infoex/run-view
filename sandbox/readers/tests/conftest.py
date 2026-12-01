import sys
from pathlib import Path

# Os testes importam os geradores de arquivos fictícios (fixtures.py) desta pasta.
sys.path.insert(0, str(Path(__file__).parent))
