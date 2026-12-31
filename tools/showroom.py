#!/usr/bin/env python3
"""Snapshot IF Hub and its games into the showroom (#163).

The workshop (johnesco.github.io) shows whatever was last pushed. The showroom
(the `showroom` block of workspaces.json: a folder of the gallery repo) shows only
what this command copied into it. Nothing else writes there.

Usage:
    python tools/showroom.py <game>...            copy each game, as committed now, with its card
    python tools/showroom.py --hub                copy the hub's own pages (library, player, themes)
    python tools/showroom.py <game>... --remove   take the card and the copy out
    python tools/showroom.py --status             per game: in the showroom or not, and whether it matches
    ... --dry-run                                 say what would change; write nothing
    ... --tree <folder>                           use this folder in place of the gallery repo: files are
                                                  written, nothing is committed or pushed (a local trial;
                                                  serve it with `python tools/serve.py --tree <folder>`)

What is copied
    A game: the files its Pages workflow publishes (web/*, lib, assets, audio, sfx, src,
    and the root's html, txt, ni, ink, json, bas, js, css, rez and story files), plus
    ifhub.conf, read from the game repo's HEAD commit. Uncommitted work is never copied.
    Its index.html is not copied: the showroom writes a one-line page there that opens
    the game in the hub's player.
    The hub: site/ at the hub repo's HEAD, without games.json and cards.json.

Only what changed is written. A file whose content is already in the showroom is left
alone, so a group's members are separate snapshots and an unchanged game costs nothing.

The showroom has its own games.json and cards.json, built from the copies. A game is
listed there because its folder is there; `hub =` is not read. showroom.json records
the commit each copy came from.

The snapshot stops, having written nothing, when a file it would copy contains a
johnesco.github.io address.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import paths, web
from lib.output import banner, ok, warn
import build_games

FORBIDDEN = b"johnesco.github.io"

# The file set of a game's Pages workflow (publish.py WORKFLOW_CONTENT), as rules.
GAME_FOLDERS = ("lib", "assets", "audio", "sfx", "src")
GAME_ROOT_EXTS = (".html", ".txt", ".ni", ".ink", ".json", ".bas", ".js", ".css", ".rez", ".story")
GAME_ROOT_EXTRA = ("ifhub.conf",)          # the showroom's registry is built from the copy

# Files in the hub's folder that this command writes itself.
REGISTRY_FILES = ("games.json", "cards.json")
MANIFEST = "showroom.json"
ATTRIBUTES = ".gitattributes"
ATTRIBUTES_TEXT = "# Copies are stored byte for byte, so a copy can be compared with its source.\n* -text\n"
GENERATED = (*REGISTRY_FILES, MANIFEST, ATTRIBUTES)

_coauthor = os.environ.get("IFHUB_COAUTHOR", "").strip()
COAUTHOR = f"\n\nCo-Authored-By: {_coauthor}" if _coauthor else ""


class Stop(Exception):
    """A reason the snapshot cannot go ahead. Nothing has been written when it is raised."""


# ── git, read-only ──────────────────────────────────────────────────────────

def git(cwd: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode != 0:
        raise Stop(f"git {' '.join(args)} failed in {cwd}: {r.stderr.strip()}")
    return r.stdout.strip()


def head_files(repo: Path, under: str = "") -> dict[str, str]:
    """path -> blob id for every file committed at HEAD (optionally under one folder)."""
    args = ["ls-tree", "-r", "-z", "HEAD"] + ([under] if under else [])
    r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True)
    if r.returncode != 0:
        raise Stop(f"cannot read the HEAD commit of {repo}: {r.stderr.decode(errors='replace').strip()}")
    files: dict[str, str] = {}
    for record in r.stdout.split(b"\0"):
        if not record:
            continue
        meta, path = record.split(b"\t", 1)
        mode, kind, sha = meta.decode().split()
        if kind == "blob" and mode != "120000":      # no links, no submodules
            files[path.decode("utf-8")] = sha
    return files


def read_blobs(repo: Path, shas: list[str]) -> dict[str, bytes]:
    """Blob id -> bytes, as committed (no line-ending conversion)."""
    if not shas:
        return {}
    r = subprocess.run(["git", "cat-file", "--batch"], cwd=str(repo),
                       input=("\n".join(shas) + "\n").encode(), capture_output=True)
    if r.returncode != 0:
        raise Stop(f"cannot read files from {repo}: {r.stderr.decode(errors='replace').strip()}")
    out, pos, blobs = r.stdout, 0, {}
    for sha in shas:
        end = out.index(b"\n", pos)
        header = out[pos:end].split()
        size = int(header[2])
        blobs[sha] = out[end + 1:end + 1 + size]
        pos = end + 1 + size + 1
    return blobs


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def commit_of(repo: Path) -> dict:
    return {"commit": git(repo, "rev-parse", "--short", "HEAD"),
            "date": git(repo, "log", "-1", "--format=%cs", "HEAD")}


# ── what a snapshot holds ───────────────────────────────────────────────────

class Wanted:
    """The files one folder of the showroom should hold: path -> blob id, or bytes for a generated file."""

    def __init__(self, repo: Path | None = None):
        self.repo = repo
        self.blobs: dict[str, str] = {}
        self.made: dict[str, bytes] = {}

    def ids(self) -> dict[str, str]:
        return {**self.blobs, **{p: blob_id(d) for p, d in self.made.items()}}

    def contents(self, only: list[str]) -> dict[str, bytes]:
        fetched = read_blobs(self.repo, sorted({self.blobs[p] for p in only if p in self.blobs})) if self.repo else {}
        return {p: (self.made[p] if p in self.made else fetched[self.blobs[p]]) for p in only}


def game_files(game_id: str, repo: Path) -> Wanted:
    """A game's web files at HEAD, laid out as its Pages workflow lays them out."""
    if not (repo / ".git").exists():
        raise Stop(f"{game_id}: {repo} is not a git repo; the showroom copies committed files only.")
    committed = head_files(repo)
    wanted = Wanted(repo)
    for path, sha in committed.items():                 # web/* first: the workflow copies it first
        if path.startswith("web/") and not path.split("/")[1].startswith("."):
            wanted.blobs[path[4:]] = sha
    for path, sha in committed.items():
        top, _, rest = path.partition("/")
        if rest:
            if top in GAME_FOLDERS:
                wanted.blobs[path] = sha
        elif path in GAME_ROOT_EXTRA or (path.lower().endswith(GAME_ROOT_EXTS) and not path.startswith(".")):
            wanted.blobs[path] = sha
    for required in ("ifhub.conf", "play.html"):
        if required not in wanted.blobs:
            raise Stop(f"{game_id}: {required} is not committed in {repo}. Build and commit the game first.")
    conf = build_games.parse_conf_text(read_blobs(repo, [wanted.blobs["ifhub.conf"]])[wanted.blobs["ifhub.conf"]]
                                       .decode("utf-8"))
    wanted.blobs.pop("index.html", None)
    wanted.made["index.html"] = web.forward_page(game_id, conf.get("title", game_id)).encode("utf-8")
    return wanted


def hub_files() -> Wanted:
    """The hub's own pages: site/ at the hub repo's HEAD, minus the registry."""
    wanted = Wanted(paths.HUB_ROOT)
    for path, sha in head_files(paths.HUB_ROOT, "site").items():
        rel = path[len("site/"):]
        if rel not in GENERATED:
            wanted.blobs[rel] = sha
    return wanted


def on_disk(folder: Path, skip_top: set[str] = frozenset()) -> dict[str, str]:
    """path -> blob id for the files under a folder now."""
    found: dict[str, str] = {}
    if not folder.is_dir():
        return found
    for path in folder.rglob("*"):
        rel = path.relative_to(folder).as_posix()
        if path.is_file() and rel.split("/")[0] not in skip_top:
            found[rel] = blob_id(path.read_bytes())
    return found


class Change:
    """What one folder needs: files to write (with their bytes) and files to delete."""

    def __init__(self, label: str, folder: Path, wanted: Wanted | None, skip_top: set[str] = frozenset()):
        self.label, self.folder = label, folder
        have = on_disk(folder, skip_top)
        want = wanted.ids() if wanted else {}
        self.added = sorted(p for p in want if p not in have)
        self.changed = sorted(p for p in want if p in have and have[p] != want[p])
        self.deleted = sorted(p for p in have if p not in want)
        self.same = len(want) - len(self.added) - len(self.changed)
        self.data = wanted.contents(self.added + self.changed) if wanted else {}
        # every file that will be in the folder is checked, not only the ones written now
        self.forbidden = sorted(p for p, d in self.data.items() if FORBIDDEN in d.lower())
        self.forbidden += sorted(p for p in want if p in have and have[p] == want[p]
                                 and FORBIDDEN in (folder / p).read_bytes().lower())

    @property
    def empty(self) -> bool:
        return not (self.added or self.changed or self.deleted)

    def report(self, limit: int = 12) -> None:
        size = sum(len(d) for d in self.data.values())
        print(f"  {self.label}: {len(self.added)} new, {len(self.changed)} changed, "
              f"{len(self.deleted)} removed, {self.same} already there"
              + (f"  ({size / 1024:.0f} KB to write)" if size else ""))
        lines = [f"+ {p}" for p in self.added] + [f"~ {p}" for p in self.changed] + [f"- {p}" for p in self.deleted]
        for line in lines[:limit]:
            print(f"      {line}")
        if len(lines) > limit:
            print(f"      ... and {len(lines) - limit} more")

    def apply(self) -> None:
        for rel, data in self.data.items():
            target = self.folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        for rel in self.deleted:
            (self.folder / rel).unlink()
        if self.folder.is_dir():
            for sub in sorted((p for p in self.folder.rglob("*") if p.is_dir()), reverse=True):
                if not any(sub.iterdir()):
                    sub.rmdir()
            if not any(self.folder.iterdir()):
                self.folder.rmdir()


# ── the showroom tree ───────────────────────────────────────────────────────

class Showroom:
    def __init__(self, tree: str | None):
        conf = paths.showroom_config()
        self.trial = bool(tree)
        self.repo = Path(tree).resolve() if tree else conf["repo"]
        if self.repo is None:
            raise Stop("workspaces.json has no showroom.repo, and no --tree was given.")
        self.hub = self.repo / conf["folder"]
        self.folder_name = conf["folder"]
        self.address = conf["address"]
        paths.use_layout("./", "../")

    def games(self) -> dict[str, Path]:
        return paths.scan_root(self.hub)

    def manifest(self) -> dict:
        try:
            data = json.loads((self.hub / MANIFEST).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        return {"hub": data.get("hub"), "games": dict(data.get("games") or {})}

    def write_registry(self, manifest: dict) -> None:
        """Rebuild games.json and cards.json from the copies, and record where each came from."""
        self.hub.mkdir(parents=True, exist_ok=True)
        present = self.games()
        manifest["games"] = {g: manifest["games"][g] for g in sorted(manifest["games"]) if g in present}
        notes: list = []
        games, cards = build_games.build_registry(present, listed_only=False, notes=notes)
        texts = {"games.json": build_games.registry_text(games),
                 "cards.json": build_games.registry_text(cards),
                 MANIFEST: build_games.registry_text(manifest),
                 ATTRIBUTES: ATTRIBUTES_TEXT}
        for name, text in texts.items():
            data = text.encode("utf-8")
            target = self.hub / name
            if not target.is_file() or target.read_bytes() != data:
                target.write_bytes(data)
        print(f"  registry: {len(games)} game(s), {len(cards)} card(s)")
        for level, text in notes:
            if level == "problem":
                warn(text)

    # the gallery repo: checked before a real run, committed and pushed after it

    def require_ready(self) -> None:
        if not (self.repo / ".git").exists():
            raise Stop(f"{self.repo} is not a git repo. Clone the gallery repo there, or use --tree for a trial.")
        pending = git(self.repo, "status", "--porcelain", "--", self.folder_name)
        if pending:
            raise Stop(f"{self.repo} has uncommitted changes under {self.folder_name}/; "
                       f"commit or discard them first:\n{pending}")
        git(self.repo, "fetch", "--quiet", "origin")
        default = git(self.repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").split("/", 1)[1]
        branch = git(self.repo, "rev-parse", "--abbrev-ref", "HEAD")
        if branch != default:
            raise Stop(f"{self.repo} is on '{branch}'; the site is served from '{default}'.")
        if git(self.repo, "rev-list", "--count", f"HEAD..origin/{default}") != "0":
            raise Stop(f"{self.repo} is behind origin/{default}; pull first.")

    def publish(self, message: str) -> None:
        git(self.repo, "add", "--", self.folder_name)
        if not git(self.repo, "status", "--porcelain", "--", self.folder_name):
            print("  Nothing changed in the showroom; nothing to commit.")
            return
        git(self.repo, "commit", "-m", message + COAUTHOR, "--", self.folder_name)
        git(self.repo, "push")
        ok(f"pushed: {message}")
        if self.address:
            print(f"  It is live at {self.address} once Pages has deployed (about a minute).")


def require_hub_published() -> None:
    """A real --hub copies what master has, so the two hubs cannot drift apart unnoticed."""
    if git(paths.HUB_ROOT, "status", "--porcelain", "--", "site"):
        raise Stop("the hub has uncommitted changes under site/. Commit them first (or use --dry-run).")
    git(paths.HUB_ROOT, "fetch", "--quiet", "origin")
    if git(paths.HUB_ROOT, "rev-parse", "HEAD") != git(paths.HUB_ROOT, "rev-parse", "origin/master"):
        raise Stop("the hub's checkout is not at origin/master. The showroom takes the hub's pages "
                   "from master: check it out and pull (or use --dry-run or --tree for a trial).")


def resolve_games(names: list[str]) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for name in names:
        folder = paths.project_dir(name)
        if folder is None:
            raise Stop(f"'{name}' is not a game folder under any workspace root (see workspaces.json).")
        found[folder.name] = folder
    return found


# ── commands ────────────────────────────────────────────────────────────────

def snapshot(room: Showroom, names: list[str], hub: bool, remove: bool, dry_run: bool) -> None:
    manifest = room.manifest()
    changes: list[Change] = []
    notes: list[str] = []
    in_room = room.games()

    if remove:
        for name in names:
            if name not in in_room:
                raise Stop(f"{name} is not in the showroom.")
            changes.append(Change(name, room.hub / name, None))
            manifest["games"].pop(name, None)
            notes.append(f"remove {name}")
    else:
        hub_wanted = hub_files() if (hub or names) else None
        reserved = {p.split("/")[0] for p in hub_wanted.blobs} | set(GENERATED) if hub_wanted else set()
        sources = resolve_games(names)
        names = list(sources)
        for name, folder in sources.items():
            if name in reserved:
                raise Stop(f"{name}: the hub has a file or folder of that name; the game cannot sit beside it.")
            if git(folder, "status", "--porcelain"):
                warn(f"{name} has uncommitted changes. They are NOT included.")
            changes.append(Change(name, room.hub / name, game_files(name, folder)))
            manifest["games"][name] = commit_of(folder)
            notes.append(f"{name} @ {manifest['games'][name]['commit']}")
        if hub:
            changes.append(Change("hub pages", room.hub, hub_wanted, skip_top=set(in_room) | set(names) | set(GENERATED)))
            manifest["hub"] = commit_of(paths.HUB_ROOT)
            notes.append(f"hub pages @ {manifest['hub']['commit']}")

    banner("Showroom" + (" (dry run)" if dry_run else " (trial tree)" if room.trial else ""))
    print(f"  tree: {room.hub}")
    for change in changes:
        change.report()
    bad = [f"{c.label}: {p}" for c in changes for p in c.forbidden]
    if bad:
        raise Stop("these files contain a johnesco.github.io address; nothing was written:\n    "
                   + "\n    ".join(bad))
    if not remove and not hub and not (room.hub / "app.html").is_file():
        warn("the hub's own pages are not in the showroom yet; run with --hub.")

    after = (set(in_room) - set(names)) if remove else (set(in_room) | set(names))
    print(f"  cards: {len(in_room)} game(s) now, {len(after)} after")
    if dry_run:
        print("  Dry run: nothing written, committed or pushed.")
        return

    if not room.trial:
        room.require_ready()
        if hub:
            require_hub_published()
    for change in changes:
        change.apply()
    room.write_registry(manifest)
    if room.trial:
        ok(f"trial tree written. Serve it:  python tools/serve.py --tree {room.repo}")
    else:
        room.publish(f"Publish {room.folder_name}: " + ", ".join(notes))


def status(room: Showroom) -> None:
    manifest = room.manifest()
    in_room = room.games()
    banner("Showroom status")
    print(f"  tree: {room.hub}")

    if (room.hub / "app.html").is_file():
        change = Change("hub", room.hub, hub_files(), skip_top=set(in_room) | set(GENERATED))
        at = (manifest.get("hub") or {}).get("commit", "?")
        print(f"  hub pages     copied at {at}; " + ("match the hub's HEAD" if change.empty
              else f"{len(change.added) + len(change.changed) + len(change.deleted)} file(s) differ from the hub's HEAD"))
    else:
        print("  hub pages     not in the showroom")

    workspace = paths.discover_games()
    width = max((len(n) for n in set(workspace) | set(in_room)), default=4) + 2
    for name in sorted(set(workspace) | set(in_room)):
        if name not in in_room:
            continue
        at = (manifest["games"].get(name) or {}).get("commit", "?")
        if name not in workspace:
            print(f"  {name:<{width}}in the showroom at {at}; no game folder on this machine")
            continue
        try:
            change = Change(name, room.hub / name, game_files(name, workspace[name]))
            differ = len(change.added) + len(change.changed) + len(change.deleted)
            state = "matches the game's HEAD" if not differ else f"{differ} file(s) differ from the game's HEAD"
        except Stop as e:
            state = f"cannot compare: {e}"
        print(f"  {name:<{width}}in the showroom at {at}; {state}")
    absent = sorted(set(workspace) - set(in_room))
    print(f"  not in the showroom ({len(absent)}): " + (", ".join(absent) or "none"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Snapshot IF Hub and its games into the showroom.")
    parser.add_argument("games", nargs="*", help="game folder names")
    parser.add_argument("--hub", action="store_true", help="copy the hub's own pages")
    parser.add_argument("--remove", action="store_true", help="take the named games out of the showroom")
    parser.add_argument("--status", action="store_true", help="what the showroom holds")
    parser.add_argument("--dry-run", action="store_true", help="say what would change; write nothing")
    parser.add_argument("--tree", help="a folder to use in place of the gallery repo (no commit, no push)")
    args = parser.parse_args()

    try:
        room = Showroom(args.tree)
        if args.status:
            if args.games or args.hub or args.remove:
                parser.error("--status takes no games and no other action")
            status(room)
        elif args.remove:
            if not args.games or args.hub:
                parser.error("--remove needs game names, and not --hub")
            snapshot(room, args.games, False, True, args.dry_run)
        elif args.games or args.hub:
            snapshot(room, args.games, args.hub, False, args.dry_run)
        else:
            parser.error("name a game, or pass --hub or --status")
    except Stop as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
