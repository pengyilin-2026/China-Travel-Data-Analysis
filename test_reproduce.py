"""只在临时目录放置人工样本，确认核对工具会报告实际差异。"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import reproduce


class ReproductionTests(unittest.TestCase):
    def test_all_published_files(self):
        log = StringIO()
        with redirect_stdout(log):
            code = reproduce.main()
        self.assertEqual(code, 0, log.getvalue())
        self.assertIn("一致 31/31  CSV 20  SVG 3  HTML 8", log.getvalue())

    def test_line_endings_preserve_amounts_and_whitespace(self):
        with TemporaryDirectory() as folder:
            original = Path(folder).resolve() / "数字.csv"
            rebuilt = original.with_name("复算.csv")
            original.write_bytes(b"17646\r\n")
            self.assertEqual(reproduce.compare(original, rebuilt), "重建文件缺失")
            rebuilt.write_bytes(b"17646\n")
            self.assertEqual(reproduce.compare(original, rebuilt), "")
            for change in (b"17647\n", b"17646", b"17646 \n", b"17646\n\n"):
                rebuilt.write_bytes(change)
                self.assertEqual(reproduce.compare(original, rebuilt), "内容不一致")
            self.assertEqual(original.read_bytes(), b"17646\r\n")

    def test_report_all_paths_without_overwriting_originals(self):
        def fake_rebuild(name, folder):
            folder.mkdir()
            (folder / "a.csv").write_bytes(b"99\n")
            (folder / "b.csv").write_bytes(b"0\n")
            (folder / "extra.html").write_bytes(b"<main>example</main>")

        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "reports").mkdir()
            a = root / "reports" / "a.csv"
            a.write_bytes(b"39\n")
            log = StringIO()
            with patch.object(reproduce, "ROOT", root), \
                 patch.object(reproduce, "OUTPUTS", {"demo": ("a.csv", "b.csv")}), \
                 patch.object(reproduce, "rebuild", fake_rebuild), redirect_stdout(log):
                self.assertEqual(reproduce.main(), 1)
            self.assertEqual(a.read_bytes(), b"39\n")
            self.assertEqual(list(a.parent.iterdir()), [a])
            for file in ("a.csv", "b.csv", "extra.html"):
                self.assertIn("reports/" + file, log.getvalue())


if __name__ == "__main__":
    unittest.main()
