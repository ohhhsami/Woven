DS.behavior("scrim", {
  on: {
    "click": function (e, root) {
      if (e.target !== root) return;
      var ev = DS.emit(root, "ds:close", {});
      if (!ev.defaultPrevented) root.hidden = true;
    }
  }
});
