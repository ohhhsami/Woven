/* slideout: same contract as the modal (DS.overlay). */
DS.behavior("slideout", {
  on: { "click [data-ds-part=close]": function (e, root) { DS.overlay.close(root, "close"); } },
  init: function (root) { DS.overlay.label(root); }
});
