import argparse
import sys

from genealogy import Family
from visualize import to_dot, to_drawio


def build_parser():
    """Returns the argument parser of the command line interface."""
    parser = argparse.ArgumentParser(
        description="Generates a family tree graph from a CSV file",
    )
    parser.add_argument(
        "-a",
        dest="ancestor",
        help="make the family tree from an ancestor (if "
        "omitted, the program will try to find an ancestor)",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("dot", "drawio"),
        help="output format: dot (Graphviz, default) or drawio "
        "(.drawio file; also implied when -o ends with .drawio)",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="OUTPUTFILE",
        help="write the diagram to this file instead of standard output",
    )
    parser.add_argument(
        "input",
        metavar="INPUTFILE",
        help="the CSV family file (see README.md)",
    )
    return parser


def main(argv=None):
    """Entry point of the command line interface."""
    args = build_parser().parse_args(argv)

    try:
        if not args.input.lower().endswith(".csv"):
            raise ValueError(f'"{args.input}": only .csv family files are supported')

        # Create and populate the family
        family = Family()
        with open(args.input, encoding="utf-8-sig", newline="") as f:
            family.populate_csv(f)

        # Find the ancestor from whom the tree is built
        if args.ancestor:
            ancestor = family.find_person(args.ancestor)
            if ancestor is None:
                raise ValueError(f'cannot find person "{args.ancestor}"')
        else:
            ancestor = family.find_first_ancestor()
            if ancestor is None:
                raise ValueError(f"no person found in {args.input}")

        # Build the whole diagram before writing anything, so an error never
        # leaves a half-written file.
        fmt = args.format
        if fmt is None:
            fmt = "drawio" if (args.output or "").lower().endswith(".drawio") else "dot"
        content = (
            to_drawio(family, ancestor) if fmt == "drawio" else to_dot(family, ancestor)
        )

        if args.output:
            with open(args.output, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
        else:
            sys.stdout.write(content)
    except (OSError, ValueError, TypeError) as exc:
        raise SystemExit(f"error: {exc}") from None


if __name__ == "__main__":
    main()
