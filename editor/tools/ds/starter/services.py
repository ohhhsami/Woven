"""Shared behaviors and motion presets for the component starter.

Each service is one file in services/ (docs/features/component-ds-format.md):
a block's behavior.js calls it instead of carrying its own copy of the
interaction, so every overlay, popup and list in the DS moves, traps focus and
answers the keyboard the same way. FOUNDATIONS holds the CSS they rely on.
"""

MOTION_CSS = """/* motion - the enter and exit presets DS.motion plays (services/motion.js). A block names
   its preset in component.json ("motion"). Timings are the motion tokens, so a style or a
   project retimes every preset by changing tokens. */
@keyframes ds-fade-in{from{opacity:0;}}
@keyframes ds-fade-out{to{opacity:0;}}
@keyframes ds-rise-in{from{opacity:0;transform:translateY(var(--motion-distance));}}
@keyframes ds-rise-out{to{opacity:0;transform:translateY(var(--motion-distance));}}
@keyframes ds-drop-in{from{opacity:0;transform:translateY(calc(var(--motion-distance) * -1));}}
@keyframes ds-drop-out{to{opacity:0;transform:translateY(calc(var(--motion-distance) * -1));}}
@keyframes ds-scale-in{from{opacity:0;transform:scale(.96);}}
@keyframes ds-scale-out{to{opacity:0;transform:scale(.96);}}
@keyframes ds-slide-right-in{from{transform:translateX(100%);}}
@keyframes ds-slide-right-out{to{transform:translateX(100%);}}
@keyframes ds-slide-left-in{from{transform:translateX(-100%);}}
@keyframes ds-slide-left-out{to{transform:translateX(-100%);}}
[data-ds-motion="fade"].is-entering{animation:ds-fade-in var(--motion-enter) both;}
[data-ds-motion="fade"].is-leaving{animation:ds-fade-out var(--motion-exit) both;}
[data-ds-motion="rise"].is-entering{animation:ds-rise-in var(--motion-enter) both;}
[data-ds-motion="rise"].is-leaving{animation:ds-rise-out var(--motion-exit) both;}
[data-ds-motion="drop"].is-entering{animation:ds-drop-in var(--motion-enter) both;}
[data-ds-motion="drop"].is-leaving{animation:ds-drop-out var(--motion-exit) both;}
[data-ds-motion="scale"].is-entering{animation:ds-scale-in var(--motion-enter-large) both;}
[data-ds-motion="scale"].is-leaving{animation:ds-scale-out var(--motion-exit-large) both;}
[data-ds-motion="slide-right"].is-entering{animation:ds-slide-right-in var(--motion-enter-large) both;}
[data-ds-motion="slide-right"].is-leaving{animation:ds-slide-right-out var(--motion-exit-large) both;}
[data-ds-motion="slide-left"].is-entering{animation:ds-slide-left-in var(--motion-enter-large) both;}
[data-ds-motion="slide-left"].is-leaving{animation:ds-slide-left-out var(--motion-exit-large) both;}
/* an element on its way out takes no more presses */
.is-leaving{pointer-events:none;}
"""

FLOAT_CSS = """/* float - a panel DS.popup has floated next to its anchor (services/popup.js sets top and left). */
[data-ds-float]{position:fixed;z-index:1200;margin:0;max-height:calc(100vh - var(--space-base));overflow:auto;}
"""

FOUNDATIONS = {"motion.css": MOTION_CSS, "float.css": FLOAT_CSS}

MOTION = """/* @desc DS.motion.enter(el, preset) / DS.motion.exit(el, preset, done) play a named enter or exit (fade, rise, drop, scale, slide-right, slide-left) on the motion tokens; reduced motion skips to the end. */
/* @interaction */
DS.service("motion", function (DS) {
  function reduced() {
    try { return window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (_) { return false; }
  }
  // "0.28s, 120ms" -> the longest, in ms
  function ms(v) {
    var max = 0, parts = String(v || "").split(",");
    for (var i = 0; i < parts.length; i++) {
      var s = parts[i].trim(), n = parseFloat(s);
      if (isNaN(n)) continue;
      if (!/ms$/.test(s)) n *= 1000;
      if (n > max) max = n;
    }
    return max;
  }
  function clear(el) {
    if (!el) return;
    if (el.__dsMotionEnd) el.__dsMotionEnd(true);
    el.classList.remove("is-entering", "is-leaving");
    el.removeAttribute("data-ds-motion");
  }
  // hold: keep the last frame after the end (an exit whose caller hides the
  // element later, with others); the caller then calls clear().
  function play(el, preset, cls, done, hold) {
    if (!el) { if (done) done(); return; }
    clear(el);
    if (reduced()) { if (done) done(); return; }
    var finished = false, timer = null;
    function end(e) {
      if (finished || (e && e !== true && e.target !== el)) return;
      finished = true;
      clearTimeout(timer);
      el.removeEventListener("animationend", end);
      el.removeEventListener("animationcancel", end);
      el.__dsMotionEnd = null;
      if (e === true) return;                     // interrupted by the next play: its caller owns the element now
      if (!hold) { el.classList.remove(cls); el.removeAttribute("data-ds-motion"); }
      if (done) done();
    }
    el.setAttribute("data-ds-motion", preset || "fade");
    el.classList.add(cls);
    el.__dsMotionEnd = end;
    el.addEventListener("animationend", end);
    el.addEventListener("animationcancel", end);
    var cs = window.getComputedStyle(el);
    // a hidden tab, or a preset the DS does not define, fires no animation event: the timer ends it
    timer = setTimeout(end, ms(cs.animationDuration) + ms(cs.animationDelay) + 60);
  }
  return {
    enter: function (el, preset) { play(el, preset, "is-entering", null, false); },
    exit: function (el, preset, done, hold) { play(el, preset, "is-leaving", done, !!hold); },
    clear: clear,
    of: function (el) {
      var b = el && el.getAttribute ? DS.blocks[el.getAttribute("data-ds")] : null;
      return (b && b.motion) || "fade";
    },
    reduced: reduced
  };
});"""

FOCUS = """/* @desc For blocks: DS.focus.trap(root) keeps Tab inside root until the returned function is called; DS.focus.list(root) its tab stops; DS.focus.hold() returns a function that puts focus back. */
/* @interaction */
DS.service("focus", function (DS) {
  var SEL = "a[href],area[href],button,input,select,textarea,summary,iframe,[tabindex],[contenteditable]";
  var traps = [];
  function list(root) {
    var out = [], all = root ? root.querySelectorAll(SEL) : [];
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el.disabled || el.tabIndex < 0 || el.type === "hidden") continue;
      if (el.closest("[hidden],[inert]")) continue;
      if (!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)) continue;
      out.push(el);
    }
    return out;
  }
  // a floated panel (DS.popup) belongs to whatever opened it, wherever it sits in the page
  function inFloat(el) { return !!(el && el.closest && el.closest("[data-ds-float]")); }
  // the innermost live trap; one whose root left the page or was hidden is dropped
  function top() {
    while (traps.length) {
      var r = traps[traps.length - 1];
      if (r.isConnected && !r.closest("[hidden]")) return r;
      traps.pop();
    }
    return null;
  }
  document.addEventListener("keydown", function (e) {
    var root = top();
    if (!root || e.key !== "Tab" || inFloat(e.target)) return;
    var els = list(root);
    if (!els.length) { e.preventDefault(); root.focus(); return; }
    var first = els[0], last = els[els.length - 1], cur = document.activeElement;
    if (!root.contains(cur)) { e.preventDefault(); (e.shiftKey ? last : first).focus(); }
    else if (e.shiftKey && (cur === first || cur === root)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && cur === last) { e.preventDefault(); first.focus(); }
  }, true);
  document.addEventListener("focusin", function (e) {
    var root = top();
    if (!root || root.contains(e.target) || inFloat(e.target)) return;
    (list(root)[0] || root).focus();
  }, true);
  // a press outside the trap (the backdrop) must not pull focus out of it; the click still happens
  document.addEventListener("mousedown", function (e) {
    var root = top();
    if (root && !root.contains(e.target) && !inFloat(e.target)) e.preventDefault();
  }, true);
  return {
    list: list,
    trap: function (root) {
      traps.push(root);
      return function () { var i = traps.lastIndexOf(root); if (i >= 0) traps.splice(i, 1); };
    },
    hold: function () {
      var el = document.activeElement;
      return function () { if (el && el !== document.body && el.isConnected && el.focus) el.focus(); };
    }
  };
});"""

OVERLAY = """/* @desc DS.overlay.open(id) shows a ds-scrim: enter, focus moves inside and stays there, Escape and the backdrop close it. DS.overlay.close(id) emits ds:close first (cancelable, detail.reason), plays the exit, returns focus. No code needed from a button with aria-haspopup="dialog" aria-controls="<id>". */
/* @interaction */
DS.service("overlay", function (DS) {
  var stack = [], titles = 0;        // open overlays, innermost last: {host, dialog, restore, release}
  function byId(t) { return typeof t === "string" ? document.getElementById(t) : t; }
  // host: what is shown and hidden (the scrim, or a bare dialog). dialog: what holds focus.
  function parts(t) {
    t = byId(t);
    if (!t || !t.closest) return null;
    var host = t.closest("[data-ds=\\"scrim\\"]") || t.closest("[role=\\"dialog\\"]") || t;
    var dialog = host.getAttribute("role") === "dialog" ? host : (host.querySelector("[role=\\"dialog\\"]") || host);
    return { host: host, dialog: dialog };
  }
  function find(host) {
    for (var i = stack.length - 1; i >= 0; i--) if (stack[i].host === host) return i;
    return -1;
  }
  function leave(i, restoreFocus) {
    var entry = stack.splice(i, 1)[0];
    entry.release();
    if (restoreFocus) entry.restore();
  }
  function top() {
    while (stack.length) {
      var t = stack[stack.length - 1];
      if (t.host.isConnected && !t.host.hidden) return t;
      leave(stack.length - 1, false);
    }
    return null;
  }
  // a dialog the user may dismiss has a close button; one without (a loading
  // modal) ignores Escape and a press on the backdrop
  function dismissible(p) {
    return p.dialog.getAttribute("role") !== "dialog" || !!p.dialog.querySelector("[data-ds-part=close]");
  }
  // name the dialog after its title, unless the page already named it
  function label(dialog) {
    if (!dialog || dialog.hasAttribute("aria-label") || dialog.hasAttribute("aria-labelledby")) return;
    var title = dialog.querySelector("[data-ds-part=title]");
    if (!title) return;
    if (!title.id) title.id = "ds-title-" + (++titles);
    dialog.setAttribute("aria-labelledby", title.id);
  }
  function enter(p, opts) {
    var trigger = opts.trigger;
    stack.push({ host: p.host, dialog: p.dialog, release: DS.focus.trap(p.dialog),
                 restore: trigger ? function () { if (trigger.isConnected) trigger.focus(); } : DS.focus.hold() });
    label(p.dialog);
    if (opts.motion !== false) {
      if (p.host !== p.dialog) DS.motion.enter(p.host, DS.motion.of(p.host));
      DS.motion.enter(p.dialog, DS.motion.of(p.dialog));
    }
    if (opts.focus !== false) {
      var els = DS.focus.list(p.dialog), target = p.dialog.querySelector("[autofocus]");
      for (var i = 0; !target && i < els.length; i++) if (els[i].getAttribute("data-ds-part") !== "close") target = els[i];
      (target || els[0] || p.dialog).focus();
    }
  }
  function open(target, opts) {
    var p = parts(target);
    if (!p) return null;
    if (find(p.host) >= 0) return p.host;
    if (p.host.hidden) { p.host.setAttribute("data-ds-was-hidden", ""); p.host.hidden = false; }
    enter(p, opts || {});
    DS.emit(p.dialog, "ds:open", {});
    return p.host;
  }
  function close(target, reason) {
    var p = parts(target);
    if (!p) return false;
    reason = reason || "api";
    if ((reason === "escape" || reason === "backdrop") && !dismissible(p)) return false;
    if (DS.emit(p.dialog, "ds:close", { reason: reason }).defaultPrevented) return false;
    var i = find(p.host);
    if (i >= 0) leave(i, true);
    var left = p.host !== p.dialog ? 2 : 1;
    function one() {
      if (--left) return;
      p.host.hidden = true;
      p.host.removeAttribute("data-ds-was-hidden");
      DS.motion.clear(p.host);
      DS.motion.clear(p.dialog);
    }
    if (p.host !== p.dialog) DS.motion.exit(p.host, DS.motion.of(p.host), one, true);
    DS.motion.exit(p.dialog, DS.motion.of(p.dialog), one, true);
    return true;
  }
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || e.defaultPrevented) return;
    if (DS.popup && DS.popup.current()) return;        // the open popup takes this Escape
    var t = top();
    if (t && close(t.host, "escape")) e.preventDefault();
  });
  document.addEventListener("click", function (e) {
    var t = e.target && e.target.closest ? e.target.closest("[aria-haspopup=\\"dialog\\"][aria-controls]") : null;
    if (!t || t.disabled || t.getAttribute("aria-disabled") === "true") return;
    var el = document.getElementById(t.getAttribute("aria-controls"));
    if (el) open(el, { trigger: t });
  });
  // a page that shows or hides a scrim through its hidden attribute gets the same focus handling
  try {
    new MutationObserver(function (records) {
      for (var i = 0; i < records.length; i++) {
        var host = records[i].target;
        if (!host.getAttribute || host.getAttribute("data-ds") !== "scrim") continue;
        var at = find(host);
        if (!host.hidden && at < 0) enter(parts(host), {});
        else if (host.hidden && at >= 0) leave(at, true);
      }
    }).observe(document.documentElement, { attributes: true, attributeFilter: ["hidden"], subtree: true });
  } catch (_) {}
  return {
    open: open,
    close: close,
    label: label,
    // an overlay already on screen at load: Tab stays inside and Escape closes, focus is not moved
    adopt: function (target) {
      var p = parts(target);
      if (p && find(p.host) < 0 && !p.host.hidden) enter(p, { motion: false, focus: false });
    },
    isOpen: function (target) { var p = parts(target); return !!p && find(p.host) >= 0; }
  };
});"""

POPUP = """/* @desc DS.popup.open(panel, anchor, {placement}) floats a ds-menu next to its anchor, keeps it on screen, and closes it on Escape, Tab or a press outside; DS.popup.close(). No code needed from a button with aria-haspopup="menu" aria-controls="<id>" (data-placement: bottom-start, bottom-end, top-start, top-end). */
/* @interaction */
DS.service("popup", function (DS) {
  var cur = null, raf = 0;         // the one open popup: {panel, anchor, placement, up}
  var TRIGGER = "[aria-haspopup=\\"menu\\"][aria-controls],[aria-haspopup=\\"true\\"][aria-controls],[aria-haspopup=\\"listbox\\"][aria-controls]";
  function byId(t) { return typeof t === "string" ? document.getElementById(t) : t; }
  function gap(el) {
    var v = parseFloat(window.getComputedStyle(el).getPropertyValue("--space-2xs"));
    return isNaN(v) ? 4 : v;
  }
  function place() {
    if (!cur) return;
    var a = cur.anchor.getBoundingClientRect(), p = cur.panel, g = gap(p), edge = 8;
    var w = p.offsetWidth, h = p.offsetHeight, vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var below = vh - a.bottom - g - edge, above = a.top - g - edge;
    // the asked side when the panel fits there, else the side with more room
    var up = /^top/.test(cur.placement) ? (above >= h || above >= below) : (below < h && above > below);
    var top = up ? a.top - g - h : a.bottom + g;
    var left = /end$/.test(cur.placement) ? a.right - w : a.left;
    p.style.top = Math.round(Math.max(edge, Math.min(top, vh - h - edge))) + "px";
    p.style.left = Math.round(Math.max(edge, Math.min(left, vw - w - edge))) + "px";
    cur.up = up;
  }
  function again() {
    if (raf) return;
    raf = window.requestAnimationFrame(function () { raf = 0; place(); });
  }
  function onDown(e) {
    if (cur && !cur.panel.contains(e.target) && !cur.anchor.contains(e.target)) close(false);
  }
  function onKey(e) {
    if (!cur) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); }
    else if (e.key === "Tab") close(true);         // focus returns to the anchor, then Tab moves on from there
  }
  function listen(on) {
    var fn = on ? "addEventListener" : "removeEventListener";
    document[fn]("pointerdown", onDown, true);
    document[fn]("keydown", onKey, true);
    window[fn]("scroll", again, true);
    window[fn]("resize", again);
  }
  function open(panel, anchor, opts) {
    panel = byId(panel); anchor = byId(anchor); opts = opts || {};
    if (!panel || !anchor) return null;
    if (cur) close(false);
    cur = { panel: panel, anchor: anchor, placement: opts.placement || "bottom-start", up: false };
    if (panel.hidden) { panel.setAttribute("data-ds-was-hidden", ""); panel.hidden = false; }
    panel.setAttribute("data-ds-float", "");
    place();
    anchor.setAttribute("aria-expanded", "true");
    DS.motion.enter(panel, cur.up ? "rise" : "drop");
    listen(true);
    if (opts.focus !== false) {
      var item = panel.querySelector("[role=\\"menuitem\\"]:not([aria-disabled=\\"true\\"]),[role=\\"option\\"]:not([aria-disabled=\\"true\\"])")
                 || DS.focus.list(panel)[0];
      if (item) item.focus();
    }
    DS.emit(panel, "ds:open", {});
    return panel;
  }
  function close(restoreFocus) {
    if (!cur) return;
    var c = cur;
    cur = null;
    listen(false);
    c.anchor.setAttribute("aria-expanded", "false");
    if (restoreFocus && c.anchor.isConnected) c.anchor.focus();
    DS.motion.exit(c.panel, c.up ? "rise" : "drop", function () {
      c.panel.hidden = true;
      c.panel.removeAttribute("data-ds-was-hidden");
      c.panel.removeAttribute("data-ds-float");
      c.panel.style.top = "";
      c.panel.style.left = "";
      if (!c.panel.getAttribute("style")) c.panel.removeAttribute("style");
    });
    DS.emit(c.panel, "ds:close", {});
  }
  function trigger(e) {
    var t = e.target && e.target.closest ? e.target.closest(TRIGGER) : null;
    return t && !t.disabled && t.getAttribute("aria-disabled") !== "true" ? t : null;
  }
  function toggle(panel, anchor, opts) {
    panel = byId(panel);
    if (cur && cur.panel === panel) { close(true); return null; }
    return open(panel, anchor, opts);
  }
  document.addEventListener("click", function (e) {
    var t = trigger(e), panel = t && document.getElementById(t.getAttribute("aria-controls"));
    if (panel) toggle(panel, t, { placement: t.getAttribute("data-placement") || "" });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowDown" || cur) return;
    var t = trigger(e), panel = t && document.getElementById(t.getAttribute("aria-controls"));
    if (panel) { e.preventDefault(); open(panel, t, { placement: t.getAttribute("data-placement") || "" }); }
  });
  return {
    open: open,
    close: function (restoreFocus) { close(restoreFocus !== false); },
    toggle: toggle,
    current: function () { return cur ? cur.panel : null; },
    isOpen: function (panel) { return !!cur && cur.panel === byId(panel); }
  };
});"""

ROVING = """/* @desc For blocks: DS.roving.move(e, items, {orientation, loop}) the item an arrow, Home or End key moves to; DS.roving.type(e, items) type-ahead; DS.roving.focus(items, item) makes it the one tab stop. */
/* @interaction */
DS.service("roving", function (DS) {
  var typed = "", typedAt = 0;
  function usable(items) {
    var out = [];
    for (var i = 0; i < items.length; i++) {
      var el = items[i];
      if (el.disabled || el.hidden || el.getAttribute("aria-disabled") === "true") continue;
      out.push(el);
    }
    return out;
  }
  function at(list, e) {
    for (var i = 0; i < list.length; i++) if (list[i] === e.target || list[i].contains(e.target)) return i;
    return -1;
  }
  function move(e, items, opts) {
    opts = opts || {};
    var list = usable(items), n = list.length, i = at(list, e);
    if (!n || e.altKey || e.ctrlKey || e.metaKey) return null;
    var across = opts.orientation === "horizontal", rtl = false, loop = opts.loop !== false, to = -1;
    if (across) { try { rtl = window.getComputedStyle(e.target).direction === "rtl"; } catch (_) {} }
    var next = across ? (rtl ? "ArrowLeft" : "ArrowRight") : "ArrowDown";
    var prev = across ? (rtl ? "ArrowRight" : "ArrowLeft") : "ArrowUp";
    if (e.key === next) to = i + 1 < n ? i + 1 : (loop ? 0 : i);
    else if (e.key === prev) to = i > 0 ? i - 1 : (loop ? n - 1 : i);
    else if (e.key === "Home") to = 0;
    else if (e.key === "End") to = n - 1;
    if (to < 0) return null;
    e.preventDefault();
    return list[to];
  }
  function type(e, items) {
    var key = e.key || "";
    if (key.length !== 1 || key === " " || e.altKey || e.ctrlKey || e.metaKey) return null;
    var now = Date.now();
    typed = now - typedAt > 600 ? key.toLowerCase() : typed + key.toLowerCase();
    typedAt = now;
    var list = usable(items), n = list.length, i = at(list, e), same = true;
    for (var c = 1; c < typed.length; c++) if (typed.charAt(c) !== typed.charAt(0)) { same = false; break; }
    // one letter, also when repeated, steps through the items that start with it
    var q = same ? typed.charAt(0) : typed, from = same ? i + 1 : Math.max(i, 0);
    for (var k = 0; k < n; k++) {
      var el = list[(from + k) % n];
      if ((el.textContent || "").trim().toLowerCase().indexOf(q) === 0) return el;
    }
    return null;
  }
  return {
    move: move,
    type: type,
    focus: function (items, item) {
      for (var i = 0; i < items.length; i++) items[i].tabIndex = items[i] === item ? 0 : -1;
      if (item) item.focus();
    }
  };
});"""

TOAST = """/* @desc DS.toast.show(text, {tone, title, timeout}) adds a toast to the bottom-right stack and returns it (timeout ms, default 5000, 0 keeps it); DS.toast.dismiss(toast) plays its exit and removes it. */
DS.service("toast", function (DS) {
  function stack() {
    var el = document.querySelector(".toast-stack");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast-stack";
      el.setAttribute("aria-live", "polite");
      document.body.appendChild(el);
    }
    return el;
  }
  function dismiss(t) {
    if (!t || !t.parentNode) return;
    DS.motion.exit(t, "fade", function () { if (t.parentNode) t.parentNode.removeChild(t); });
  }
  return {
    show: function (text, opts) {
      opts = opts || {};
      var wrap = document.createElement("div");
      wrap.innerHTML = DS.html("toast", { tone: opts.tone || "info", title: opts.title || "", text: String(text == null ? "" : text) });
      var t = wrap.firstElementChild;
      stack().appendChild(t);
      DS.motion.enter(t, DS.motion.of(t));
      var ms = opts.timeout == null ? 5000 : opts.timeout;
      if (ms > 0) setTimeout(function () { dismiss(t); }, ms);
      return t;
    },
    dismiss: dismiss
  };
});"""

SERVICES = {"motion": MOTION, "focus": FOCUS, "overlay": OVERLAY, "popup": POPUP, "roving": ROVING, "toast": TOAST}
