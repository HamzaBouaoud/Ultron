"use strict";
// Lays out one document for printing. Everything is added as plain text.
(async () => {
  const { invoke } = window.__TAURI__.core;
  const content = await invoke("paper_content");
  if (!content) return;
  document.title = content.title;
  const add = (parent, tag, text) => {
    const node = document.createElement(tag);
    node.textContent = text;
    node.dir = "auto";                // Arabic and Hebrew run from right to left
    parent.append(node);
    return node;
  };
  add(document.body, "h1", content.title);
  let list = null;
  for (const block of content.blocks) {
    if (block.type !== "li") list = null;
    else if (!list) list = document.body.appendChild(document.createElement("ul"));
    if (block.type === "li") add(list, "li", block.text).classList.toggle("numbered", /^\d+\. /.test(block.text));
    else add(document.body, block.type === "h" ? "h2" : "p", block.text);
  }
  await document.fonts.ready;
  await invoke("paper_ready");
})();
