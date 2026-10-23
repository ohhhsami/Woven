/* modal: the close button and Escape emit ds:close (cancelable); unless
   prevented, the enclosing ds-scrim (or the modal itself) is hidden. */
function closeIt(root) {
  var ev = DS.emit(root, "ds:close", {});
  if (ev.defaultPrevented) return;
  var host = root.closest(".scrim") || root;
  host.hidden = true;
}
DS.behavior("modal", {
  on: {
    "click [data-ds-part=close]": function (e, root) { closeIt(root); },
    "keydown": function (e, root) { if (e.key === "Escape" && root.querySelector("[data-ds-part=close]")) closeIt(root); }
  }
});
