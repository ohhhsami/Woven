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
- **Pin your own**: drop or paste an image, a video or a link anywhere on
  the board, or use Add in the title bar (images, videos, fonts, or a link: a
  video file, YouTube, Vimeo or an X post plays as an embed, and a page link
  uses the page's own video or preview image). A dropped font file installs
  as a font card.
- **Several samples per find**: a waiting find comes with 4 to 6 samples
  (real captures from its sources first, each with the page it came from;
  generated takes fill the rest), shown side by side in its detail. Keep or
  drop each (the card shows "N samples"); click one to open it large, with
  boxes. "More like my keepers" asks Muse for up to 3 new samples that mix
  what you kept; they land on the find marked New. Adding the find keeps
  only your keepers (or everything not dropped when none was kept).
- **Moving samples**: work that moves comes as a video or a post (YouTube,
  Vimeo, X), not as a still of it, and a find's card leads with its moving
  sample (after your keepers), so it plays on the board. A Motion scenes or
  Shaders find always has one; other families get one when a source has it.
  When its sources have no video, a Motion scenes or Shaders find gets one
  generated clip (a few seconds, silent). Capabilities > Caretaker, settings:
  "videos" per run (2 at first, 0 turns them off). Other generated takes are
  still pictures.
- **Video**: a video card plays silently while it is on screen and pauses
  off it or while the tab is hidden; an embed card shows its still (or the
  player's name) with a play mark. The detail plays the video with controls,
  or the embed's player; boxes ("Mark a part") are for pictures. The
  Caretaker's Pin assessor gives each new pin a first look (family, tags,
  closest entries, a short name) as suggestions you take one by one.
- **Open a card** for its detail: Like or Not my taste for the card; tags
  that cycle like, not my taste, neutral on click, each with a scope (this
  family only, all vibes or all patterns, or everywhere); boxes on parts of
  the image ("Mark a part"), each with its own tag, mark and scope; notes
  where `#tag` and `[[link]]` complete as you type. Arrow keys step through
  the filtered board. Catalog words (roster mood words, index category and
  era) and the Caretaker's suggestions show as one-click tags.
- **Keep the parts only**: a find is not only a yes or a no. Draw a box on
  each part that matters (a new box is a yes; flip it to not my taste, tag
  it, say why), then "Keep N parts only" in the detail. Each marked part is
  cut out and joins My taste as a card of its own (it names the reference it
  came from), and the rest of the find is removed, which is never a dislike
  (Undo brings the find back; the parts stay). The same button is on an own
  pin with marked parts. Parts steer the search: the digest lists them and
  the Caretaker's workers open the pictures.
- **Add to catalog**: a Caretaker find is added as before, and the marks made
  on it move to the catalog entry (or the installed font); an own pin goes to
  Muse, which drafts a catalog entry from it, checked like any draft, and
  comes back under Suggestions.
- **Remove** takes a card off the board. It is never read as a dislike. A
  catalog entry leaves the catalog (builds stop seeing it) and stays out
  after an app update; a Caretaker find is dismissed so it is not brought
  back; an own pin or installed font goes to a trash. Undo, or Restore from
  the Removed chip of the list it was on. A find already turned down leaves
  the board, and its "no" stays in the Caretaker's memory. Shift-click
  selects several cards for Like, Not my taste, a tag or Remove.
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
  Its schedules, jobs and runs are under Capabilities > Caretaker. When the
  Caretaker's check of a run's finds fails before it finishes (an API error,
  a dead stream), the run goes back in the review queue and is tried again
  with no limit, waiting 5, 10, 20, then 60 minutes between tries
  (`_queue_review_retry` in `caretaker.py`); its drafts never end up hidden.
  While a check is being retried, a toast at the top of the editor says so
  (`CaretakerRetryToast`, from `reviewRetries` in `/__caretaker?lite=1`).
- **Brands**: the taste picker after the list switch ("Mine") switches
  whose taste Suggestions and My taste show: the user's own or a brand (a
  client's or a product's eye). New brand… creates one. With a brand shown,
  likes, tags, boxes, notes and regions are saved for the brand, images
  dropped are its pins, the My taste tab reads the brand's name and opens
  with its header (description, the projects that follow it, Edit: rename,
  description, design systems, delete), and For you ranks by the brand,
  using the user's own marks for families the brand never marked.
  Suggestions shows a chip per taste the finds were made for, and each
  brand's find says "for <brand>"; turning one down marks it in that brand.
- **The Catalog is the same for every brand**: no picker there; cards show,
  rank by and save the user's own marks whatever brand is picked, and images
  dropped there are the user's pins. A card's detail on the Catalog has a
  "For me" switch: pick a brand there to see and save that card's marks for
  the brand (it holds while stepping through cards).
- **A project's brand**: picked in the new-project wizard (a global design
  system that names its brand preselects it) or in Settings > Brand. The
  project card shows it.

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
- **Loading**: on the landing (no `?project=`) `index.html` paints the boot
  veil as the landing's header plus a shimmering board (markup from
  `window.WovenSkeleton.board()`, `.skel` in `styles.css`) and starts the
  `/__catalog/board` request while the scripts download; `useBoardData` takes
  that response (`bdTakePrefetch`, used within 30 s) instead of asking again.
  Until data lands the board renders the same markup (`BoardSkeleton`), so the
  veil fades onto an identical placeholder. The last payload is kept for the
  page's life (`bdDataCache`), so coming back to the landing paints at once and
  refreshes behind. Card images, project thumbnails and share thumbnails are
  `ShimmerImg` (`app.js`): a shimmer over the box until the bytes land, then a
  cross-fade.
- **Brands** (`taste.py`): a brand is a folder of its own,
  `taste/brands/<slug>/` with `_brand.md` (name; the description as body),
  `pins/` (its marks, the same note format) and `regions/`. The vault root is
  the user's own taste ("mine"). Own pin records and images always stay in
  `taste/pins/`; `home` names the taste a pin was pinned for, and another
  taste's marks on it are a marks-only note in that taste. Marks, regions,
  `/__catalog/board` and `/__taste/pin` take `taste`; a brand's board also
  sends the user's own marks per card (`mine`, with `gtasteMine` and
  `regionsMine`), which the Catalog list shows. `GET|POST /__taste/brands`
  lists them (with the projects and global design systems that name each)
  and creates, renames, describes, deletes (to `taste/.trash/brands/`,
  restorable), restores and links design systems (`meta.json` `brand`, kept
  on push). A project follows one brand through `<project>/.brand.json`
  (`/__taste/project-brand`, `/__projects/new` `brand`); `/__projects` rows
  carry `brand` and `brandName`.
- **Taste vault** (`<workspace>/taste/`): one note per marked or pinned card,
  `pins/<kind>--<id>.md`, frontmatter values in JSON (valid YAML, so the
  folder opens in Obsidian) and the user's notes as the body. Own pin images
  sit in `pins/<id>/`; regions in `regions/<name>.md`; CLIP vectors in
  `.embeddings/<model>.json`; font specimens in `specimens/`. Removed catalog
  entries wait in `<workspace>/.catalog-removed/` and are taken out again at
  boot after an update. Every write under `/__taste/*` is page-only (Origin
  or editor Referer); agents only read.
- **Parts** (`POST /__taste/parts {id, taste, title, family, parts, remove}`,
  page only): the page cuts each marked box out of the picture on a canvas
  (`bdCropPart`, at most 1600 px) and sends it with the box's mark, tag,
  scope and reason. `keep_parts` saves each as an own pin whose record
  carries `part` (`of`, `title`, `img`, `box`), with the mark saved in the
  taste it was made for; with `remove` the boxes leave the card's note and
  the card is removed like any other. The digest lists parts kept and parts
  turned down (tag, reason, the reference) and leaves them out of the card
  lists; a worker's brief adds the eight newest with the file to open
  (`parts_brief`), the manager's does not.
- **Digest** (`GET /__taste/digest?family=&project=`): plain text for
  agents. Liked and disliked tags and cards, parts kept from references,
  recent notes, named regions,
  what was removed, and (with embeddings) unmarked cards nearest to what is
  liked. With a family, only marks whose scope covers it. A project that
  follows a brand gets the brand first (its description, then its marks;
  where the brand says something it wins, and a family it never marked says
  so) and the user's own taste below it for the gaps, about 2400 characters
  in all. No project, or one with no brand, reads exactly as before; an
  unknown project falls back to the user's taste, never an error.
  `&taste=<brand>` reads one brand.
- **Who reads taste**: the spawn preamble points every build at the digest
  when it chooses a direction, imagery or type; Step -1's direction options
  lean one option into it; the photography, illustration, shader, material,
  sound and motion pickers read their family's digest, all with
  `&project=$TH_PROJECT_ID`; `GET /__fonts` carries each family's taste
  (with `&project=`, the brand's once it has marked a font) and filters by
  `&pol=` or `&tag=`. The Caretaker's memory and every worker's brief carry
  the user's digest and a short one per brand (most recently marked first,
  about 4000 characters in all), with a standing rule to search near each
  taste's likes, keep one find just outside, and never bring back what is
  disliked, removed or dismissed. Muse spreads a run's drafts across the
  user's taste and every brand (at least one per brand when the cap allows;
  the cap stays the run's total) and tags each with `taste`; custom workers
  tag findings the same way. Rejections and dismissals record the taste, so
  a brand's no never steers another taste. Pins pinned for a brand are
  assessed with that brand's digest.
- **Media** (`editor/media.py`): a card's `images` are pictures, videos or
  embeds (`type`, a video's `poster`, an embed's `embed` player URL, a
  capture's `source`). Files are recognised by their bytes. With ffmpeg a
  video is cut to 15 s, at most 720 px tall and silent (H.264 .mp4), and its
  first frame saved beside it as `<name>.poster.jpg` (thumbnails, size and
  the map use the poster); without ffmpeg it is kept as sent, up to 40 MB.
  Embeds are made only for YouTube (youtube-nocookie), Vimeo and X post
  links. Videos are sent with byte ranges (`/__taste/file`, `/catalog/`).
  `POST /__taste/own-file?name=&taste=` takes a dropped file as raw bytes.
- **Samples** (`caretaker.py`): a find's `images` carry `kind` (capture or
  take), `source`, `type`, `pick` and `new`. Muse posts captures to `POST
  /__caretaker/media?run=` (a scratch file, a picture or video link, or a
  YouTube, Vimeo or X post, with `source` and `caption`) and new takes to
  `/__caretaker/image` with `src: "new"`; a first run may give a draft up to
  6, a "more" run (`POST /__caretaker/proposals/<id>/more`, page only) up to
  3 more, 9 in all. `POST /__caretaker/proposals/<id>/samples` records the
  user's `pick` (page only, logged to `picks.jsonl`, summed in the
  Caretaker's memory by kind and by site) or the Caretaker's `drop` of a
  broken sample. On accept, kept takes go beside the entry and kept captures
  to `catalog/captured/<slug>/` (gitignored, backed up and restored after
  an update); the entry's `images:` lines carry `type`, `poster`, `source`
  and `embed`.
- **Moving samples** (`MOVING_FAMILIES` in `caretaker.py`: motion, shader):
  Muse's brief asks for the video file or the post of any piece that moves.
  `/__caretaker/media` drops a still capture whose bytes are the still of a
  post just added (`replaced` in the reply) and refuses a still that doubles
  a post already there; while a draft in a moving family has only stills,
  the draft's and each capture's reply say so in `next`. The review packet
  marks each video or post `MOVES` (the file listed is only its still) and
  such a draft `NO MOVING SAMPLE`: the Caretaker never drops a moving sample
  as a duplicate of a picture, and sends that draft back once for one.
  `taste.board` sorts a find's samples by pick, then video, post, picture.
- **Video takes** (`POST /__caretaker/video?run=` `{proposal, src: "new",
  prompt | promptFile, reason, aspect}`; `GET ?job=&wait=` like an image
  job): only for a draft in a moving family, one per draft (a "more" run may
  add its own), `muse.maxVideos` per run, counted when asked. `_video_route`
  renders from a prompt alone on fal: the Settings video default (an
  image-to-video pick becomes its text-to-video sibling), else the model
  catalog's default; no fal key means no video takes and the brief leaves
  the step out. The clip is `VIDEO_TAKE_S` seconds, cut and given a poster
  like any video. A render that fails removes its sample; a video is never
  drawn again (`/__caretaker/image` refuses a video `src`). On accept a kept
  clip goes to `catalog/captured/<slug>/` with the captures. Revising a
  draft's text keeps the captures and extra takes added since.
- **Research in the Woven browser** (`agent_browser.py`, Capabilities >
  Browser; References has one line and a Browser settings window with the
  same panel): in the `woven` mode, Caretaker workers get a config holding
  only `reference_browser` (`~/.woven/agent-browser/mcp-caretaker.json`) and
  every input tool denied (click, fill, hover, press_key, drag, upload,
  dialogs). Their brief's Browsing block says how: their own tab, read lists
  with `evaluate_script`, screenshots saved to files, never type, post, like
  or accept. In "My Chrome" or Off they research without logins (an
  unattended run never raises Chrome's allow prompt).
- **Any agent CLI** (`caretaker.runtime()`): the Caretaker's thread, its
  workers and its image checker run on the user's agent CLI (Settings >
  Default models > Chat/agent), with its model. On Codex, OpenCode and Gemini
  the spec goes in front of the message (with a note on that CLI's tool
  names) and the limits come from a restricted spawn
  (docs/features/runtime-portability.md): the thread gets no MCP servers and
  no file edits, web search or subagents; workers get only the read-only
  browser and no subagents; none gets the CLI's own browser, computer use or
  image generation. A
  session cannot move between CLIs, so after a switch the old thread is set
  aside once idle and the next message starts a new one.
- **Image checks** (every runtime, `caretaker.start_look`): what a picture
  costs a model is its pixel count and, once an agent opens it, every later
  call rewrites it into the cache, so the Caretaker never looks at pictures
  itself and never starts a subagent for them, and a picture is looked at
  ONCE. It posts `POST /__caretaker/look {run, paths, question}` (then `GET
  /__caretaker/look?job=&wait=50` until `done`).
  - **Memory:** a picture or video that was checked and has not changed (path,
    change time, size) is answered from its stored verdict in
    `.caretaker/looks.json`, whatever the question and across restarts. Only
    `"force": true` looks again. A check answered wholly from memory does not
    count against the run.
  - **Pictures:** the daemon shrinks each to 720 px on the long edge (a copy)
    and asks the typed image judge two yes/no questions (does it show what the
    question says; no garbled text, logo, watermark or site chrome).
  - **Videos:** a video, or the `.poster.jpg` beside it, is checked across 4
    frames spread over the clip: no frame may show chrome, a pop-up or
    garbage, the effect must show in most frames, and code measures that the
    frames differ (a still clip fails).
  - **Agent fallback:** only what the judge could not decide (or all of it
    when no image judge is set up or typed visual judgment is off) goes to the
    visual-verifier: at most 8 per check, each opened exactly once, a video as
    one contact sheet of its frames; the rest read UNCHECKED. Its verdicts are
    stored too, named by the picture the caller sent. A run may start 4 checks
    that needed a look.
- **Failed runs**: a worker's turn is judged by its result frame, not its
  label (a CLI that cannot sign in closes the turn as done with `is_error`
  and the error as its only text), an error result, or a process that exits
  non-zero before any result. With no drafts the run ends `failed` with that
  reason (red under Recent runs, chat-started ones too); drafts it saved
  still go to review, the reason in the review steps. A sign-in failure is
  kept as `state.authFailure` and holds every job (Chat and Run now too)
  until the login changes or `AUTH_HOLD_S` (6 h) passes; a turn that works
  clears it. Availability reads `claude auth status --json` (no model call):
  signed out or `loginExpiresAt` past means not available, and that expiry
  is the login stamp. Other CLIs only show that a login is stored.
- **Image backfill**: draws up to `perRun` missing sample images. A draw
  that fails `IMAGE_FAIL_SKIP` (2) times in a row is skipped for a week after
  its last failure (`state.imageFails`, keyed `entry/src`, cleared when
  drawn). Only the image call counts: a prompt writer failure blames no
  image, stops the run at a sign-in error or at the second in a row, and a
  call the Mac slept through (`ImageCallSlept`, the wall clock ran ahead of
  the monotonic one) is retried once. One image call gets `IMAGE_CALL_S`
  (420) awake seconds. `workSeconds` is awake time, so a scheduled run that
  starts in a 3am dark wake and crawls on until morning does not count the night.
- **Sources** (Capabilities > Caretaker, below Jobs): the user's sites, each
  in one or more areas (Vibe and motion, Layout and patterns, Brand and
  image, mapped to families in `SOURCE_AREAS`), on or off, and marked
  Sign-in when it is read with the user's logins. Stored as `sources` in
  `.caretaker/caretaker.json` (seeded until first edited; `POST
  /__caretaker/config {sources}`). Each Muse run gets up to six that cover
  its families, least recently used first (`state.sourceUse`), picked once
  per run; sign-in sites only with the Woven browser. Capabilities > Browser
  lists the sign-in sources to open and sign in to.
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

`editor/tests/test_catalog.py`, `test_taste.py`, `test_brand_taste.py`, `test_caretaker_research.py`, `test_caretaker_runtimes.py`, `test_caretaker_failures.py`, `test_gfonts.py` (Python,
no network) and `test-catalog-board.cjs` (the board against a stub built
from the repo's catalog: the three lists, masonry, chips, detail, regions,
remove, a find let go with only its marked parts kept, a find turned down, the empty Suggestions, a brand made from the
picker with its own marks and pins, the Catalog showing the user's own marks
with a brand picked and its detail marking for the brand, finds per taste,
fonts, map with a fake embedder). `SHOTS=<dir>` saves screenshots;
`BOARD_FIXTURE=<file> SHOTS_ONLY=1` renders another payload.
