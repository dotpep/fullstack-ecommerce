"""Run the notebook's training cell with the dependencies in the Compose image."""
import json
from pathlib import Path

notebook_path = Path(__file__).with_suffix(".ipynb")


if __name__ == "__main__":
    cells = json.loads(notebook_path.read_text(encoding="utf-8"))["cells"]
    namespace = {"__name__": "__main__"}
    for cell in cells:
        if cell["cell_type"] == "code":
            source = "".join(cell["source"])
            if not source.startswith("%pip"):
                exec(compile(source, str(notebook_path), "exec"), namespace)
