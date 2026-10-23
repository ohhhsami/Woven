DS.behavior("segmented", {
  on: {
    "click button": function (e, root) {
      if (root.classList.contains("is-readonly") || root.classList.contains("is-disabled")) return;
      var btn = e.target.closest("button");
      var all = root.querySelectorAll("button");
      for (var i = 0; i < all.length; i++) {
        var on = all[i] === btn;
        all[i].classList.toggle("is-active", on);
        all[i].setAttribute("aria-pressed", on ? "true" : "false");
      }
      DS.emit(root, "ds:change", { value: btn.textContent.trim() });
    }
  }
});
