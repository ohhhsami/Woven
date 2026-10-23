DS.behavior("input-affix", {
  on: {
    "click .stepper-btn": function (e, root) {
      var input = root.querySelector("input");
      var step = Number(e.target.closest(".stepper-btn").getAttribute("data-step")) || 0;
      var v = (Number(input.value) || 0) + step;
      input.value = String(v);
      input.dispatchEvent(new Event("input", { bubbles: true }));
      DS.emit(root, "ds:change", { value: v });
    },
    "click .input-affix__reveal": function (e, root) {
      var input = root.querySelector("input");
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      e.target.closest("button").setAttribute("aria-label", show ? "Hide password" : "Show password");
    }
  }
});
