DS.behavior("upload", {
  on: {
    "change .upload__input": function (e, root) { DS.emit(root, "ds:files", { files: e.target.files }); },
    "dragover": function (e, root) { e.preventDefault(); root.classList.add("is-dragover"); },
    "dragleave": function (e, root) { root.classList.remove("is-dragover"); },
    "drop": function (e, root) {
      e.preventDefault();
      root.classList.remove("is-dragover");
      if (e.dataTransfer && e.dataTransfer.files) DS.emit(root, "ds:files", { files: e.dataTransfer.files });
    }
  }
});
