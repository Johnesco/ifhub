#!/usr/bin/env python3
"""Where every game folder stands: listed or not, saved or not, live or not.

    python tools/status.py                 every game folder, from disk
    python tools/status.py --deployed      also ask GitHub and the live site (slower)
    python tools/status.py --json          the same rows as JSON, for another program
    python tools/status.py <game>...       only these games

Columns:
    listed      the hub lists it (hub = yes in ifhub.conf)
    branch      the branch checked out in the game's repo; "-" when the folder is not a repo
    changed     files changed or untracked in the folder (not committed)
    unpushed    commits the remote does not have; "-" when there is no remote
With --deployed:
    remote      "same" when the remote's branch is at the local commit, else "differs"
    live        "yes" when <org>.github.io/<game>/play.html answers

This reads and reports. It changes nothing.
"""

import argparse
import json
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import git, output, paths
import build_games


def git_out(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def local_row(name: str, game_dir: Path) -> dict:
    conf = build_games.parse_conf(game_dir / "ifhub.conf")
    row = {
        "id": name,
        "path": str(game_dir),
        "title": conf.get("title", name),
        "engine": conf.get("engine", ""),
        "tags": build_games.parse_tags(conf.get("tags", "")),
        "listed": build_games.as_bool(conf.get("hub")),
        "built": (game_dir / "play.html").exists(),
        "repo": git.is_repo_root(game_dir),
        "branch": None, "changed": None, "unpushed": None, "hasRemote": False,
    }
    if row["repo"]:
        row["branch"] = git.current_branch(game_dir)
        status = git.status(cwd=game_dir)
        row["changed"] = len(status.splitlines()) if status else 0
        row["hasRemote"] = git.has_remote(game_dir)
        if row["hasRemote"]:
            row["unpushed"] = git.ahead_count(game_dir) if git.has_upstream(game_dir) else None
    return row


def add_deployed(row: dict) -> dict:
    """Ask the remote and the live site. Network; one call each."""
    row["remote"] = None
    row["live"] = None
    game_dir = Path(row["path"])
    if row["hasRemote"] and row["branch"]:
        head = git_out(game_dir, "rev-parse", "HEAD")
        remote = git_out(game_dir, "ls-remote", "origin", f"refs/heads/{row['branch']}").split("\t")[0]
        row["remote"] = "missing" if not remote else ("same" if remote == head else "differs")
    url = f"https://{paths.GH_ORG.lower()}.github.io/{row['id']}/play.html"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as r:
            row["live"] = r.status < 400
    except Exception:
        row["live"] = False
    return row


def survey(names: list[str] | None = None, deployed: bool = False) -> list[dict]:
    dirs = build_games.discover_game_dirs()
    if names:
        missing = [n for n in names if n not in dirs]
        if missing:
            print(f"ERROR: not a game folder under any workspace root: {', '.join(missing)}", file=sys.stderr)
            sys.exit(1)
        dirs = {n: dirs[n] for n in names}
    rows = [local_row(name, d) for name, d in sorted(dirs.items())]
    if deployed:
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(add_deployed, rows))
    return rows


def cell(value, yes="yes", no="no", none="-") -> str:
    if value is None:
        return none
    if value is True:
        return yes
    if value is False:
        return no
    return str(value)


def needs_attention(row: dict) -> bool:
    return bool(row["changed"]) or bool(row["unpushed"]) or row.get("remote") == "differs" \
        or (row["listed"] and row.get("live") is False)


def print_table(rows: list[dict], deployed: bool) -> None:
    heads = ["game", "engine", "listed", "branch", "changed", "unpushed"] + (["remote", "live"] if deployed else [])
    table = []
    for r in rows:
        line = [r["id"], r["engine"], cell(r["listed"]), cell(r["branch"]),
                cell(r["changed"]), cell(r["unpushed"])]
        if deployed:
            line += [cell(r["remote"]), cell(r["live"])]
        table.append((line, needs_attention(r)))
    widths = [max(len(h), *(len(line[i]) for line, _ in table)) for i, h in enumerate(heads)]
    print(output.bold("  ".join(h.ljust(w) for h, w in zip(heads, widths))))
    for line, flag in table:
        text = "  ".join(c.ljust(w) for c, w in zip(line, widths)).rstrip()
        print(output.yellow(text) if flag else text)
    listed = sum(1 for r in rows if r["listed"])
    flagged = sum(1 for _, flag in table if flag)
    print(f"\n{len(rows)} game folder(s), {listed} listed, {flagged} needing attention"
          + (" (highlighted)" if flagged else ""))


def main() -> None:
    parser = argparse.ArgumentParser(description="Report where every game folder stands.")
    parser.add_argument("games", nargs="*", metavar="game", help="Only these games (default: all)")
    parser.add_argument("--deployed", action="store_true", help="Also check the remote and the live site")
    parser.add_argument("--json", action="store_true", help="Print JSON")
    args = parser.parse_args()

    rows = survey(args.games, args.deployed)
    if args.json:
        json.dump(rows, sys.stdout, indent=2)
        print()
        return
    print_table(rows, args.deployed)


if __name__ == "__main__":
    main()
