# IF Hub — where finished games get published

IF Hub is **receive-only**. It displays a game, its source, and its walkthrough (plus a test report and a stylesheet when the game ships them). It does not build, compile, or test games. Every engine has its own workspace under `C:\code\text-games\<engine>\` with a `tools/build.py`; the hub takes the folder that produces and puts it online.

- Live site: https://johnesco.github.io/ifhub/ — deployed from `site/` by GitHub Actions on every push to `master` that touches `site/**`.
- **Two hubs (#163).** That site is the workshop: it shows every game's latest push. The showroom, https://iamnotastone.com/ifhub/, is for finished work and shows only what `tools/showroom.py` copied into it: the hub's pages and each game's web files live in the `ifhub/` folder of the gallery repo (`C:\code\iamnotastone.github.io`, named in `workspaces.json`), games at `ifhub/<game>/`. Nothing in the showroom may name a `johnesco.github.io` address; the snapshot refuses a file that does.
- Each game is its own git repo, published to `https://johnesco.github.io/<game>/`. The hub iframes it from there; nothing is copied into the hub.
- This is a personal showcase for getting games in front of people quickly, not a product.

## The contract

A game folder that IF Hub can receive contains:

| File | Required | What it is for |
|---|---|---|
| `ifhub.conf` | yes | `engine`, `title`, `description`, `tags`, `source`, `style`, `walkthrough`, `sound`, and `hub = yes` to be listed |
| `play.html` | yes | self-contained web player, with the libs it needs (`lib/parchment/`, `theme-listener.js`, ...) |
| source file | no | the raw file named by `source =`; the hub highlights it (Inform 7, Rez, Ink, BASIC, Chord). `sourceBrowser = yes` means the game ships its own `source.html` |
| `walkthrough.txt`, `walkthrough_output.txt`, `walkthrough-guide.txt` | no | at the game root; the hub renders them in `site/walkthrough.html` |
| `tests.html` | no | a test report page; its presence turns on the Tests tab |
| stylesheet | no | the file named by `style =` (a mood overlay, an author stylesheet); the hub shows it in the CSS tab, highlighted like source |
| `landing.json` | no | the long text for the game's card in the library (about, credits, links, per-version summaries); also feeds a group's landing page |
| `index.html` | generated | the game's landing page, the only file `tools/ship.py` writes into a game folder |

Full details, per-engine build commands, and how to add an engine: `docs/publishing.md`.

## Commands

```bash
# In the engine workspace: build, test, and lay out the game folder
python C:/code/text-games/i7/tools/build.py <game>          # I7 and Z-machine; other workspaces: ink, rez, basic

# In the hub: put the folder online and list it
python tools/ship.py <game>              # verify contract, wrapper pages, register, publish to Pages, push hub
python tools/ship.py <game> --local      # register only (local preview)
python tools/ship.py <game> --refresh-pages   # rewrite the landing page from the current template
python tools/ship.py <game> --clean-wrappers  # delete source.html / walkthrough.html an older hub generated
python tools/ship.py <game>... --list        # list game(s) in the hub (hub = yes); visibility only, nothing republished
python tools/ship.py <game>... --unlist      # take game(s) out of the hub (hub = no); visibility only
python tools/ship.py --status                # which games the hub lists
python tools/ship.py <game> --wait           # ship, then wait until the game and the hub are live
python tools/conf.py <game>... --add-tag demo  # change ifhub.conf lines (--set key=value, --remove-tag, --show) and push the registry
python tools/status.py [--deployed]          # every game folder: listed, branch, uncommitted, unpushed; --deployed adds remote and live
python tools/wait_live.py <game>... [--hub]  # wait for a Pages deploy and check the live address

# The showroom (iamnotastone.com/ifhub/): only these commands put anything there
python tools/showroom.py <game>...           # copy each game, as committed, into the showroom with its card; commit and push the gallery repo
python tools/showroom.py --hub               # copy the hub's own pages (site/ at master) into the showroom
python tools/showroom.py <game>... --remove  # take the card and the copy out
python tools/showroom.py --status            # what the showroom holds, and whether each copy matches its source
python tools/showroom.py ... --dry-run       # say what would change; write nothing
python tools/showroom.py ... --tree <folder> # a local trial in a scratch folder; then: python tools/serve.py --tree <folder>

# Maintenance
python tools/build_games.py              # regenerate site/games.json + site/cards.json from every ifhub.conf
python tools/check_links.py [--fix]      # verify every URL in the registry resolves on disk
python tools/check_links.py --deployed   # verify every URL resolves on the LIVE site (catches a registry ahead of what is published)
python tools/check_links.py --showroom [--deployed]  # the same two checks for the showroom's registry
python tools/check_groups.py [--all] [--showroom]    # how games are grouped into cards, and what is wrong with the grouping
python tools/build_landing.py --all      # regenerate landing pages for versioned groups (zork1)
python tools/check_drift.py [--fix]      # which games carry a stale Pages workflow or landing page; --fix re-publishes them (--force for landing pages)
python tools/check_drift.py --deployed   # the same, read from each remote's default branch: what Pages actually runs, not what the folder has
```

## Layout

```
ifhub/
├── CLAUDE.md, README.md
├── workspaces.json          ← roots scanned for game folders: ../text-games/<engine>; `showroom`: where the gallery repo is
├── site/                    ← the static hub: index.html + library.js (the library: a grid of cards), app.html + app.css + app.js (the player),
│                              walkthrough.html (walkthrough viewer), themes.js (themes), count.js (visit counting, on iamnotastone.com only), hub.js (data loading,
│                              collections), search.js + search.css (the one text search, used by both the
│                              source pane and the walkthrough viewer), crt.css (the CRT scanlines, used by the
│                              landing page and the player), games.json, cards.json, hubs.json
│   └── fonts.css + fonts/   ← the machines' own character sets, self-hosted (Google Fonts carries none of them);
│                              redistributed under their licenses — read site/fonts/README.md before touching them
├── tools/
│   ├── ship.py              ← intake: contract check → landing page → register → publish → push hub
│   ├── build_games.py       ← every ifhub.conf → games.json + cards.json (idempotent)
│   ├── publish.py           ← push a game folder to Johnesco/<game> and enable Pages
│   ├── push_hub.py          ← commit + push site/games.json, cards.json, hubs.json
│   ├── conf.py              ← change lines of a game's ifhub.conf, push the registry
│   ├── showroom.py          ← snapshot the hub's pages and games into the showroom (the gallery repo's ifhub/ folder)
│   ├── status.py, wait_live.py ← read-only: where every game folder stands; is a push live yet
│   ├── check_links.py, check_groups.py, check_drift.py, build_landing.py, serve.py (local preview: hub + games on one port)
│   ├── build_topaz.py       ← Amiga disk font → site/fonts/TopazDoubleSerif.ttf (needs fonttools)
│   ├── fonts/               ← vendored font sources the hub builds from, each with a SOURCE.md
│   ├── web/                 ← landing-page generator + templates (single game, versioned group)
│   └── lib/                 ← paths, git, output, process, web (template substitution)
├── docs/                    ← publishing.md (the contract), functional-spec.md (what the site does), sdlc.md (how work happens)
├── reference/               ← css-overlay.md (theming), multi-version-guide.md (versioned games)
└── .claude/launch.json      ← hub-site: tools/serve.py on port 8892 (what the Browser pane's preview runs)
```

**Game discovery:** `build_games.py` scans each root in `workspaces.json` for subfolders containing an `ifhub.conf`. A game is listed when its conf says `hub = yes`. Publishing and listing are separate (#156): `ship.py <game>` puts a game online at its own address without changing that line, and `ship.py <game>... --list` / `--unlist` change the line without publishing. Card text (title, subtitle from `author`, description) comes from the same conf, so nothing in `games.json` or `cards.json` is hand-maintained.

## Hub behavior worth knowing

- `site/app.html` is the player: one game under a thin bar, with source, walkthrough, tests, and CSS as optional side panels. It has no game or collection menu; another game is chosen in the library (#143). Source is fetched raw and highlighted in the hub (Inform 7, Rez, Ink, BASIC, Chord; games with `sourceBrowser = yes` are iframed instead); the CSS pane shows the stylesheet named by `style =` through the same code table; walkthroughs render in `site/walkthrough.html?game=<id>` from the game's txt files; 15 platform themes from `themes.js`; `site/index.html` is the library: a grid with one card per game or group, search, an Engine filter and a demos toggle; a card expands to take the page (members, about text from the game's `landing.json`), Play into the player (#152); `hubs.json` only keeps old `?hub=` links working. Theming reaches into game pages through `theme-listener.js` (each workspace ships a copy) and `ifhub:applyTheme` messages. See `reference/css-overlay.md`.
- Groups (zork1 v0..v3, dracula, familyzoo, cloak): every member names one key with `versionOf` in `ifhub.conf` and the group is one card, with or without its main game (#169); `build_games.py` resolves groups once and writes them into `games.json` (`group`, `groupRank`, ...), which the player reads; `tools/check_groups.py` reports a broken group; `groupKind` on the primary says whether the members are `versions` (default), `steps` (a tutorial, with a Next step button) or `editions` (one game in several engines). See `reference/multi-version-guide.md`.
- Local preview: `python tools/serve.py` (or the `hub-site` launch config) serves `site/` at `/ifhub/` and every game folder at `/<game>/` on one port, the same URL layout as GitHub Pages. Zero configuration, nothing to install. `--base <folder>` serves it all under a folder; `--tree <folder>` serves a showroom tree instead.
- The hub does not assume the domain root (#154): the registry, `themes.js` and the landing-page templates use relative addresses only. The layout is two lines in `tools/lib/paths.py` (`GAMES_FROM_HUB`, `HUB_FROM_GAME`); never write an address that starts with `/`.

## Engine workspaces (outside this repo)

| Workspace | Build command | Notes |
|---|---|---|
| `text-games/i7/` | `tools/build.py <game>` | Inform 7: compile, walkthrough + regtests + ifPlayer tests, Parchment player, tests.html. Z-machine stories (`engine = zmachine`, e.g. zork1-v0) live here too and are wrapped in the same player. I7 language references in `i7/reference/`; native interpreters in `i7/tools/interpreters/` |
| `text-games/ink/` | `tools/build.py <game>` | compiles with inklecate when installed, else uses the committed .json |
| `text-games/rez/` | `tools/build.py <game>` | Rez compiler in `rez/tools/bin/`; dist → play.html |
| `text-games/basic/` | `tools/build.py <game>` | every BASIC dialect (wwwbasic, applesoft, bwbasic, qbjc, jsdos); `engine =` in ifhub.conf picks the player template; bwBASIC runtime in `basic/tools` |
| `text-games/sharpee/` | `tools/build.py <game>` | Sharpee (Chord): `sharpee compose --check`, `build`, `test`; play.html from the built page with the theme listener, the `.story` highlighted by the hub, tests.html, walkthrough files |

Each workspace has its own `CLAUDE.md` with authoring rules and is a git repo that holds only the tooling (GitHub: `Johnesco/inform7-workspace`, `ink-workspace`, `rez-workspace`, `basic-workspace`, `sharpee-workspace`); the game folders inside it are ignored because every game is its own repo.

## Instructions for Claude

> The process fits on one page: `docs/sdlc.md`. The key rules:

**Claude cannot QA its own work.** The Verify column is always human-owned.

1. **Ticket first** — create a GitHub Issue before code, then `gh project item-add 3 --owner Johnesco --url [ISSUE_URL]`
2. **Read before editing.** Follow existing patterns. Keep it simple.
3. **Docs are part of done** — update `docs/functional-spec.md` for behavior or data-format changes, this file for structure changes, `README.md` for public-facing changes, `docs/publishing.md` when the contract or a build command changes.
4. **Commits:** `#XX: description`. Branches: `[type]/[short-description]` (feature/, fix/, docs/, task/, spike/). `Fixes #XX` in the PR body.
5. **Never do game work in this repo.** Compiling, testing, and scaffolding belong in the engine workspaces.
6. **And never change the contract from a game folder.** A game owns how it plays; the hub owns how it ships. If a change forces more than one game repo to move, it is a hub decision and gets a ticket here. See "Who decides what" in `docs/sdlc.md`.
7. **Routine tasks are scripts.** If a task on a game or the hub is done more than once, it is a command in `tools/` that runs with no assistant; use the command, and when there is none, write it first (#160).
8. **American spelling, everywhere.** Prose, code comments, docs, commit messages, issues and PR bodies: color not colour, gray not grey, behavior not behaviour, -ize not -ise (normalize, parameterize, recognize), center, license, catalog, analyze.

Board: https://github.com/users/Johnesco/projects/3 (project 3, owner Johnesco).
