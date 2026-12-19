import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from genealogy import Family, Person

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "genealogy.py"
EXAMPLE = ROOT / "LouisXIVfamily.txt"
CSV_EXAMPLE = ROOT / "LouisXIVfamily.csv"


def build(*lines):
    """Build a Family from input file lines."""
    fam = Family()
    fam.populate(io.StringIO("\n".join(lines) + "\n"))
    return fam


def dot_output(fam, ancestor):
    """Run output_descending_tree and return the DOT text."""
    out = io.StringIO()
    with redirect_stdout(out):
        fam.output_descending_tree(ancestor)
    return out.getvalue()


def run_cli(content, *args, suffix=".txt"):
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


class ExampleTest(unittest.TestCase):
    def test_example_family_renders(self):
        fam = Family()
        with open(EXAMPLE, encoding="utf-8") as f:
            fam.populate(f)
        out = dot_output(fam, fam.find_person("Louis XIV"))
        self.assertIn(
            'p_LouisXIV[label="Louis XIV\\n1638-09-05 † 1715-09-01"',
            out,
        )
        self.assertIn("p_LouisXIV -> h0 -> p_MarieThrsedAutriche;", out)

    def test_families_do_not_share_state(self):
        f1 = Family()
        f1.add_person("Alice (F)")
        f2 = Family()
        self.assertEqual(f2.everybody, {})
        self.assertEqual(f2.households, [])
        f1.add_person("Bob (M)")
        self.assertEqual(list(f2.everybody), [])


class WalkTest(unittest.TestCase):
    def test_cycle_terminates_and_draws_each_household_once(self):
        fam = build(
            "A (M)",
            "B (F)",
            "\tC (M)",
            "",
            "C (M)",
            "D (F)",
            "\tA (M)",
        )
        out = dot_output(fam, fam.find_person("A"))
        self.assertLess(len(out), 5000)
        self.assertEqual(out.count("-> h0 ->"), 1)
        self.assertEqual(out.count("-> h1 ->"), 1)

    def test_shared_child_is_not_duplicated(self):
        fam = build(
            "Root (M)",
            "Wife1 (F)",
            "\tKid (M)",
            "",
            "Root (M)",
            "Wife2 (F)",
            "\tKid (M)",
            "",
            "Kid (M)",
            "Spouse (F)",
            "\tGrand (M)",
        )
        out = dot_output(fam, fam.find_person("Root"))
        self.assertEqual(out.count("h2_0 -> p_Grand;"), 1)
        self.assertNotIn("p_Grand -> p_Grand", out)

    def test_two_spouses_are_drawn(self):
        fam = build("A (M)", "B (F)", "", "A (M)", "C (F)", "\tD (M)")
        out = dot_output(fam, fam.find_person("A"))
        self.assertIn("p_B -> h0 -> p_A;", out)
        self.assertIn("p_A -> h1 -> p_C;", out)
        self.assertIn("h1_0 -> p_D;", out)

    def test_more_than_two_spouses_fails_before_output(self):
        fam = build("A (M)", "B (F)", "", "A (M)", "C (F)", "", "A (M)", "D (F)")
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(ValueError):
            fam.output_descending_tree(fam.find_person("A"))
        self.assertEqual(out.getvalue(), "")


class DotSafetyTest(unittest.TestCase):
    def test_quotes_in_name_are_escaped(self):
        fam = build('A "the Great" (M)', "Queen (F)", "\tKid (M)")
        out = dot_output(fam, fam.find_person('A "the Great"'))
        self.assertIn(
            'p_AtheGreat[label="A \\"the Great\\"",style=filled,fillcolor=azure2];',
            out,
        )

    def test_dot_keyword_name_is_prefixed(self):
        fam = build("Node (M)", "Jane (F)", "\tKid (M)")
        out = dot_output(fam, fam.find_person("Node"))
        self.assertIn('p_Node[label="Node"', out)

    def test_explicit_id_does_not_collide_with_household_node(self):
        fam = build("John (M, id=h0)", "Jane (F)", "\tKid (M)")
        out = dot_output(fam, fam.find_person("John"))
        self.assertIn('p_h0[label="John"', out)
        self.assertIn("p_h0 -> h0 -> p_Jane;", out)

    def test_invalid_explicit_id_is_rejected(self):
        with self.assertRaises(ValueError):
            Person("John (M, id=my id)")

    def test_non_ascii_names_get_valid_distinct_ids(self):
        fam = build("张三 (M)", "李四 (F)", "\t王五 (M)")
        out = dot_output(fam, fam.find_person("张三"))
        ids = [p.dot_id for p in fam.everybody.values()]
        self.assertEqual(len(set(ids)), 3)
        for node_id in ids:
            self.assertRegex(node_id, r"^p_[0-9A-Za-z_]+$")
        self.assertIn('p_p1[label="张三"', out)
        self.assertIs(fam.add_person("张三 (M)"), fam.find_person("张三"))
        self.assertEqual(len(fam.everybody), 3)


class ParsingTest(unittest.TestCase):
    def test_parens_in_name_and_equals_in_value(self):
        p = Person("John (Jack) Smith (M)")
        self.assertEqual(p.name, "John (Jack) Smith")
        self.assertEqual(p.id, "JohnJackSmith")
        self.assertTrue(p.attr["M"])

        p = Person("A (M, notes=x=y)")
        self.assertEqual(p.attr["notes"], "x=y")

        p = Person("John (M) Smith")
        self.assertEqual(p.name, "John (M) Smith")

    def test_unique_ids_are_deterministic_and_distinct(self):
        def jean_ids():
            fam = build(
                "Jean (M, unique)",
                "Marie (F)",
                "",
                "Jean (M, unique)",
                "Anne (F)",
            )
            return [p.id for p in fam.everybody.values() if p.name == "Jean"]

        self.assertEqual(jean_ids(), ["Jean", "Jean1"])
        self.assertEqual(jean_ids(), jean_ids())

    def test_get_spouse_works_on_instance(self):
        fam = build("A (M)", "B (F)", "", "A (M)", "C (F)")
        a = fam.find_person("A")
        self.assertIs(fam.get_spouse(a.households[0], a), fam.find_person("B"))
        self.assertIs(fam.get_spouse(a.households[1], a), fam.find_person("C"))


class CliErrorTest(unittest.TestCase):
    def test_single_parent_fails_without_touching_stdout(self):
        res = run_cli("Parent (M)\n\tChild (M)\n")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("error:", res.stderr)
        self.assertIn("exactly 2 parents", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_empty_input_fails_cleanly(self):
        res = run_cli("# only comments\n")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("no person found", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_unknown_ancestor_fails_cleanly(self):
        res = run_cli("A (M)\nB (F)\n\tC (M)\n", "-a", "Nobody")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn('cannot find person "Nobody"', res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_cli_renders_example(self):
        res = subprocess.run(
            [sys.executable, str(SCRIPT), "-a", "Louis XIV", str(EXAMPLE)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(res.stdout.startswith("digraph {"))
        self.assertTrue(res.stdout.rstrip().endswith("}"))


class CsvTest(unittest.TestCase):
    def build_csv(self, *lines):
        fam = Family()
        fam.populate_csv(io.StringIO("\n".join(lines) + "\n"))
        return fam

    def test_example_csv_renders_tree_and_titles(self):
        fam = Family()
        with open(CSV_EXAMPLE, encoding="utf-8-sig", newline="") as f:
            fam.populate_csv(f)
        self.assertEqual(len(fam.everybody), 11)
        self.assertEqual(len(fam.households), 3)
        out = dot_output(fam, fam.find_person("Louis XIV"))
        self.assertIn(
            'p_LouisXIV[label="Louis XIV\\n1638-09-05 † 1715-09-01"',
            out,
        )
        self.assertIn("« la Petite Madame»", out)
        self.assertIn("« Duc d'Anjou»", out)
        self.assertIn("« duc de Bourgogne»", out)
        self.assertIn("« roi d'Espagne sous le nom de Philippe V»", out)
        self.assertEqual(
            [p.name for p in fam.find_person("LouisXV").parents],
            ["Louis de France", "Marie-Adélaïde de Savoie"],
        )

    def test_surname_and_title_are_displayed(self):
        fam = self.build_csv(
            "name,gender,surname,title",
            "Louis XIV,M,Capétien,roi de France",
        )
        out = dot_output(fam, fam.find_person("Louis XIV"))
        self.assertIn("« Capétien»", out)
        self.assertIn("« roi de France»", out)

    def test_quoted_cells_and_skipped_blank_lines(self):
        fam = self.build_csv(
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
        fam = self.build_csv(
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
        fam = self.build_csv(
            "name,id,gender,father,mother",
            "Fils,,M,pere,mere",
            "Père,pere,M,,",
        )
        fils = fam.find_person("Fils")
        self.assertEqual([p.name for p in fils.parents], ["Père", "mere"])
        self.assertEqual(len(fam.everybody), 3)

    def test_newline_in_quoted_cell_becomes_dot_escape(self):
        fam = self.build_csv(
            "name,gender,spouse",
            '"A\nB",M,C',
            r"C,F,A\nB",
        )
        a = fam.find_person(r"A\nB")
        self.assertIsNotNone(a)
        self.assertIn('p_AnB[label="A\\nB"', dot_output(fam, a))
        self.assertEqual(len(fam.households), 1)

    def test_csv_header_is_case_insensitive(self):
        fam = self.build_csv("Name,Gender", "Alice,F")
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

    def test_cli_renders_example_csv(self):
        res = subprocess.run(
            [sys.executable, str(SCRIPT), "-a", "Louis XIV", str(CSV_EXAMPLE)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(res.stdout.startswith("digraph {"))

    def test_cli_reports_csv_errors_cleanly(self):
        res = run_cli("name,father\nKid,Parent\n", suffix=".csv")
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout, "")
        self.assertIn("CSV line 2", res.stderr)
        self.assertNotIn("Traceback", res.stderr)


if __name__ == "__main__":
    unittest.main()
