"""Write the OpenAPI spec to a file: `uv run python scripts/export_openapi.py openapi.json`.

Keys are sorted so the output is stable and CI can diff it.
"""

import json
import sys
from pathlib import Path

from mycelium.main import app


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
    out.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
