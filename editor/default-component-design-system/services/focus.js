/* @desc For blocks: DS.focus.trap(root) keeps Tab inside root until the returned function is called; DS.focus.list(root) its tab stops; DS.focus.hold() returns a function that puts focus back. */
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
});
