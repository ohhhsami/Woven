DS.behavior("check-button", {
  on: {
    "click": function (e, root) {
      var on = !root.classList.contains("is-active");
      root.classList.toggle("is-active", on);
      root.setAttribute("aria-pressed", on ? "true" : "false");
      DS.emit(root, "ds:change", { active: on });
    }
  }
});
