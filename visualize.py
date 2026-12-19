import tomllib
import unicodedata
from pathlib import Path

_STYLE_PATH = Path(__file__).with_name("style.toml")

_INVISIBLE_DOT = '[shape=circle,label="",height=0.01,width=0.01]'


def _html_escape(text):
    """Escapes text for use inside an HTML label."""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _xml_escape(text, quote=False):
    """Escapes text for use inside XML text or attribute values."""
    text = _html_escape(text)
    if quote:
        text = text.replace('"', "&quot;")
    return text


def _fmt(value):
    """Formats a coordinate without a trailing '.0'."""
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _text_units(text):
    """Approximate display width of text in monospace-ish character units."""
    return sum(
        2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text
    )


# --------------------------------------------------------------------------
# Style configuration (style.toml)
# --------------------------------------------------------------------------


def _style_table(parent, key, path):
    """Returns the sub-table ``key`` of a parsed style."""
    if not isinstance(parent, dict):
        raise TypeError(f'style file: "{path}" parent must be a table')
    if key not in parent:
        raise ValueError(f'style file: missing section "{path}"')
    table = parent[key]
    if not isinstance(table, dict):
        raise TypeError(f'style file: section "{path}" must be a table')
    return table


def _style_value(table, key, kind, path):
    """Returns a validated scalar value from a parsed style table."""
    if key not in table:
        raise ValueError(f'style file: missing key "{path}.{key}"')
    value = table[key]
    if kind is float:
        valid = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif kind is int:
        valid = isinstance(value, int) and not isinstance(value, bool)
    else:
        valid = isinstance(value, kind)
    if not valid:
        names = {
            bool: "true/false",
            int: "an integer",
            float: "a number",
            str: "a string",
        }
        raise ValueError(f'style file: "{path}.{key}" must be {names[kind]}')
    return float(value) if kind is float else value


def _style_box_colors(box, gender, path):
    """Returns the validated fill/stroke colours for one gender of box."""
    section = _style_table(box, gender, f"{path}.{gender}")
    where = f"{path}.{gender}"
    return {
        "fill": _style_value(section, "fill", str, where),
        "stroke": _style_value(section, "stroke", str, where),
    }


def load_style(path=None):
    """Loads and validates the draw.io style file.

    ``path`` defaults to style.toml next to this module. Raises ``ValueError``
    when the file cannot be read, is not valid TOML, or misses a setting, and
    ``TypeError`` when a section is not a table.

    """
    path = Path(path) if path is not None else _STYLE_PATH
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except OSError as exc:
        raise ValueError(f'cannot read style file "{path}": {exc}') from None
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f'invalid style file "{path}": {exc}') from None

    drawio = _style_table(data, "drawio", "drawio")
    layout = _style_table(drawio, "layout", "drawio.layout")
    box = _style_table(drawio, "box", "drawio.box")
    junction = _style_table(drawio, "junction", "drawio.junction")
    marriage = _style_table(drawio, "marriage", "drawio.marriage")
    descent = _style_table(drawio, "descent", "drawio.descent")

    layout_path = "drawio.layout"
    layout_cfg = {
        key: _style_value(layout, key, kind, layout_path)
        for key, kind in (
            ("h_gap", float),
            ("x_gap", float),
            ("y_gap", float),
            ("pad", float),
            ("box_min_width", int),
            ("box_max_width", int),
            ("char_width", float),
            ("box_width_padding", int),
            ("box_min_height", int),
            ("box_height_base", int),
            ("line_height", int),
        )
    }

    box_path = "drawio.box"
    box_cfg = {
        "rounded": _style_value(box, "rounded", bool, box_path),
        "arc_size": _style_value(box, "arc_size", int, box_path),
        "font_color": _style_value(box, "font_color", str, box_path),
        "font_size": _style_value(box, "font_size", int, box_path),
        "male": _style_box_colors(box, "male", box_path),
        "female": _style_box_colors(box, "female", box_path),
        "unknown": _style_box_colors(box, "unknown", box_path),
    }

    junction_path = "drawio.junction"
    junction_cfg = {
        "size": _style_value(junction, "size", float, junction_path),
        "fill": _style_value(junction, "fill", str, junction_path),
        "stroke": _style_value(junction, "stroke", str, junction_path),
    }

    marriage_path = "drawio.marriage"
    marriage_cfg = {
        "edge_style": _style_value(marriage, "edge_style", str, marriage_path),
        "stroke": _style_value(marriage, "stroke", str, marriage_path),
        "stroke_width": _style_value(marriage, "stroke_width", float, marriage_path),
    }

    descent_path = "drawio.descent"
    descent_cfg = {
        "edge_style": _style_value(descent, "edge_style", str, descent_path),
        "rounded": _style_value(descent, "rounded", bool, descent_path),
        "stroke": _style_value(descent, "stroke", str, descent_path),
        "stroke_width": _style_value(descent, "stroke_width", float, descent_path),
    }

    return {
        "layout": layout_cfg,
        "box": box_cfg,
        "junction": junction_cfg,
        "marriage": marriage_cfg,
        "descent": descent_cfg,
    }


def _check_spouses(family):
    """Rejects data with more than two unions per person."""
    for p in family.everybody.values():
        if len(p.households) > 2:
            raise ValueError(
                f'person "{p.name}" has more than 2 '
                "spouses/husbands: drawing this is not implemented",
            )


# --------------------------------------------------------------------------
# Labels shared by both output formats
# --------------------------------------------------------------------------


def label_lines(person):
    """Returns the text lines shown inside this person's node."""
    lines = [person.name]
    lines.extend(
        "« " + str(person.attr[key]) + "»"
        for key in ("surname", "title")
        if key in person.attr
    )
    if "birthday" in person.attr:
        dates = str(person.attr["birthday"])
        if "deathday" in person.attr:
            dates += " † " + str(person.attr["deathday"])
        lines.append(dates)
    elif "deathday" in person.attr:
        lines.append("† " + str(person.attr["deathday"]))
    if "notes" in person.attr:
        lines.append(str(person.attr["notes"]))
    return lines


# --------------------------------------------------------------------------
# DOT output (Graphviz)
# --------------------------------------------------------------------------


def _dot_node(person):
    """Returns the DOT node statement of a person."""
    label = "\\n".join(label_lines(person)).replace('"', '\\"')
    if "F" in person.attr:
        fill = "bisque"
    elif "M" in person.attr:
        fill = "azure2"
    else:
        fill = "white"
    return f'{person.dot_id}[label="{label}",style=filled,fillcolor={fill}]'


def _display_generation(family, gen, drawn, out):
    """Appends one generation of the DOT graph.

    'drawn' holds the ids of households already written for an earlier
    generation, so that each household is drawn only once.

    """
    out.append("\t{ rank=same;")

    prev = None
    new_households = set()
    for p in gen:
        count = len(p.households)

        if prev is not None and prev != p.dot_id:
            if count <= 1:
                out.append(f"\t\t{prev} -> {p.dot_id} [style=invis];")
            else:
                mate = family.get_spouse(p.households[0], p)
                out.append(f"\t\t{prev} -> {mate.dot_id} [style=invis];")

        if count == 0:
            prev = p.dot_id
            continue

        # Display those on the left (if any)
        for i in range(count // 2):
            h = p.households[i]
            if h.id in drawn or h.id in new_households:
                continue
            spouse = family.get_spouse(h, p)
            out.append(f"\t\t{spouse.dot_id} -> h{h.id} -> {p.dot_id};")
            out.append(f"\t\th{h.id}{_INVISIBLE_DOT};")
            new_households.add(h.id)

        # Display those on the right (at least one)
        for i in range(count // 2, count):
            h = p.households[i]
            if h.id in drawn or h.id in new_households:
                continue
            spouse = family.get_spouse(h, p)
            out.append(f"\t\t{p.dot_id} -> h{h.id} -> {spouse.dot_id};")
            out.append(f"\t\th{h.id}{_INVISIBLE_DOT};")
            new_households.add(h.id)
            prev = spouse.dot_id
    out.append("\t}")

    child_households = []
    for p in gen:
        for h in p.households:
            if len(h.kids) > 0 and h.id in new_households and h not in child_households:
                child_households.append(h)

    # Display lines below households
    out.append("\t{ rank=same;")
    prev = None
    for h in child_households:
        if prev is not None:
            out.append(f"\t\t{prev} -> h{h.id}_0 [style=invis];")
        count = len(h.kids)
        if count % 2 == 0:
            # We need to add a node to keep symmetry
            count += 1
        out.append("\t\t" + " -> ".join(f"h{h.id}_{x}" for x in range(count)) + ";")
        for i in range(count):
            out.append(f"\t\th{h.id}_{i}{_INVISIBLE_DOT};")
            prev = f"h{h.id}_{i}"
    out.append("\t}")

    for h in child_households:
        out.append(f"\t\th{h.id} -> h{h.id}_{int(len(h.kids) / 2)};")
        i = 0
        for c in h.kids:
            out.append(f"\t\th{h.id}_{i} -> {c.dot_id};")
            i += 1
            if i == len(h.kids) / 2:
                i += 1

    drawn.update(new_households)


def to_dot(family, ancestor):
    """Returns the descending family tree from ancestor in DOT format."""
    _check_spouses(family)

    out = ["digraph {", "\tnode [shape=box];", "\tedge [dir=none];", ""]
    out.extend("\t" + _dot_node(p) + ";" for p in family.everybody.values())
    out.append("")

    # A person can be reached twice (cousin marriage, remarried parent
    # listing the same child, cycle in the data): draw each person and
    # household once so the walk always ends.
    seen = {ancestor}
    drawn_households = set()
    gen = [ancestor]
    while gen:
        _display_generation(family, gen, drawn_households, out)
        next_gen = []
        for p in family.next_generation(gen):
            if p not in seen:
                seen.add(p)
                next_gen.append(p)
        gen = next_gen

    out.append("}")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# draw.io output
# --------------------------------------------------------------------------


class _Block:
    """A horizontal group of a draw.io generation row.

    'persons' are listed left to right and 'households[i]' is the union drawn
    between persons[i] and persons[i + 1], so a remarried person forms one
    block of three boxes and two marriage dots.

    """

    def __init__(self, persons, households=None):
        self.persons = persons
        self.households = households or []
        self.x = 0.0
        self.width = 0.0
        self.height = 0.0

    @property
    def center(self):
        return self.x + self.width / 2


def _drawio_html(person):
    """Returns the HTML label shown inside this person's draw.io box."""
    parts = []
    for i, line in enumerate(label_lines(person)):
        text = _html_escape(line)
        text = text.replace("\\n", "<br>").replace("\n", "<br>")
        if i == 0:
            text = f"<b>{text}</b>"
        elif text.startswith("« "):
            text = f"<i>{text}</i>"
        parts.append(text)
    return "<br>".join(parts)


def _drawio_size(person, layout_cfg):
    """Returns the (width, height) a draw.io box needs for this label."""
    lines = []
    for line in label_lines(person):
        lines.extend(line.replace("\n", "\\n").split("\\n"))
    units = max(_text_units(line) for line in lines)
    width = min(
        layout_cfg["box_max_width"],
        max(
            layout_cfg["box_min_width"],
            int(units * layout_cfg["char_width"]) + layout_cfg["box_width_padding"],
        ),
    )
    height = max(
        layout_cfg["box_min_height"],
        layout_cfg["box_height_base"] + layout_cfg["line_height"] * len(lines),
    )
    return width, height


def _drawio_colors(person, box_cfg):
    """Returns the (fill, stroke) colours of this person's box."""
    if "F" in person.attr:
        colors = box_cfg["female"]
    elif "M" in person.attr:
        colors = box_cfg["male"]
    else:
        colors = box_cfg["unknown"]
    return colors["fill"], colors["stroke"]


class _RowBuilder:
    """Collects the left-to-right tokens of one draw.io generation row.

    A token is ``("p", person)`` or ``("j", household)``. ``pos`` maps each
    placed person to its index in ``tokens``.

    """

    def __init__(self):
        self.tokens = []
        self.pos = {}

    def reindex(self):
        self.pos.clear()
        for i, (kind, obj) in enumerate(self.tokens):
            if kind == "p":
                self.pos[obj] = i

    def add(self, person):
        if person not in self.pos:
            self.tokens.append(("p", person))
            self.reindex()

    def attach_before(self, person, mate, h):
        items = []
        if mate not in self.pos:
            items.append(("p", mate))
        items.append(("j", h))
        if person in self.pos:
            at = self.pos[person]
            self.tokens[at:at] = items
            self.reindex()
        else:
            self.tokens.extend(items)
            self.tokens.append(("p", person))
            self.reindex()

    def attach_after(self, person, mate, h):
        self.add(person)
        items = [("j", h)]
        if mate not in self.pos:
            items.append(("p", mate))
        at = self.pos[person] + 1
        self.tokens[at:at] = items
        self.reindex()


def _drawio_rows(family, ancestor):
    """Groups the drawn persons and households into generation rows.

    Generations come from the descending walk: the ancestor is in row 0,
    children in row 1, and so on. Spouses without parents in the tree sit
    next to their partner; unions whose two parents belong to different
    rows (possible with cyclic data) are left out.

    """
    # Descendant depth of every person reachable through children
    depth = {ancestor: 0}
    frontier = [ancestor]
    level = 0
    while frontier:
        next_frontier = []
        for p in frontier:
            for h in p.households:
                for k in h.kids:
                    if k not in depth:
                        depth[k] = level + 1
                        next_frontier.append(k)
        frontier = next_frontier
        level += 1

    rows = []
    placed = {ancestor}
    frontier = [ancestor]
    drawn = set()
    while frontier:
        current = set(frontier)
        builder = _RowBuilder()
        tokens = builder.tokens
        pos = builder.pos

        for p in frontier:
            count = len(p.households)
            for i in range(count // 2):
                h = p.households[i]
                if h.id in drawn:
                    continue
                drawn.add(h.id)
                mate = family.get_spouse(h, p)
                if mate in placed or (mate in depth and mate not in current):
                    continue
                builder.attach_before(p, mate, h)
            for i in range(count // 2, count):
                h = p.households[i]
                if h.id in drawn:
                    continue
                drawn.add(h.id)
                mate = family.get_spouse(h, p)
                if mate in placed or (mate in depth and mate not in current):
                    continue
                builder.attach_after(p, mate, h)
            if count == 0:
                builder.add(p)
            elif p not in pos:
                # All unions were skipped or already drawn: keep the person.
                builder.add(p)

        # A junction always sits between two persons; consecutive persons
        # without a junction between them are separate blocks.
        blocks = []
        i = 0
        while i < len(tokens):
            kind, obj = tokens[i]
            if kind != "p":
                i += 1
                continue
            persons = [obj]
            households = []
            i += 1
            while (
                i + 1 < len(tokens) and tokens[i][0] == "j" and tokens[i + 1][0] == "p"
            ):
                households.append(tokens[i][1])
                persons.append(tokens[i + 1][1])
                i += 2
            blocks.append(_Block(persons, households))

        rows.append(blocks)
        for b in blocks:
            for p in b.persons:
                placed.add(p)

        next_frontier = []
        for b in blocks:
            for h in b.households:
                for k in h.kids:
                    if k not in placed and k not in next_frontier:
                        next_frontier.append(k)
        frontier = next_frontier
    return rows


def _layout_drawio(rows, layout_cfg):
    """Assigns coordinates to boxes, marriage dots and child links."""
    h_gap = layout_cfg["h_gap"]
    x_gap = layout_cfg["x_gap"]
    y_gap = layout_cfg["y_gap"]
    pad = layout_cfg["pad"]

    sizes = {}
    for blocks in rows:
        for b in blocks:
            dims = [_drawio_size(p, layout_cfg) for p in b.persons]
            sizes.update(zip(b.persons, dims, strict=True))
            b.width = sum(dim[0] for dim in dims) + h_gap * (len(dims) - 1)
            b.height = max(dim[1] for dim in dims)

    row_y = []
    row_h = []
    y = float(pad)
    for blocks in rows:
        height = max(b.height for b in blocks)
        row_y.append(y)
        row_h.append(height)
        x = float(pad)
        for b in blocks:
            b.x = x
            x += b.width + x_gap
        y += height + y_gap

    block_row = {}
    person_block = {}
    for r, blocks in enumerate(rows):
        for b in blocks:
            block_row[id(b)] = r
            for p in b.persons:
                person_block[p] = b

    # Blocks of the next row that hold the children of each union
    union_kids = {}
    for r, blocks in enumerate(rows):
        for b in blocks:
            for h in b.households:
                kids = []
                for k in h.kids:
                    kb = person_block.get(k)
                    if kb is not None and block_row[id(kb)] == r + 1 and kb not in kids:
                        kids.append(kb)
                if kids:
                    union_kids[h.id] = kids

    # Pull every block over the middle of its children, then re-pack each
    # row left to right so boxes never overlap. Rows float freely here;
    # the whole drawing is shifted inside the page margin afterwards.
    for _ in range(100):
        targets = {}
        for blocks in rows:
            for b in blocks:
                kids = [kb for h in b.households for kb in union_kids.get(h.id, ())]
                targets[id(b)] = (
                    sum(kb.center for kb in kids) / len(kids) if kids else b.center
                )
        moved = 0.0
        for blocks in rows:
            cursor = None
            for b in blocks:
                center = targets[id(b)]
                if cursor is not None:
                    center = max(center, cursor + b.width / 2)
                moved = max(moved, abs(center - b.center))
                b.x = center - b.width / 2
                cursor = center + b.width / 2 + x_gap
        if moved < 0.5:
            break

    shift = pad - min(b.x for blocks in rows for b in blocks)
    for blocks in rows:
        for b in blocks:
            b.x += shift

    rects = {}
    junctions = {}
    right = bottom = 0.0
    for r, blocks in enumerate(rows):
        top = row_y[r]
        height = row_h[r]
        cy = top + height / 2
        bottom = max(bottom, top + height)
        for b in blocks:
            x = b.x
            for i, p in enumerate(b.persons):
                w, h = sizes[p]
                rects[p] = (x, top + (height - h) / 2, w, h)
                right = max(right, x + w)
                x += w + h_gap
                if i < len(b.households):
                    junctions[b.households[i].id] = (x - h_gap / 2, cy)

    links_out = []
    for r, blocks in enumerate(rows):
        if r + 1 >= len(rows):
            break
        bus = (row_y[r] + row_h[r] + row_y[r + 1]) / 2
        for b in blocks:
            for h in b.households:
                kids = union_kids.get(h.id)
                if not kids:
                    continue
                box = set(h.kids)
                for kb in kids:
                    k = next(p for p in kb.persons if p in box)
                    kx, _, kw, _ = rects[k]
                    links_out.append((h.id, k, kx + kw / 2, bus))

    return {
        "rects": rects,
        "junctions": junctions,
        "links": links_out,
        "width": int(right + pad),
        "height": int(bottom + pad),
    }


def to_drawio(family, ancestor, style_path=None):
    """Returns the descending family tree as a draw.io (.drawio) document."""
    _check_spouses(family)

    style_cfg = load_style(style_path)
    rows = _drawio_rows(family, ancestor)
    layout = _layout_drawio(rows, style_cfg["layout"])
    rects = layout["rects"]
    junctions = layout["junctions"]
    width = str(layout["width"])
    height = str(layout["height"])
    title = _xml_escape(f"Descendants of {ancestor.name}", quote=True)

    out = [
        (
            '<mxfile host="app.diagrams.net" agent="genealogy" '
            'version="24.0.0" type="device">'
        ),
        f'  <diagram id="family-tree" name="{title}">',
        (
            f'    <mxGraphModel dx="{width}" dy="{height}" grid="1" gridSize="10" '
            'guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" '
            f'pageScale="1" pageWidth="{width}" pageHeight="{height}" '
            'math="0" shadow="0">'
        ),
        "      <root>",
        '        <mxCell id="0"/>',
        '        <mxCell id="1" parent="0"/>',
    ]

    box_cfg = style_cfg["box"]
    box_base = (
        f"rounded={int(box_cfg['rounded'])};whiteSpace=wrap;html=1;"
        f"arcSize={box_cfg['arc_size']};"
    )
    for blocks in rows:
        for b in blocks:
            for p in b.persons:
                x, y, w, h = rects[p]
                fill, stroke = _drawio_colors(p, box_cfg)
                style = (
                    f"{box_base}fillColor={fill};strokeColor={stroke};"
                    f"fontColor={box_cfg['font_color']};"
                    f"fontSize={box_cfg['font_size']};"
                )
                value = _xml_escape(_drawio_html(p), quote=True)
                out.append(
                    f'        <mxCell id="{p.dot_id}" value="{value}" '
                    f'style="{style}" vertex="1" parent="1">',
                )
                out.append(
                    f'          <mxGeometry x="{_fmt(x)}" y="{_fmt(y)}" '
                    f'width="{_fmt(w)}" height="{_fmt(h)}" as="geometry"/>',
                )
                out.append("        </mxCell>")

    junction_cfg = style_cfg["junction"]
    junction_style = (
        "ellipse;html=1;"
        f"fillColor={junction_cfg['fill']};strokeColor={junction_cfg['stroke']};"
        "aspect=fixed;"
    )
    half = junction_cfg["size"] / 2
    dot_size = _fmt(junction_cfg["size"])
    for hid in junctions:
        jx, jy = junctions[hid]
        out.append(
            f'        <mxCell id="h{hid}" value="" '
            f'style="{junction_style}" vertex="1" parent="1">',
        )
        out.append(
            f'          <mxGeometry x="{_fmt(jx - half)}" y="{_fmt(jy - half)}" '
            f'width="{dot_size}" height="{dot_size}" as="geometry"/>',
        )
        out.append("        </mxCell>")

    marriage_cfg = style_cfg["marriage"]
    marriage = (
        f"edgeStyle={marriage_cfg['edge_style']};html=1;"
        "endArrow=none;startArrow=none;"
        f"strokeColor={marriage_cfg['stroke']};"
        f"strokeWidth={_fmt(marriage_cfg['stroke_width'])};"
    )
    for blocks in rows:
        for b in blocks:
            for i, h in enumerate(b.households):
                left, right = b.persons[i], b.persons[i + 1]
                for suffix, person, ex in (("l", left, 1), ("r", right, 0)):
                    out.append(
                        f'        <mxCell id="e{h.id}_{suffix}" value="" '
                        f'style="{marriage}exitX={ex};exitY=0.5;exitDx=0;'
                        f"exitDy=0;entryX={1 - ex};entryY=0.5;entryDx=0;entryDy=0;"
                        f'" edge="1" parent="1" source="{person.dot_id}" '
                        f'target="h{h.id}">',
                    )
                    out.append('          <mxGeometry relative="1" as="geometry"/>')
                    out.append("        </mxCell>")

    descent_cfg = style_cfg["descent"]
    descent = (
        f"edgeStyle={descent_cfg['edge_style']};"
        f"rounded={int(descent_cfg['rounded'])};html=1;endArrow=none;"
        "startArrow=none;"
        f"strokeColor={descent_cfg['stroke']};"
        f"strokeWidth={_fmt(descent_cfg['stroke_width'])};"
        "exitX=0.5;exitY=1;exitDx=0;exitDy=0;"
        "entryX=0.5;entryY=0;entryDx=0;entryDy=0;"
    )
    for n, (hid, kid, kx, bus) in enumerate(layout["links"]):
        jx, _ = junctions[hid]
        out.append(
            f'        <mxCell id="e{hid}_k{n}" value="" style="{descent}" '
            f'edge="1" parent="1" source="h{hid}" target="{kid.dot_id}">',
        )
        out.append('          <mxGeometry relative="1" as="geometry">')
        out.append('            <Array as="points">')
        out.append(f'              <mxPoint x="{_fmt(jx)}" y="{_fmt(bus)}"/>')
        out.append(f'              <mxPoint x="{_fmt(kx)}" y="{_fmt(bus)}"/>')
        out.append("            </Array>")
        out.append("          </mxGeometry>")
        out.append("        </mxCell>")

    out.extend(
        [
            "      </root>",
            "    </mxGraphModel>",
            "  </diagram>",
            "</mxfile>",
        ],
    )
    return "\n".join(out) + "\n"
