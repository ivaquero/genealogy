import io
import tempfile
import unittest
from pathlib import Path

from genealogy import Family
from visualize import load_style, to_drawio

ROOT = Path(__file__).resolve().parent.parent
STYLE_FILE = ROOT / "style.toml"
VALID_STYLE = STYLE_FILE.read_text(encoding="utf-8")


def sample_family():
    """Builds a small three-person family with one marriage and one child."""
    fam = Family()
    fam.populate_csv(
        io.StringIO(
            "name,gender,spouse,father,mother\n"
            "Root,M,Wife,,\n"
            "Wife,F,Root,,\n"
            "Kid,F,,Root,Wife\n",
        ),
    )
    return fam


class StyleConfigTest(unittest.TestCase):
    def test_default_style_file_matches_documented_values(self):
        style = load_style()
        self.assertEqual(style["box"]["male"], {"fill": "#E0EEEE", "stroke": "#8FAFB3"})
        self.assertEqual(
            style["box"]["female"], {"fill": "#FFE4C4", "stroke": "#C9A27E"},
        )
        self.assertEqual(
            style["box"]["unknown"], {"fill": "#FFFFFF", "stroke": "#AAAAAA"},
        )
        self.assertEqual(style["marriage"]["edge_style"], "none")
        self.assertEqual(style["descent"]["edge_style"], "orthogonalEdgeStyle")
        self.assertEqual(style["junction"]["size"], 8.0)

    def test_custom_style_path_changes_drawio_output(self):
        fam = sample_family()
        ancestor = fam.find_person("Root")
        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / "custom.toml"
            custom.write_text(
                VALID_STYLE.replace('fill = "#FFE4C4"', 'fill = "#123456"').replace(
                    "stroke_width = 1", "stroke_width = 2.5",
                ),
                encoding="utf-8",
            )
            doc = to_drawio(fam, ancestor, custom)
        self.assertIn("fillColor=#123456", doc)
        self.assertIn("strokeWidth=2.5", doc)
        self.assertNotIn("fillColor=#FFE4C4", doc)

    def test_invalid_style_files_raise_value_error(self):
        cases = {
            "invalid TOML": "drawio = [",
            "missing key": VALID_STYLE.replace("font_size = 12\n", ""),
            "wrong type": VALID_STYLE.replace("font_size = 12", 'font_size = "12"'),
            "missing section": VALID_STYLE.replace(
                "[drawio.descent]", "[drawio.other]",
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for label, content in cases.items():
                path = Path(tmp) / "style.toml"
                path.write_text(content, encoding="utf-8")
                with (
                    self.subTest(case=label),
                    self.assertRaises(ValueError) as ctx,
                ):
                    load_style(path)
                self.assertIn("style file", str(ctx.exception))
            with self.assertRaises(ValueError) as ctx:
                load_style(Path(tmp) / "does-not-exist.toml")
            self.assertIn("cannot read style file", str(ctx.exception))

    def test_non_table_section_raises_type_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "style.toml"
            path.write_text("drawio = 1\n", encoding="utf-8")
            with self.assertRaises(TypeError) as ctx:
                load_style(path)
            self.assertIn("style file", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
