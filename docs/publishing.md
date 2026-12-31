# Publishing a game to IF Hub

IF Hub is a receive-only display. A game is written, built, and tested in its engine workspace; the hub receives a finished folder and puts it online. This page is the contract between the two.

It is changed from the hub, not from a game folder: a change here forces every game to move. See "Who decides what" in `docs/sdlc.md` for which side a change belongs to.

## 1. The game folder

Every game is a folder that is its own git repo and is published to `https://johnesco.github.io/<game>/`. The hub can receive it when it contains:

| File | Required | Notes |
|---|---|---|
| `ifhub.conf` | yes | flat `key = value` lines, see below |
| `play.html` | yes | a self-contained web player. Everything it loads must be in the folder (`lib/parchment/`, `theme-listener.js`, the story data) or on a public CDN |
| source file | no | the raw file named by `source =`. The hub highlights it in the source pane (Inform 7, Rez, Ink, BASIC, Chord). A game with a multi-file or custom source view ships its own `source.html` and sets `sourceBrowser = yes` |
| `walkthrough.txt` | no | one command per line, at the game root. Optional companions next to it: `walkthrough_output.txt` (transcript) and `walkthrough-guide.txt` (annotated guide). The hub renders them in its own walkthrough viewer |
| `tests.html` | no | any self-contained test report page. When present the hub shows a Tests tab. Inform 7 games get one from ifPlayer |
| stylesheet | no | the file named by `style =`: a mood overlay or an author stylesheet the game wants readable, not only visible. The hub shows it in the player's CSS tab, highlighted like source. Name one only when there is something to read; a Sharpee game's three-line stub does not earn the tab |
| `landing.json` | no | the long text for the game's card in the library, and for a group's landing page; see below. Kept in the primary's folder for a group |
| `index.html` | generated | the game's landing page. `tools/ship.py` writes it when missing and `--refresh-pages` rewrites it. The hub also writes and owns `.github/workflows/deploy-pages.yml`; `tools/check_drift.py` reports any game whose copy of either is from an older template |

### landing.json

Optional. Everything the hub says about a game beyond its `ifhub.conf` description comes from here. `build_games.py` copies it into `cards.json` for the library's expanded card; `build_landing.py` uses the same file for a versioned group's landing page. A group keeps one file, in its primary's folder. All keys are optional:

| Key | What it is |
|---|---|
| `introHtml` | the about text: the story of the game or the project, as HTML. A long one folds behind "Read the whole story" in the library |
| `outroHtml` | more HTML shown after the about text |
| `creditsHtml` | who made it and under what license. Without it the card shows the author and the engines |
| `links` | a list of `{ "label": ..., "url": ... }` for the game's own companion pages (a map, a testing write-up). See the note on links below |
| `versions` | a map from game id to `{ "summary": ..., "features": [...] }`, for the game itself and for each member of its group |
| `title`, `meta`, `subtitle`, `description`, `primaryCtaLabel` | used by the landing page only |

Write every link in this file relative to the game's own folder: `map.html` for a page of the game, `../zork1-v0/source.html` for a sibling game. A game does not know where the hub is, so a link into the hub is written `hub:<page>`, for example `hub:app.html?game=zork1-v2`. Do not start a link with `/`: the site is not always at the root of its domain.

The library keeps paragraphs, lists, emphasis, code and links from the HTML and drops everything else, so write plain markup. Give the primary a `versions` entry too: it is what the card says about the game's current version.

### ifhub.conf

```ini
engine = inform7                 # inform7 | zmachine | ink | rez | wwwbasic | applesoft
title = Babel Fish Puzzle from HHGG
author = An Homage To Adams and Meretzky
description = One or two sentences for the card.
tags = classic, puzzle           # hubs.json filters on these
source = story.ni                # shown in the source pane
sourceLabel = babel.ni           # optional label for the source toolbar
style = overlay.css              # optional: a stylesheet to show in the CSS tab
walkthrough = walkthrough.txt    # optional
sound = blorb                    # optional: game has embedded audio
hub = yes                        # the hub lists the game only when this is yes (ship.py --list / --unlist)
```

Games that belong together are grouped into one card by one line: `versionOf = <key>` on every member, where the key is the main game's folder name (the main game needs no line when others name it; `versionPrimary = yes` says it outright). A member's label comes from `versionLabel`, else from the parentheses in its title, and its order from the number in its folder name. `python tools/check_groups.py` shows the groups and reports a misspelled or missing line. `groupKind` on the main game says what the group is: `versions` (the default: releases of one game), `steps` (ordered lessons) or `editions` (the same game in several engines). See `reference/multi-version-guide.md`.

The hub reads nothing else. Anything engine-specific (test configs, compiler settings) is the workspace's business.

## 2. Build in the workspace

Each engine workspace under `C:/code/text-games/` has a `tools/build.py` that turns source into the folder above. Run it with a game folder name or a path.

| Engine | Command | What it does |
|---|---|---|
| Inform 7 | `python C:/code/text-games/i7/tools/build.py <game>` | I7 → I6 → Glulx (or .gblorb with sound), Parchment player into `lib/parchment/`, walkthrough + regtests + ifPlayer tests, `tests.html`. `--no-test`, `--compile-only`, `--force` |
| Z-machine | `python C:/code/text-games/i7/tools/build.py <game>` | same workspace as Inform 7 (`engine = zmachine` in ifhub.conf): wraps the `.z3/.z5` (or an already encoded `.js`) named by `binary =` in Parchment. No compile, no tests |
| Ink | `python C:/code/text-games/ink/tools/build.py <game>` | compiles the `.ink` with inklecate when Inky is installed, otherwise uses the committed `.json`; ink.js player with the story inlined; copies `theme-listener.js` |
| Rez | `python C:/code/text-games/rez/tools/build.py <game>` | `rez compile` from the game root (compiler: `rez` on PATH or `rez/tools/bin/rez_windows.exe`), then `dist/index.html` → `play.html` with the theme listener. `--no-compile` reuses `dist/` |
| BASIC (wwwbasic, applesoft, bwbasic, qbjc, jsdos) | `python C:/code/text-games/basic/tools/build.py <game>` | inlines the `.BAS` named by `source =` into the dialect's player template; `engine =` in ifhub.conf picks the dialect |
| Sharpee (Chord) | `python C:/code/text-games/sharpee/tools/build.py <game>` | `sharpee compose --check` (the load gates), `sharpee build`, `sharpee test` on `<id>.tests.json`; then `play.html` from the built page with the theme listener, `game.js` + CSS at the root, themes under `lib/themes/`, the `.story` highlighted by the hub, `tests.html`, `walkthrough.txt` + `walkthrough_output.txt`. `--force`, `--no-test`. Games still on the 0.9.x pipeline are re-laid from `browser/` |

`--force` overwrites an existing `play.html`. Games with a hand-tuned player keep a `play-template.html` in their folder; the build scripts prefer it over the generic template, which makes `--force` safe.

Preview any game locally with `python -m http.server 8000 --directory <game>`, or run `python tools/serve.py` in the hub and open `http://127.0.0.1:8892/ifhub/app.html?game=<game>` to see it inside the hub.

## 3. Ship to the hub

From the hub repo:

```bash
python tools/ship.py <game>                   # full: verify, wrapper pages, register, publish, push hub
python tools/ship.py <game> --local           # register only; preview the hub on disk
python tools/ship.py <game> --refresh-pages   # rewrite index.html from the current template
python tools/ship.py <game> --clean-wrappers  # delete source.html / walkthrough.html an older hub generated
python tools/ship.py <game> --message "msg"   # commit message for the game repo
python tools/ship.py <game>... --list         # list the game(s) in the hub (hub = yes); nothing is republished
python tools/ship.py <game>... --unlist       # take the game(s) out of the hub (hub = no); nothing is republished
python tools/ship.py --status                 # which games the hub lists
python tools/ship.py <game> --wait            # ship, then wait until the game and the hub are live
```

Around shipping:

```bash
python tools/conf.py <game>... --set description="..."   # change ifhub.conf lines; also --add-tag, --remove-tag, --show
python tools/status.py [--deployed] [--json]            # every game folder: listed, branch, uncommitted, unpushed, remote, live
python tools/wait_live.py <game>... [--hub]             # wait for a Pages deploy and check the live address
```

Steps, in order:

1. **Contract check** — `ifhub.conf` with `engine` and `title`, `play.html` present, `source =` (if given) exists.
2. **Landing page** — `index.html` via `tools/web/generate_pages.py` when missing. Source and walkthrough views are not files in the game folder; the hub renders them from the raw source and the walkthrough txt files.
3. **Publish** — `tools/publish.py` commits everything in the game folder and pushes to `<org>/<game>`; on a first publish it creates the repo, adds the Pages workflow, and enables Pages. Every git and gh step is checked: if any fails the script exits non-zero and shipping stops here, with the hub registry untouched. The org is `IFHUB_GH_ORG` (default `Johnesco`); the commits carry `Co-Authored-By: $IFHUB_COAUTHOR` when that is set and no trailer otherwise, so set it when Claude is driving and leave it unset when you ship by hand. It refuses to publish from any branch but the one the remote deploys from (a clean checkout left on a feature branch would otherwise commit, push, deploy nothing, and report success), and it finishes a push that an earlier run committed but failed to send. It also refuses when `origin` points at any repo other than `<org>/<game>`, so a mis-set remote cannot push a game into some other repository.
4. **Register** — runs `tools/build_games.py`, which regenerates `site/games.json` and `site/cards.json` from every `ifhub.conf` under the `workspaces.json` roots. Title, author (the card subtitle), description, tags, and version fields come from the conf; URL fields (`sourceUrl`, `walkthroughUrl`, `testsUrl`, `landingUrl`) are only emitted when the file exists.
5. **Push hub** — `tools/push_hub.py` regenerates the registry once more, commits `site/games.json`, `cards.json`, `hubs.json`, and pushes. The hub redeploys from `master`.

**Publishing and listing are separate (#156).** Shipping puts a game online at its own address, `<org>.github.io/<game>/play.html`, and never changes whether the hub lists it. The hub lists a game when its `ifhub.conf` says `hub = yes`. `--list` and `--unlist` change only that line: they take several games, rebuild the registry once and push the hub, and no game is rebuilt or republished. `--list` refuses a game that is not online. The changed `ifhub.conf` is committed in the game's repo, and pushed only when it is that repo's one unpushed commit, so a visibility change never publishes other work. A new game is not listed by its first ship; run `--list` when it is ready.

**Publishing comes before registering on purpose.** The registry is what puts a card on the live hub, so it is not written until the game is actually online. A failed publish leaves the hub exactly as it was, rather than advertising a URL that 404s (#101, #98).

A first publish is decided by whether the folder has a **remote**, not by whether it has a `.git` directory. Running `git init` to keep local history while building a game is ordinary and does not mean the game was ever published; a folder with history but no remote is adopted — its remote created and its existing commits pushed.

`--local` rebuilds the registry on disk and stops before step 4. Steps 4 and 6 are the only ones that touch GitHub.

## 4. The showroom

There are two hubs (#163). The **workshop**, `johnesco.github.io/ifhub/`, is everything above: a push to a game's repo changes what it shows, and it lists the games that say `hub = yes`. The **showroom**, `iamnotastone.com/ifhub/`, is for finished work. It shows the version of a game that was last copied into it, and nothing reaches it except through one command:

```bash
python tools/showroom.py <game>...            # copy each game, as committed now, with its card
python tools/showroom.py --hub                # copy the hub's own pages (library, player, themes)
python tools/showroom.py <game>... --remove   # take the card and the copy out
python tools/showroom.py --status             # per game: in the showroom or not, and whether the copy matches
python tools/showroom.py ... --dry-run        # say what would change; write nothing
python tools/showroom.py ... --tree <folder>  # write a trial tree; commit and push nothing
python tools/serve.py --tree <folder>         # look at a trial tree (or the gallery repo) locally
python tools/check_links.py --showroom [--deployed]
```

- **Where it lives.** The `showroom` block of `workspaces.json` names the gallery repo (`../iamnotastone.github.io`), the hub's folder in it (`ifhub`) and its address. The hub's `site/` files sit at `ifhub/`, each game at `ifhub/<game>/`: the games are inside the hub's folder there, not beside it, and `showroom.py` switches the layout in `tools/lib/paths.py` accordingly (`./` and `../`).
- **What a game snapshot copies.** The files the game's Pages workflow publishes (`web/*`, `lib`, `assets`, `audio`, `sfx`, `src`, and the root's html, txt, ni, ink, json, bas, js, css, rez and story files), plus `ifhub.conf`, read from the game repo's HEAD commit. Uncommitted work is never copied. The game is copied whole, with its own interpreter. Its `index.html` is not copied; the showroom writes a one-line page there that opens the game in the hub's player.
- **What `--hub` copies.** `site/` at the hub's HEAD, without `games.json` and `cards.json`. A real run requires the checkout to be at `origin/master` with nothing uncommitted under `site/`. A merge to `master` changes the workshop at once; the showroom changes only when this is run. Snapshotting a game does not carry hub changes along.
- **Only what changed is written.** Each file is compared by content with what the showroom holds. A group is not a unit: every member is its own snapshot, and several games in one command make one commit in the gallery repo.
- **The showroom has its own registry.** `ifhub/games.json` and `ifhub/cards.json` are rebuilt from the copies, so a card says what the snapshotted version says. A game is listed there because its folder is there; `hub =` is not read. A group's card is built from the members that are in the showroom, and a member whose primary is not there gets a card of its own. `ifhub/showroom.json` records the commit each copy came from, which is what `--status` compares.
- **No `johnesco.github.io` address.** If any file a snapshot would put in the showroom contains one, the command stops and writes nothing. Fix the game (or the hub), commit, and run it again.
- **Before a real run** the gallery repo must be on its default branch, level with its remote, with nothing uncommitted under `ifhub/`. The commit message names each game and the commit it came from; `IFHUB_COAUTHOR` adds a trailer as it does for `publish.py`.
- `ifhub/.gitattributes` turns line-ending conversion off for the folder, so a copy stays byte for byte what the game committed.

## 5. Snapshots and versions

Publish whenever the game is worth showing; `ship.py` is idempotent. To keep an older state visible next to the current one, give it its own folder and repo (`zork1-v1`, `zork1-v2`, ...) and mark the group with `versionOf` / `versionPrimary` in `ifhub.conf`; the landing page for the group is generated by `tools/build_landing.py`. The same fields group a tutorial's steps (`groupKind = steps`) and one game's engine editions (`groupKind = editions`, where each edition keeps its own landing page). A plain git tag in the game repo is enough when the old state does not need to stay playable.

## 6. Adding an engine

1. Make a workspace `C:/code/text-games/<engine>/` and add its root to `workspaces.json`.
2. Give it `tools/build.py <game>` that produces the folder in section 1. Copy `theme-listener.js` from an existing workspace into the player so hub themes apply.
3. Add a highlighter for the engine's source to `site/app.js` (Inform 7, Rez, Ink, BASIC and Chord exist; add the source extension to the Pages workflow in `tools/publish.py` and to `ENGINE_SOURCE_EXT`, then `python tools/check_drift.py --fix` to roll the changed workflow out — a game only picks it up when it is next published), or have games ship their own `source.html` and set `sourceBrowser = yes`.
4. Add a `<engine>/CLAUDE.md` with the authoring rules, and a row to the table in section 2.

The hub itself does not need to know the engine name; `build_games.py` copies whatever `engine =` says into `games.json`, and `hubs.json` can filter on it.

## 7. Where things live

| Thing | Location |
|---|---|
| Engine workspaces and game repos | `C:/code/text-games/<engine>/<game>/` (each game its own repo). Workspaces: `i7` (Inform 7 + Z-machine), `ink`, `rez`, `basic` (all BASIC dialects), `sharpee` (Chord and TypeScript) |
| Workspace tooling | `C:/code/text-games/<engine>/tools/` — each engine folder is a git repo (branch `main`) holding only `tools/`, `CLAUDE.md`, `README.md`, and for I7 and Sharpee `reference/`; the game folders inside it are ignored because each game is its own repo. Remotes: `Johnesco/inform7-workspace`, `ink-workspace`, `rez-workspace`, `basic-workspace`, `sharpee-workspace` |
| Inform 7 language references, interpreters, test framework | `C:/code/text-games/i7/reference/`, `i7/tools/interpreters/`, `i7/tools/` |
| ifPlayer (I7 test runner and report format) | `C:/code/text-games/ifPlayer/` — repo `Johnesco/ifplayer` |
| Local preview server | `tools/serve.py` in the hub: `site/` at `/ifhub/`, every game folder at `/<game>/`, one port |
| The hub | `C:/code/ifhub/` — repo `Johnesco/ifhub`, site deployed from `site/` |
