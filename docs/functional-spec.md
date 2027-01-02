# IF Hub — Functional Specification

> What the hub site does today. How games get here is in `docs/publishing.md`; how work happens is in `docs/sdlc.md`.

## 1. What IF Hub is

IF Hub is a static site at https://johnesco.github.io/ifhub/ that shows interactive fiction games next to their source code and walkthroughs. It is receive-only: games are built and tested in their engine workspaces and published to their own GitHub Pages repos (`johnesco.github.io/<game>/`); the hub lists and displays them.

- Pure static site: no server, accounts or tracking. Deployed by GitHub Actions from `site/` on every push to `master` that touches it.
- Nothing from a game is copied into the hub. Every game asset loads from the game's own URL. All repos live under `johnesco.github.io`, so iframes, `fetch()` and `postMessage` are same-origin.
- The data files (`games.json`, `cards.json`) are generated from each game's `ifhub.conf`; nothing in them is edited by hand.

## 2. Pages

| Page | File | Purpose |
|---|---|---|
| Library | `index.html` | a grid with one card per game; a card expands to take the page; search, an Engine filter, a demos toggle, theme picker |
| Player | `app.html` | one game under a thin bar, with its source, walkthrough, tests and stylesheet as optional panels in a resizable split view |
| Walkthrough viewer | `walkthrough.html?game=<id>` | renders a game's walkthrough files; used by the player pane and standalone |

Shared scripts: `themes.js` (themes, §5), `hub.js` (loading `games.json`/`cards.json` plus `hubs.json`, resolving `?hub=`, filtering; a failed load shows a message instead of an empty page), `search.js` with `search.css` (the text search, §4, used by the player and the walkthrough viewer), and `crt.css` (the CRT scanlines, §5.4, used by the landing page and the player). The player's code is in `app.js` and `app.css`; the library's is in `library.js`.

### 2.1 Library

`index.html` is a grid of cards, one per game. A group of versions, tutorial steps or engine editions is one card (§3.2). A card expands to take the page and say everything the hub knows about the game; **Play** there opens the player. The page's code is `library.js`.

- Fetches `cards.json` and `hubs.json`. The masthead holds the title and a one-line description, then the controls: a search box, an Engine filter, a **Demos and tutorials** checkbox, the "Style" theme picker (§5.1, persisted in `localStorage` under `ifhub-theme`) and the CRT checkbox (§5.4). CRT draws its scanlines over the whole page.
- One grid, sorted by title. A card shows the title, one line (the first sentence of `description`), the engines of its members, and for a group a count: "5 versions", "16 versions" for a tutorial (its lessons, not counting the finished game) or "3 engines".
- **Demos and tutorials** is on by default. Off, it hides every card whose tags include `demo` or `tutorial` (for a group, the primary's tags).
- Search matches the title, description, author and member labels. The Engine filter lists the engines present, with every BASIC dialect under "BASIC"; a group matches when any member does, so Ink still finds Cloak of Darkness. When nothing matches, a line says so.
- **Clicking a card expands it.** The grid, the filters and the page footer give way to the card: a **Library** button, the title and author, and, for a single game, **Play**. Directly below, for a group, two columns:
  - **The members**, as buttons, each with a line about itself (its description, or the first sentence of its `summary`): versions with the primary first and then newest first; steps numbered in order ("3. Scenery", from the label "v03 — Scenery") with the finished game last; engine editions as equals. Picking one changes the text beside it and what Play starts; it does not leave the page.
  - **The selected member**: its `summary` and `features` when the game wrote them, else its description, else the card's description; and under that text, **Play** for that member. This column is sticky (#166): it stays in view while a long list of members scrolls, so Play is never far from the member just chosen. Text taller than the window scrolls inside the column, and Play keeps to the window's lower edge. In a window too narrow for two columns (760px and under) the list is one column of names with their lines hidden, and the selected member opens in place: its text and then Play, right under its name. Under long text Play keeps to the window's lower edge until the end of the text reaches it.
  A single game has no members and goes straight to About. The card does not show the game's opening text: a start screen says little about a game and can mislead.
  - **About**: the description, then the game's `aboutHtml` and `outroHtml`. In a group whose primary has no `summary`, the description is already beside the members and is not repeated here. A long about text shows the description and a **Read the whole story** button that unfolds the rest.
  - **More about this game**: the game's `links`. **Credits**: its `creditsHtml`, or the author and engines when it has none. **Tags**.
- A game with no `landing.json` still has an expanded card: its description, credit line and tags.
- Text a game supplies as HTML is cleaned before it is shown: paragraphs, lists, emphasis, code and links (http, https or a path) are kept, headings become small headings, and scripts, styles, classes and handlers are dropped.
- **Play** is the only way into a game and opens the player (§2.2) on the selected member. A card opens on its primary, or on the first step of a tutorial; with the Engine filter or a collection on, on the first member that matches. The library does not link to a game's bare `play.html` or its landing page.
- **Library**, Escape, or the browser's Back button closes the card and returns to the grid at the card that was open.
- The address bar is always a link to what is shown: `?q=<text>`, `?engine=<key>`, `?demos=0`, and `#<id>` for the expanded card. `#<id>` may be a card's id or a member's: a member's id opens its card on that member. Opening a card adds a history entry; everything else uses `history.replaceState`.
- Old collection links still work. `?hub=<id>` for an engine collection becomes the Engine filter (`?hub=ink` is rewritten to `?engine=ink`). For a tag collection it narrows the grid as before, the page title becomes "<collection> — IF Hub", and a line above the grid says "Showing the <collection> collection" with a link that shows all games. `hubs.json` (§3.3) is kept for these links; nothing on the page lists the collections.
- A short "about" paragraph, a one-line credits row and a link home to iamnotastone.com close the page.
- **Visits are counted on the showroom only** (`count.js`, #164). On iamnotastone.com the hub loads the gallery's GoatCounter and counts three things: the library (`<hub>/`), a card opened in it (`<hub>/#<card id>`), and a game opened in the player (`<hub>/app.html?game=<id>`, without the view, theme or bar settings; choosing another member in the player counts that member). On any other host, the local preview included, nothing is loaded and nothing is sent. Game files are never touched: nothing is injected into a game, and a game page inside the player's frame is not counted again.

### 2.2 Player (`app.html`)

URL parameters: `?game=<id>` (default: first game), `?view=<panes>` (for example `game+source`, `walkthrough`), `?theme=<id>`, `?crt=1` (scanlines over the game pane, §5.4), `?bar=0` (the bar hidden), `?hub=<id>` (the collection the Library link returns to; it no longer filters anything in the player).

The address bar is always a shareable link to what is on screen: every version, view, style, CRT or bar change rewrites those parameters with `history.replaceState` (not `pushState`, because the game iframe adds its own history entries). Defaults stay out of the URL: the game-only view, the Classic theme, the "all" collection, CRT off, and the bar shown. An overlay game shows its own overlay but keeps the `theme` it arrived with, so switching to a non-overlay game applies it.

The player holds one game. There is no collection or game selector: another game is chosen in the library, which the Library link returns to.

Bar, in order: the Library link (keeps the collection filter); the game's title; a group menu, only when the game belongs to a group (§3.2), in the order its kind gives and loading the chosen member in place: it reads Version, Step or Engine; in a steps group, a **Next step** button that loads the following step (not shown on the last step or on the finished game); the panel buttons Source, Guide (the walkthrough viewer), Tests and CSS; the **Style** pulldown; the **CRT** button; **Hide bar**. For a group the title is the primary's with its trailing parenthetical removed ("Zork I (Current)" reads "Zork I"), since the menu beside it names the version.

Style is a pulldown of the theme choices (§5.2) and CRT is an on/off button for the scanlines (§5.4); both sit in the bar itself (#174). Volume is not in the bar: a game with sound carries its own control (§6).

Hide bar removes the bar so the game has the whole window, and leaves a small Show bar tab at the top right. The state is `?bar=0`, so a link or a reload keeps it. It replaces the old Full Page link to the game's bare `play.html`.

Panels: the game opens alone. Source, Walkthrough, Tests and CSS are mutually exclusive and open beside it; clicking the open one closes it. A button appears only when the game has that file: Guide needs `walkthroughUrl`, Tests `testsUrl`, CSS `styleUrl`. While a panel is open a Game button appears before them; turning it off gives the panel the full width, which is what a `?view=source` link opens. The combination is written to `?view=`. A link to a panel the game lacks opens Source.

Layout: CSS grid with the game pane, a 5px resize handle (mouse and touch) and the side pane; each pane at least 200px. Below 1024px the source sidebar is hidden; below 800px the layout is a single column with the game above the side pane. At any width a lone pane (the game alone, or Source, Guide, Tests or CSS alone) fills the whole area below the bar. Below 800px the bar wraps onto several lines.

Panes:

- Game: iframe of `playUrl`.
- Source: §4.
- Walkthrough: iframe of `walkthrough.html?game=<id>` when the game has `walkthroughUrl`, otherwise "Not available".
- Tests: iframe of `testsUrl`, whatever report page the workspace produced (Inform 7 games ship an ifPlayer report).
- CSS: the stylesheet at `styleUrl`, rendered through the source viewer's code table (§4) with the CSS highlighter, so line numbers, search and the theme's syntax colors come free; the toolbar's file label shows the stylesheet's name. The hub shows the file the game names and reads nothing out of `play.html`.

Ctrl+F or Cmd+F focuses the source search while the Source or CSS pane is visible.

### 2.3 Walkthrough viewer (`walkthrough.html`)

Looks `?game=<id>` up in `games.json`, takes the game folder from `walkthroughUrl`, and fetches `walkthrough.txt`, `walkthrough_output.txt` and `walkthrough-guide.txt` from it. One view. It opens with only the spoiler warning and three buttons: **Show all** (every command with the game's reply, under the guide's section headers), **Replay** (typed playback at 0.5x to 4x; Space, arrow keys and 1 to 4 control it) and **Commands only** (the numbered command list, with guide sections and a navigation sidebar when a guide exists). Until a replay is started, a line under the opening text says how to start it. Without a transcript, Show all and Replay are disabled and the command list is shown straight away; a game that ships only the guide still gets Commands. Download links for the commands and the guide. Replay speed is stored per game under `ifhub-wt-<id>-replay-speed`.

### 2.4 Per-game pages (served in place)

A game repo publishes `play.html` (its own player), `index.html` (a landing page the hub writes once, linking Play plus the hub's Source and Guide views; it is the game's front door on its own site, for visitors who arrive there directly, and the library does not link to it), its raw source file, its walkthrough text files, and optionally the stylesheet named by `style =`. Player pages include `theme-listener.js` so hub themes apply (§5.3). The full contract is in `docs/publishing.md`.

## 3. Data

### 3.1 `games.json`

One entry per game, generated from its `ifhub.conf`. URL fields are emitted only when the file exists at build time.

Every address in the registry is relative to the hub's folder (`../zork1/play.html`), never to the domain root, so the hub works from any address (#154). Where the game folders sit relative to the hub is one setting, `GAMES_FROM_HUB` in `tools/lib/paths.py`; today they sit beside it.

| Field | Meaning |
|---|---|
| `id` | the game folder name, e.g. `zork1-v3` |
| `title`, `author`, `description` | from the conf; `author` is the card subtitle |
| `engine`, `tags` | used by collections and by the source highlighter |
| `playUrl` | `../<game>/play.html`, always present |
| `sourceUrl`, `sourceLabel`, `sourceBrowser` | the raw source file, or the game's own `source.html` when `sourceBrowser` is true (only when the conf says `sourceBrowser = yes`); the label shows in the pane toolbar |
| `walkthroughUrl` | `../<game>/walkthrough.txt`, or `walkthrough-guide.txt` when only the guide exists; its folder is where the viewer reads from |
| `testsUrl` | `../<game>/tests.html` when the file exists |
| `styleUrl` | the stylesheet named by `style =`, when the file exists; shown in the CSS pane |
| `landingUrl` | `../<game>/` when the game has an `index.html` |
| `sound` | `blorb` for games with embedded audio |
| `overlayLabel` | the name the Style dropdown gives the game's own look (§5.2); optional, the entry reads "Game's own look" without it |
| `versionOf`, `versionLabel`, `versionOrder`, `versionPrimary`, `versionPrimaryLabel` | group data (§3.2) |
| `group`, `groupTitle`, `groupKind`, `groupLabel`, `groupRank`, `groupMain` | on every member of a group of two or more, the group as `build_games.py` resolved it (§3.2): the key the members share, the name the player's bar shows, `steps` or `editions` (absent means `versions`), the member's name in the menu, its place in reading order, and `true` on the main game. The player reads these and works nothing out itself (#169) |

### 3.2 `cards.json`

Generated from `games.json`: one card per game or group. Fields: `id`, `base`, `title`, `meta` (the author), `description`, `playUrl`, `landingUrl`, `engine`, `tags`, and when present `sound`, `sourceUrl`, `walkthroughUrl`, `testsUrl`, `styleUrl`. A group card adds `primaryLabel`, `groupKind` when it is not `versions`, and a `versions` list (`id`, `label`, `playUrl`, `landingUrl`, `engine`, `tags`, `description` when the member has one, plus the optional URL fields); its `title` is the primary's without the trailing parenthetical; `base` is the group's key.

A group is every game that names the same key with `versionOf` (#169). The game whose id is the key, or that says `versionPrimary = yes`, is the main game and belongs to the group without naming it; so does an id of the form `<key>-vN` when the key is in use. A group exists whenever one of its members is present. When the main game is absent, a member stands in for it on the card (the newest version, the last step, the first edition), and the card lacks only the long text, which lives in the main game's `landing.json`. A member's label is its `versionLabel`, else what its title says in parentheses; its order is `versionOrder`, else the number in its id. `python tools/check_groups.py` prints the groups and reports a group without its main game, a game alone in its group, two main games, members that disagree on `groupKind`, and two cards with one title.

What an expanded card shows (§2.1) is read from the game folders when the registry is built:

- From the primary's optional `landing.json` (`docs/publishing.md`): `aboutHtml` (its `introHtml`), `outroHtml`, `creditsHtml`, `links` (a list of `label` and `url`). Links in this text are written relative to the game's folder and rewritten for the hub; `hub:<page>` is a link into the hub, and for the card and each member its `summary` and `features` from the file's `versions` map.

A group is one of three kinds, set by `groupKind` in the main game's `ifhub.conf` (any member may state it, so the kind survives without the main game):

| `groupKind` | The members are | Menu | Order | Landing page |
|---|---|---|---|---|
| `versions` (default) | releases of one game (Zork I, Dracula) | Version | primary, then newest first | one page for the group, from `build_landing.py` |
| `steps` | ordered lessons (Family Zoo) | Step | first step first, the primary (the finished game) last | one page for the group |
| `editions` | the same game in several engines (Cloak of Darkness) | Engine | primary, then by `versionOrder`, then by label | each edition keeps its own |


### 3.3 `hubs.json`

The list of collections, kept so old `?hub=<id>` links resolve (§2.1) and so the player's Library link can return to one: `id`, `title`, `description`, and `filter`, which is `{ "engine": ... }`, `{ "tag": ... }`, both (AND), or `null` for everything.

## 4. Source viewer

- Fetches `sourceUrl`, or `styleUrl` while the CSS pane is showing (each cached per game), normalizes line endings, and renders a numbered table with syntax highlighting. The eight highlight classes follow the selected theme, from its `syntax` block (§5.1); search hits follow it too, drawn as inverse video from the same palette.
- Highlighters by engine: Inform 7 (the default: headings, strings, text substitutions, comments, keywords, tables), Rez (`@element` blocks, comments, strings), Ink (knots and stitches, choices, diverts, tags, logic lines), BASIC for wwwbasic, applesoft, bwbasic and qbjc (line numbers, keywords, strings, REM comments), Chord for sharpee (`##` comments, header fields and phrase keys, `create` headings, structural keywords, kinds, traits and states, strings, numbers; a line is colored only when its opening words read as code, so prose paragraphs stay plain apart from `{markers}`), and CSS for the stylesheet pane (comments, at-rules, selectors, property names, custom properties, strings, numbers and colors, `!important`; the scanner carries its state across lines, so multi-line comments, values and nested blocks color correctly, and a one-line comment at column 0 is a heading row).
- Navigation sidebar (220px, hidden below 1024px): Inform 7 Volume/Book/Part/Chapter/Section headings, Rez elements, Ink knots and stitches, BASIC REM lines, and for a stylesheet its comment banners plus its keyframes, media queries, font faces and layers. Clicking scrolls to the line and marks it active.
- Search: Ctrl+F, at least two characters, 200ms debounce, highlighted hits with a current-hit marker; Enter and Shift+Enter step through, Escape clears. It walks text nodes, so highlighting is preserved, and marks every occurrence in a line rather than the first alone. The source pane and the walkthrough viewer share one implementation, `site/search.js`, styled by `site/search.css`; each supplies its own container and element selector.
- Browser mode: when `sourceBrowser` is true the pane iframes the game's own `source.html` instead. Used by zork1-v0 (multi-file ZIL browser) and dracula-v0 (annotated BASIC).

## 5. Themes

### 5.1 Platform themes

Fifteen themes live in `themes.js`: classic (default), dos, apple2, c64, amiga, mac, atarist, cpm, atari8, trs80, sepia, midnight, forest, lavender, solarized. Each defines `chrome` (hub UI colors and font), `game` (colors, fonts and sizes pushed into game pages), `syntax` (the source pane's eight highlight colors) and `scrollbar`. The choice persists in `localStorage` under `ifhub-theme`; pages apply the chrome by setting CSS custom properties on the root element. Fonts load on demand from two places: Google Fonts for the hub chrome faces, and the hub's own `fonts.css` for the machine character sets it self-hosts.

Classic is an ordinary theme: it is the default, and it is applied like any other rather than meaning "leave everything alone". Every theme reaches every surface — hub chrome, the source pane, the walkthrough viewer, the game and the tests report — and all of them follow the same selection, so a shared `?theme=` link looks the same for the reader as for the sender.

Every text pairing a theme draws (page, cards, toolbar, buttons, chips, badges, code, and the game panes' text, input, emphasis, headers and status line) meets WCAG AA contrast of 4.5:1, with one deliberate exception: Solarized's muted text on its card background stays at Solarized's own 4.1:1. The `syntax` block carries its own values rather than deriving them from the chrome, because the narrow palettes cannot supply eight hues: a phosphor terminal or a black-on-white Mac separates the classes by brightness, the way those machines did, and Apple II, CP/M, TRS-80, Macintosh and Atari ST are written that way. Every syntax color clears 4.5:1 against its own theme's `codeBg`, except comments, which are meant to recede and are held at 3:1 while also being italic, and Solarized, which keeps its own ratios as it already does elsewhere.

A theme named after a system puts that machine's own character set in the game pane, because the game is where the platform illusion has to land. MS-DOS renders in IBM VGA 8×16, Apple II in the 40-column character ROM, Atari 800 in ATASCII, Atari ST in the TOS system font, TRS-80 in the Model III ROM, the C64 in its own character ROM and the Amiga in the AmigaOS 1.2/1.3 Topaz, and CP/M keeps VT323 because Kaypro terminals emulated the ADM-3A. Google Fonts carries none of the first seven, so `site/fonts.css` declares them against files in `site/fonts/` and `ensureRetroFonts()` injects that stylesheet into the hub and into every game iframe — a browser downloads only the face the selected theme names. Each face is a bitmap traced to outlines, so each theme's `bufferSize` is that face's native pixel height or a whole multiple of it (16px for IBM VGA 8×16, Print Char 21, Candy Antics, Project Jason Tall, Pet Me 64 and Topaz; 24px for the Model III face); moving off those values is what makes a pane blurry. No font carries a CRT effect: a scanline look distorts the glyphs, so it belongs on the screen, where it can be tuned and switched off, and never in the outlines, where it only resolves at a few sizes and goes lumpy at the rest. Topaz is built from the Amiga disk font by `tools/build_topaz.py`, which traces every pixel, so the file can be regenerated rather than edited. The source, walkthrough and tests panes keep their readable fonts and follow the theme in color only. A BASIC game draws its own text into a canvas, which no stylesheet can reach, so it keeps the emulator's font whatever the theme.

A theme named after a system uses that system's palette: MS-DOS is CGA light gray on black with the Norton blue for fills, Commodore 64 draws every value from the C64 palette exactly — white on the machine's blue in the game pane, black behind the source with yellow, light green and cyan on it — and Amiga anchors on Workbench 1.3's four colors, white text on Workbench blue with orange kept for the chrome, and the secondary shades held to tints of those same two hues, Atari 800 is GRAPHICS 0 — the stock `$94` blue with its text one luminance step above stock, because GRAPHICS 0 can only vary luminance within the background's hue and the stock `$9A` is 3.74:1, with its chrome drawn from the same hue a step darker so the screen reads as the lit thing in its frame, every value a GTIA palette entry —  TRS-80 is the Model III's white-gray phosphor on black, CP/M (Kaypro) is green phosphor on black, Apple II is green phosphor, Macintosh and Atari ST are black on white. Where a theme names a machine Infocom shipped on, its status line is drawn in reverse video, because that is what every Infocom interpreter did: the Amiga's is a white bar with blue text, the Atari ST's a black bar with white, the MS-DOS and TRS-80 ones light bars with dark text.

### 5.2 Style dropdown and overlays

In the player the Style dropdown lists the platform themes, then a separator, then **Native**. A game has its own look when its `ifhub.conf` names a stylesheet with `style =` (`styleUrl` in the registry; `overlayLabel` alone still counts). Its own look comes first in the dropdown, before the themes, and is that game's default.

Native is the one entry that is not a theme: it injects nothing into pages the hub did not write — the game's own player, its own `source.html` when it ships one, and the workspace's tests report — so they can be seen as their author built them. Surfaces the hub does write (chrome, the source pane, the walkthrough viewer) still need colors and fall back to classic. Under Native the ifPlayer tests report therefore shows its own light theme inside a dark hub, which is what Native asks for.

There are two choices, kept apart (#170). The hub's theme, picked in the library or on a plain game, is stored in `localStorage` under `ifhub-theme`: it colors the library, the player's bar and panels, and every game with no look of its own. A game with its own look opens in that look whatever the hub's theme is, with the bar and panels around it in the hub's theme. Its own look is a default, not a lock: a theme chosen in the dropdown while that game is open, Classic and Native included, overrides it for that game only, is stored under `ifhub-theme-game:<id>`, and survives switching away and back; choosing the game's own look again removes it. The selection lives in the URL as `?theme=` (omitted when it is the game's default); on a link to a game with its own look, `?theme=` overrides that game alone. Choosing a platform theme injects a style block into the same-origin game, source-browser, walkthrough and tests iframes, using engine-specific CSS builders chosen by the game's `engine` (Parchment for Inform 7 and Z-machine, Ink, BASIC for every BASIC dialect, Rez, Sharpee, and the test report; Sharpee pages are themed through their `--theme-*` variables plus explicit rules for the menu bar, dropdowns, status bar, input line and dialogs), and posts `ifhub:applyTheme` to the game. Choosing the overlay posts `ifhub:restoreOverlay`.

### 5.4 CRT

CRT ON lays horizontal scanlines over the screen: in the player over the game pane only, so source, walkthrough and tests stay plain; on the landing page over the whole page, fixed to the viewport so it stays in place as the page scrolls. It is off by default, one setting for the whole hub rather than one per theme, saved in `localStorage` under `ifhub-crt`, and offered beside the theme picker on both the landing page (a checkbox) and the player (a button in the bar). A `?crt=1` link turns it on for that view without changing the reader's own saved setting, the way a `?theme=` link does. Under **Native**, which asks the hub to inject nothing into the game, the control is hidden and no scanlines are drawn, whatever the setting says; the setting itself is kept, so the next platform theme brings CRT back as it was, and `?crt=1` leaves the URL until then.

The lines are drawn on the screen, never carved into a typeface: fonts whose outlines carry a scanline effect only resolve at a few sizes and go lumpy at the rest, which is why none is used (§5.1). Because the overlay sits in the hub above the game's iframe, it works over every engine, BASIC's canvas included; on either page it takes no pointer input, so everything under it stays clickable.

The pattern is sized in whole device pixels, not CSS pixels. On a display scaled to 125% a 2px period would be 2.5 device pixels and the lines would go uneven, so `alignCrtOverlay()` in `themes.js` — one implementation, called by both pages, drawing the pattern `crt.css` defines — picks a period of about 2.4 CSS pixels rounded to whole device pixels, with a one-device-pixel dark line, and shifts the pattern so its first line lands on a pixel boundary even when the pane itself starts partway through one. It re-aligns on resize and zoom, which change the ratio, and when the pane moves.

### 5.3 Message protocol

| Message | Direction | Fields | Purpose |
|---|---|---|---|
| `ifhub:applyTheme` | hub → game | `game`, `scrollbar` | apply the theme colors; the game adds `body.platform-theme-active` and hides its own effects |
| `ifhub:restoreOverlay` | hub → game | | remove the theme and restore the game's own overlay |

## 6. Sound controls

The hub has no sound controls (#148). A game with sound carries its own: its page loads `sound-control.js`, which its engine workspace's build adds, and that script puts one master volume over everything the page plays and draws a small floating control (a speaker icon; a slider and a Mute button behind it) once audio starts. It works at the game's own address and inside the player alike, and a game without sound never shows it. The setting is kept in the browser under `ifhub-audio-volume` (0 to 100) and `ifhub-audio-muted`, shared by every game on the same site. No message passes between the hub and the game for sound.

## 7. Hosting and local development

- The hub deploys to GitHub Pages from `site/` through the Actions workflow on every push to `master` that touches `site/**`. Games deploy from their own repos.
- There is a second copy of the hub, the showroom, at `iamnotastone.com/ifhub/` (#163). It is the same pages with its own `games.json` and `cards.json`, and its games sit inside the hub's folder (`ifhub/<game>/`) instead of beside it, so its registry addresses begin `./`. It changes only when `tools/showroom.py` copies something into it: a game's committed web files, or the hub's pages. There a game's own address, `ifhub/<game>/`, opens the game in the player. See `docs/publishing.md`, section 4.
- Locally, `python tools/serve.py` serves `site/` at `/ifhub/` and every game folder at `/<game>/` on port 8892; the `hub-site` launch config runs it. `--base <folder>` serves the whole tree under a folder, to check that nothing depends on the domain root; `--tree <folder>` serves a showroom tree. Opening the files over `file://` does not work.

## 8. Building and publishing

The hub does not build or test games. Each engine workspace has a `tools/build.py`; the hub's `tools/ship.py` verifies the folder, writes the landing page, publishes the game repo, and only then regenerates the data files and pushes the hub — so a failed publish leaves the hub unchanged rather than listing a game that 404s. Shipping does not change whether a game is listed: `ship.py <game>... --list` and `--unlist` set `hub = yes` or `no` and push the registry without publishing anything, and `ship.py --status` reports which games are listed (#156). `tools/check_links.py --deployed` audits the registry against the live site, and `tools/check_drift.py` reports which games carry a stale copy of the Pages workflow or landing page the hub wrote into them (`--fix` re-publishes them; `--deployed` reads each remote's default branch instead of the folder, which is what catches a publish that landed somewhere Pages does not deploy from). See `docs/publishing.md`.
