"""Prepare the 200 homework orders and the resume lists for an interrupted group.

Standard library only. Writes only inside this homework3 folder.

  python prepare_orders.py split
      Write orders/all-200.csv and eight groups of 25 (orders/group-01.csv ... group-08.csv).

  python prepare_orders.py resume --group 2 --saved saved-group-02.txt
      Write orders/group-02-resume.csv with the group's orders that are NOT in the saved list.
      saved-group-02.txt holds one order ID per line: the IDs whose illustration.png
      was complete and readable when you cancelled the Job.

  python prepare_orders.py check --saved saved-group-02.txt --drawn drawn-group-02-resume.txt
      Compare the IDs the replacement Job actually drew (from its illustration timings)
      with the saved list. Prints the redraw count for homework Question 4.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Works from both layouts: inside the course tree (03-.../homework3) or beside it at the repo root.
_COURSE_ROOTS = [HERE.parents[1], HERE.parent]
SOURCE = next(
    (root / "01-consistent-media-generation-on-serverless-gpus" / "assets" / "kids.csv"
     for root in _COURSE_ROOTS
     if (root / "01-consistent-media-generation-on-serverless-gpus" / "assets" / "kids.csv").exists()),
    _COURSE_ROOTS[0] / "01-consistent-media-generation-on-serverless-gpus" / "assets" / "kids.csv",
)
ORDERS = HERE / "orders"
COLUMNS = ["id", "name", "age", "wishlist", "wish", "greeting", "prompt"]
GROUP_SIZE = 25
ORDER_COUNT = 200


def read_orders() -> list[dict[str, str]]:
    with SOURCE.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        header = reader.fieldnames or []
    missing = [column for column in COLUMNS if column not in header]
    if missing:
        raise SystemExit(f"{SOURCE} is missing columns: {missing}")
    if len(rows) != ORDER_COUNT:
        raise SystemExit(f"expected {ORDER_COUNT} orders, found {len(rows)}")
    ids = [row["id"] for row in rows]
    if len(set(ids)) != len(ids):
        raise SystemExit("order IDs are not unique")
    for row in rows:
        for column in ("wish", "greeting", "prompt"):
            if not row[column].strip():
                raise SystemExit(f"order {row['id']} has an empty {column}")
    return rows


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def read_ids(path: Path) -> set[str]:
    return {line.strip() for line in path.read_text(encoding="utf-8").split() if line.strip()}


def split() -> None:
    rows = read_orders()
    write_rows(ORDERS / "all-200.csv", rows)
    for start in range(0, len(rows), GROUP_SIZE):
        number = start // GROUP_SIZE + 1
        write_rows(ORDERS / f"group-{number:02d}.csv", rows[start : start + GROUP_SIZE])
    print(f"Wrote {len(rows)} orders to {ORDERS / 'all-200.csv'} and "
          f"{len(rows) // GROUP_SIZE} groups of {GROUP_SIZE} in {ORDERS}")


def resume(group: int, saved_file: Path) -> None:
    rows = read_orders()
    start = (group - 1) * GROUP_SIZE
    group_rows = rows[start : start + GROUP_SIZE]
    if not group_rows:
        raise SystemExit(f"group {group} does not exist")
    saved = read_ids(saved_file)
    unknown = saved - {row["id"] for row in group_rows}
    if unknown:
        raise SystemExit(f"saved IDs are not in group {group}: {sorted(unknown)}")
    remaining = [row for row in group_rows if row["id"] not in saved]
    output = ORDERS / f"group-{group:02d}-resume.csv"
    write_rows(output, remaining)
    print(f"Group {group}: {len(saved)} saved, {len(remaining)} to draw -> {output}")


def check(saved_file: Path, drawn_file: Path) -> None:
    saved = read_ids(saved_file)
    drawn = read_ids(drawn_file)
    redrawn = sorted(saved & drawn)
    print(f"Saved before interruption: {len(saved)}")
    print(f"Drawn by replacement Job:  {len(drawn)}")
    print(f"Redrawn saved pictures (homework Question 4): {len(redrawn)}")
    if redrawn:
        print("  " + ", ".join(redrawn))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("split")
    resume_parser = commands.add_parser("resume")
    resume_parser.add_argument("--group", type=int, required=True)
    resume_parser.add_argument("--saved", type=Path, required=True)
    check_parser = commands.add_parser("check")
    check_parser.add_argument("--saved", type=Path, required=True)
    check_parser.add_argument("--drawn", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "split":
        split()
    elif args.command == "resume":
        resume(args.group, args.saved)
    else:
        check(args.saved, args.drawn)


if __name__ == "__main__":
    main()
