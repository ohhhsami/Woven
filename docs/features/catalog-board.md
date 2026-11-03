# Board

The home screen's first tab: a masonry board in three lists.

- **Suggestions** (the first screen): the Caretaker's finds waiting for a
  yes or no. Add to catalog (the + on the card, or the detail) puts one into
  use; Not my taste turns it down and tells the Caretaker why; Remove only
  hides it. After a yes or no in the detail, the next find opens. Chips
  split finds by what they add (New entries, Sample images for entries
  already in the catalog, Notes) when more than one kind waits.
- **My taste**: the user's own pins and every card they liked, turned down,
  tagged, boxed or wrote a note on, from any list. Finds turned down stay
  here as a "no" (with the reason given). Chips: Everything, Liked, Not my
  taste, My pins, Removed.
- **Catalog**: the entries every build draws on, split into **Vibes** and
  **Patterns**, plus installed fonts and Google Fonts to discover. Chips:
  All, Not marked yet, Vibes or Patterns, Removed.

On each card the user records taste: what they like, what is not their taste
and why. Agents read that taste when they pick a direction, imagery or type.

## Use

- **Filter** each list with its chip rows: the list's own chips, a family
  (Aesthetics, Styles, Photography, Illustration, Materials, Shaders, Sound,
  Fonts, Shells, Recipes, Motion scenes; only families the list holds), and
  the list's most used #tags. The search box matches text, or `#tag`. Sort
  by For you, Newest or A to Z (My taste opens on Newest: most recently
  marked). "For you" ranks by what is marked anywhere on the board: liked
  families and tags rise, turned-down ones sink; with nothing marked yet it
  mixes families so the range shows. Switching lists clears the filters.
- **Pin your own**: drop or paste an image or a link anywhere on the board,
  or use Add in the title bar (images, fonts, or a link; a page link uses the
  page's preview image). A dropped font file installs as a font card. The
  Caretaker's Pin assessor gives each new pin a first look (family, tags,
  closest entries, a short name) as suggestions you take one by one.
- **Open a card** for its detail: Like or Not my taste for the card; tags
  that cycle like, not my taste, neutral on click, each with a scope (this
  family only, all vibes or all patterns, or everywhere); boxes on parts of
  the image ("Mark a part"), each with its own tag, mark and scope; notes
  where `#tag` and `[[link]]` complete as you type. Arrow keys step through
  the filtered board. Catalog words (roster mood words, index category and
  era) and the Caretaker's suggestions show as one-click tags.
- **Add to catalog**: a Caretaker find is added as before, and the marks made
  on it move to the catalog entry (or the installed font); an own pin goes to
  Muse, which drafts a catalog entry from it, checked like any draft, and
  comes back under Suggestions.
- **Remove** takes a card off the board. It is never read as a dislike. A
  catalog entry leaves the catalog (builds stop seeing it) and stays out
  after an app update; a Caretaker find is dismissed so it is not brought
  back; an own pin or installed font goes to a trash. Undo, or Restore from
  the Removed chip of the list it was on. A find already turned down has no
  Remove. Shift-click selects several cards for Like, Not my taste, a tag or
  Remove.
- **Fonts**: installed families show a live specimen; their detail keeps
  the library fields (use for display, text or mono, letterform class, the
  note agents read) and opens the design-system preview. Under Fonts, the
  Google Fonts chip lists trending or newest families you do not have, with
  Google's description; Add to my fonts downloads the latin files.
- **Taste map** (the crosshair beside Sort): every card placed by how its
  picture looks (CLIP image embeddings, run in the browser; the model loads
  once, about 90 MB, when you ask) or between two of your tags, coloured by
  your marks. Google Fonts cards can also sit by weight, width or slant.
  Drag around a group to name it as a region of your taste.
- **Caretaker**: the spark button in the title bar slides its chat in; "Ask
  Caretaker about this" in a card's detail opens it with the card named.
  Its schedules, jobs and runs are under Capabilities > Caretaker.

With nothing waiting, Suggestions says what the Caretaker is doing (looking
now, when it looks next, or why it cannot run) and offers Find new references
(a Muse run now), Ask Caretaker, Set a schedule (Capabilities > Caretaker) and
Browse the catalog. With nothing marked yet, Suggestions (when empty) and My
taste offer twelve varied catalog cards to say yes or no to. The board opens
on Suggestions on every load and keeps the chosen list while the page is
open. A first run (setup to finish, or no project yet with the tour to come)
opens on Projects instead.

## How it works

- **Families** (`editor/catalog.py`): one table of every family with its
  label, Vibes or Patterns, the agent that reads it, its generated index and
  whether PROTOTYPE.md rosters it. `serve.py`, `caretaker.py` and
  `scripts/build-catalog-indexes.py` read it. Entries are
  `catalog/<prefix>-<slug>.md` (the folder was `design-library/`; the old
  path, URL and `/__prototype_catalog` still answer, and a boot step folds a
  leftover `design-library/` folder into `catalog/`).
- **Board** (`GET /__catalog/board`, `editor/taste.py`): the catalog
  payload, pending Caretaker proposals and the 300 most recent rejected ones
  (`status`, `reason`; one turned down before the board kept marks reads as
  a "no"), installed global fonts and own pins, each with its taste, image
  sizes (read from file headers) and a thumbnail URL; `removed` lists
  removed entries, trashed pins, hidden Google Fonts and dismissed finds.
  The page sorts items into the three lists (`bdInList` in `board.js`).
  `/__thumb` serves cached downscales made with macOS `sips`.
- **Taste vault** (`<workspace>/taste/`): one note per marked or pinned card,
  `pins/<kind>--<id>.md`, frontmatter values in JSON (valid YAML, so the
  folder opens in Obsidian) and the user's notes as the body. Own pin images
  sit in `pins/<id>/`; regions in `regions/<name>.md`; CLIP vectors in
  `.embeddings/<model>.json`; font specimens in `specimens/`. Removed catalog
  entries wait in `<workspace>/.catalog-removed/` and are taken out again at
  boot after an update. Every write under `/__taste/*` is page-only (Origin
  or editor Referer); agents only read.
- **Digest** (`GET /__taste/digest?family=`): plain text for agents. Liked
  and disliked tags and cards, recent notes, named regions, what was removed,
  and (with embeddings) unmarked cards nearest to what is liked. With a
  family, only marks whose scope covers it.
- **Who reads taste**: the spawn preamble points every build at the digest
  when it chooses a direction, imagery or type; Step -1's direction options
  lean one option into it; the photography, illustration, shader, material,
  sound and motion pickers read their family's digest; `GET /__fonts`
  carries each family's taste and filters by `&pol=` or `&tag=`. The
  Caretaker's memory and every worker's brief carry it too, with a standing
  rule to search near what is liked, keep one find just outside, and never
  bring back what is disliked, removed or dismissed.
- **Pin assessor**: a shipped Caretaker worker
  (`editor/caretaker-workers/pin-assessor/`). New own pins queue for two
  minutes, then up to twelve go to one run; it posts
  `/__caretaker/assessment?run=` per pin, stored as the note's `suggested`,
  never as the user's tags. No manager review.
- **Google Fonts** (`editor/gfonts.py`): `/__gfonts/meta` (the
  fonts.google.com metadata, cached a day, one card per superfamily),
  `/__gfonts/about` (DESCRIPTION from the google/fonts repository) and
  `/__gfonts/install` (css2 latin files into the workspace font library;
  marks on the Google card move to the installed family).
- **Map** (`board.js`): a module worker loads transformers.js 3.7.6 and
  `Xenova/clip-vit-base-patch32` (q8) from the CDN, embeds 240px thumbnails
  (fonts as a drawn specimen), and posts vectors to
  `/__taste/embeddings`. Layout is PCA of the visible cards' vectors, or the
  projection onto the difference of two tags' text vectors; cards carrying a
  pole tag sit at that pole.

## Tests

`editor/tests/test_catalog.py`, `test_taste.py`, `test_gfonts.py` (Python,
no network) and `test-catalog-board.cjs` (the board against a stub built
from the repo's catalog: the three lists, masonry, chips, detail, regions,
remove, a find turned down, the empty Suggestions, fonts, map with a fake
embedder). `SHOTS=<dir>` saves screenshots;
`BOARD_FIXTURE=<file> SHOTS_ONLY=1` renders another payload.
