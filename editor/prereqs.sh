#!/bin/bash
# Woven prerequisite check + auto-install for macOS.
#
# Checks everything the daemon needs before it can run, and installs what is
# missing, reporting one 0-100% progress figure:
#
#   clt     Apple Command Line Tools (git, and the system python3).
#           Installed through Apple's own installer window; the script opens
#           it and waits until it finishes.
#   python  Python 3.9 or newer. Normally the one from the Command Line Tools;
#           if none qualifies, a standalone CPython is downloaded.
#   node    Node.js 18 or newer with npm (the shader render check needs it).
#           Downloaded from nodejs.org when missing or too old.
#
# Downloads are pinned and SHA-256 verified, need no admin password, and land
# in $WOVEN_RUNTIME_DIR (default ~/Woven/runtime):
#   ~/Woven/runtime/node/bin     node, npm, npx
#   ~/Woven/runtime/python/bin   python3
# Callers put those bin dirs first on PATH when they exist (serve.command,
# Woven.app, and serve.py itself at boot).
#
# Usage:
#   prereqs.sh             draws a progress bar in the terminal (serve.command)
#   prereqs.sh --machine   one event per line, for Woven.app:
#       @@progress <0-100> <text>
#       @@step <clt|python|node> <checking|installing|waiting|ok|failed> <detail>
#       @@result ok <python path>
#       @@result fail <message>
#
# Exit status 0 when everything is ready, 1 otherwise. Must stay bash 3.2
# compatible (the macOS /bin/bash).

set -u

MACHINE=0
[ "${1:-}" = "--machine" ] && MACHINE=1

RT="${WOVEN_RUNTIME_DIR:-$HOME/Woven/runtime}"
# Test hook: "python node" treats those as missing, to exercise the installs
# (point WOVEN_RUNTIME_DIR at a scratch dir when using it).
FORCE=" ${WOVEN_PREREQS_FORCE_INSTALL:-} "
forced() { case "$FORCE" in *" $1 "*) return 0 ;; esac; return 1; }

# Pinned downloads. To bump: replace version + both sha256 values (Node:
# https://nodejs.org/dist/<v>/SHASUMS256.txt; Python: the release's asset
# digests on github.com/astral-sh/python-build-standalone).
NODE_VERSION="v24.23.0"
NODE_SHA_ARM64="fceeebf57c1f4f18aa6aa92114e60e3a55fa8a31210fffac52a2886b24a957c6"
NODE_SHA_X64="fea7684ed898b204119a840a8283e7062eb61c5a185c1965996d2ebfc36ef666"
NODE_MIN_MAJOR=18
PY_BUILD="20261201"
PY_VERSION="3.12.16"
PY_SHA_ARM64="0e261d16dc690890b864c7e4895dd353b2b90d53177822ad3c16c5949e1417c2"
PY_SHA_X64="5f511089f588c511ed3c26bbbc1de5047dcbead229d2a715160f4dd159c0180e"

# Progress bands per step (start, end).
CLT_LO=0;     CLT_HI=35
PY_LO=35;     PY_HI=60
NODE_LO=60;   NODE_HI=95

# Native arch even when this shell runs under Rosetta.
if [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ]; then
  ARCH=arm64
else
  ARCH=x64
fi

# Runtime dirs first, so a runtime we installed wins over an older copy.
[ -d "$RT/node/bin" ] && PATH="$RT/node/bin:$PATH"
[ -d "$RT/python/bin" ] && PATH="$RT/python/bin:$PATH"
export PATH

# ---------------------------------------------------------------- output ----

LAST_PCT=0
LAST_TEXT=""

progress() { # <pct> <text>
  local pct=$1 text=$2
  [ "$pct" -lt "$LAST_PCT" ] && pct=$LAST_PCT
  [ "$pct" -gt 100 ] && pct=100
  LAST_PCT=$pct
  LAST_TEXT=$text
  if [ $MACHINE = 1 ]; then
    echo "@@progress $pct $text"
  else
    local width=30 filled bar
    filled=$((pct * width / 100))
    bar="$(printf '%*s' "$filled" '' | tr ' ' '#')$(printf '%*s' $((width - filled)) '' | tr ' ' '.')"
    printf '\r\033[K  [%s] %3d%%  %s' "$bar" "$pct" "$text"
  fi
}

step() { # <id> <state> <detail>   (the app shows <detail> beside its own row title)
  if [ $MACHINE = 1 ]; then
    echo "@@step $1 $2 $3"
  elif [ "$2" = "ok" ] || [ "$2" = "failed" ]; then
    local tag="ok" label
    [ "$2" = "failed" ] && tag="!!"
    case $1 in
      clt) label="Apple Command Line Tools" ;;
      python) label="Python" ;;
      node) label="Node.js" ;;
      *) label=$1 ;;
    esac
    printf '\r\033[K  [%s] %s: %s\n' "$tag" "$label" "$3"
    [ -n "$LAST_TEXT" ] && progress "$LAST_PCT" "$LAST_TEXT"
  fi
}

fail() { # <message>
  if [ $MACHINE = 1 ]; then
    echo "@@result fail $1"
  else
    printf '\r\033[K\n  Woven could not finish setting up:\n  %s\n\n' "$1"
  fi
  exit 1
}

# A share of a band that creeps toward its end while waiting on something
# with no measurable progress: elapsed/(elapsed+k) never reaches 1.
creep() { # <lo> <hi> <elapsed> <k>
  echo $(( $1 + ($2 - $1 - 1) * $3 / ($3 + $4) ))
}

# --------------------------------------------------------------- helpers ----

# Download <url> to <file>, reporting bytes as progress inside <lo>-<hi>.
download() { # <url> <file> <lo> <hi> <label>
  local url=$1 out=$2 lo=$3 hi=$4 label=$5 total have pid pct
  total=$(curl -sIL --max-time 20 "$url" 2>/dev/null \
    | awk 'tolower($1)=="content-length:" { v=$2 } END { gsub("\r", "", v); print v+0 }')
  rm -f "$out"
  curl -fsSL --retry 3 --connect-timeout 20 -o "$out" "$url" &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    have=0
    [ -f "$out" ] && have=$(stat -f%z "$out" 2>/dev/null || echo 0)
    if [ "${total:-0}" -gt 0 ]; then
      pct=$((lo + (hi - lo) * have / total))
      progress "$pct" "$label ($((have / 1048576)) of $((total / 1048576)) MB)"
    else
      progress "$lo" "$label ($((have / 1048576)) MB)"
    fi
    sleep 0.4
  done
  wait "$pid"
}

verify_sha() { # <file> <sha256>
  [ "$(/usr/bin/shasum -a 256 "$1" | awk '{print $1}')" = "$2" ]
}

# Unpack <tarball> and move its single top-level dir to <dest> atomically
# enough: a half-finished unpack never sits at <dest>.
install_tarball() { # <tarball> <dest>
  local tmp top
  tmp="$RT/.unpack-$$"
  rm -rf "$tmp"
  mkdir -p "$tmp" || return 1
  tar -xzf "$1" -C "$tmp" || { rm -rf "$tmp"; return 1; }
  top=$(ls "$tmp" | head -1)
  [ -n "$top" ] && [ -d "$tmp/$top" ] || { rm -rf "$tmp"; return 1; }
  rm -rf "$2.old"
  [ -e "$2" ] && mv "$2" "$2.old"
  mv "$tmp/$top" "$2" || { rm -rf "$tmp"; [ -e "$2.old" ] && mv "$2.old" "$2"; return 1; }
  rm -rf "$tmp" "$2.old"
}

# ----------------------------------------------------- 1. Command Line Tools --

clt_ok() {
  local dir
  dir=$(/usr/bin/xcode-select -p 2>/dev/null) || return 1
  [ -x "$dir/usr/bin/git" ]
}

installer_running() {
  /usr/bin/pgrep -f "Install Command Line Developer Tools" >/dev/null 2>&1
}

progress $CLT_LO "Checking Apple Command Line Tools"
step clt checking "Apple Command Line Tools"
if ! clt_ok; then
  step clt waiting "Apple's installer is open - click Install there"
  /usr/bin/xcode-select --install >/dev/null 2>&1
  started=$(date +%s)
  seen_installer=0
  while ! clt_ok; do
    now=$(date +%s)
    elapsed=$((now - started))
    if installer_running; then
      seen_installer=1
    elif [ $elapsed -gt 30 ]; then
      # The installer window closed (or never opened) and the tools are
      # still missing: cancelled, or the install failed.
      step clt failed "Apple Command Line Tools were not installed"
      fail "Apple Command Line Tools were not installed. Woven needs them for git and Python. Open Woven again to retry, and click Install in Apple's window."
    fi
    [ $elapsed -gt 2700 ] && fail "Apple Command Line Tools did not finish installing within 45 minutes."
    if [ $seen_installer = 1 ]; then
      progress "$(creep $CLT_LO $CLT_HI $elapsed 240)" "Installing Apple Command Line Tools (in Apple's window)"
    else
      progress "$(creep $CLT_LO $CLT_HI $elapsed 240)" "Waiting for Apple's installer - click Install in its window"
    fi
    sleep 2
  done
fi
if ! /usr/bin/git --version >/dev/null 2>&1; then
  step clt failed "git does not run"
  fail "git is installed but does not run. If you use Xcode, open it once to accept its license, then open Woven again."
fi
step clt ok "$(/usr/bin/git --version | awk '{print "git " $3}')"
progress $CLT_HI "Apple Command Line Tools ready"

# ------------------------------------------------------------- 2. Python ----

find_python() {
  local cand
  for cand in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python3.9; do
    if command -v "$cand" >/dev/null 2>&1 \
       && "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] >= (3, 9) else 1)' >/dev/null 2>&1; then
      command -v "$cand"
      return 0
    fi
  done
  return 1
}

progress $PY_LO "Checking Python"
step python checking "Python 3.9+"
PY="$(find_python)"
forced python && PY=""
if [ -z "$PY" ]; then
  step python installing "Downloading Python $PY_VERSION"
  if [ $ARCH = arm64 ]; then
    triple=aarch64-apple-darwin; sha=$PY_SHA_ARM64
  else
    triple=x86_64-apple-darwin; sha=$PY_SHA_X64
  fi
  url="https://github.com/astral-sh/python-build-standalone/releases/download/$PY_BUILD/cpython-$PY_VERSION%2B$PY_BUILD-$triple-install_only.tar.gz"
  mkdir -p "$RT" || fail "Could not create $RT"
  tgz="$RT/.python-$PY_VERSION.tar.gz"
  download "$url" "$tgz" $PY_LO $((PY_HI - 5)) "Downloading Python $PY_VERSION" \
    || { rm -f "$tgz"; step python failed "Python download failed"; fail "Could not download Python. Check the internet connection and try again."; }
  verify_sha "$tgz" "$sha" \
    || { rm -f "$tgz"; step python failed "Python download was corrupted"; fail "The Python download did not match its checksum. Try again."; }
  progress $((PY_HI - 4)) "Unpacking Python $PY_VERSION"
  install_tarball "$tgz" "$RT/python" \
    || { rm -f "$tgz"; step python failed "Python unpack failed"; fail "Could not unpack Python into $RT/python."; }
  rm -f "$tgz"
  PATH="$RT/python/bin:$PATH"; export PATH
  PY="$(find_python)"
  [ -n "$PY" ] || { step python failed "Python does not run"; fail "Python was installed but does not run."; }
fi
step python ok "$("$PY" -c 'import platform; print(platform.python_version())') ($PY)"
progress $PY_HI "Python ready"

# -------------------------------------------------------------- 3. Node -----

node_ok() {
  command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1 \
    && node -e "process.exit(+process.versions.node.split('.')[0] >= $NODE_MIN_MAJOR ? 0 : 1)" >/dev/null 2>&1
}

progress $NODE_LO "Checking Node.js"
step node checking "Node.js $NODE_MIN_MAJOR+"
if forced node || ! node_ok; then
  step node installing "Downloading Node.js $NODE_VERSION"
  if [ $ARCH = arm64 ]; then sha=$NODE_SHA_ARM64; else sha=$NODE_SHA_X64; fi
  url="https://nodejs.org/dist/$NODE_VERSION/node-$NODE_VERSION-darwin-$ARCH.tar.gz"
  mkdir -p "$RT" || fail "Could not create $RT"
  tgz="$RT/.node-$NODE_VERSION.tar.gz"
  download "$url" "$tgz" $NODE_LO $((NODE_HI - 5)) "Downloading Node.js $NODE_VERSION" \
    || { rm -f "$tgz"; step node failed "Node.js download failed"; fail "Could not download Node.js. Check the internet connection and try again."; }
  verify_sha "$tgz" "$sha" \
    || { rm -f "$tgz"; step node failed "Node.js download was corrupted"; fail "The Node.js download did not match its checksum. Try again."; }
  progress $((NODE_HI - 4)) "Unpacking Node.js $NODE_VERSION"
  install_tarball "$tgz" "$RT/node" \
    || { rm -f "$tgz"; step node failed "Node.js unpack failed"; fail "Could not unpack Node.js into $RT/node."; }
  rm -f "$tgz"
  PATH="$RT/node/bin:$PATH"; export PATH
  node_ok || { step node failed "Node.js does not run"; fail "Node.js was installed but does not run."; }
fi
step node ok "$(node --version) ($(command -v node))"
progress $NODE_HI "Node.js ready"

# --------------------------------------------------------------- done -------

progress 100 "All prerequisites ready"
if [ $MACHINE = 1 ]; then
  echo "@@result ok $PY"
else
  printf '\n'
fi
exit 0
