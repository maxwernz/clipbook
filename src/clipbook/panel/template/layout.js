// Shared by the offline reader and the desktop designer. Source references are
// chapter-local block indices, guarded by a fingerprint in the exporter.
window.PanelLayout = (() => {
  "use strict";
  const picture = b => b?.classList.contains("pic");
  const heading = b => /^H[2-6]$/.test(b?.tagName) || b?.classList.contains("crumb");
  const clamp = (n, low, high) => Math.min(high, Math.max(low, n));
  const box = cls => Object.assign(document.createElement("div"), {className: cls});
  const shapes = svg => svg ? [...svg.children].filter(e => !["defs","svg"].includes(e.localName) && !e.hasAttribute("data-hit")) : [];

  function content(item, source) {
    const node = source ? source.cloneNode(true) : document.createElement("p");
    if (item.kind === "arrow" || item.kind === "line") {
      node.className = "stroke " + item.kind;

    } else if (item.kind === "label") node.className = "caption";
    if (item.text != null) {
      const field = node.querySelector("li") || node;
      const values = new Map([...field.querySelectorAll("[data-variable]")].map(span =>
        [span.dataset.variable, span.textContent]));
      field.textContent = item.text.replace(/\{\{([^}]+)\}\}/g, (token, key) => values.get(key) ?? token);
      field.style.whiteSpace = "pre-wrap";
    }
    if (item.size) {
      node.style.fontSize = item.size + "px";
      node.querySelectorAll("[style*='font-size']").forEach(el => el.style.fontSize = "inherit");
    }
    if (item.bold != null) node.style.fontWeight = item.bold ? "700" : "400";
    if (item.italic != null) node.style.fontStyle = item.italic ? "italic" : "normal";
    if (item.align) node.style.textAlign = item.align;
    if (picture(node)) {
      const image = node.firstElementChild;
      image.style.transformOrigin = (item.cx ?? 50) + "% " + (item.cy ?? 50) + "%";
      image.style.transform = "scale(" + (item.zoom || 1) + ")";
      const elements = shapes(node.querySelector("svg.fig"));
      elements.forEach((el, i) => {
        // Word writes the backing rectangle immediately before its text box.
        const next = elements[i+1];
        const backing = el.matches("rect") && next?.matches("foreignObject") &&
          ["x","y","width","height"].every(key => el.getAttribute(key) === next.getAttribute(key));
        const part = item.parts?.[i] || (backing && item.parts?.[i+1]);
        if (!part) return;
        const rotate = part.angle ? "rotate(" + part.angle + " " + part.cx + " " + part.cy + ") " : "";
        el.setAttribute("transform", "translate(" + part.x + " " + part.y + ") " + rotate + (el.getAttribute("transform") || ""));
        if (el.matches("line")) {
          for (const attr of ["x1","y1","x2","y2"])
            if (part[attr]!=null) el.setAttribute(attr,part[attr]);
        }
        if (part.hidden) el.style.display = "none";
        const text = el.querySelector(".tb");
        if (text && part.text != null) {
          text.textContent = part.text;
          text.style.whiteSpace = "pre-wrap";
        }
        if (text && part.size) {
          text.style.fontSize = part.size + "px";
          text.querySelectorAll("[style*='font-size']").forEach(t => t.style.fontSize = "inherit");
        }
      });
    }
    return node;
  }

  function draw(page, blocks) {
    const root = box("screen composed");
    const free = page.mode === "free";
    const area = box(free ? "canvas" : "flow");
    root.append(area);
    const text = box("col-text"), photos = box("photos");
    let lastTable;
    page.items.forEach((item, index) => {
      const source = blocks[item.ref];
      const pic = picture(source);
      const row = source?.classList.contains("tpart");
      if (row && (!free || item.continuation) && lastTable?.dataset.table === source.dataset.table) {
        lastTable.querySelector("tbody").append(source.lastChild.cloneNode(true));
        return;
      }
      const wrap = box("piece" + (pic ? " photo" : free ? " col-text" : ""));
      if (item.kind === "arrow" || item.kind === "line") {
        wrap.classList.add("annotation");
        if (!free) {
          wrap.style.width = (item.w || 240) + "px";
          wrap.style.height = (item.h || 52) + "px";
        }
      }
      if (item.angle) wrap.style.transform = "rotate(" + item.angle + "deg)";
      wrap.dataset.index = index;
      lastTable = null;
      if (row) {
        const table = box("tablewrap");
        table.dataset.table = source.dataset.table;
        table.innerHTML = "<table><tbody></tbody></table>";
        table.querySelector("tbody").append(...[...source.children].map(c => c.cloneNode(true)));
        wrap.append(table);
        lastTable = table;
      } else wrap.append(content(item, source));
      if (free) {
        Object.assign(wrap.style, {left:item.x+"px", top:item.y+"px", width:item.w+"px", height:item.h+"px"});
        area.append(wrap);
      } else (pic ? photos : text).append(wrap);
    });
    if (free) return root;
    const vertical = ["top", "bottom", "full", "pair"].includes(page.mode);
    const split = clamp(page.split ?? 45, 10, 90);
    const gap = (page.gap ?? 20) + "px";
    area.style.gap = photos.style.gap = gap;
    if (text.childElementCount) area.append(text);
    if (photos.childElementCount) {
      if (["left","top"].includes(page.mode)) area.prepend(photos);
      else area.append(photos);
      photos.style.gridTemplateColumns = "repeat(" + Math.min(photos.childElementCount, 2) + ",minmax(0,1fr))";
      if (text.childElementCount) {
        const sizes = [split, 100-split];
        if (photos === area.firstChild) sizes.reverse();
        area.style[vertical ? "gridTemplateRows" : "gridTemplateColumns"] =
          sizes.map(n => "minmax(0," + n + "fr)").join(" ");
      }
    }
    return root;
  }

  function scale(stage) {
    const canvas = stage.querySelector(".canvas");
    if (canvas) canvas.style.transform = "translate(-50%, -50%) scale(" +
      Math.min(stage.clientWidth / 1240, stage.clientHeight / 616) + ")";
  }

  function plan(stage, blocks, saved) {
    if (saved?.length && saved.every(p => p.items.every(it => it.ref == null || blocks[it.ref]))) return saved;
    const probe = box("probe");
    stage.append(probe);
    const pages = [];
    let items = [];
    function measure(list) {
      const pics = list.map(it => blocks[it.ref]).filter(picture);
      if (pics.length > 2) return null;
      const ratio = pics.length ? pics.reduce((sum,b) => {
        const v = b.querySelector("svg")?.viewBox.baseVal;
        return sum + (Number(b.dataset.ratio) || (v && v.width/v.height) || 1);
      }, 0) : 0;
      // A caption or title alone should not reserve a whole text column.
      const caption = list.every(it => picture(blocks[it.ref]) || heading(blocks[it.ref]));
      const choices = !pics.length ? [["full",50]] : [
        ...(caption ? [["bottom",12], ["bottom",22]] : []),
        ...(ratio > 1.65 ? [["bottom",22], ["bottom",40]] : []),
        ["right",ratio < .85 ? 54 : 38], ["right",55], ["right",68], ["bottom",65]
      ];
      for (const [mode,split] of choices) {
        const page = {mode, split, items:list};
        const screen = draw(page,blocks);
        probe.replaceChildren(screen);
        const col = screen.querySelector(".col-text");
        if (!col || (col.scrollHeight <= col.clientHeight + 1 && col.scrollWidth <= col.clientWidth + 1)) return page;
      }
      return null;
    }
    const finish = list => pages.push(measure(list) || {items:list, mode:"full", split:50});
    for (let ref = 0; ref < blocks.length; ref++) {
      const next = [...items,{ref}];
      if (!items.length || measure(next)) { items = next; continue; }
      const carry = [];
      while (items.length > 1 && heading(blocks[items[items.length-1].ref])) carry.unshift(items.pop());
      finish(items);
      items = [...carry,{ref}];
      if (carry.length && !measure(items)) { finish(carry); items = [{ref}]; }
    }
    if (items.length || !pages.length) finish(items);
    probe.remove();
    return pages;
  }
  return {draw, plan, scale, shapes, picture, clamp};
})();
