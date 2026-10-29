# Screen capture

A screenshot taken anywhere on the Mac lands in the chat as an image pill,
with no file on the desktop.

## Use

Open the chat composer's "+" menu and turn on **Screen capture**. While it is
on the "+" stays lit. Press macOS's own **Ctrl+Shift+Cmd+4** (drag a region,
or press Space and click a window) and the picture appears in the composer
you last worked in, as if you had pasted it. The shortcut can be rebound in
System Settings > Keyboard > Keyboard Shortcuts > Screenshots ("Copy picture
of selected area to the clipboard"), for example to a three-key ⇧⌘2. The
switch's hint says the capture uses the Mac's screenshot-to-clipboard
shortcut and names whatever keys are bound there (re-read each time the "+"
menu opens). Its "Change shortcut" link ("Turn it on" when the shortcut is
off) opens a how-to dialog: the steps plus a drawn copy of the Screenshots
settings (`ScreenCaptureHelp`, HTML, never a capture of the user's screen)
with the clipboard row outlined.

The switch is a sticky preference (settings blob, `screenCapture`), shared by
every editor tab. It only appears on a Mac.

## How it works

- **Daemon** (`editor/screen_capture.py`): a JXA watcher (`osascript -l
  JavaScript`) polls the general pasteboard's change count every 250ms. A new
  item that holds a picture and no HTML or file URL is written as PNG into a
  private temp dir, read by the daemon, deleted, and held in memory (at most
  6, for 2 minutes) until claimed. Images copied out of web pages or design
  tools (they carry HTML) and files copied in Finder (file URL) are ignored.
  A picture whose bytes match one of the last 32 taken is skipped too: the
  clipboard can be rewritten with a picture already taken, with no new
  screenshot (seen each time the user switched back to the editor window),
  and that is not a capture. A composer also never stages two pills with one
  path (identical bytes are stored once, so a repeat claim has the same path).
- **Lease**: the watcher starts on the first feed poll and stops 40s after the
  last poll ends, so nothing reads the clipboard unless an editor tab with the
  switch on is open. Turning the switch off stops it at once. It also exits by
  itself when the daemon dies (heartbeat file older than 20s).
- **Routes** (host-only, not on the live-session proxy allow-lists):
  - `GET /__screen_capture?since=<seq>&wait=<s>` long-poll feed:
    `{boot, seq, captures: [{id, seq, at, size}], watching, error}`.
  - `POST /__screen_capture/claim?id=<id>&project=<id>` stores the picture in
    the project's `attachments/` (same store as a pasted image) and returns
    `{path, mime, size}`; a second claim of the same id gets 410.
  - `POST /__screen_capture/stop` stops the watcher and drops held pictures.
  - `GET /__screen_capture/shortcut` returns `{shortcut}`: the glyphs bound to
    hotkey 31 in `com.apple.symbolichotkeys` (read through `defaults`, cached
    5s), `""` when it is turned off, `⌃⇧⌘4` when it was never changed.
- **Editor** (`app.js`, search `useScreenCaptureIntake`): one feed per tab,
  running while the switch is on and a composer is mounted. Each composer
  registers on mount and moves to the front when focused or clicked; the
  front one takes the picture. Tabs elect an owner through localStorage
  (`th.screenCapture.owner`, written on focus): the owner claims at once,
  other tabs wait 1.5s first, and the exactly-once claim means a picture is
  never attached twice. A feed error shows in the switch row and in the
  composer's error line.

Test: `editor/tests/test-chat-screen-capture.cjs`.
