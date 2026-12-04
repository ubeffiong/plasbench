/* Expand and zoom for the diagrams and the plasmid map: click (or Enter) opens a full-window view; zoom with the buttons, the + and - keys or
   Ctrl and the mouse wheel; scroll to move around; Esc or Close returns. */
(function () {
  "use strict";
  var css = ".zoomable{cursor:zoom-in;position:relative}" +
    ".zoom-hint{display:block;margin:.25rem auto 0;font:500 .8rem system-ui,sans-serif;background:none;border:1px solid currentColor;border-radius:999px;padding:.15rem .7rem;color:inherit;opacity:.75;cursor:zoom-in}" +
    "dialog.zoom{width:96vw;height:92vh;max-width:96vw;max-height:92vh;padding:0;border:1px solid #8aa0bd;border-radius:10px;background:#fff;color:#122033;--fg:#122033;--muted:#52627a;--open:#b4620a}" +
    "dialog.zoom[open]{display:flex;flex-direction:column}dialog.zoom::backdrop{background:rgba(6,12,22,.7)}" +
    ".zoom-bar{display:flex;gap:.5rem;align-items:center;justify-content:flex-end;padding:.5rem .7rem;border-bottom:1px solid #d5deea}" +
    ".zoom-bar button{font:600 .95rem system-ui,sans-serif;min-width:2.6rem;padding:.35rem .7rem;border:1px solid #8aa0bd;border-radius:6px;background:#f6f8fb;color:#122033;cursor:pointer}" +
    ".zoom-bar output{font:500 .85rem system-ui,sans-serif;min-width:3.5rem;text-align:center}" +
    ".zoom-stage{flex:1;overflow:auto;padding:1rem}.zoom-stage svg{display:block;margin:0 auto;max-width:none!important;max-height:none!important}";
  var style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  var dialog = document.createElement("dialog");
  dialog.className = "zoom";
  dialog.setAttribute("aria-label", "Enlarged diagram");
  dialog.innerHTML = '<div class="zoom-bar"><button type="button" data-z="out" aria-label="Zoom out">−</button><output>100%</output>' +
    '<button type="button" data-z="in" aria-label="Zoom in">+</button><button type="button" data-z="fit">Fit</button>' +
    '<button type="button" data-z="close">Close</button></div><div class="zoom-stage"></div>';
  document.body.appendChild(dialog);
  var stage = dialog.querySelector(".zoom-stage"), shown = dialog.querySelector("output"), picture = null, fit = 0, ratio = 1, level = 1;

  function draw() {
    if (!picture) return;
    picture.setAttribute("width", Math.round(fit * level));
    picture.setAttribute("height", Math.round(fit * level / ratio));
    picture.style.width = picture.style.height = "";
    shown.textContent = Math.round(level * 100) + "%";
  }
  function zoom(factor) { level = Math.min(8, Math.max(0.5, level * factor)); draw(); }
  function open(svg) {
    var box = svg.viewBox && svg.viewBox.baseVal, size = svg.getBoundingClientRect();
    ratio = box && box.width && box.height ? box.width / box.height : size.width / size.height;
    picture = svg.cloneNode(true);
    stage.replaceChildren(picture);
    dialog.showModal();
    fit = Math.min(stage.clientWidth - 40, (stage.clientHeight - 40) * ratio);
    // a very wide diagram fitted to the window is unreadable: open it large enough to read and let it scroll
    level = Math.min(4, Math.max(1, (stage.clientHeight * 0.5) / (fit / ratio)));
    draw();
    stage.scrollLeft = 0;
  }
  dialog.addEventListener("click", function (event) {
    var action = event.target.getAttribute && event.target.getAttribute("data-z");
    if (action === "in") zoom(1.25);
    else if (action === "out") zoom(0.8);
    else if (action === "fit") { level = 1; draw(); }
    else if (action === "close" || event.target === dialog) dialog.close();
  });
  dialog.addEventListener("keydown", function (event) {
    if (event.key === "+" || event.key === "=") zoom(1.25);
    else if (event.key === "-") zoom(0.8);
  });
  stage.addEventListener("wheel", function (event) {
    if (!event.ctrlKey) return;
    event.preventDefault();
    zoom(event.deltaY < 0 ? 1.1 : 0.9);
  }, { passive: false });

  function ready(holder) {
    var svg = holder.querySelector("svg");
    if (!svg || holder.dataset.zoom) return;
    holder.dataset.zoom = "1";
    holder.classList.add("zoomable");
    var button = document.createElement("button");
    button.type = "button";
    button.className = "zoom-hint";
    button.textContent = "Expand and zoom";
    holder.addEventListener("click", function () { open(holder.querySelector("svg")); });
    if (holder.tagName === "FIGURE") holder.appendChild(button);      // inside, so a grid layout keeps it with its picture
    else {
      button.addEventListener("click", function () { open(holder.querySelector("svg")); });
      holder.after(button);
    }
  }
  window.opbiZoom = function () { document.querySelectorAll("pre.mermaid, figure.zoom-me").forEach(ready); };
  window.opbiZoom();
})();
