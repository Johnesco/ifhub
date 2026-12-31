#!/usr/bin/env python3
"""Rebuild site/games.json and site/cards.json from ifhub.conf files.

`ifhub.conf` is the single source of truth for every game's metadata. This
script walks every game folder under the workspaces.json roots, parses each
`ifhub.conf`, and emits one games.json entry per game (title, author,
description, tags, URLs). It then collapses versioned groups into cards.json
for the landing page. Nothing in either file is hand-maintained.

URLs (playUrl, landingUrl, sourceUrl, walkthroughUrl, testsUrl, styleUrl) are
computed from the deploy directory name. Each URL is probed on
disk and only emitted if the target file exists — same logic check_links.py
uses in reverse. `playUrl` is always emitted (a missing play.html is a build
bug, not a data bug).

Usage:
    python tools/build_games.py

Idempotent: running twice produces no diff.
"""

from __future__ import annotations

import configparser
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import paths
from lib.paths import SITE_DIR


TRUE_VALUES = {"yes", "true", "1", "on"}


def as_bool(val: str | None) -> bool:
    return (val or "").strip().lower() in TRUE_VALUES


# ── Config parsing ──────────────────────────────────────────────────────────

def parse_conf(path: Path) -> dict:
    """Parse ifhub.conf (flat `key = value` lines) into a dict.

    Section headers are not supported. Anything after the first `[section]`
    line is ignored with a warning.
    """
    return parse_conf_text(path.read_text(encoding="utf-8"), str(path))


def parse_conf_text(text: str, path: str = "ifhub.conf") -> dict:
    """parse_conf for text already in hand (a committed copy, not a file on disk)."""
    body_lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            print(f"  warn: {path} has a [section] header; sections are not "
                  f"supported and everything after it is ignored")
            break
        body_lines.append(line)

    cp = configparser.ConfigParser()
    cp.optionxform = str
    cp.read_string("[DEFAULT]\n" + "\n".join(body_lines))
    return dict(cp.defaults())


# ── Game discovery ──────────────────────────────────────────────────────────

def discover_game_dirs() -> dict[str, Path]:
    """folder name -> game folder for every ifhub.conf under the workspaces.json roots."""
    return paths.discover_games()


# ── Entry building ──────────────────────────────────────────────────────────

# Fields passed through unchanged from conf → games.json entry (straight copy).
# Left side is the conf key, right side the games.json key.
PASSTHROUGH_STRING_FIELDS = {
    "sourceLabel": "sourceLabel",
    "overlayLabel": "overlayLabel",
    "versionLabel": "versionLabel",
    "versionPrimaryLabel": "versionPrimaryLabel",
}


# What a version group is (#145). `groupKind` on the primary's ifhub.conf:
#   versions  releases of one game, newest first (the default; never written out)
#   steps     ordered lessons, first step first, the primary last
#   editions  the same game in several engines; each keeps its own landing page
GROUP_KINDS = ("versions", "steps", "editions")


def group_kind(entry: dict) -> str:
    return entry.get("groupKind", "versions")


def group_title(title: str) -> str:
    """A group's name: the primary's title without its trailing parenthetical."""
    return re.sub(r"\s*\([^()]*\)\s*$", "", title) or title


def parse_tags(raw: str) -> list[str]:
    return [t.strip() for t in raw.split(",") if t.strip()]


ENGINE_SOURCE_EXT = {
    "inform7": ".ni",
    "ink": ".ink",
    "rez": ".rez",
    "wwwbasic": ".bas",
    "qbjc": ".bas",
    "applesoft": ".bas",
    "zmachine": ".zil",
    "sharpee": ".story",
}


def derive_source_label(conf: dict, fallback_id: str) -> str:
    """Sensible fallback if ifhub.conf doesn't set sourceLabel explicitly."""
    source = conf.get("source", "")
    if source:
        return Path(source).name
    ext = ENGINE_SOURCE_EXT.get(conf.get("engine", ""), ".ni")
    return f"{fallback_id}{ext}"


def build_entry(game_id: str, conf: dict, deploy_dir: Path,
                url_prefix: str) -> dict:
    """Turn a resolved conf dict into a games.json entry.

    `url_prefix` is prepended to per-file URLs: the game's folder relative to the hub's,
    e.g. '../zork1' (#154).
    """
    entry: dict = {
        "id": game_id,
        "title": conf.get("title", game_id),
    }
    if conf.get("author"):
        entry["author"] = conf["author"]
    if conf.get("description"):
        entry["description"] = conf["description"]

    # sourceLabel: explicit override > derived from source field
    src_label = conf.get("sourceLabel") or derive_source_label(conf, game_id)
    entry["sourceLabel"] = src_label

    sound = conf.get("sound", "").strip().lower()
    if sound:
        # "yes"/"true" → "blorb" (the legacy value); explicit "blorb" preserved
        entry["sound"] = "blorb" if sound in TRUE_VALUES else sound

    if "overlayLabel" in conf:
        entry["overlayLabel"] = conf["overlayLabel"]

    if "versionLabel" in conf:
        entry["versionLabel"] = conf["versionLabel"]
    if "versionPrimaryLabel" in conf:
        entry["versionPrimaryLabel"] = conf["versionPrimaryLabel"]

    entry["playUrl"] = f"{url_prefix}/play.html"

    probe_root = deploy_dir

    # The hub renders walkthroughs itself (site/walkthrough.html) from the raw
    # files at the game root; walkthroughUrl names the commands file (or the guide
    # when a game only ships the annotated guide).
    for wt_name in ("walkthrough.txt", "walkthrough-guide.txt"):
        if (probe_root / wt_name).exists():
            entry["walkthroughUrl"] = f"{url_prefix}/{wt_name}"
            break

    tests_html = probe_root / "tests.html"
    if tests_html.exists():
        entry["testsUrl"] = f"{url_prefix}/tests.html"

    landing_html = probe_root / "index.html"
    if landing_html.exists():
        entry["landingUrl"] = f"{url_prefix}/"

    # The hub renders source itself from the raw file named by `source =`.
    # `sourceBrowser = yes` is an explicit opt-in for games that ship their own
    # source.html (e.g. a multi-file ZIL browser); it is never inferred.
    source_html = probe_root / "source.html"
    if as_bool(conf.get("sourceBrowser")) and source_html.exists():
        entry["sourceBrowser"] = True
        entry["sourceUrl"] = f"{url_prefix}/source.html"
    elif conf.get("source"):
        src_rel = conf["source"].replace("\\", "/").strip("/")
        if (probe_root / src_rel).is_file():
            entry["sourceUrl"] = f"{url_prefix}/{src_rel}"

    # An optional stylesheet the game names with `style =` (a mood overlay, an
    # author stylesheet). The hub shows it in the player's CSS pane, highlighted
    # like source (#141). The file is the trigger: nothing is read out of play.html.
    if conf.get("style"):
        style_rel = conf["style"].replace("\\", "/").strip("/")
        if (probe_root / style_rel).is_file():
            entry["styleUrl"] = f"{url_prefix}/{style_rel}"

    engine = conf.get("engine", "")
    if engine:
        entry["engine"] = engine
    entry["tags"] = parse_tags(conf.get("tags", ""))

    # Version flags (for cards.json grouping)
    if "versionOf" in conf:
        entry["versionOf"] = conf["versionOf"]
    if as_bool(conf.get("versionPrimary")):
        entry["versionPrimary"] = True
    if "versionOrder" in conf:
        try:
            entry["versionOrder"] = int(conf["versionOrder"])
        except ValueError:
            pass
    kind = conf.get("groupKind", "").strip().lower()
    if kind and kind not in GROUP_KINDS:
        print(f"  warn: {game_id}: groupKind = {kind} is not one of {', '.join(GROUP_KINDS)}; ignored")
    elif kind and kind != "versions":
        entry["groupKind"] = kind

    return entry


def build_entries_for_dir(deploy_dir: Path, listed_only: bool = True) -> list[dict]:
    """Return the games.json entry contributed by one deploy dir (0 or 1).

    A game must set `hub = yes` in its ifhub.conf to be listed; that flag is
    the only 'which games appear in the hub' signal. The showroom passes
    listed_only=False: there a game is listed because its folder is there (#163).
    """
    conf = parse_conf(deploy_dir / "ifhub.conf")
    if listed_only and not as_bool(conf.get("hub")):
        return []
    # The id comes from the deploy dir name. (The conf's optional `name`
    # field is cosmetic, left for human reference.)
    deploy_name = deploy_dir.name
    return [build_entry(deploy_name, conf, deploy_dir, paths.game_url(deploy_name).rstrip("/"))]


# ── Cards (version-group collapsing) ───────────────────────────────────────

VERSION_SUFFIX_RE = re.compile(r"^(?P<base>.+?)-v?(?P<num>\d+)$")


def infer_base(game_id: str) -> tuple[str, int] | None:
    """If id looks like '<base>-v?NN', return (base, NN). Else None."""
    m = VERSION_SUFFIX_RE.match(game_id)
    if not m:
        return None
    return m.group("base"), int(m.group("num"))


PAREN_RE = re.compile(r"\(([^()]*)\)\s*$")


def version_order(gid: str, entry: dict) -> int:
    if "versionOrder" in entry:
        return int(entry["versionOrder"])
    inferred = infer_base(gid)
    if inferred:
        return inferred[1]
    return 0


def version_label(gid: str, entry: dict, game_meta: dict) -> str:
    """A member's name in its group: versionLabel, else what its title says in parentheses."""
    if entry.get("versionLabel"):
        return entry["versionLabel"]
    title = game_meta.get("title") or gid
    paren = PAREN_RE.search(title)
    if paren and paren.group(1).strip():
        return paren.group(1).strip()
    inferred = infer_base(gid)
    if inferred:
        _, num = inferred
        suffix = f"v{num:02d}" if num < 100 else f"v{num}"
        if suffix.lower() in title.lower():
            return title
        return f"{suffix} — {title}"
    return title


def main_label(gid: str, entry: dict) -> str:
    """The main game's name in its group."""
    if entry.get("versionPrimaryLabel"):
        return entry["versionPrimaryLabel"]
    if entry.get("versionLabel") or PAREN_RE.search(entry.get("title", "")):
        return version_label(gid, entry, entry)
    return "Current"


def resolve_groups(games_by_id: dict) -> dict[str, dict]:
    """Every group among these games, resolved once (#169). Key -> group.

    A game belongs to the group it names with `versionOf`. A game named by others, or
    flagged `versionPrimary`, belongs to the group of its own id, and so does an id of
    the form '<key>-vN' when the key is in use. A group exists when any member is
    here: it does not need its main game.

    A group:
        key     what the members name
        main    the main game's id (flagged, or the one whose id is the key); None when absent
        lead    the member that opens first: the main game, or a stand-in when it is absent
                (the newest version, the last step, the first edition)
        rest    the other members, in the order of the kind
        order   every member in reading order (steps: rest then lead; otherwise lead first)
        kind    versions | steps | editions: the first `groupKind` stated, the main game's first
        title   the lead's title without its parenthetical (its whole title when alone)
        labels  id -> the member's name in the group
    """
    ids = sorted(games_by_id)
    key_of: dict[str, str] = {}
    for gid in ids:
        entry = games_by_id[gid]
        if entry.get("versionOf"):
            key_of[gid] = entry["versionOf"]
        elif entry.get("versionPrimary"):
            key_of[gid] = gid
    keys = set(key_of.values())
    for gid in ids:
        if gid in key_of:
            continue
        if gid in keys:
            key_of[gid] = gid
            continue
        inferred = infer_base(gid)
        if inferred and inferred[0] in keys:
            key_of[gid] = inferred[0]

    members: dict[str, list[str]] = {}
    for gid in ids:
        if gid in key_of:
            members.setdefault(key_of[gid], []).append(gid)

    groups: dict[str, dict] = {}
    for key, group_ids in members.items():
        flagged = [g for g in group_ids if games_by_id[g].get("versionPrimary")]
        main = flagged[0] if flagged else (key if key in group_ids else None)
        stated = [games_by_id[g]["groupKind"] for g in ([main] if main else []) + group_ids
                  if games_by_id[g].get("groupKind")]
        kind = stated[0] if stated else "versions"
        labels = {g: main_label(g, games_by_id[g]) if g == main
                  else version_label(g, games_by_id[g], games_by_id[g]) for g in group_ids}
        rest = [g for g in group_ids if g != main]
        rank = lambda g: version_order(g, games_by_id[g])
        if kind == "editions":
            rest.sort(key=lambda g: (rank(g), labels[g].lower()))
        else:
            # steps read first to last; versions newest first
            rest.sort(key=rank, reverse=(kind != "steps"))
        lead = main
        if lead is None:
            lead = rest.pop() if kind == "steps" else rest.pop(0)
        title = games_by_id[lead].get("title", lead)
        groups[key] = {
            "key": key, "main": main, "lead": lead, "rest": rest, "kind": kind,
            "order": rest + [lead] if kind == "steps" else [lead] + rest,
            "title": group_title(title) if rest else title,
            "labels": labels,
            "flagged": flagged,
        }
    return groups


def build_groups(games_by_id: dict) -> tuple[dict[str, str], dict[str, dict]]:
    """Group membership as build_landing.py reads it: only groups whose main game is here.

    Returns:
        member_to_base: every group-member id -> group key
        base_meta:      group key -> {"primary_id": str, "primary_label": str}
    """
    groups = resolve_groups(games_by_id)
    member_to_base = {gid: key for key, grp in groups.items() for gid in grp["order"]}
    primaries = {key: {"primary_id": grp["main"], "primary_label": grp["labels"][grp["main"]]}
                 for key, grp in groups.items() if grp["main"]}
    return member_to_base, primaries


def _title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", group_title(title).lower())


def group_notes(games_by_id: dict, groups: dict[str, dict] | None = None) -> list[tuple[str, str]]:
    """What is wrong or odd about the grouping: [(level, text)], level 'problem' or 'note'.

    A problem is something that would otherwise go wrong without a word: a card that
    splits, a group with no main game. A note is worth a look and breaks nothing.
    """
    if groups is None:
        groups = resolve_groups(games_by_id)
    out: list[tuple[str, str]] = []
    grouped: set[str] = set()
    for key, grp in groups.items():
        grouped.update(grp["order"])
        if len(grp["flagged"]) > 1:
            out.append(("problem", f"group '{key}': {', '.join(grp['flagged'])} all say "
                                   f"versionPrimary = yes; {grp['main']} is used"))
        if grp["main"] is None and not grp["rest"]:
            out.append(("problem", f"{grp['lead']} names group '{key}', and no other game here "
                                   f"belongs to it: a card of its own, without the group's text"))
        elif grp["main"] is None:
            out.append(("problem", f"group '{key}': its main game is not here; {grp['lead']} "
                                   f"stands in, and the card has no long text"))
        kinds = sorted({games_by_id[g]["groupKind"] for g in grp["order"]
                        if games_by_id[g].get("groupKind")})
        if len(kinds) > 1:
            out.append(("problem", f"group '{key}': members disagree on groupKind "
                                   f"({', '.join(kinds)}); {grp['kind']} is used"))
        titles = sorted({group_title(games_by_id[g].get("title", g)) for g in grp["order"]})
        if len({_title_key(t) for t in titles}) > 1:
            out.append(("note", f"group '{key}': members carry different titles ("
                                + ", ".join(f'"{t}"' for t in titles)
                                + f'); the card reads "{grp["title"]}"'))

    # one title on two cards: a group line is missing or misspelled
    by_title: dict[str, list[str]] = {}
    for key, grp in groups.items():
        by_title.setdefault(_title_key(games_by_id[grp["lead"]].get("title", key)), []).append(
            f"group '{key}'")
    for gid in sorted(games_by_id):
        if gid not in grouped:
            by_title.setdefault(_title_key(games_by_id[gid].get("title", gid)), []).append(gid)
    for names in by_title.values():
        if len(names) > 1:
            out.append(("problem", f"{' and '.join(names)} have the same title and are separate "
                                   f"cards; if they belong together, give them one versionOf"))
    return out


def annotate_groups(games: list[dict], groups: dict[str, dict]) -> None:
    """Write each group into its members' games.json entries, so the player reads the
    grouping and does not work it out a second time (#169).

        group       the group's key
        groupTitle  the name the bar shows
        groupKind   steps | editions (absent: versions)
        groupLabel  this member's name in the menu
        groupRank   its place in reading order
        groupMain   true on the main game
    """
    games_by_id = {g["id"]: g for g in games}
    for key, grp in groups.items():
        if not grp["rest"]:
            continue
        for rank, gid in enumerate(grp["order"]):
            entry = games_by_id[gid]
            entry["group"] = key
            entry["groupTitle"] = grp["title"]
            entry.pop("groupKind", None)
            if grp["kind"] != "versions":
                entry["groupKind"] = grp["kind"]
            entry["groupLabel"] = grp["labels"][gid]
            entry["groupRank"] = rank
            if gid == grp["main"]:
                entry["groupMain"] = True


# ── What an expanded card shows (#152) ─────────────────────────────────────

def load_landing(game_dir: Path | None) -> dict:
    """A game folder's optional landing.json: the long text its card and landing page show."""
    if game_dir is None:
        return {}
    path = game_dir / "landing.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"  warn: could not parse {path}: {e}")
        return {}
    return data if isinstance(data, dict) else {}


def landing_links(landing: dict, game_id: str) -> list[dict]:
    """`links` from landing.json: [{label, url}]; a url is relative to the game's folder."""
    links = []
    for item in landing.get("links") or []:
        if not isinstance(item, dict) or not item.get("label") or not item.get("url"):
            continue
        url = paths.game_relative_url(game_id, str(item["url"]))
        links.append({"label": str(item["label"]), "url": url})
    return links


HREF_RE = re.compile(r'''(\bhref\s*=\s*)(["'])(.*?)\2''', re.I)


def game_html(game_id: str, html: str) -> str:
    """HTML a game wrote: its links are relative to its folder; rewrite them for the hub."""
    return HREF_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{paths.game_relative_url(game_id, m.group(3))}{m.group(2)}", html)


def add_member_detail(target: dict, game_id: str, blurbs: dict,
                      dirs: dict[str, Path]) -> None:
    """A member's own summary and feature list, when it has them."""
    blurb = blurbs.get(game_id) or {}
    if blurb.get("summary"):
        target["summary"] = blurb["summary"]
    if blurb.get("features"):
        target["features"] = list(blurb["features"])


def add_card_detail(card: dict, game_id: str, dirs: dict[str, Path]) -> dict:
    """Carry landing.json's long text into the card; returns the per-member blurbs."""
    landing = load_landing(dirs.get(game_id))
    if landing.get("introHtml"):
        card["aboutHtml"] = game_html(game_id, landing["introHtml"])
    if landing.get("outroHtml"):
        card["outroHtml"] = game_html(game_id, landing["outroHtml"])
    if landing.get("creditsHtml"):
        card["creditsHtml"] = game_html(game_id, landing["creditsHtml"])
    links = landing_links(landing, game_id)
    if links:
        card["links"] = links
    blurbs = landing.get("versions") if isinstance(landing.get("versions"), dict) else {}
    add_member_detail(card, game_id, blurbs, dirs)
    return blurbs


def _build_cards(games: list[dict], dirs: dict[str, Path] | None = None,
                 groups: dict[str, dict] | None = None) -> list[dict]:
    """Collapse game groups into library cards (fully derived from games)."""
    dirs = dirs or {}
    games_by_id = {g["id"]: g for g in games}
    if groups is None:
        groups = resolve_groups(games_by_id)

    out_cards: list[dict] = []
    handled_ids: set[str] = set()

    for key, grp in groups.items():
        # the lead fills the main game's place on the card, whether or not it is the main game
        primary_id = grp["lead"]
        primary_game = games_by_id[primary_id]
        members = members_sorted = grp["rest"]
        kind = grp["kind"]

        card: dict = {
            "id": primary_id,
            "base": key,
            "title": grp["title"],
            "meta": primary_game.get("author") or "An Interactive Fiction",
            "description": primary_game.get("description", ""),
            "primaryLabel": grp["labels"][primary_id],
        }
        if kind != "versions":
            card["groupKind"] = kind
        if primary_game.get("sound"):
            card["sound"] = primary_game["sound"]
        card["playUrl"] = primary_game["playUrl"]
        group_landing = paths.game_url(primary_id)
        card["landingUrl"] = group_landing
        card["engine"] = primary_game.get("engine", "inform7")
        card["tags"] = primary_game.get("tags", [])
        if primary_game.get("sourceUrl"):
            card["sourceUrl"] = primary_game["sourceUrl"]
        if primary_game.get("walkthroughUrl"):
            card["walkthroughUrl"] = primary_game["walkthroughUrl"]
        if primary_game.get("testsUrl"):
            card["testsUrl"] = primary_game["testsUrl"]
        if primary_game.get("styleUrl"):
            card["styleUrl"] = primary_game["styleUrl"]

        blurbs = add_card_detail(card, primary_id, dirs)

        versions_list = []
        for mid in members_sorted:
            mgame = games_by_id.get(mid, {})
            v = {
                "id": mid,
                "label": grp["labels"][mid],
                "playUrl": mgame.get("playUrl", paths.game_url(mid, "play.html")),
                # an edition keeps its own page; a version or step is a section of the group's
                "landingUrl": (mgame.get("landingUrl") or group_landing) if kind == "editions"
                              else f"{group_landing}#{mid}",
                # so a collection that filters by engine or tag can find a member (#145)
                "engine": mgame.get("engine", ""),
                "tags": mgame.get("tags", []),
            }
            # the library lists a group's members with their own line (#144)
            if mgame.get("description"):
                v["description"] = mgame["description"]
            if mgame.get("sound"):
                v["sound"] = mgame["sound"]
            if mgame.get("sourceUrl"):
                v["sourceUrl"] = mgame["sourceUrl"]
            if mgame.get("walkthroughUrl"):
                v["walkthroughUrl"] = mgame["walkthroughUrl"]
            if mgame.get("testsUrl"):
                v["testsUrl"] = mgame["testsUrl"]
            if mgame.get("styleUrl"):
                v["styleUrl"] = mgame["styleUrl"]
            add_member_detail(v, mid, blurbs, dirs)
            versions_list.append(v)
        if versions_list:
            card["versions"] = versions_list

        out_cards.append(card)
        handled_ids.add(primary_id)
        handled_ids.update(members)

    for game in games:
        gid = game["id"]
        if gid in handled_ids:
            continue
        card = {
            "id": gid,
            "base": gid,
            "title": game.get("title", gid),
            "meta": game.get("author") or "An Interactive Fiction",
            "description": game.get("description", ""),
        }
        if game.get("sound"):
            card["sound"] = game["sound"]
        card["playUrl"] = game["playUrl"]
        if game.get("landingUrl"):
            card["landingUrl"] = game["landingUrl"]
        card["engine"] = game.get("engine", "inform7")
        card["tags"] = game.get("tags", [])
        if game.get("sourceUrl"):
            card["sourceUrl"] = game["sourceUrl"]
        if game.get("walkthroughUrl"):
            card["walkthroughUrl"] = game["walkthroughUrl"]
        if game.get("testsUrl"):
            card["testsUrl"] = game["testsUrl"]
        if game.get("styleUrl"):
            card["styleUrl"] = game["styleUrl"]
        add_card_detail(card, gid, dirs)

        out_cards.append(card)
        handled_ids.add(gid)

    out_cards.sort(key=lambda c: c["id"])
    return out_cards


# ── Main ────────────────────────────────────────────────────────────────────

def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def build_registry(dirs: dict[str, Path], listed_only: bool = True,
                   notes: list | None = None) -> tuple[list[dict], list[dict]]:
    """(games, cards) for a set of game folders, under the layout in lib/paths.py.

    `notes`, when given, receives what group_notes() says about these games.
    """
    all_entries: list[dict] = []
    for deploy_dir in dirs.values():
        try:
            all_entries.extend(build_entries_for_dir(deploy_dir, listed_only))
        except (OSError, configparser.Error) as e:
            print(f"  warn: could not parse {deploy_dir}/ifhub.conf: {e}")
    all_entries.sort(key=lambda e: e["id"])
    by_id = {e["id"]: e for e in all_entries}
    groups = resolve_groups(by_id)
    if notes is not None:
        notes.extend(group_notes(by_id, groups))
    cards = _build_cards(all_entries, dirs, groups)
    annotate_groups(all_entries, groups)
    return all_entries, cards


def registry_text(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    games_path = SITE_DIR / "games.json"
    cards_path = SITE_DIR / "cards.json"

    dirs = discover_game_dirs()
    notes: list = []
    all_entries, cards = build_registry(dirs, notes=notes)

    _write_json(games_path, all_entries)
    print(f"  games.json: wrote {len(all_entries)} entries "
          f"from {len(dirs)} deploy dir(s)")

    _write_json(cards_path, cards)
    print(f"  cards.json: wrote {len(cards)} cards")

    for level, text in notes:
        print(f"  {'warn' if level == 'problem' else 'note'}: {text}")


if __name__ == "__main__":
    main()
