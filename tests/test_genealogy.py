import io
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from cli import main
from genealogy import Family, Person
from visualize import to_dot, to_drawio

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "cli.py"
CSV_EXAMPLE = ROOT / "examples" / "LouisXIVfamily.csv"


def build_family(*lines):
    """Build a Family from CSV lines (header first)."""
    fam = Family()
    fam.populate_csv(io.StringIO("\n".join(lines) + "\n"))
    return fam


def load_example():
    fam = Family()
    with open(CSV_EXAMPLE, encoding="utf-8-sig", newline="") as f:
        fam.populate_csv(f)
    return fam


def dot_output(fam, ancestor):
    """Render the family tree as DOT text."""
    return to_dot(fam, ancestor)


def run_cli(content, *args, suffix=".csv"):
    """Run the script on a family file and return the completed process."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"family{suffix}"
        path.write_text(content, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args, str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )


def drawio_boxes(doc):
    """Return ({cell_id: (x, y, w, h)}, [mxCell, ...]) of a drawio document."""
    root = ET.fromstring(doc)  # noqa: S314
    boxes = {}
    for cell in root.findall(".//mxCell"):
        cell_id = cell.get("id")
        if cell.get("vertex") != "1" or cell_id in (None, "0", "1"):
            continue
        geo = cell.find("mxGeometry")
        if geo is None:
            raise AssertionError(f"cell {cell_id} has no mxGeometry")
        coords = []
        for key in ("x", "y", "width", "height"):
            value = geo.get(key)
            if value is None:
                raise AssertionError(f"cell {cell_id} has no {key}")
            coords.append(float(value))
        boxes[cell_id] = tuple(coords)
    return boxes, root.findall(".//mxCell")


def assert_no_overlap(case, boxes):
    items = list(boxes.items())
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            ax, ay, aw, ah = items[i][1]
            bx, by, bw, bh = items[j][1]
            overlap = ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah
            case.assertFalse(overlap, f"{items[i][0]} overlaps {items[j][0]}")


class ExampleTest(unittest.TestCase):
    def test_example_family_renders(self):
        fam = load_example()
        out = dot_output(fam, fam.find_person("Louis XIV"))
        self.assertIn(
            'p_LouisXIV[label="Louis XIV\\n1638-09-05 † 1715-09-01"',
            out,
        )
        self.assertIn("p_LouisXIV -> h0 -> p_MarieThrsedAutriche;", out)

    def test_families_do_not_share_state(self):
        f1 = Family()
        f1.populate_csv(io.StringIO("name,gender\nAlice,F\n"))
        f2 = Family()
        self.assertEqual(f2.everybody, {})
        self.assertEqual(f2.households, [])
        self.assertEqual(list(f1.everybody), ["Alice"])
        self.assertEqual(list(f2.everybody), [])


class WalkTest(unittest.TestCase):
    def test_cycle_terminates_and_draws_each_household_once(self):
        fam = build_family(
            "name,gender,spouse,father,mother",
            "A,M,C,,",
            "B,F,A,,",
            "C,F,D,A,B",
            "D,M,C,,",
            "E,M,,C,D",
        )
        out = dot_output(fam, fam.find_person("A"))
        self.assertLess(len(out), 5000)
        self.assertEqual(out.count("-> h0 ->"), 1)
        self.assertEqual(out.count("-> h1 ->"), 1)

    def test_repeated_child_row_is_drawn_once(self):
        fam = build_family(
            "name,gender,id,spouse,father,mother",
            "Root,M,r,W1,,",
            "W1,F,w1,r,,",
            "Kid,M,k,Wife,r,w1",
            "Kid,M,k,Wife,r,w1",
            "Wife,F,wife,k,,",
            "Grand,M,g,,k,wife",
        )
        out = dot_output(fam, fam.find_person("Root"))
        self.assertEqual(out.count("-> h0 ->"), 1)
        self.assertEqual(len(fam.households), 2)
        self.assertEqual(out.count("-> p_g;"), 1)
        self.assertEqual(out.count("-> p_k;"), 1)
        self.assertNotIn("p_g -> p_g", out)

    def test_two_spouses_are_drawn(self):
        fam = build_family(
            "name,gender,spouse,father,mother",
            "A,M,B,,",
            "A,M,C,,",
            "D,M,,A,C",
        )
        out = dot_output(fam, fam.find_person("A"))
        self.assertIn("p_B -> h0 -> p_A;", out)
        self.assertIn("p_A -> h1 -> p_C;", out)
        self.assertIn("h1_0 -> p_D;", out)

    def test_more_than_two_spouses_fails_before_output(self):
        fam = build_family(
            "name,gender,spouse",
            "A,M,B",
            "A,M,C",
            "A,M,D",
        )
        with self.assertRaises(ValueError):
            to_dot(fam, fam.find_person("A"))


class DotSafetyTest(unittest.TestCase):
    def test_quotes_in_name_are_escaped(self):
        fam = build_family(
            "name,gender,spouse",
            '"A ""the Great""",M,Queen',
            "Queen,F,",
        )
        out = dot_output(fam, fam.find_person('A "the Great"'))
        self.assertIn(
            'p_AtheGreat[label="A \\"the Great\\"",style=filled,fillcolor=azure2];',
            out,
        )

    def test_dot_keyword_name_is_prefixed(self):
        fam = build_family("name,gender", "Node,M", "Jane,F")
        out = dot_output(fam, fam.find_person("Node"))
        self.assertIn('p_Node[label="Node"', out)

    def test_explicit_id_does_not_collide_with_household_node(self):
        fam = build_family(
            "name,id,gender,spouse",
            "John,h0,M,Jane",
            "Jane,jane,F,John",
        )
        out = dot_output(fam, fam.find_person("John"))
        self.assertIn('p_h0[label="John"', out)
        self.assertIn("p_h0 -> h0 -> p_jane;", out)

    def test_invalid_explicit_id_is_rejected(self):
        with self.assertRaises(ValueError):
            Person("John", {"M": True, "id": "my id"})

    def test_non_ascii_names_get_valid_distinct_ids(self):
        fam = build_family(
            "name,gender,father,mother",
            "张三,M,,",
            "李四,F,,",
            "王五,M,张三,李四",
        )
        out = dot_output(fam, fam.find_person("张三"))
        ids = [p.dot_id for p in fam.everybody.values()]
        self.assertEqual(len(set(ids)), 3)
        for node_id in ids:
            self.assertRegex(node_id, r"^p_[0-9A-Za-z_]+$")
        self.assertIn('p_p1[label="张三"', out)
        fam2 = build_family("name,gender", "张三,M", "张三,M")
        self.assertEqual(len(fam2.everybody), 1)


class ModelTest(unittest.TestCase):
    def test_person_keeps_name_and_derives_id(self):
        p = Person("John (Jack) Smith", {"M": True, "notes": "x=y"})
        self.assertEqual(p.name, "John (Jack) Smith")
        self.assertEqual(p.id, "JohnJackSmith")
        self.assertTrue(p.attr["M"])
        self.assertEqual(p.attr["notes"], "x=y")

    def test_unique_column_gives_distinct_deterministic_ids(self):
        def jean_ids():
            fam = build_family(
                "name,gender,id,unique,spouse",
                "Jean,M,jean,yes,Marie",
                "Jean,M,jean,yes,Anne",
            )
            return [p.id for p in fam.everybody.values() if p.name == "Jean"]

        self.assertEqual(jean_ids(), ["jean", "jean1"])
        self.assertEqual(jean_ids(), jean_ids())

    def test_get_spouse_works_on_instance(self):
        fam = build_family("name,gender,spouse", "A,M,B", "A,M,C")
        a = fam.find_person("A")
        self.assertIs(fam.get_spouse(a.households[0], a), fam.find_person("B"))
        self.assertIs(fam.get_spouse(a.households[1], a), fam.find_person("C"))


class CliErrorTest(unittest.TestCase):
    def test_single_parent_fails_without_touching_stdout(self):
        res = run_cli("name,father\nKid,Parent\n")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("error:", res.stderr)
        self.assertIn("father and mother must both be set", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_empty_family_fails_cleanly(self):
        res = run_cli("name\n")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("no person found", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_unknown_ancestor_fails_cleanly(self):
        res = run_cli("name,gender\nA,M\n", "-a", "Nobody")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn('cannot find person "Nobody"', res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_non_csv_file_is_rejected(self):
        res = run_cli("name,gender\nA,M\n", suffix=".txt")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("only .csv family files are supported", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_cli_renders_example(self):
        res = subprocess.run(
            [sys.executable, str(SCRIPT), "-a", "Louis XIV", str(CSV_EXAMPLE)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(res.stdout.startswith("digraph {"))
        self.assertTrue(res.stdout.rstrip().endswith("}"))


class DrawioTest(unittest.TestCase):
    def test_example_renders_all_people_and_unions(self):
        fam = load_example()
        doc = to_drawio(fam, fam.find_person("Louis XIV"))
        boxes, cells = drawio_boxes(doc)
        ids = [c.get("id") for c in cells]
        self.assertEqual(len(ids), len(set(ids)), "duplicate cell ids")
        persons = [c for c in cells if (c.get("id") or "").startswith("p_")]
        unions = [c for c in cells if (c.get("id") or "").startswith("h")]
        self.assertEqual(len(persons), 11)
        self.assertEqual(len(unions), 3)
        for cell in cells:
            if cell.get("edge") == "1":
                self.assertIn(cell.get("source"), boxes)
                self.assertIn(cell.get("target"), boxes)

        louis = next(c for c in persons if c.get("id") == "p_LouisXIV")
        self.assertEqual(
            louis.get("value"),
            "<b>Louis XIV</b><br>1638-09-05 † 1715-09-01",
        )
        self.assertIn("fillColor=#E0EEEE", louis.get("style"))
        petite = next(c for c in persons if c.get("id") == "p_MarieThrsedeFrance")
        self.assertIn("<i>« la Petite Madame»</i>", petite.get("value"))
        self.assertIn("fillColor=#FFE4C4", petite.get("style"))

        root = ET.fromstring(doc)  # noqa: S314
        self.assertEqual(root.tag, "mxfile")
        model = root.find(".//mxGraphModel")
        if model is None:
            self.fail("draw.io document has no mxGraphModel")
        page_width = model.get("pageWidth")
        if page_width is None:
            self.fail("mxGraphModel has no pageWidth")
        right_edge = max(x + w for x, _, w, _ in boxes.values())
        self.assertGreaterEqual(float(page_width), right_edge)

    def test_boxes_do_not_overlap_and_parents_sit_above_children(self):
        fam = load_example()
        doc = to_drawio(fam, fam.find_person("Louis XIV"))
        boxes, _ = drawio_boxes(doc)
        assert_no_overlap(self, boxes)
        louis = boxes["p_LouisXIV"]
        son = boxes["p_Louis1661"]
        grandson = boxes["p_LouisXV"]
        self.assertLess(louis[1] + louis[3], son[1])
        self.assertLess(son[1] + son[3], grandson[1])

    def test_remarried_person_is_drawn_once_between_both_spouses(self):
        fam = build_family(
            "name,id,gender,spouse,father,mother",
            "A,a,M,B,,",
            "B,b,F,A,,",
            "A,a,M,C,,",
            "C,c,F,A,,",
            "D,d,M,,A,C",
        )
        doc = to_drawio(fam, fam.find_person("A"))
        boxes, cells = drawio_boxes(doc)
        ids = [c.get("id") for c in cells]
        self.assertEqual(ids.count("p_a"), 1)
        self.assertEqual(sum(1 for i in ids if i.startswith("h")), 2)
        # A, B, C, D and two marriage dots
        self.assertEqual(len(boxes), 6)
        ax, _, aw, _ = boxes["p_a"]
        b_right = boxes["p_b"][0] + boxes["p_b"][2]
        c_left = boxes["p_c"][0]
        self.assertGreaterEqual(ax, b_right)
        self.assertGreaterEqual(c_left, ax + aw)
        assert_no_overlap(self, boxes)

    def test_cycle_terminates_without_duplicate_boxes(self):
        fam = build_family(
            "name,gender,spouse,father,mother",
            "A,M,C,,",
            "B,F,A,,",
            "C,F,D,A,B",
            "D,M,C,,",
            "E,M,,C,D",
        )
        doc = to_drawio(fam, fam.find_person("A"))
        boxes, cells = drawio_boxes(doc)
        ids = [c.get("id") for c in cells]
        self.assertEqual(len(ids), len(set(ids)))
        for name in ("p_A", "p_B", "p_C", "p_E"):
            self.assertIn(name, boxes)
        assert_no_overlap(self, boxes)

    def test_cousin_marriage_keeps_one_box_per_person(self):
        fam = build_family(
            "name,gender,id,spouse,father,mother",
            "Root,M,r,,,",
            "Wife,F,w,r,,",
            "A,M,a,AM,r,w",
            "AM,F,am,a,,",
            "B,F,b,BF,r,w",
            "BF,M,bf,b,,",
            "AX,F,ax,BY,a,am",
            "BY,M,by,AX,b,bf",
        )
        doc = to_drawio(fam, fam.find_person("Root"))
        boxes, cells = drawio_boxes(doc)
        ids = [c.get("id") for c in cells]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sum(1 for i in ids if i.startswith("p_")), 8)
        assert_no_overlap(self, boxes)

    def test_more_than_two_spouses_raises(self):
        fam = build_family(
            "name,gender,spouse",
            "A,M,B",
            "A,M,C",
            "A,M,D",
        )
        with self.assertRaises(ValueError):
            to_drawio(fam, fam.find_person("A"))

    def test_special_characters_are_escaped_and_parse_back(self):
        fam = build_family(
            "name,gender,notes,spouse",
            '"A ""B"" <C> & D",M,x=1 & y<2,"E, F"',
            '"E, F",F,,"A ""B"" <C> & D"',
        )
        doc = to_drawio(fam, fam.find_person('A "B" <C> & D'))
        boxes, cells = drawio_boxes(doc)
        self.assertIn("p_ABCD", boxes)
        cell = next(c for c in cells if c.get("id") == "p_ABCD")
        self.assertEqual(
            cell.get("value"),
            '<b>A "B" &lt;C&gt; &amp; D</b><br>x=1 &amp; y&lt;2',
        )

    def test_surname_title_and_notes_lines(self):
        fam = build_family(
            "name,gender,surname,title,notes",
            "Louis,M,Capétien,roi de France,le Roi-Soleil",
        )
        doc = to_drawio(fam, fam.find_person("Louis"))
        _, cells = drawio_boxes(doc)
        cell = next(c for c in cells if c.get("id") == "p_Louis")
        self.assertEqual(
            cell.get("value"),
            "<b>Louis</b><br><i>« Capétien»</i><br><i>« roi de France»</i>"
            "<br>le Roi-Soleil",
        )


class CsvTest(unittest.TestCase):
    def test_example_csv_renders_tree_and_titles(self):
        fam = load_example()
        self.assertEqual(len(fam.everybody), 11)
        self.assertEqual(len(fam.households), 3)
        out = dot_output(fam, fam.find_person("Louis XIV"))
        self.assertIn("« la Petite Madame»", out)
        self.assertIn("« Duc d'Anjou»", out)
        self.assertIn("« duc de Bourgogne»", out)
        self.assertIn("« roi d'Espagne sous le nom de Philippe V»", out)
        self.assertEqual(
            [p.name for p in fam.find_person("LouisXV").parents],
            ["Louis de France", "Marie-Adélaïde de Savoie"],
        )

    def test_surname_and_title_are_displayed(self):
        fam = build_family(
            "name,gender,surname,title",
            "Louis XIV,M,Capétien,roi de France",
        )
        out = dot_output(fam, fam.find_person("Louis XIV"))
        self.assertIn("« Capétien»", out)
        self.assertIn("« roi de France»", out)

    def test_quoted_cells_and_skipped_blank_lines(self):
        fam = build_family(
            "name,gender,notes,spouse,father,mother",
            'Jean,M,"note, with comma",Marie,,',
            "",
            "Marie,F,,Jean,,",
            '"Jean, fils",M,,,Jean,Marie',
        )
        jean = fam.find_person("Jean")
        self.assertEqual(jean.attr["notes"], "note, with comma")
        self.assertEqual(len(jean.households), 1)
        fils = fam.find_person("Jean, fils")
        self.assertEqual([p.name for p in fils.parents], ["Jean", "Marie"])
        self.assertIn('p_Jeanfils[label="Jean, fils"', dot_output(fam, jean))

    def test_repeated_rows_add_a_second_spouse(self):
        fam = build_family(
            "name,gender,spouse",
            "A,M,B",
            "A,M,C",
            "B,F,A",
            "C,F,A",
        )
        a = fam.find_person("A")
        self.assertEqual(len(a.households), 2)
        self.assertEqual(len(fam.households), 2)

    def test_references_by_id_and_unknown_names(self):
        fam = build_family(
            "name,id,gender,father,mother",
            "Fils,,M,pere,mere",
            "Père,pere,M,,",
        )
        fils = fam.find_person("Fils")
        self.assertEqual([p.name for p in fils.parents], ["Père", "mere"])
        self.assertEqual(len(fam.everybody), 3)

    def test_newline_in_quoted_cell_becomes_dot_escape(self):
        fam = build_family(
            "name,gender,spouse",
            '"A\nB",M,C',
            r"C,F,A\nB",
        )
        a = fam.find_person(r"A\nB")
        self.assertIsNotNone(a)
        self.assertIn('p_AnB[label="A\\nB"', dot_output(fam, a))
        self.assertEqual(len(fam.households), 1)

    def test_csv_header_is_case_insensitive(self):
        fam = build_family("Name,Gender", "Alice,F")
        self.assertTrue(fam.find_person("Alice").attr["F"])

    def test_csv_errors_report_line_numbers(self):
        cases = [
            ("", "CSV file is empty"),
            ("name,\nAlice,", "empty column name"),
            ("name,name\nA,B", 'duplicate column "name"'),
            ("id,gender\nA,M", 'must include a "name" column'),
            ("name,gender\n,M", "missing name"),
            ("name,gender\nA,X", "gender must be M or F"),
            ("name\nA,B", "more fields than header"),
            ("name,father\nKid,Parent", "father and mother must both be set"),
            ("name,id\nA,bad id", "invalid id"),
        ]
        for content, message in cases:
            with (
                self.subTest(message=message),
                self.assertRaises(ValueError) as ctx,
            ):
                Family().populate_csv(io.StringIO(content))
            self.assertIn(message, str(ctx.exception))

    def test_cli_reports_csv_errors_cleanly(self):
        res = run_cli("name,father\nKid,Parent\n")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("CSV line 2", res.stderr)
        self.assertNotIn("Traceback", res.stderr)


class CliMainTest(unittest.TestCase):
    def test_main_accepts_argv_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "family.drawio"
            main(["-a", "Louis XIV", "-o", str(out), str(CSV_EXAMPLE)])
            boxes, _ = drawio_boxes(out.read_text(encoding="utf-8"))
            self.assertEqual(len(boxes), 14)

    def test_main_raises_system_exit_on_error(self):
        with self.assertRaises(SystemExit) as ctx:
            main(["-a", "Nobody", str(CSV_EXAMPLE)])
        self.assertIn('cannot find person "Nobody"', str(ctx.exception))


class DrawioCliTest(unittest.TestCase):
    def test_cli_writes_drawio_file_from_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "family.drawio"
            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "-a",
                    "Louis XIV",
                    "-o",
                    str(out),
                    str(CSV_EXAMPLE),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout, "")
            doc = out.read_text(encoding="utf-8")
            self.assertTrue(doc.startswith("<mxfile"))
            boxes, _ = drawio_boxes(doc)
            self.assertEqual(len(boxes), 14)

    def test_cli_format_flag_selects_drawio_on_stdout(self):
        res = run_cli("name,gender\nAlice,F\nBob,M\n", "-f", "drawio")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(res.stdout.startswith("<mxfile"))
        ET.fromstring(res.stdout)  # noqa: S314

    def test_cli_writes_dot_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "family.dot"
            res = subprocess.run(
                [sys.executable, str(SCRIPT), "-o", str(out), str(CSV_EXAMPLE)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout, "")
            self.assertTrue(out.read_text(encoding="utf-8").startswith("digraph {"))

    def test_cli_error_does_not_create_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "family.drawio"
            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "-a",
                    "Nobody",
                    "-o",
                    str(out),
                    str(CSV_EXAMPLE),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res.returncode, 1)
            self.assertEqual(res.stdout, "")
            self.assertFalse(out.exists())
            self.assertIn('cannot find person "Nobody"', res.stderr)
            self.assertNotIn("Traceback", res.stderr)


if __name__ == "__main__":
    unittest.main()
