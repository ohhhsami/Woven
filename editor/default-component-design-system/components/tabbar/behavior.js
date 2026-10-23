DS.behavior("tabbar", {
  on: {
    "click .tabbar__item": function (e, root) {
      var item = e.target.closest(".tabbar__item");
      if (item.getAttribute("href") !== "#") return;
      e.preventDefault();
      var all = root.querySelectorAll(".tabbar__item");
      for (var i = 0; i < all.length; i++) {
        all[i].classList.toggle("is-active", all[i] === item);
        if (all[i] === item) all[i].setAttribute("aria-current", "page"); else all[i].removeAttribute("aria-current");
      }
      DS.emit(root, "ds:change", { value: item.querySelector(".tabbar__label").textContent });
    }
  }
});
