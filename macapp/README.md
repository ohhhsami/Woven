# Woven.app for macOS

The desktop app is the recommended way to use Woven. Follow the
[Mac installation steps](../README.md#install-on-mac) to download
**Woven-macos.zip** and open Woven for the first time.

Woven.app bundles the editor, starts the local server (`editor/serve.py`)
and displays the editor in a native window (WKWebView). The menu bar
provides access to updates and server controls.

## What it does

- Setup checklist with a 0-100% bar, shown on first launch (until it has
  reached 100% once) and on any later launch that finds something missing:
  1. Apple Command Line Tools, Python 3.9+, Node.js 18+ - checked and
     installed by `editor/prereqs.sh` (bundled into the app, the same script
     `serve.command` runs). The Command Line Tools come from Apple's own
     installer window; Node.js and a fallback Python download (pinned,
     SHA-256 checked, no admin password) into `~/Woven/runtime/`.
  2. The Woven files - from the tree bundled in the app, else a GitHub
     release.
  3. The daemon.
  4. The local tools (rembg, cloudflared, glslang, shader-verify) through
     the daemon's own `/__local_install`, for a daemon the app started.
  The editor opens at 100%. A failed step shows Retry / Quit (local tools:
  Retry / Continue).
- The Woven files ship inside the app: `build.sh` packs a `git archive` of
  HEAD into `Resources/woven-tree.zip`, and the app installs it into
  `~/Woven/app/v<version>/` when it is newer than what is installed. This is
  what keeps the app working while the GitHub repo is private with no
  releases. A GitHub release is still checked on every launch and
  downloaded only when it is NEWER than what is installed (never a
  downgrade).
- Runs `python3 serve.py` with the Python the check found,
  `TH_WORKSPACE_DIR=~/Documents/Woven`, and the user's login-shell PATH with
  `~/Woven/runtime/*/bin` in front (so the claude/codex/opencode CLIs and the
  installed Node.js are found even when launched from Finder).
- Probes port 5731 before spawning: an already-running daemon (for example
  one you started in Terminal) is attached to, never killed. A foreign
  process on the port gets a friendly error instead of an eviction.
- Editor opens in an app window. localhost pages and blob previews open as
  in-app child windows; external links (GitHub auth, docs, trycloudflare
  share URLs) open in the default browser; downloads land in `~/Downloads`.
- Quit sends SIGTERM to the daemon it spawned (serve.py then shuts down its
  agent CLI children and cloudflared tunnels). Attached daemons are left
  untouched.
- Updates never restart the daemon by themselves - the menubar shows
  "Update ready - Restart Daemon to apply" and the user picks the moment.

## Blank window on launch

WebKit can finish loading the editor while its graphics process waits for
macOS to report the default audio device. Woven checks that lookup in a
separate process during startup. On failure or a timeout after 1.5 seconds,
it asks WebKit to render locally for this launch. The switches depend on
WebKit version. You can test the fallback with `--local-rendering-probe`.

Check that the board draws and that clicking My taste and Suggestions
changes the visible cards. A successful navigation log alone cannot verify
drawing. Video cards can show still posters in this mode. For playback,
open the editor in Chrome at `http://localhost:5731/editor/` (substitute
your configured port).

In recovery mode, save any unsaved edits and click **Restart editor** in the
banner. Woven checks audio again. If the check fails, the editor stays open.
If it passes, Woven reloads the current URL with normal rendering and removes
the banner. The daemon and other windows keep running. A full app relaunch
also checks the device.

## Build

Requires only the Xcode Command Line Tools (Swift 6+):

    macapp/build.sh [version]

Commit first: the bundled tree and `prereqs.sh` come from HEAD, and the
version argument becomes the bundled tree's tag (`v<version>`), so bump it
past the installed tag or the app keeps the installed files.

Produces `macapp/dist/Woven.app` (ad-hoc signed) and
`macapp/dist/Woven-macos.zip` for release upload.

Pushing a `v*` tag runs `.github/workflows/release.yml`, which does the same
build on a Mac runner and publishes a release with `Woven-macos.zip` (the
app) and `Woven-<tag>.zip` (the tree the app updates from).

Test only the prerequisite rows (no daemon, no file install; safe beside a
running daemon):

    macapp/dist/Woven.app/Contents/MacOS/Woven --check-prereqs

For Developer ID signing later:

    CODESIGN_IDENTITY="Developer ID Application: ..." macapp/build.sh 1.0.0

then notarize + staple (commands are printed by the script).

## Distribution notes (until Developer ID signing lands)

- macOS may block the first launch of an ad-hoc signed build. The
  [first-launch instructions](../README.md#install-on-mac) cover the
  app-specific `xattr` command and Apple's **Open Anyway** option.
- First write into `~/Documents/Woven` and the first download into
  `~/Downloads` each trigger a one-time macOS permission prompt.

## On-disk layout

    ~/Woven/app/<tag>/          unpacked release trees (newest 2 kept)
    ~/Woven/app/current         symlink to the active tag (atomic swap)
    ~/Woven/runtime/            Node.js / fallback Python installed by prereqs.sh
    ~/Library/Application Support/Woven/state.json
    ~/Library/Logs/Woven/daemon.log
    ~/Documents/Woven/          workspace (projects), never touched by updates

Overrides: `defaults write com.heysami.Woven EditorPort <port>` and
`defaults write com.heysami.Woven WorkspaceDir <path>`.

`macapp/` is export-ignored in `.gitattributes`, so the Release zip that the
app itself downloads does not contain the app.
