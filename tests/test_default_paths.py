import re
import unittest
from pathlib import Path


class DefaultPathTemplateTest(unittest.TestCase):
    def test_index_template_uses_expected_default_paths(self):
        template = Path(__file__).resolve().parents[1] / "templates" / "index.html"
        html = template.read_text(encoding="utf-8")

        source_match = re.search(r'id="sourcePath"[^>]*value="([^"]+)"', html)
        dest_match = re.search(r'id="destPath"[^>]*value="([^"]+)"', html)

        self.assertIsNotNone(source_match)
        self.assertIsNotNone(dest_match)
        self.assertEqual(source_match.group(1), "/data/train-tools/ai-toolkit/output")
        self.assertEqual(dest_match.group(1), "/data/run_trains/ComfyUI/models")


if __name__ == "__main__":
    unittest.main()
