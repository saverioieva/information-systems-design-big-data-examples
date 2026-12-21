import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "init_notebooks", Path(__file__).resolve().parents[1] / "runtime/init-notebooks.py")
# Runtime script is mounted separately in Docker; use its mounted path there.
if not Path(spec.origin).exists():
    spec = importlib.util.spec_from_file_location("init_notebooks", "/opt/init-notebooks.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class NotebookWorkspaceTests(unittest.TestCase):
    def test_seed_preserves_edits_and_adds_new_notebooks(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "originals"
            workspace = Path(directory) / "workspace"
            (source / "lab").mkdir(parents=True)
            original = source / "lab/example.ipynb"
            original.write_text("original")
            module.seed(source, workspace)
            copy = workspace / "lab/example.ipynb"
            self.assertEqual(copy.read_text(), "original")
            copy.write_text("student work")
            (source / "lab/new.ipynb").write_text("new")
            module.seed(source, workspace)
            self.assertEqual(copy.read_text(), "student work")
            self.assertEqual(original.read_text(), "original")
            self.assertEqual((workspace / "lab/new.ipynb").read_text(), "new")
