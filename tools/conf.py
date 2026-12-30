#!/usr/bin/env python3
"""Change what a game's ifhub.conf says, and tell the hub.

    python tools/conf.py <game> --show
    python tools/conf.py <game>... --set description="A short line about the game"
    python tools/conf.py <game>... --add-tag demo --remove-tag puzzle
    python tools/conf.py <game>... --set title="New Title" --local

Edits the named lines of ifhub.conf and nothing else in the file, commits that file in
the game's repo, rebuilds site/games.json + site/cards.json once, and pushes the hub.
With --local nothing is pushed: the conf is changed and committed, and the registry is
rebuilt on disk.

The game itself is not rebuilt or republished. The conf commit is pushed only when it is
the repo's one unpushed commit, so a text change never publishes other work.

`hub` is not set here: listing is `ship.py <game> --list` / `--unlist`.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import output, paths
import build_games
import ship

# The lines people change by hand. Anything else is accepted with a warning, since a
# typo in a key would otherwise add a line nothing reads.
KNOWN_KEYS = {
    "title", "author", "description", "tags", "source", "sourceLabel", "sourceBrowser",
    "style", "walkthrough", "sound", "overlayLabel", "versionOf", "versionPrimary",
    "versionLabel", "versionPrimaryLabel", "versionOrder", "groupKind", "engine",
}


def write_fields(game_dir: Path, fields: dict[str, str]) -> list[str]:
    """Set these `key = value` lines in the game's ifhub.conf. Returns the keys that changed."""
    conf_path = game_dir / "ifhub.conf"
    raw = conf_path.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    before = build_games.parse_conf(conf_path)
    lines = text.splitlines()
    changed = []
    for key, value in fields.items():
        if before.get(key, "") == value:
            continue
        lines = ship.upsert_conf_field(lines, key, value)
        changed.append(key)
    if changed:
        new_text = "\n".join(lines) + "\n"
        conf_path.write_bytes((new_text.replace("\n", "\r\n") if crlf else new_text).encode("utf-8"))
    return changed


def show(game_dir: Path) -> None:
    conf = build_games.parse_conf(game_dir / "ifhub.conf")
    print(output.bold(game_dir.name))
    for key, value in conf.items():
        print(f"  {key} = {value}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Change lines of a game's ifhub.conf and update the hub.")
    parser.add_argument("games", nargs="+", metavar="game", help="Game folder name(s), or a path")
    parser.add_argument("--show", action="store_true", help="Print the conf and change nothing")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                        help="Set a line, e.g. --set title=\"Zork I\". Repeatable")
    parser.add_argument("--add-tag", action="append", default=[], metavar="TAG", help="Add a tag. Repeatable")
    parser.add_argument("--remove-tag", action="append", default=[], metavar="TAG", help="Remove a tag. Repeatable")
    parser.add_argument("--local", action="store_true", help="Do not push the game repo or the hub")
    args = parser.parse_args()

    game_dirs = [ship.resolve_game(g) for g in args.games]
    if args.show:
        for d in game_dirs:
            show(d)
        return

    fields: dict[str, str] = {}
    for item in args.set:
        if "=" not in item:
            parser.error(f"--set takes KEY=VALUE, got: {item}")
        key, value = item.split("=", 1)
        key, value = key.strip(), value.strip()
        if key == "hub":
            parser.error("listing is not set here: use ship.py <game> --list or --unlist")
        if key == "tags" and (args.add_tag or args.remove_tag):
            parser.error("use --set tags=... or --add-tag/--remove-tag, not both")
        if "\n" in value or "\r" in value:
            parser.error(f"{key}: a conf value is one line")
        if key not in KNOWN_KEYS:
            output.warn(f"`{key}` is not a line the hub reads; setting it anyway")
        fields[key] = value
    if not fields and not args.add_tag and not args.remove_tag:
        parser.error("nothing to change: use --set, --add-tag, --remove-tag or --show")

    changed_any = []
    for d in game_dirs:
        wanted = dict(fields)
        if args.add_tag or args.remove_tag:
            tags = build_games.parse_tags(build_games.parse_conf(d / "ifhub.conf").get("tags", ""))
            drop = {t.strip().lower() for t in args.remove_tag}
            tags = [t for t in tags if t.lower() not in drop]
            for t in args.add_tag:
                if t.strip() and t.strip().lower() not in {x.lower() for x in tags}:
                    tags.append(t.strip())
            wanted["tags"] = ", ".join(tags)
        changed = write_fields(d, wanted)
        if not changed:
            print(f"  {d.name}: already so")
            continue
        print(f"  {d.name}: set {', '.join(changed)}")
        ship.commit_conf(d, f"ifhub.conf: {', '.join(changed)}", args.local)
        changed_any.append(d.name)

    if not changed_any:
        print("Nothing changed.")
        return
    build_games.main()
    if args.local:
        output.skip("--local: hub registry rebuilt on disk only")
        return
    message = f"Update {', '.join(changed_any)} in the registry"
    if ship.run([sys.executable, paths.TOOLS_DIR / "push_hub.py", ", ".join(changed_any), "--message", message]):
        print(output.red("=== failed at push hub ==="))
        sys.exit(1)
    print(output.green("=== hub registry pushed ==="))


if __name__ == "__main__":
    main()
