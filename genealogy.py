"""genealogy

This program creates family tree graphs from simple text files.

The input file format is very simple, you describe persons of your family line
by line, children just have to follow parents in the file. Persons can be
repeated as long as they keep the same name or id. An example is given in the
file LouisXIVfamily.txt.

A CSV file (name ending in .csv) is also accepted: one row per person with a
header row, see LouisXIVfamily.csv and README.md for the columns.

This script outputs a graph descriptor in DOT format. To make the image
containing the graph, you will need a graph drawer such as GraphViz.

For instance:

$ ./genealogy.py -a 'Louis XIV' LouisXIVfamily.txt | \
	dot -Tpng -o LouisXIVfamily.png

will generate the tree from the infos in LouisXIVfamily.txt, starting from
Louis XIV and saving the image in LouisXIVfamily.png.

"""

import argparse
import csv
import re


class Person:
    """This class represents a person.

    Characteristics:
    - name			real name of the person
    - id			unique ID to be distinguished in a dictionnary
    - attr			attributes (e.g. gender, birth date...)
    - households	list of households this person belongs to
    - follow_kids	boolean to tell the algorithm to display this person's
                                    descendent or not

    """

    def __init__(self, desc):
        self.name = ""
        self.attr = {}
        self.parents = []
        self.households = []

        desc = desc.strip()
        if desc.endswith(")") and "(" in desc:
            name, attr = desc[:-1].rsplit("(", 1)
            self.name = name.strip()
            attr = (x.strip() for x in attr.split(","))
            for a in attr:
                if "=" in a:
                    k, v = a.split("=", 1)
                    self.attr[k] = v
                else:
                    self.attr[a] = True
        else:
            self.name = desc
        self._finish()

    @classmethod
    def from_attributes(cls, name, attr):
        """Creates a person from a name and an attribute mapping."""
        person = cls.__new__(cls)
        person.name = name.strip()
        person.attr = dict(attr)
        person.parents = []
        person.households = []
        person._finish()
        return person

    def _finish(self):
        if "id" in self.attr:
            self.id = str(self.attr["id"])
            if not re.fullmatch(r"[0-9A-Za-z_]+", self.id):
                raise ValueError(
                    f'invalid id "{self.id}" for person "{self.name}": '
                    "only letters, digits and _ are allowed"
                )
        else:
            self.id = re.sub("[^0-9A-Za-z]", "", self.name)

        self.follow_kids = True

    @property
    def dot_id(self):
        """Node name in DOT output, kept apart from the hN household nodes."""
        return "p_" + self.id

    def graphviz(self):
        label = self.name
        for key in ("surname", "title"):
            if key in self.attr:
                label += "\\n« " + str(self.attr[key]) + "»"
        if "birthday" in self.attr:
            label += "\\n" + str(self.attr["birthday"])
            if "deathday" in self.attr:
                label += " † " + str(self.attr["deathday"])
        elif "deathday" in self.attr:
            label += "\\n† " + str(self.attr["deathday"])
        if "notes" in self.attr:
            label += "\\n" + str(self.attr["notes"])
        opts = ['label="' + label.replace('"', '\\"') + '"']
        opts.append("style=filled")
        opts.append(
            "fillcolor="
            + (
                ("F" in self.attr and "bisque")
                or (("M" in self.attr and "azure2") or "white")
            )
        )
        return self.dot_id + "[" + ",".join(opts) + "]"


class Household:
    """This class represents a household, i.e. a union of two person.

    Those two persons are listed in 'parents'. If they have children, they are
    listed in 'kids'.

    """

    def __init__(self):
        self.parents = []
        self.kids = []
        self.id = 0

    def isempty(self):
        return not self.parents and not self.kids


class Family:
    """Represents the whole family.

    'everybody' contains all persons, indexed by their unique id
    'households' is the list of all unions (with or without children)

    """

    invisible = '[shape=circle,label="",height=0.01,width=0.01]'

    def __init__(self):
        self.everybody = {}
        self.households = []
        self._name_ids = {}

    def add_person(self, person):
        """Adds a person to self.everybody, or updates their info if this
        person already exists. 'person' is a description string or a Person.

        """
        p = person if isinstance(person, Person) else Person(person)
        key = p.id

        if not key:
            # The name has no ASCII letters or digits (e.g. a CJK name).
            # Assign an id; repeated occurrences of the same name reuse it.
            if p.name not in self._name_ids:
                n = 1
                while f"p{n}" in self.everybody:
                    n += 1
                self._name_ids[p.name] = f"p{n}"
            key = self._name_ids[p.name]
        elif "unique" in p.attr:
            # Each occurrence is a different person: take the next free
            # numbered id instead of a random one.
            base = key
            n = 1
            while key in self.everybody:
                key = f"{base}{n}"
                n += 1
        p.id = key

        if key in self.everybody:
            self.everybody[key].attr.update(p.attr)
        else:
            self.everybody[key] = p

        return self.everybody[key]

    def add_household(self, h):
        """Adds a union (household) to self.households, and updates the
        family members infos about this union.

        """
        if len(h.parents) != 2:
            raise ValueError(
                f"a household needs exactly 2 parents, got {len(h.parents)}"
            )

        h.id = len(self.households)
        self.households.append(h)

        for p in h.parents:
            if h not in p.households:
                p.households.append(h)

    def find_person(self, name):
        """Tries to find a person matching the 'name' argument."""
        # First, search in ids
        if name in self.everybody:
            return self.everybody[name]
        # Ancestor not found in 'id', maybe it's in the 'name' field?
        for p in self.everybody.values():
            if p.name == name:
                return p
        return None

    def populate(self, f):
        """Reads the input file line by line, to find persons and unions."""
        h = Household()
        while True:
            line = f.readline()
            if line == "":  # end of file
                if not h.isempty():
                    self.add_household(h)
                break
            line = line.rstrip()
            if line == "":
                if not h.isempty():
                    self.add_household(h)
                h = Household()
            elif line[0] == "#":
                continue
            else:
                if line[0] == "\t":
                    p = self.add_person(line[1:])
                    p.parents = h.parents
                    h.kids.append(p)
                else:
                    p = self.add_person(line)
                    h.parents.append(p)

    def populate_csv(self, f):
        """Reads a CSV family file: one row per person, with a header row.

        The header must contain a 'name' column. Optional columns: 'id',
        'gender' (M or F), 'spouse', 'father' and 'mother' (id or name of
        another person). Every other column becomes a person attribute such
        as birthday, deathday, title, surname, notes or unique.

        """
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError("CSV file is empty") from None

        columns = [c.strip().lower() for c in header]
        if any(not c for c in columns):
            raise ValueError("CSV header has an empty column name")
        for c in columns:
            if columns.count(c) > 1:
                raise ValueError(f'CSV header has duplicate column "{c}"')
        if "name" not in columns:
            raise ValueError('CSV header must include a "name" column')

        structural = {"name", "id", "gender", "spouse", "father", "mother"}
        rows = []
        for raw in reader:
            lineno = reader.line_num
            extra = [x for x in raw[len(columns) :] if x.strip()]
            if extra:
                raise ValueError(f"CSV line {lineno}: more fields than header columns")
            raw = (raw + [""] * len(columns))[: len(columns)]
            cells = dict(zip(columns, (_csv_text(x) for x in raw), strict=True))
            if not any(cells.values()):
                continue
            if not cells["name"]:
                raise ValueError(f"CSV line {lineno}: missing name")

            attrs = {
                col: value
                for col, value in cells.items()
                if value and col not in structural
            }
            gender = cells.get("gender", "").upper()
            if gender:
                if gender not in ("M", "F"):
                    raise ValueError(
                        f"CSV line {lineno}: gender must be M or F, "
                        f'got "{cells["gender"]}"'
                    )
                attrs[gender] = True
            if cells.get("id"):
                attrs["id"] = cells["id"]
            try:
                p = self.add_person(Person.from_attributes(cells["name"], attrs))
            except ValueError as exc:
                raise ValueError(f"CSV line {lineno}: {exc}") from None
            rows.append((lineno, p, cells))

        for lineno, p, cells in rows:
            if cells.get("spouse"):
                self.get_union(p, self._csv_person(cells["spouse"]))
            father = cells.get("father", "")
            mother = cells.get("mother", "")
            if father or mother:
                if not (father and mother):
                    raise ValueError(
                        f'CSV line {lineno} ("{p.name}"): '
                        "father and mother must both be set"
                    )
                h = self.get_union(self._csv_person(father), self._csv_person(mother))
                p.parents = h.parents
                if p not in h.kids:
                    h.kids.append(p)

    def get_union(self, a, b):
        """Returns the household of persons a and b, creating it if needed."""
        for h in self.households:
            if frozenset(h.parents) == {a, b}:
                return h
        h = Household()
        h.parents = [a, b]
        self.add_household(h)
        return h

    def _csv_person(self, ref):
        """Returns the person referenced by id or name in a CSV cell.

        A name that matches nobody yet defines a new person, like a parent
        line does in the text format.

        """
        person = self.find_person(ref)
        if person is None:
            person = self.add_person(Person.from_attributes(ref, {}))
        return person

    def find_first_ancestor(self):
        """Returns the first ancestor found.

        A person is considered an ancestor if he/she has no parents.

        This function is not very good, because we can have many persons with
        no parents, it will always return the first found. A better practice
        would be to return the one with the highest number of descendant.

        """
        for p in self.everybody.values():
            if len(p.parents) == 0:
                return p

    def next_generation(self, gen):
        """Takes the generation N in argument, returns the generation N+1.

        Generations are represented as a list of persons.

        """
        next_gen = []

        for p in gen:
            if not p.follow_kids:
                continue
            for h in p.households:
                next_gen.extend(h.kids)
                # append mari/femme

        return next_gen

    @staticmethod
    def get_spouse(household, person):
        """Returns the spouse or husband of a person in a union."""
        return (
            household.parents[0] == person and household.parents[1]
        ) or household.parents[0]

    def display_generation(self, gen, drawn):
        """Outputs an entire generation in DOT format.

        'drawn' holds the ids of households already written for an earlier
        generation, so that each household is drawn only once.

        """
        # Display persons
        print("\t{ rank=same;")

        prev = None
        new_households = set()
        for p in gen:
            count = len(p.households)

            if prev is not None and prev != p.dot_id:
                if count <= 1:
                    print(f"\t\t{prev} -> {p.dot_id} [style=invis];")
                else:
                    print(
                        f"\t\t{prev} -> {Family.get_spouse(p.households[0], p).dot_id} [style=invis];"
                    )

            if count == 0:
                prev = p.dot_id
                continue

            # Display those on the left (if any)
            for i in range(count // 2):
                h = p.households[i]
                if h.id in drawn or h.id in new_households:
                    continue
                spouse = Family.get_spouse(h, p)
                print(f"\t\t{spouse.dot_id} -> h{h.id} -> {p.dot_id};")
                print(f"\t\th{h.id}{Family.invisible};")
                new_households.add(h.id)

            # Display those on the right (at least one)
            for i in range(count // 2, count):
                h = p.households[i]
                if h.id in drawn or h.id in new_households:
                    continue
                spouse = Family.get_spouse(h, p)
                print(f"\t\t{p.dot_id} -> h{h.id} -> {spouse.dot_id};")
                print(f"\t\th{h.id}{Family.invisible};")
                new_households.add(h.id)
                prev = spouse.dot_id
        print("\t}")

        child_households = []
        for p in gen:
            for h in p.households:
                if (
                    len(h.kids) > 0
                    and h.id in new_households
                    and h not in child_households
                ):
                    child_households.append(h)

        # Display lines below households
        print("\t{ rank=same;")
        prev = None
        for h in child_households:
            if prev is not None:
                print(f"\t\t{prev} -> h{h.id}_0 [style=invis];")
            count = len(h.kids)
            if count % 2 == 0:
                # We need to add a node to keep symmetry
                count += 1
            print("\t\t" + " -> ".join(f"h{h.id}_{x}" for x in range(count)) + ";")
            for i in range(count):
                print(f"\t\th{h.id}_{i}{Family.invisible};")
                prev = f"h{h.id}_{i}"
        print("\t}")

        for h in child_households:
            print(f"\t\th{h.id} -> h{h.id}_{int(len(h.kids) / 2)};")
            i = 0
            for c in h.kids:
                print(f"\t\th{h.id}_{i} -> {c.dot_id};")
                i += 1
                if i == len(h.kids) / 2:
                    i += 1

        drawn.update(new_households)

    def output_descending_tree(self, ancestor):
        """Outputs the whole descending family tree from a given ancestor,
        in DOT format.

        """
        # Check what cannot be drawn before writing anything to stdout.
        for p in self.everybody.values():
            if len(p.households) > 2:
                raise ValueError(
                    f'person "{p.name}" has more than 2 '
                    "spouses/husbands: drawing this is not implemented"
                )

        print("digraph {\n" + "\tnode [shape=box];\n" + "\tedge [dir=none];\n")

        for p in self.everybody.values():
            print("\t" + p.graphviz() + ";")
        print()

        # A person can be reached twice (cousin marriage, remarried parent
        # listing the same child, cycle in the data): draw each person and
        # household once so the walk always ends.
        seen = {ancestor}
        drawn_households = set()
        gen = [ancestor]
        while gen:
            self.display_generation(gen, drawn_households)
            next_gen = []
            for p in self.next_generation(gen):
                if p not in seen:
                    seen.add(p)
                    next_gen.append(p)
            gen = next_gen

        print("}")


def _csv_text(value):
    """Trims a CSV cell and converts real line breaks to DOT \\n escapes."""
    return value.strip().replace("\r\n", "\n").replace("\n", "\\n")


def main():
    """Entry point of the program when called as a script."""
    # Parse command line options
    parser = argparse.ArgumentParser(
        description="Generates a family tree graph from a text or CSV file"
    )
    parser.add_argument(
        "-a",
        dest="ancestor",
        help="make the family tree from an ancestor (if "
        "omitted, the program will try to find an ancestor)",
    )
    parser.add_argument(
        "input",
        metavar="INPUTFILE",
        help="family file: the simple text format, or a CSV file",
    )
    args = parser.parse_args()

    try:
        # Create the family
        family = Family()

        # Populate the family
        with open(args.input, encoding="utf-8-sig", newline="") as f:
            if args.input.lower().endswith(".csv"):
                family.populate_csv(f)
            else:
                family.populate(f)

        # Find the ancestor from whom the tree is built
        if args.ancestor:
            ancestor = family.find_person(args.ancestor)
            if ancestor is None:
                raise ValueError(f'cannot find person "{args.ancestor}"')
        else:
            ancestor = family.find_first_ancestor()
            if ancestor is None:
                raise ValueError(f"no person found in {args.input}")

        # Output the graph descriptor, in DOT format
        family.output_descending_tree(ancestor)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"error: {exc}") from None


if __name__ == "__main__":
    main()
