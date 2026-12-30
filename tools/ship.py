#!/usr/bin/env python3
"""Ship a game folder to IF Hub.

IF Hub is receive-only: it does not build or test games. A game is built in its
engine workspace (text-games/<engine>/tools/build.py) and then shipped here.

Usage:
    python tools/ship.py <game> [--local] [--refresh-pages] [--wait] [--message "commit message"]
    python tools/ship.py <game> --clean-wrappers [--local]
    python tools/ship.py <game> [<game> ...] --list   [--local]
    python tools/ship.py <game> [<game> ...] --unlist [--local]
    python tools/ship.py --status

<game> is the folder name of a game under one of the workspaces.json roots, or a path.

The contract (what the folder must contain):
    ifhub.conf      engine, title (plus description, tags, source, walkthrough, sound...)
    play.html       a self-contained web player, with any libs it needs (lib/parchment/, ...)
Optional, picked up when present (the hub renders these itself):
    <source>        the raw file named by `source =` in ifhub.conf (highlighted in the source pane;
                    or set sourceBrowser = yes and ship your own source.html)
    walkthrough.txt, walkthrough_output.txt, walkthrough-guide.txt   at the game root
    tests.html      a test report page; the hub shows a Tests tab when it exists
    <style>         the stylesheet named by `style =` in ifhub.conf (a mood overlay, an author
                    stylesheet); the hub shows it in a CSS tab, highlighted like source

Steps:
    1. verify the contract
    2. write the game's landing page (index.html) when missing
       (--refresh-pages rewrites it from the current template)
    3. publish the folder to <org>.github.io/<game>/                   (skipped with --local)
    4. register: rebuild site/games.json + site/cards.json
    5. commit and push the hub registry                                (skipped with --local)

Publishing comes before registering on purpose. The registry is what puts a card on
the live hub, so it is not written until the game is actually online; a failed publish
leaves the hub untouched rather than advertising a URL that 404s (#101, #98).
With --local the registry is rebuilt on disk at step 3 and nothing is published.

Publishing and listing are separate (#156). Shipping puts a game online at its own
address, <org>.github.io/<game>/play.html, and never changes whether the hub lists it.
The hub lists a game when its ifhub.conf says `hub = yes`; with `hub = no`, or no line,
the hub does not know the game and it plays only at its own address.

--list and --unlist change that line and nothing else: `yes` and `no`. They take one
game or several, rebuild the registry once and push the hub (unless --local). Nothing is
rebuilt or republished. --list refuses a game that is not online. The changed ifhub.conf
is committed in the game's repo; it is pushed only when that is the repo's one unpushed
commit, so a visibility change never publishes other work.
--status prints every game folder and whether the hub lists it (tools/status.py says more).
--wait, after a ship, waits for the game's and the hub's Pages deploys and checks the live
addresses (tools/wait_live.py), so "shipped" means online and not only pushed.
--clean-wrappers deletes source.html / walkthrough.html that an older hub generated into the
folder (source.html is kept when the conf says sourceBrowser = yes), then continues shipping.
"""

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import git, output, paths
import build_games
import check_drift
import check_links
import publish


def resolve_game(arg: str) -> Path:
    p = Path(arg)
    if (p / "ifhub.conf").exists():
        return p.resolve()
    dirs = build_games.discover_game_dirs()
    if arg in dirs:
        return dirs[arg]
    print(f"ERROR: '{arg}' is not a game folder and is not under any workspace root.", file=sys.stderr)
    print("  Roots come from workspaces.json; a game folder needs an ifhub.conf.", file=sys.stderr)
    sys.exit(1)


def verify_contract(game_dir: Path) -> tuple[dict, list[str]]:
    problems: list[str] = []
    conf_path = game_dir / "ifhub.conf"
    conf = build_games.parse_conf(conf_path) if conf_path.exists() else {}
    if not conf_path.exists():
        problems.append("ifhub.conf is missing")
    else:
        for key in ("engine", "title"):
            if not conf.get(key):
                problems.append(f"ifhub.conf has no `{key} =` line")
    if not (game_dir / "play.html").exists():
        problems.append("play.html is missing: build the game in its workspace first")
    src = conf.get("source")
    if src and not (game_dir / src).exists():
        problems.append(f"ifhub.conf names `source = {src}` but that file does not exist")
    sty = conf.get("style")
    if sty and not (game_dir / sty).exists():
        problems.append(f"ifhub.conf names `style = {sty}` but that file does not exist")
    return conf, problems


def run(cmd: list) -> int:
    return subprocess.run([str(c) for c in cmd]).returncode


def generate_landing(game_dir: Path, conf: dict, refresh: bool) -> None:
    """index.html is the only file the hub writes into a game folder."""
    if not refresh and (game_dir / "index.html").exists():
        print("  index.html: present")
        return
    reps = check_drift.landing_replacements(game_dir.name, conf)
    cmd = [sys.executable, paths.WEB_DIR / "generate_pages.py",
           "--title", reps["__TITLE__"], "--meta", reps["__META__"],
           "--description", reps["__DESCRIPTION__"],
           "--id", reps["__ID__"], "--out", game_dir]
    if refresh:
        cmd.append("--force")
    if run(cmd):
        raise RuntimeError("generate_pages.py failed")


def stale_wrappers(game_dir: Path, conf: dict) -> list[Path]:
    """Pages an older hub generated into the folder; the hub renders these views itself now."""
    stale = []
    if (game_dir / "walkthrough.html").exists():
        stale.append(game_dir / "walkthrough.html")
    if (game_dir / "source.html").exists() and not build_games.as_bool(conf.get("sourceBrowser")):
        stale.append(game_dir / "source.html")
    return stale


def upsert_conf_field(lines: list[str], key: str, value: str) -> list[str]:
    """Set `key = value` in ifhub.conf lines (before any [section]); append if absent."""
    out: list[str] = []
    found = False
    in_section = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_section = True
        if not in_section and not found and "=" in line and line.split("=", 1)[0].strip() == key:
            out.append(f"{key} = {value}")
            found = True
            continue
        out.append(line)
    if not found:
        insert_at = next((i for i, l in enumerate(out) if l.strip().startswith("[")), len(out))
        out.insert(insert_at, f"{key} = {value}")
    return out


def set_hub_flag(game_dir: Path, value: str) -> None:
    """Write `hub = yes|no` into the game's ifhub.conf, preserving everything else."""
    conf_path = game_dir / "ifhub.conf"
    text = conf_path.read_text(encoding="utf-8")
    lines = upsert_conf_field(text.splitlines(), "hub", value)
    new_text = "\n".join(lines)
    if text.endswith("\n") or not new_text.endswith("\n"):
        new_text += "\n" if not new_text.endswith("\n") else ""
    if new_text != text:
        conf_path.write_text(new_text, encoding="utf-8")
        print(f"  ifhub.conf: set hub = {value}")


def commit_conf(game_dir: Path, message: str, local: bool) -> None:
    """Commit a changed ifhub.conf in the game's repo, and nothing else in the folder.

    Pushing a game repo publishes it, so the commit is pushed only when it is the one
    unpushed commit; other unpushed work waits for the next ship.
    """
    if not git.is_repo_root(game_dir):
        return
    if "ifhub.conf" not in git.status(cwd=game_dir):
        return
    rc = subprocess.run(["git", "commit", "-q", "-m", f"{message}{publish.COAUTHOR}", "--", "ifhub.conf"],
                        cwd=game_dir).returncode
    if rc:
        output.warn(f"{game_dir.name}: could not commit ifhub.conf; it is changed on disk")
        return
    if local or not git.has_remote(game_dir):
        return
    if git.ahead_count(game_dir) == 1:
        if git.push(cwd=game_dir):
            output.warn(f"{game_dir.name}: ifhub.conf committed but not pushed")
    else:
        output.skip(f"{game_dir.name}: ifhub.conf committed; not pushed, the repo has other unpushed commits")


def is_online(name: str) -> bool:
    found, _ = check_links.resolve_deployed(paths.game_url(name, "play.html"))
    return found is not None


def set_visibility(game_dirs: list[Path], value: str, local: bool) -> None:
    """--list / --unlist: change `hub =` for these games, rebuild the registry once, push the hub."""
    verb = "list" if value == "yes" else "unlist"
    print(output.bold(f"=== {verb} {', '.join(d.name for d in game_dirs)} ==="))
    if value == "yes":
        problems = []
        for d in game_dirs:
            _, contract = verify_contract(d)
            problems += [f"{d.name}: {p}" for p in contract]
            if not contract and not local and not is_online(d.name):
                problems.append(f"{d.name}: not online yet; ship it first (python tools/ship.py {d.name})")
        if problems:
            for p in problems:
                output.fail(p)
            print(output.red("=== nothing was changed ==="))
            sys.exit(1)
    for d in game_dirs:
        set_hub_flag(d, value)
        commit_conf(d, f"{'List' if value == 'yes' else 'Unlist'} on IF Hub", local)
    build_games.main()
    if local:
        output.skip("--local: hub registry rebuilt on disk only")
        return
    names = ", ".join(d.name for d in game_dirs)
    if run([sys.executable, paths.TOOLS_DIR / "push_hub.py", names,
            "--message", f"{'List' if value == 'yes' else 'Unlist'} {names} in IF Hub"]):
        print(output.red(f"=== {verb} failed at push hub ==="))
        sys.exit(1)
    for d in game_dirs:
        if value == "yes":
            print(output.green(f"  {d.name}: listed in the library"))
        else:
            print(output.green(f"  {d.name}: not listed; if published it still plays at "
                               f"https://{paths.GH_ORG.lower()}.github.io/{d.name}/play.html"))


def print_status() -> None:
    """Every game folder and whether the hub lists it."""
    groups: dict[str, list[str]] = {"listed": [], "not listed": []}
    for name, game_dir in sorted(build_games.discover_game_dirs().items()):
        conf = build_games.parse_conf(game_dir / "ifhub.conf")
        groups["listed" if build_games.as_bool(conf.get("hub")) else "not listed"].append(name)
    notes = {"listed": "hub = yes: in the library",
             "not listed": "the hub does not know it; a published game plays at its own address"}
    for state, names in groups.items():
        print(output.bold(f"{state} ({len(names)}): {notes[state]}"))
        for n in names:
            print(f"  {n}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ship a built game folder to IF Hub.")
    parser.add_argument("games", nargs="*", metavar="game",
                        help="Game folder name (under a workspaces.json root) or a path; "
                             "--list and --unlist take several")
    parser.add_argument("--local", action="store_true", help="Register only; do not publish or push")
    parser.add_argument("--refresh-pages", action="store_true",
                        help="Regenerate index.html from the current template")
    parser.add_argument("--message", default="", help="Commit message for the game repo")
    parser.add_argument("--list", action="store_true", dest="list_games",
                        help="Set hub = yes: show the game(s) in the library. Nothing is republished")
    parser.add_argument("--unlist", action="store_true",
                        help="Set hub = no: take the game(s) out of the hub; a published game still plays at its own address")
    parser.add_argument("--status", action="store_true",
                        help="Print which games the hub lists")
    parser.add_argument("--wait", action="store_true",
                        help="After shipping, wait for the Pages deploys and check the live addresses")
    parser.add_argument("--clean-wrappers", action="store_true",
                        help="Delete source.html / walkthrough.html left behind by the old hub-generated pages")
    args = parser.parse_args()

    if args.status:
        print_status()
        return
    if not args.games:
        parser.error("name a game (or use --status)")
    if args.list_games and args.unlist:
        parser.error("--list and --unlist cannot be combined")
    if args.list_games or args.unlist:
        set_visibility([resolve_game(g) for g in args.games], "yes" if args.list_games else "no", args.local)
        return
    if len(args.games) > 1:
        parser.error("ship one game at a time; only --list and --unlist take several")

    game_dir = resolve_game(args.games[0])
    name = game_dir.name

    print(output.bold(f"=== ship {name} ==="))

    print(output.bold("1. contract"))
    conf, problems = verify_contract(game_dir)
    if problems:
        for p in problems:
            output.fail(p)
        print("\nSee the docstring of this script (or docs/publishing.md) for what a game folder needs.")
        sys.exit(1)
    output.ok(f"{conf['engine']} game '{conf['title']}' at {game_dir}")
    # The workflow brings itself current on every publish; the landing page does not.
    if check_drift.landing_state(game_dir, conf) == "stale":
        output.warn("index.html is from an older landing template; --refresh-pages rewrites it")
    if not (game_dir / "walkthrough.txt").exists() and list(game_dir.glob("tests/*/walkthrough.txt")):
        output.warn("walkthrough.txt exists under tests/ but not at the game root; the hub only reads the root")
    stale = stale_wrappers(game_dir, conf)
    if stale and args.clean_wrappers:
        for f in stale:
            f.unlink()
            print(f"  removed stale {f.name}")
    elif stale:
        output.warn("old generated " + ", ".join(f.name for f in stale) + " present; the hub renders these now. Remove with --clean-wrappers")

    try:
        print(output.bold("2. landing page"))
        generate_landing(game_dir, conf, args.refresh_pages)
        listed = build_games.as_bool(conf.get("hub"))
    except RuntimeError as e:
        print(output.red(f"=== ship failed: {e} ==="))
        sys.exit(1)

    if args.local:
        print(output.bold("3. register"))
        build_games.main()
        print()
        output.skip("--local: not publishing. The on-disk registry is rebuilt" + ("." if listed else "; the game is not listed (--list)."))
        print(f"  Preview:  python tools/serve.py, then http://127.0.0.1:8892/ifhub/app.html?game={name}")
        return

    # Publish before registering. The registry is what puts a card on the live hub, so
    # it must not be written until the game is actually online — otherwise a failed
    # publish leaves the hub advertising a 404 (#101, #98).
    print(output.bold("3. publish"))
    cmd = [sys.executable, paths.TOOLS_DIR / "publish.py", name]
    if args.message:
        cmd.append(args.message)
    if run(cmd):
        print(output.red("=== ship failed at publish ==="))
        output.fail("the hub registry was not written, so nothing on the live hub points at this game")
        sys.exit(1)

    print(output.bold("4. register"))
    build_games.main()

    print(output.bold("5. push hub"))
    if run([sys.executable, paths.TOOLS_DIR / "push_hub.py", name]):
        print(output.red("=== ship failed at push hub ==="))
        sys.exit(1)

    print()
    print(output.green(output.bold("=== shipped ===")))
    print(f"  Game:  https://{paths.GH_ORG.lower()}.github.io/{name}/play.html")
    if listed:
        print(f"  Hub:   https://{paths.GH_ORG.lower()}.github.io/ifhub/app.html?game={name}")
    print("  (Pages redeploys take a minute or two)")
    if not listed:
        print("  Not listed: it plays at the address above and the hub does not show it.")
        print(f"  List it:  python tools/ship.py {name} --list")
    if args.wait:
        print(output.bold("6. wait for live"))
        if run([sys.executable, paths.TOOLS_DIR / "wait_live.py", name, "--hub"]):
            print(output.red("=== pushed, but not confirmed live ==="))
            sys.exit(1)


if __name__ == "__main__":
    main()
