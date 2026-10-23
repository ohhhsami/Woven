DS.behavior("button-group", {
  on: {
    "click .btn": function (e, root) {
      if (root.classList.contains("is-readonly")) return;
      var btn = e.target.closest(".btn"), all = root.querySelectorAll(".btn");
      for (var i = 0; i < all.length; i++) all[i].classList.toggle("is-active", all[i] === btn);
      DS.emit(root, "ds:change", { value: btn.textContent.trim() });
    }
  }
});
