DS.behavior("toast", {
  on: {
    "click .toast__close": function (e, root) {
      var ev = DS.emit(root, "ds:dismiss", {});
      if (!ev.defaultPrevented && root.parentNode) root.parentNode.removeChild(root);
    }
  }
});
