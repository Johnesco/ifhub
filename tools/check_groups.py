#!/usr/bin/env python3
"""Show how the games are grouped into cards, and say what is wrong with the grouping.

A group is every game that names the same key with `versionOf` in its ifhub.conf (#169).
build_games.py resolves the groups; this prints them and reports what would otherwise
go wrong without a word:

    problem   a group whose main game is not here (the card has no long text)
    problem   a game that names a group no other game here belongs to
    problem   two games in one group that both say versionPrimary = yes
    problem   members of one group that disagree on groupKind
    problem   two cards with the same title (a versionOf line is missing or misspelled)
    note      members of one group whose titles differ

Usage:
    python tools/check_groups.py                    the workshop (games with hub = yes)
    python tools/check_groups.py --all              every game folder, listed or not
    python tools/check_groups.py --showroom         what the showroom holds
    python tools/check_groups.py --showroom --tree <folder>   a trial tree

Exit code 1 when there is a problem. Reads only; changes nothing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import paths
from lib.output import banner, ok, warn
import build_games


def main() -> None:
    parser = argparse.ArgumentParser(description="Show the groups and report grouping problems.")
    parser.add_argument("--all", action="store_true",
                        help="Every game folder, not only the listed ones (hub = yes)")
    parser.add_argument("--showroom", action="store_true",
                        help="The games the showroom holds, instead of the workshop's")
    parser.add_argument("--tree", default="",
                        help="With --showroom: a trial tree written by showroom.py --tree")
    args = parser.parse_args()
    if args.tree and not args.showroom:
        parser.error("--tree goes with --showroom")

    if args.showroom:
        room = paths.showroom_config()
        if args.tree:
            room["repo"] = Path(args.tree).resolve()
        if not room.get("repo"):
            print("ERROR: workspaces.json has no showroom.repo.", file=sys.stderr)
            sys.exit(1)
        dirs = paths.scan_root(Path(room["repo"]) / room["folder"])
        where = "showroom"
    else:
        dirs = paths.discover_games()
        where = "every game folder" if args.all else "workshop"

    notes: list = []
    games, _cards = build_games.build_registry(dirs, listed_only=not (args.showroom or args.all),
                                               notes=notes)
    by_id = {g["id"]: g for g in games}
    groups = build_games.resolve_groups(by_id)

    banner(f"Groups ({where}: {len(games)} game(s))")
    for key in sorted(groups):
        grp = groups[key]
        if not grp["rest"]:
            continue
        print(f"  {grp['title']}  [{key}, {grp['kind']}]")
        for gid in grp["order"]:
            mark = "main" if gid == grp["main"] else "stand-in" if gid == grp["lead"] else ""
            print(f"      {gid:<28} {grp['labels'][gid]:<36} {mark}")
    grouped = sum(len(g["order"]) for g in groups.values() if g["rest"])
    print(f"  {grouped} game(s) in {sum(1 for g in groups.values() if g['rest'])} group(s); "
          f"{len(games) - grouped} on a card of their own")

    problems = [text for level, text in notes if level == "problem"]
    for level, text in notes:
        if level == "problem":
            warn(text)
        else:
            print(f"  note: {text}")
    if problems:
        sys.exit(1)
    ok("no grouping problems")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    main()
