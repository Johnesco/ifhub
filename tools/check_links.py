#!/usr/bin/env python3
"""Scan every link in site/games.json and site/cards.json; report 404s.

Two checks, answering two different questions:

--deployed  asks the live site, over HTTP. This is the one that catches a registry
            that has got ahead of what is actually published — the hub advertising a
            game whose repo was never pushed (#98, #101). Slower: one request per URL.
default     resolves each URL to a local file in the game's own repo via the
            workspaces.json scan and checks the working copy. Fast, and the right
            check while editing; it cannot see whether anything was published.

By default only reports. With --fix, removes broken URLs from games.json
and cards.json (only sourceUrl/walkthroughUrl/landingUrl — playUrl is never
removed, since a missing play.html is always a build problem, not a data
problem). --fix applies to the on-disk check only.

Usage:
    python tools/check_links.py
    python tools/check_links.py --deployed
    python tools/check_links.py --fix
    python tools/check_links.py --showroom [--deployed]   the showroom's registry (#163)
"""

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import paths
from lib.paths import SITE_DIR, HUB_ROOT, GH_ORG
import build_games


LIVE_HUB = ""     # --showroom sets this to the showroom's address


FIELDS = ("playUrl", "landingUrl", "sourceUrl", "walkthroughUrl", "testsUrl", "styleUrl")


def resolve_path(raw: str) -> Path:
    p = Path(raw)
    if not p.is_absolute():
        p = (HUB_ROOT / p).resolve()
    return p


def build_segment_index() -> dict[str, list[Path]]:
    """Map URL first-segment (e.g., 'zork1') to candidate deploy-dir paths.

    Uses the same workspace scanner build_games.py uses, so the resolver
    always matches what the build pipeline actually publishes.
    """
    idx: dict[str, list[Path]] = {}
    for name, path in build_games.discover_game_dirs().items():
        if not path.exists():
            continue
        idx.setdefault(name, [])
        if path not in idx[name]:
            idx[name].append(path)
    return idx


def resolve_local(url: str, seg_idx: dict[str, list[Path]]) -> tuple[Path | None, list[Path]]:
    """Return (existing_local_file, tried_paths). None if nothing exists."""
    game_path = paths.url_game_path(url)
    if not game_path:
        return None, []
    parts = game_path.split("/")
    segment = parts[0]
    rest = "/".join(parts[1:]) if len(parts) > 1 else ""
    repo_paths = seg_idx.get(segment, [])
    tried: list[Path] = []

    for repo_path in repo_paths:
        # Directory URL (trailing /) -> index.html
        target_rest = rest if rest else "index.html"
        if target_rest.endswith("/"):
            target_rest += "index.html"

        candidate = repo_path / target_rest
        tried.append(candidate)
        if candidate.exists():
            return candidate, tried
    return None, tried


def resolve_deployed(url: str, _seg_idx: dict[str, list[Path]] | None = None):
    """Ask the live site whether the URL resolves. Returns (url, tried) or (None, tried).

    The on-disk resolver answers a different question — whether the file exists in the
    working copy — and the registry getting ahead of what is actually published is the
    failure this catches (#98, #101).
    """
    if not paths.url_game_path(url):
        return None, []
    # registry addresses are relative to the hub's folder (#154)
    target = urllib.parse.urljoin(LIVE_HUB or f"https://{GH_ORG.lower()}.github.io/ifhub/", url)
    req = urllib.request.Request(target, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return (target if r.status < 400 else None), [target]
    except Exception:
        return None, [target]


def scan(data: list[dict], seg_idx: dict[str, list[Path]],
         label: str, resolve=resolve_local) -> list[tuple[str, str, str]]:
    """Return list of (game_id, field, url) for each broken link."""
    broken: list[tuple[str, str, str]] = []
    for entry in data:
        gid = entry.get("id", "?")
        for field in FIELDS:
            url = entry.get(field)
            if not url:
                continue
            found, _ = resolve(url, seg_idx)
            if found is None:
                broken.append((gid, field, url))
        for v in entry.get("versions", []) or []:
            vid = v.get("id", "?")
            url = v.get("playUrl")
            if not url:
                continue
            found, _ = resolve(url, seg_idx)
            if found is None:
                broken.append((f"{gid}/versions/{vid}", "playUrl", url))
    return broken


def fix(data: list[dict], seg_idx: dict[str, list[Path]]) -> int:
    """Remove broken sourceUrl/walkthroughUrl/landingUrl entries. Return count removed."""
    removed = 0
    removable_fields = ("sourceUrl", "walkthroughUrl", "landingUrl")
    for entry in data:
        for field in removable_fields:
            url = entry.get(field)
            if not url:
                continue
            found, _ = resolve_local(url, seg_idx)
            if found is None:
                del entry[field]
                removed += 1
    return removed


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan IF Hub URLs for broken links.")
    parser.add_argument("--fix", action="store_true",
                        help="Remove broken sourceUrl/walkthroughUrl/landingUrl entries")
    parser.add_argument("--deployed", action="store_true",
                        help="Check the live site over HTTP instead of the working copy "
                             "(slower; one request per URL). Catches a registry that is "
                             "ahead of what is actually published.")
    parser.add_argument("--showroom", action="store_true",
                        help="Check the showroom's registry instead of the workshop's: its "
                             "copies on disk, or with --deployed its live address (#163).")
    parser.add_argument("--tree", default="",
                        help="With --showroom: a trial tree written by showroom.py --tree, "
                             "in place of the gallery repo.")
    args = parser.parse_args()

    if args.showroom and args.fix:
        print("ERROR: the showroom's registry is rebuilt by showroom.py; it is not edited.", file=sys.stderr)
        sys.exit(2)

    if args.deployed and args.fix:
        print("ERROR: --fix works on the on-disk check only. A network blip is not a "
              "reason to delete a URL from the registry.", file=sys.stderr)
        sys.exit(2)

    resolve = resolve_deployed if args.deployed else resolve_local

    site_dir = SITE_DIR
    if args.showroom:
        global LIVE_HUB
        room = paths.showroom_config()
        if args.tree:
            room["repo"] = Path(args.tree).resolve()
        if room["repo"] is None:
            print("ERROR: workspaces.json has no showroom.repo.", file=sys.stderr)
            sys.exit(2)
        site_dir = room["repo"] / room["folder"]
        LIVE_HUB = room["address"]
        paths.use_layout("./", "../")
        print(f"Showroom: {LIVE_HUB if args.deployed else site_dir}")

    games_path = site_dir / "games.json"
    cards_path = site_dir / "cards.json"
    if not games_path.is_file():
        print(f"ERROR: no games.json in {site_dir}. Nothing has been snapshotted there yet.", file=sys.stderr)
        sys.exit(2)
    games = json.loads(games_path.read_text(encoding="utf-8"))
    cards = json.loads(cards_path.read_text(encoding="utf-8"))

    seg_idx = ({name: [path] for name, path in paths.scan_root(site_dir).items()}
               if args.showroom else build_segment_index())

    broken_games = scan(games, seg_idx, "games.json", resolve)
    broken_cards = scan(cards, seg_idx, "cards.json", resolve)

    print(f"games.json: {len(broken_games)} broken link(s)")
    for gid, field, url in broken_games:
        print(f"  {gid}: {field} -> {url}")

    print(f"cards.json: {len(broken_cards)} broken link(s)")
    for gid, field, url in broken_cards:
        print(f"  {gid}: {field} -> {url}")

    if args.fix:
        rg = fix(games, seg_idx)
        rc = fix(cards, seg_idx)
        if rg:
            games_path.write_text(json.dumps(games, indent=2, ensure_ascii=False) + "\n",
                                  encoding="utf-8")
        if rc:
            cards_path.write_text(json.dumps(cards, indent=2, ensure_ascii=False) + "\n",
                                  encoding="utf-8")
        print(f"\n--fix: removed {rg} URL(s) from games.json, {rc} from cards.json")
        print("Note: broken playUrl entries are never auto-fixed — they indicate missing builds.")
        if rg:
            print("Re-run 'python tools/build_games.py' to re-sync cards.json.")


if __name__ == "__main__":
    main()
