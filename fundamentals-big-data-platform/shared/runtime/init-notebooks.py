"""Seed missing lab notebooks without overwriting student work."""
import os
from pathlib import Path
import shutil
import sys


def seed(source, workspace):
    for original in sorted(source.rglob("*.ipynb")):
        relative = original.relative_to(source)
        if any(part.startswith(".") for part in relative.parts):
            continue
        target = workspace / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with target.open("xb") as output:
                with original.open("rb") as input_file:
                    shutil.copyfileobj(input_file, output)
        except FileExistsError:
            continue


if __name__ == "__main__":
    seed(Path("/notebook-originals"), Path("/workspace"))
    os.execvp(sys.argv[1], sys.argv[1:])
