DS.behavior("otp", {
  on: {
    "input input": function (e, root) {
      var boxes = root.querySelectorAll("input"), i = Array.prototype.indexOf.call(boxes, e.target);
      e.target.value = e.target.value.replace(/\D/g, "").slice(-1);
      if (e.target.value && i < boxes.length - 1) boxes[i + 1].focus();
      var code = "";
      for (var k = 0; k < boxes.length; k++) code += boxes[k].value;
      if (code.length === boxes.length) DS.emit(root, "ds:complete", { code: code });
    },
    "keydown input": function (e, root) {
      if (e.key !== "Backspace" || e.target.value) return;
      var boxes = root.querySelectorAll("input"), i = Array.prototype.indexOf.call(boxes, e.target);
      if (i > 0) boxes[i - 1].focus();
    }
  }
});
