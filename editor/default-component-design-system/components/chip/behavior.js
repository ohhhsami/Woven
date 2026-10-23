DS.behavior("chip", {
  on: {
    "click .chip__close": function (e, root) {
      var ev = DS.emit(root, "ds:remove", { label: root.textContent.trim() });
      if (!ev.defaultPrevented && root.parentNode) root.parentNode.removeChild(root);
    }
  }
});
