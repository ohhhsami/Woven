/* tooltip: the hint is tied to its trigger for screen readers (aria-describedby),
   and Escape hides it without moving the pointer. */
var hovered = null;
function trigger(root) {
  var bubble = root.querySelector(".tooltip__bubble"), els = DS.focus.list(root);
  for (var i = 0; i < els.length; i++) if (!bubble.contains(els[i])) return els[i];
  return null;
}
document.addEventListener("keydown", function (e) {
  if (e.key === "Escape" && hovered) hovered.classList.add("is-dismissed");
});
DS.behavior("tooltip", {
  on: {
    "keydown": function (e, root) { if (e.key === "Escape") root.classList.add("is-dismissed"); },
    "mouseenter": function (e, root) { if (e.target === root) hovered = root; },
    "mouseleave": function (e, root) {
      if (e.target !== root) return;
      if (hovered === root) hovered = null;
      root.classList.remove("is-dismissed");
    },
    "focusout": function (e, root) { if (!root.contains(e.relatedTarget)) root.classList.remove("is-dismissed"); }
  },
  init: function (root) {
    var bubble = root.querySelector(".tooltip__bubble"), t = trigger(root);
    if (!bubble || !t) return;
    if (!bubble.id) bubble.id = "ds-tip-" + root.getAttribute("data-ds-i");
    var ids = (t.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
    if (ids.indexOf(bubble.id) < 0) ids.push(bubble.id);
    t.setAttribute("aria-describedby", ids.join(" "));
  }
});
