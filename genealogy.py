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

    def __init__(self, name, attr=None):
        self.name = name.strip()
        self.attr = dict(attr or {})
        self.parents = []
        self.households = []

        if "id" in self.attr:
            self.id = str(self.attr["id"])
            if not re.fullmatch(r"[0-9A-Za-z_]+", self.id):
                raise ValueError(
                    f'invalid id "{self.id}" for person "{self.name}": '
                    "only letters, digits and _ are allowed",
                )
        else:
            self.id = re.sub("[^0-9A-Za-z]", "", self.name)

        self.follow_kids = True

    @property
    def dot_id(self):
        """Node name in DOT output, kept apart from the hN household nodes."""
        return "p_" + self.id


class Household:
    """This class represents a household, i.e. a union of two person.

    Those two persons are listed in 'parents'. If they have children, they are
    listed in 'kids'.

    """

    def __init__(self):
        self.parents = []
        self.kids = []
        self.id = 0


class Family:
    """Represents the whole family.

    'everybody' contains all persons, indexed by their unique id
    'households' is the list of all unions (with or without children)

    """

    def __init__(self):
        self.everybody = {}
        self.households = []
        self._name_ids = {}

    def add_person(self, person):
        """Adds a Person to self.everybody, or updates their info if this
        person already exists.

        """
        key = person.id

        if not key:
            # The name has no ASCII letters or digits (e.g. a CJK name).
            # Assign an id; repeated occurrences of the same name reuse it.
            if person.name not in self._name_ids:
                n = 1
                while f"p{n}" in self.everybody:
                    n += 1
                self._name_ids[person.name] = f"p{n}"
            key = self._name_ids[person.name]
        elif "unique" in person.attr:
            # Each occurrence is a different person: take the next free
            # numbered id instead of a random one.
            base = key
            n = 1
            while key in self.everybody:
                key = f"{base}{n}"
                n += 1
        person.id = key

        if key in self.everybody:
            self.everybody[key].attr.update(person.attr)
        else:
            self.everybody[key] = person

        return self.everybody[key]

    def add_household(self, h):
        """Adds a union (household) to self.households, and updates the
        family members infos about this union.

        """
        if len(h.parents) != 2:
            raise ValueError(
                f"a household needs exactly 2 parents, got {len(h.parents)}",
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
                        f'got "{cells["gender"]}"',
                    )
                attrs[gender] = True
            if cells.get("id"):
                attrs["id"] = cells["id"]
            try:
                p = self.add_person(Person(cells["name"], attrs))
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
                        "father and mother must both be set",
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

        A name that matches nobody yet defines a new person with no attributes.

        """
        person = self.find_person(ref)
        if person is None:
            person = self.add_person(Person(ref))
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


def _csv_text(value):
    """Trims a CSV cell and converts real line breaks to DOT \\n escapes."""
    return value.strip().replace("\r\n", "\n").replace("\n", "\\n")
