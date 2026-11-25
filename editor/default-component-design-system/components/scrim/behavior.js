/* scrim: a press on the backdrop closes its dialog, when that dialog can be
   dismissed. A scrim already on screen at load keeps Tab inside and answers Escape. */
DS.behavior("scrim", {
  on: { "click": function (e, root) { if (e.target === root) DS.overlay.close(root, "backdrop"); } },
  init: function (root) { DS.overlay.adopt(root); }
});
