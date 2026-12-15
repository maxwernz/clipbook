// Desktop-only layout review. Both export paths measure the offline renderer.
window.PanelReview = (() => {
  const {draw,plan,shapes} = PanelLayout;
  function collect() {
    const chapters=[];
    for (const c of MANUAL.components) for (const lang of MANUAL.languages)
      (c.pages[lang] || []).forEach((p,i) => chapters.push({c,lang,p,i,layout:p.layout || null}));
    return chapters;
  }
  function checkPage(stage,c) {
    const warnings=new Set();
    if (c.p.stale && !c.reset && !c.layout) warnings.add("Word-Inhalt geändert");
    if (c.c.layoutVersion==null) warnings.add("Layoutdatei nicht lesbar");
    if (c.c.fallback?.[c.lang]) warnings.add("Übersetzung fehlt");
    const bounds=stage.getBoundingClientRect();
    const nodes=[...stage.querySelectorAll(".piece")];
    let used=0;
    const rects=[];
    for (const node of nodes) {
      const r=(node.querySelector(".stroke") || node).getBoundingClientRect();
      let area=r.width*r.height;
      if (r.left<bounds.left-1 || r.top<bounds.top-1 || r.right>bounds.right+1 || r.bottom>bounds.bottom+1 ||
        node.scrollHeight>node.clientHeight+1 && !node.classList.contains("photo") ||
        node.scrollWidth>node.clientWidth+1 && !node.classList.contains("photo")) warnings.add("Inhalt abgeschnitten");
      if (node.classList.contains("photo")) {
        const fig=node.firstElementChild;
        const v=fig.querySelector("svg")?.viewBox.baseVal;
        const ratio=Number(fig.dataset.ratio) || (v && v.width/v.height) || 1;
        area=Math.min(r.width,r.height*ratio)*Math.min(r.height,r.width/ratio);
        if (area<bounds.width*bounds.height*.07) warnings.add("Kleine Abbildung");
      }
      used+=area;
      if (!node.querySelector(".stroke,.caption")) rects.push(r);
      for (const shape of shapes(node.querySelector("svg.fig"))) {
        if (shape.style.display==="none") continue;
        const s=shape.getBoundingClientRect();
        if (s.left<r.left-2 || s.right>r.right+2 || s.top<r.top-2 || s.bottom>r.bottom+2)
          warnings.add("Beschriftung oder Form abgeschnitten");
      }
    }
    const col=stage.querySelector(".flow > .col-text");
    if (col && (col.scrollHeight>col.clientHeight+1 || col.scrollWidth>col.clientWidth+1)) warnings.add("Text abgeschnitten");
    if (rects.some((a,i)=>rects.slice(i+1).some(b=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>2 &&
      Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2))) warnings.add("Überlappung");
    if (used<bounds.width*bounds.height*.22) warnings.add(nodes.length?"Viel freie Fläche":"Leere Seite");
    return [...warnings];
  }

  function audit(chapters) {
    const issues=[], stage=document.createElement("div");
    stage.style.cssText="position:fixed;left:-3000px;top:0;visibility:hidden;width:1240px;height:616px";
    document.body.append(stage);
    for (const c of chapters) {
      const source=window.panelBlocks(c.c,c.i,c.lang);
      const screens=c.layout || plan(stage,source);
      screens.forEach((page,i)=>{
        stage.replaceChildren(draw(page,source));
        const warnings=checkPage(stage,c);
        if (warnings.length) issues.push({c,i,warnings});
      });
      stage.replaceChildren();
    }
    stage.remove();
    return issues;
  }
  function description({c,i,warnings}) {
    return [c.lang.toUpperCase(),c.c.title[c.lang] || c.c.id,c.p.title,"Seite "+(i+1),warnings.join(", ")].join(" · ");
  }
  return {checkPage,collect,audit,description};
})();
