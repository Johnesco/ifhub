# Hub tools

Every routine hub task is one of these commands: none of them needs an assistant, and anything a dashboard or an assistant does should be one of them (#160).

These scripts run on the receive side only. They never compile, run, or test a game; that happens in the engine workspaces (`C:/code/text-games/<engine>/tools/build.py`). The folder contract and the whole workflow are in `docs/publishing.md`.

| Script | Purpose |
|---|---|
| `ship.py <game> [--local] [--refresh-pages] [--wait] [--message "msg"]` | The intake. Verifies the folder contract, writes the landing page when missing, publishes the game, rebuilds the registry, pushes the hub. It does not change whether the game is listed. `--local` stops after registering; `--wait` waits until the game and the hub are live; `--clean-wrappers` deletes old generated source.html / walkthrough.html |
| `ship.py <game>... --list` / `--unlist` | Visibility only: sets `hub = yes` / `no` for one or several games, commits the conf in each game repo, rebuilds the registry once and pushes the hub. Nothing is republished. `ship.py --status` prints which games are listed |
| `conf.py <game>... --set key=value` / `--add-tag` / `--remove-tag` / `--show` | Changes lines of a game's `ifhub.conf` (title, description, tags, ...), commits the conf in the game repo, rebuilds the registry and pushes the hub. `--local` pushes nothing. Does not set `hub` |
| `status.py [<game>...] [--deployed] [--json]` | Read-only report on every game folder: engine, listed, branch, uncommitted files, unpushed commits; `--deployed` adds whether the remote has the local commit and whether the game answers on the live site |
| `wait_live.py <game>... [--hub]` | Read-only: waits for the Pages deploy of the pushed commit and checks the live address. Exit code 1 when something is not live |
| `showroom.py <game>...` / `--hub` / `<game>... --remove` / `--status` | The only way anything reaches the showroom (`iamnotastone.com/ifhub/`, #163). Copies a game's web files from its HEAD commit, or the hub's pages from `site/` at master, into the `ifhub/` folder of the gallery repo named in `workspaces.json`; writes only the files that changed; rebuilds the showroom's own `games.json` and `cards.json` from the copies; commits and pushes the gallery repo. Refuses a file that names a `johnesco.github.io` address. `--dry-run` writes nothing; `--tree <folder>` writes a trial tree and commits nothing |
| `build_games.py` | Regenerates `site/games.json` and `site/cards.json` from every `ifhub.conf` under the `workspaces.json` roots. Title, author, description, tags, and version fields all come from the conf. Idempotent; run by ship and push_hub |
| `publish.py <game> ["message"]` | Commits and pushes a game folder to `Johnesco/<game>`. First run creates the repo, adds the Pages workflow, enables Pages |
| `push_hub.py <game> [--message "msg"]` | Rebuilds the registry, commits and pushes `site/games.json`, `cards.json`, `hubs.json` |
| `serve.py [--port 8892]` | Local preview: serves `site/` at `/ifhub/` and every game folder at `/<game>/` on one port, the GitHub Pages layout. The `hub-site` launch config runs it. `--tree <folder>` serves a showroom tree (the gallery repo, or a trial folder) instead |
| `check_links.py [--fix]` | Verifies every URL in the registry resolves to a file on disk; `--fix` drops broken optional URLs. `--showroom` checks the showroom's registry against its copies, and with `--deployed` against its live address |
| `check_groups.py [--all] [--showroom [--tree <folder>]]` | Prints how the games are grouped into cards (each group, its members in order, the main game or its stand-in) and reports grouping problems: a group without its main game, a game alone in its group, two main games, members that disagree on `groupKind`, two cards with one title. Exit code 1 on a problem. Reads only. |
| `build_landing.py --all` or `<base>` | Regenerates the landing page of a versioned group (zork1, dracula) from the group data in `games.json` and the primary folder's `landing.json` |
| `build_topaz.py [--preview]` | Rebuilds `site/fonts/TopazDoubleSerif.ttf`, the Amiga theme's Topaz, by parsing the AmigaOS disk font vendored in `fonts/TopazDouble/` and tracing each pixel into TrueType outlines. Needs `pip install fonttools`; nothing else in the hub does. `--preview` prints sample glyphs as text |
| `web/generate_pages.py` | Writes a game's landing page (index.html) from `web/landing-template.html`; used by ship. The only file the hub writes into a game folder |

`lib/`: `paths` (hub root, site dir, workspace discovery), `git` (git and gh helpers), `output`, `process`, `web` (template substitution).

`fonts/`: vendored source for fonts the hub builds rather than downloads. Each folder carries a `SOURCE.md` with the upstream commit and blob hash.
