"""Path resolution for IF Hub tools (the receive side).

Layout:
    ifhub/                 HUB_ROOT
    ifhub/site/            SITE_DIR — the static hub site (games.json, cards.json, hubs.json, app.html, ...)
    ifhub/tools/           TOOLS_DIR
    ifhub/tools/web/       WEB_DIR — templates for the wrapper pages the hub generates
    ifhub/workspaces.json  roots scanned for game folders that contain an ifhub.conf

Game discovery is the workspace scan and nothing else: a game is a subfolder of a
workspace root that contains an ifhub.conf, and its id is the folder name.
"""

import json
import os
import posixpath
import re
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
HUB_ROOT = TOOLS_DIR.parent
SITE_DIR = HUB_ROOT / "site"
WEB_DIR = TOOLS_DIR / "web"
WORKSPACES_FILE = HUB_ROOT / "workspaces.json"

# GitHub account that owns the game Pages repos — override with IFHUB_GH_ORG
GH_ORG = os.environ.get("IFHUB_GH_ORG", "Johnesco")

# Where things sit on the published site, as relative addresses (#154). Nothing the hub
# writes starts at the domain root, so the hub works from any address. These two lines
# are the whole layout: today a game folder sits beside the hub's.
HUB_SCHEME = "hub:"           # how a game's own text names a page of the hub
GAMES_FROM_HUB = "../"        # from the hub's folder to the folder that holds the game folders
HUB_FROM_GAME = "../ifhub/"   # from a game folder to the hub


def use_layout(games_from_hub: str, hub_from_game: str) -> None:
    """Switch the layout for the rest of this run (#163).

    The showroom keeps the game folders inside the hub's folder ('./' and '../'); the
    workshop keeps them beside it (the defaults above). Every address the tools write
    comes from these two values, so one call moves them all.
    """
    global GAMES_FROM_HUB, HUB_FROM_GAME
    GAMES_FROM_HUB, HUB_FROM_GAME = games_from_hub, hub_from_game


def showroom_config() -> dict:
    """The `showroom` block of workspaces.json: where the showroom's tree is (#163).

    repo     the gallery repo's folder (absolute, or relative to the hub)
    folder   the hub's folder inside it
    address  where that folder is served
    """
    try:
        data = json.loads(WORKSPACES_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        data = {}
    conf = data.get("showroom") or {}
    return {
        "repo": resolve_root(conf.get("repo", "")) if conf.get("repo") else None,
        "folder": conf.get("folder", "ifhub"),
        "address": conf.get("address", ""),
    }


def scan_root(root: Path) -> dict[str, Path]:
    """folder name -> game folder, for every subfolder of one root with an ifhub.conf."""
    result: dict[str, Path] = {}
    if not root.is_dir():
        return result
    for subdir in sorted(root.iterdir()):
        if subdir.is_dir() and (subdir / "ifhub.conf").exists():
            result[subdir.name] = subdir
    return result


def game_url(game_id: str, rest: str = "") -> str:
    """The registry address of a file in a game folder, relative to the hub's folder."""
    return f"{GAMES_FROM_HUB}{game_id}/{rest}"


def url_game_path(url: str) -> str | None:
    """'<game>/<file>' for a registry address, or None when it is not one of ours."""
    if not url or re.match(r"^([a-z][a-z0-9+.-]*:|/)", url, re.I):
        return None
    if GAMES_FROM_HUB != "./" and not url.startswith(GAMES_FROM_HUB):
        return None
    rest = url[len(GAMES_FROM_HUB):] if url.startswith(GAMES_FROM_HUB) else url
    return None if rest.startswith("../") else rest


def url_from_game(url: str) -> str:
    """A registry address rewritten for a page inside a game folder (game folders are siblings)."""
    rest = url_game_path(url)
    return url if rest is None else f"../{rest}"


def game_relative_url(game_id: str, url: str) -> str:
    """An address a game wrote relative to its own folder, as the hub must write it.

    'map.html' in zork1 -> '../zork1/map.html'; '../zork1-v0/source.html' -> '../zork1-v0/source.html'.
    A game cannot know where the hub is, so it writes a link into the hub as 'hub:<page>'
    ('hub:app.html?game=zork1-v2'). Full addresses, root-absolute paths and #anchors are
    left as written.
    """
    if url.startswith(HUB_SCHEME):
        return url[len(HUB_SCHEME):] or "./"
    if not url or re.match(r"^([a-z][a-z0-9+.-]*:|/|#)", url, re.I):
        return url
    joined = posixpath.normpath(game_url(game_id, url))   # keeps leading '..' segments
    return joined + "/" if url.endswith("/") else joined


def resolve_root(raw: str) -> Path:
    """A workspaces.json root: absolute, or relative to HUB_ROOT. Accepts /c/... posix paths."""
    if not raw:
        return Path()
    if raw.startswith("/") and len(raw) > 2 and raw[2] == "/":
        raw = to_windows(raw)
    p = Path(raw)
    if not p.is_absolute():
        p = (HUB_ROOT / p).resolve()
    return p


_cache: dict[str, Path] | None = None


def discover_games() -> dict[str, Path]:
    """folder name -> game folder, for every subfolder with an ifhub.conf under a workspace root."""
    global _cache
    if _cache is not None:
        return dict(_cache)
    result: dict[str, Path] = {}
    if WORKSPACES_FILE.exists():
        try:
            data = json.loads(WORKSPACES_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
        for ws in data.get("workspaces", []):
            root = resolve_root(ws.get("root", ""))
            if root == Path() or not root.is_dir():
                continue
            try:
                entries = sorted(root.iterdir())
            except OSError:
                continue
            for subdir in entries:
                if subdir.is_dir() and (subdir / "ifhub.conf").exists():
                    result[subdir.name] = subdir
    _cache = result
    return dict(result)


def project_dir(name: str | Path) -> Path | None:
    """Resolve a game folder by name (workspace scan) or by path. None if unknown."""
    p = Path(str(name))
    if (p / "ifhub.conf").exists():
        return p.resolve()
    return discover_games().get(str(name))


def to_posix(path: str | Path) -> str:
    """C:\\code\\ifhub -> /c/code/ifhub"""
    s = str(path).replace("\\", "/")
    m = re.match(r"^([A-Za-z]):/", s)
    if m:
        s = "/" + m.group(1).lower() + "/" + s[3:]
    return s


def to_windows(path: str) -> str:
    """/c/code/ifhub -> C:\\code\\ifhub"""
    m = re.match(r"^/([a-zA-Z])/(.*)", path)
    if m:
        return f"{m.group(1).upper()}:\\{m.group(2).replace('/', chr(92))}"
    return path.replace("/", "\\")
