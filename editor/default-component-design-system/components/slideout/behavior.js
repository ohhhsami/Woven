DS.behavior("slideout", {
  on: {
    "click [data-ds-part=close]": function (e, root) {
      var ev = DS.emit(root, "ds:close", {});
      if (!ev.defaultPrevented) (root.closest(".scrim") || root).hidden = true;
    }
  }
});
