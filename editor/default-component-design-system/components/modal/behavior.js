/* modal: opening, focus, Escape and closing are DS.overlay's (services/overlay.js).
   The close button emits ds:close {reason} (cancelable); unless prevented, the
   enclosing ds-scrim (or the modal itself) plays its exit and is hidden. */
DS.behavior("modal", {
  on: { "click [data-ds-part=close]": function (e, root) { DS.overlay.close(root, "close"); } },
  init: function (root) { DS.overlay.label(root); }
});
