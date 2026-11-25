/* @desc DS.overlay.open(id) shows a ds-scrim: enter, focus moves inside and stays there, Escape and the backdrop close it. DS.overlay.close(id) emits ds:close first (cancelable, detail.reason), plays the exit, returns focus. No code needed from a button with aria-haspopup="dialog" aria-controls="<id>". */
/* @interaction */
DS.service("overlay", function (DS) {
  var stack = [], titles = 0;        // open overlays, innermost last: {host, dialog, restore, release}
  function byId(t) { return typeof t === "string" ? document.getElementById(t) : t; }
  // host: what is shown and hidden (the scrim, or a bare dialog). dialog: what holds focus.
  function parts(t) {
    t = byId(t);
    if (!t || !t.closest) return null;
    var host = t.closest("[data-ds=\"scrim\"]") || t.closest("[role=\"dialog\"]") || t;
    var dialog = host.getAttribute("role") === "dialog" ? host : (host.querySelector("[role=\"dialog\"]") || host);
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
    var t = e.target && e.target.closest ? e.target.closest("[aria-haspopup=\"dialog\"][aria-controls]") : null;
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
});
