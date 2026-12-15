window.startDesigner = api => {
  "use strict";
  const {draw,plan,picture,clamp,shapes} = PanelLayout;
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => Object.assign(document.createElement(tag), {className:cls || "", textContent:text ?? ""});
  const copy = value => JSON.parse(JSON.stringify(value));
  const options = (select, list, selected, change) => {
    select.replaceChildren(...list.map(([value,label]) => new Option(label, value)));
    select.value = String(selected);
    select.onchange = () => change(select.value);
    return select;
  };
  const button = (parent, title, action, disabled=false) => {
    const b = el("button","",title);
    b.disabled = disabled;
    b.onclick = action;
    parent.append(b);
    return b;
  };
  const M = window.MANUAL;
  const {checkPage,collect,audit,description}=PanelReview;
  const chapters=collect();
  const history = [], redo = [];
  let ctx, blocks, pages, n=0, selected=-1, part=-1, scale=1, drag, editing, reference;
  const current = () => pages[n];
  const item = () => current().items[selected];
  const piece = (index=selected) => $("stage").querySelector('[data-index="'+index+'"]');
  const label = c => c.c.title[c.lang] || c.c.id;
  const changed = c => JSON.stringify(c.layout) !== JSON.stringify(c.p.layout || null) || c.reset;
  function state() {
    document.title = "Panel-Designer" + (editing || chapters.some(changed) ? " *" : "");
    $("undo").disabled = !history.length;
    $("redo").disabled = !redo.length;
  }

  const panel = el("div");
  panel.id="panel";
  panel.append($("bar"),$("view"));
  document.body.className="design";
  document.body.insertAdjacentHTML("afterbegin", `
    <nav>
      <button id="undo" title="Rückgängig (Strg/⌘ Z)">↶ Rückgängig</button>
      <button id="redo" title="Wiederholen (Strg/⌘ Umschalt Z)">↷ Wiederholen</button>
      <button id="snap" aria-pressed="true" title="Kanten und Mittelpunkte ausrichten. Alt hält das Einrasten an.">Einrasten</button>
      <button id="grid" aria-pressed="false" title="Raster im Abstand von 20 Pixeln einblenden">Raster</button>
      <span class="spacer"></span>
      <label for="lang">Sprache</label><select id="lang"></select>
      <select id="compare" aria-label="Sprachen vergleichen"></select>
      <button id="check">Alle prüfen</button>
    </nav>
    <aside id="rail">
      <h3 class="ui">Bausteine</h3>
      <input id="search" type="search" placeholder="Anleitung durchsuchen" aria-label="Bausteine und Kapitel suchen">
      <div id="modules"></div>
      <h3 class="ui">Kapitel</h3><div id="outline"></div>
      <h3 class="ui" id="pageTitle">Seiten im Kapitel</h3><div id="thumbs"></div>
    </aside>
    <div id="desk"><div id="work"></div><div id="compareBox"></div><footer id="info"></footer><div id="results" hidden></div></div>
    <aside id="inspector"></aside><div class="checking" id="probe"></div>`);
  $("work").append(panel);
  $("view").addEventListener("click", e => {if (e.target.closest("#stage")) e.stopImmediatePropagation();}, true);
  function fit() {
    scale = Math.min(($("work").clientWidth-24)/1280, ($("work").clientHeight-24)/800);
    panel.style.transform = "translate(-50%,-50%) scale("+Math.max(.05,scale)+")";
    document.querySelectorAll(".mini").forEach(m => m.firstChild.style.transform="scale("+m.clientWidth/1240+")");
  }
  new ResizeObserver(fit).observe($("work"));

  function outline() {
    const query=$("search").value.trim().toLocaleLowerCase();
    const modules=$("modules"), list=$("outline");
    modules.replaceChildren();
    list.replaceChildren();
    for (const c of M.components) {
      const group=chapters.filter(x=>x.lang===ctx.lang && x.c===c &&
        (label(x)+" "+x.p.title).toLocaleLowerCase().includes(query));
      if (!group.length) continue;
      const module=button(modules,label(group[0]),()=>open(group[0]));
      module.dataset.module=c.id;
      module.title=module.textContent;
      module.classList.toggle("selected",c===ctx.c);
      if (!query && ctx.c!==c) continue;
      if (query) list.append(el("strong","hint",label(group[0])));
      for (const x of group) {
        const b=button(list,(x.i+1)+"  "+x.p.title,()=>open(x));
        b.dataset.chapter=x.i;
        b.classList.toggle("selected",ctx===x);
        b.title=x.p.title;
      }
    }
    if (!list.childElementCount) list.append(el("p","hint","Keine Treffer"));
    if (!query) for (const parent of [modules,list])
      parent.querySelector(".selected")?.scrollIntoView({block:"nearest"});
  }
  $("search").oninput=outline;
  const enabled=id=>$(id).getAttribute("aria-pressed")==="true";
  for (const id of ["snap","grid"]) $(id).onclick=()=>{
    $(id).setAttribute("aria-pressed",String(!enabled(id)));
    mark();
  };

  function open(c, index=0, sel=-1) {
    ctx=c;
    $("results").hidden=true;
    blocks=api.chapter(c.c,c.i,c.lang);
    function navigate(step) {
      if (pages[n+step]) { n+=step; selected=part=-1; render(); return; }
      const adjacent=chapters.find(x=>x.c===ctx.c && x.lang===ctx.lang && x.i===ctx.i+step);
      if (adjacent) open(adjacent,step>0?0:Infinity);
    }
    $("prev").onclick=()=>navigate(-1);
    $("next").onclick=()=>navigate(1);
    pages=copy(c.layout || plan($("probe"),blocks));
    n=clamp(index,0,pages.length-1);
    selected=sel;
    part=-1;
    $("search").value="";
    outline();
    options($("lang"),M.languages.map(l=>[l,l.toUpperCase()]),c.lang,l=>{
      const list=chapters.filter(x=>x.lang===l);
      open(list.find(x=>x.c===c.c && x.i===c.i) || list.find(x=>x.c===c.c) || list[0],n);
    });
    if (reference===c.lang) reference="";
    options($("compare"),[["","Vergleichen"],...M.languages.filter(l=>l!==c.lang).map(l=>[l,l.toUpperCase()])],
      reference || "",l=>{ reference=l; render(); });
    render();
  }

  function record(layout, reset=false) {
    history.push({ctx,layout:ctx.layout,n,reset:ctx.reset});
    if (history.length>200) history.shift();
    redo.length=0;
    ctx.layout=layout;
    ctx.reset=reset;
    state();
  }
  function commit(sel=selected, index=n) {
    record(copy(pages));
    n=index; selected=sel; part=-1;
    render();
  }
  function travel(from,to) {
    if (!from.length) return;
    const saved=from.pop(), c=saved.ctx;
    to.push({ctx:c,layout:c.layout,n:c===ctx?n:saved.n,reset:c.reset});
    c.layout=saved.layout; c.reset=saved.reset;
    open(c,saved.n);
  }
  $("undo").onclick=()=>travel(history,redo);
  $("redo").onclick=()=>travel(redo,history);

  function thumbnail(page, source) {
    const mini=el("div","mini");
    const screen=draw(page,source);
    mini.append(screen);
    return mini;
  }
  function render() {
    const stage=$("stage");
    stage.tabIndex=-1;
    stage.replaceChildren(draw(current(),blocks));
    $("prev").style.visibility=n || ctx.i ? "" : "hidden";
    $("next").style.visibility=n<pages.length-1 || ctx.i<ctx.c.pages[ctx.lang].length-1 ? "" : "hidden";
    $("dots").replaceChildren(...pages.map((_,i)=>el("i",i===n?"on":"")));
    $("pageTitle").textContent="Seiten · "+ctx.p.title;
    $("pageTitle").title=ctx.p.title;
    $("thumbs").replaceChildren(...pages.map((p,i)=>{
      const b=el("button","thumb"+(n===i?" selected":""));
      b.dataset.page=i;
      b.append(thumbnail(p,blocks),document.createTextNode("Seite "+(i+1)));
      b.onclick=()=>{ n=i; selected=part=-1; render(); };
      b.draggable=true;
      b.ondragstart=e=>e.dataTransfer.setData("text/plain",String(i));
      b.ondragover=e=>e.preventDefault();
      b.ondrop=e=>{
        e.preventDefault();
        const from=Number(e.dataTransfer.getData("text/plain"));
        if (Number.isInteger(from) && pages[from] && from!==i) {
          pages.splice(i,0,...pages.splice(from,1)); commit(-1,i);
        }
      };
      return b;
    }));
    $("thumbs").children[n].scrollIntoView({block:"nearest"});
    $("compareBox").replaceChildren();
    if (reference) {
      const other=chapters.find(x=>x.c===ctx.c && x.lang===reference && x.i===ctx.i);
      if (other) {
        const source=api.blocks(other.c,other.i,other.lang);
        const plan2=other.layout || plan($("probe"),source);
        const box=$("compareBox");
        box.append(el("small","",reference.toUpperCase()+" · "+other.p.title+" · "+(n+1)+" / "+plan2.length));
        if (plan2[n]) box.append(thumbnail(plan2[n],source));
      } else $("compareBox").append("Kein entsprechendes Kapitel");
    }
    fit();
    mark();
    inspect();
    const warnings=checkPage(stage,ctx);
    $("info").replaceChildren(el("span",warnings.length?"warn":"",warnings.join(" · ") || "Keine Layoutprobleme erkannt"));
    state();
  }

  const selectedShape=()=>shapes(piece()?.querySelector("svg.fig"))[part];
  const center=r=>new DOMPoint(r.left+r.width/2,r.top+r.height/2);
  const local=(point,matrix)=>point.matrixTransform(matrix.inverse());
  const degrees=(a,b)=>Math.atan2(b.y-a.y,b.x-a.x)*180/Math.PI;
  const normalized=a=>Math.round(((a+540)%360+360)%360-180);

  function partData() {
    const it=item();
    it.parts ||= {};
    return it.parts[part] ||= {x:0,y:0};
  }
  function rotationCenter(shape,data) {
    const point=local(center(shape.getBoundingClientRect()),shape.ownerSVGElement.getScreenCTM());
    // After an endpoint edit the old pivot may no longer be the midpoint.
    // Rebase the translation so changing the pivot preserves the visible centre.
    if (!data.angle) return {cx:point.x-data.x,cy:point.y-data.y};
    const unrotate=new DOMMatrix().translate(data.cx,data.cy).rotate(-data.angle).translate(-data.cx,-data.cy);
    const pivot=new DOMPoint(point.x-data.x,point.y-data.y).matrixTransform(unrotate);
    return {cx:pivot.x,cy:pivot.y,x:point.x-pivot.x,y:point.y-pivot.y};
  }

  // The enlarged hit paths exist only on the editable surface. Never change
  // the geometry, marker references or numbering of the original Word shapes.
  function hitAreas() {
    for (const svg of $("stage").querySelectorAll("svg.fig")) {
      if (svg.querySelector("[data-hit]")) continue;
      shapes(svg).forEach((shape,i)=>{
        if (!shape.matches("line,path") || shape.style.display==="none") return;
        const hit=shape.cloneNode(false);
        for (const attr of ["marker-start","marker-end","id"]) hit.removeAttribute(attr);
        hit.dataset.hit=i;
        hit.setAttribute("vector-effect","non-scaling-stroke");
        hit.style.cssText="stroke:transparent;stroke-width:18;fill:none;pointer-events:stroke";
        shape.after(hit);
      });
    }
  }

  function mark() {
    const stage=$("stage");
    stage.querySelectorAll(".grip,.selection,.guide").forEach(g=>g.remove());
    stage.classList.toggle("gridOn",enabled("grid"));
    hitAreas();
    stage.querySelectorAll(".part").forEach(s=>s.classList.remove("part"));
    stage.querySelectorAll(".piece").forEach(p=>p.classList.toggle("active",part<0 && p===piece()));
    if (!piece()) return;
    const shape=selectedShape(), target=shape || piece();
    if (shape?.style.display==="none") return;
    const bounds=stage.getBoundingClientRect(), r=target.getBoundingClientRect();
    const x=(r.left-bounds.left)/scale, y=(r.top-bounds.top)/scale;
    const w=r.width/scale,h=r.height/scale;
    function handle(dir,point,title) {
      const grip=el("i","grip "+dir,dir==="rotate"?"↻":"");
      grip.title=title;
      grip.dataset.dir=dir;
      grip.style.left=(point.x-bounds.left)/scale+"px";
      grip.style.top=(point.y-bounds.top)/scale+"px";
      stage.append(grip);
    }
    if (shape) {
      shape.classList.add("part");
      const frame=el("div","selection");
      frame.style.cssText="left:"+(x-5)+"px;top:"+(y-5)+"px;width:"+(w+10)+"px;height:"+(h+10)+"px";
      stage.append(frame);
      if (shape.matches("line")) {
        for (const k of [1,2]) {
          const end=new DOMPoint(shape["x"+k].baseVal.value,shape["y"+k].baseVal.value);
          handle("end"+k,end.matrixTransform(shape.getScreenCTM()),"Endpunkt ziehen");
        }
      }
    } else if (target.matches(".annotation")) {
      const rad=(item().angle || 0)*Math.PI/180, c=center(r);
      for (const k of [1,2]) {
        const d=(k===1?-1:1)*piece().offsetWidth*scale/2;
        handle("end"+k,new DOMPoint(c.x+Math.cos(rad)*d,c.y+Math.sin(rad)*d),"Endpunkt ziehen");
      }
    } else {
      for (const dir of ["nw","ne","sw","se"]) {
        const grip=el("i","grip");
        grip.dataset.dir=dir;
        grip.style.cssText=(dir[0]==="n"?"top":"bottom")+":0;"+(dir[1]==="w"?"left":"right")+":0;cursor:"+dir+"-resize";
        piece().append(grip);
      }
    }
    const above=y>44 || y+h>570;
    handle("rotate",new DOMPoint(bounds.left+clamp(x+w/2,20,1220)*scale,
      bounds.top+clamp(above?y-30:y+h+30,18,598)*scale),"Drehen · Umschalt für 15°-Schritte");
  }

  // Convert a flowing screen into a fixed canvas only on an explicit free edit.
  function freeze() {
    if (current().mode==="free") return;
    const origin=$("stage").getBoundingClientRect();
    let last;
    current().items.forEach((it,i)=>{
      const node=piece(i);
      delete it.origin;
      if (!node) {
        it.continuation=true;
        Object.assign(it,{x:last.x,y:last.y,w:last.w,h:last.h});
        return;
      }
      const r=node.getBoundingClientRect();
      // Rotation changes the bounding rectangle, but not the layout dimensions.
      const width=node.offsetWidth, height=node.offsetHeight;
      Object.assign(it,{x:Math.round((center(r).x-origin.left)/scale-width/2),y:Math.round((center(r).y-origin.top)/scale-height/2),
        w:width,h:height});
      last=it;
    });
    current().mode="free";
  }
  function range(index) {
    let count=1;
    while (index+count<current().items.length && !piece(index+count)) count++;
    return count;
  }
  function moveItem(target) {
    const dest=pages[target];
    const moved=current().items.splice(selected,range(selected));
    for (const it of moved) delete it.origin;
    if (dest.mode==="free") {
      moved.forEach(it=>Object.assign(it,{x:40,y:40,w:500,h:picture(blocks[it.ref])?350:100}));
    }
    dest.items.push(...moved);
    commit(dest.items.length-moved.length,target);
  }
  function inspect() {
    const page=current(), it=item();
    const inspector=$("inspector");
    const scroll=inspector.scrollTop;
    inspector.replaceChildren();
    function group(title) {
      const g=el("div","group");
      g.append(el("h3","ui",title));
      inspector.append(g);
      return g;
    }
    function field(parent,name,obj,key,min,max,fallback,slider=false) {
      const label=el("label","",name);
      const input=el("input");
      input.type=slider?"range":"number";
      input.min=min; input.max=max; input.value=obj[key]??fallback;
      input.onchange=()=>{
        if (obj===it && ["angle","x","y","w","h"].includes(key)) {
          freeze();
          remember(it);
        }
        obj[key]=clamp(Number(input.value),min,max);
        commit();
      };
      if (slider) input.oninput=()=>{
        obj[key]=Number(input.value);
        $("stage").replaceChildren(draw(page,blocks));
        mark();
      };
      label.append(input); parent.append(label);
    }
    const g=group("Seite "+(n+1)+" von "+pages.length);
    if (ctx.c.layoutVersion==null) g.append(el("div","warn","Layoutdatei nicht lesbar. Änderungen können nicht gespeichert werden."));
    const tools=el("div","tools");
    g.append(tools);
    button(tools,"+ Seite",()=>{ pages.splice(n+1,0,{mode:"full",items:[]}); commit(-1,n+1); });
    button(tools,"Duplizieren",()=>{ pages.splice(n+1,0,copy(page)); commit(-1,n+1); });
    button(tools,"Löschen",()=>{ pages.splice(n,1); commit(-1,Math.min(n,pages.length-1)); },pages.length===1);
    button(tools,"Zusammenführen",()=>{
      page.items.push(...pages.splice(n+1,1)[0].items); page.mode="right"; commit(-1);
    },n===pages.length-1);
    const modes=[["right","Text links · Bild rechts"],["left","Bild links · Text rechts"],
      ["top","Bild oben · Text unten"],["bottom","Text oben · Bild unten"],
      ["pair","Zwei Bilder nebeneinander"],["full","Volle Breite"],["free","Freies Layout"]];
    const pics=page.items.filter(i=>picture(blocks[i.ref]));
    if (pics.length && pics.length<page.items.length) modes.push(["single","Großes Einzelbild"],["text","Nur Text / Tabelle"]);
    g.append(options(el("select"),modes,page.mode,mode=>{
      if (mode==="single" || mode==="text") {
        const keep=mode==="single" ? [pics[0]] : page.items.filter(i=>!pics.includes(i));
        const other=page.items.filter(i=>!keep.includes(i));
        pages.splice(n+1,0,{mode:"right",items:other});
        page.items=keep;
        page.mode="full";
        commit(-1);
        return;
      }
      if (mode==="free") freeze();
      else { page.mode=mode; page.split=["full","pair"].includes(mode)?20:45; }
      commit();
    }));
    if (page.mode!=="free") {
      if (page.items.some(i=>picture(blocks[i.ref])) && page.items.some(i=>!picture(blocks[i.ref])))
        field(g,"Textanteil %",page,"split",10,90,45,true);
      field(g,"Abstand",page,"gap",0,80,20,true);
    }
    button(g,"Kapitel automatisch setzen",()=>{record(null,true); open(ctx);});
    const add=el("div","tools");
    for (const [kind,title] of [["text","Text"],["label","Beschriftung"],["arrow","Pfeil"],["line","Linie"]]) {
      button(add,"+ "+title,()=>{
        freeze();
        const extra={kind,x:Math.round((1240-240)/2),y:Math.round((616-52)/2),w:240,h:52};
        if (kind==="label" || kind==="text") extra.text=title;
        page.items.push(extra);
        commit(page.items.length-1);
      });
    }
    g.append(add);
    if (!it || !piece()) {
      g.append(el("div","hint","Block ziehen oder doppelt auf Text klicken. Für einen Seitenwechsel den Block auf eine Miniatur ziehen."));
    } else {
      const source=blocks[it.ref];
      const pic=picture(source);
      const line=["arrow","line"].includes(it.kind);
      const props=group(pic?"Bild":line?"Zeichnung":"Text und Inhalt");
      inspector.prepend(props);
      if (pic) {
        if (part<0) {
        field(props,"Zoom ×",it,"zoom",1,5,1,true);
        const zoom=props.querySelector("input");
        zoom.step=".05"; zoom.value=it.zoom || 1;
        field(props,"Horizontal",it,"cx",0,100,50,true);
        field(props,"Vertikal",it,"cy",0,100,50,true);
        }
        const parts=shapes(piece().querySelector("svg.fig"));
        if (parts.length) {
          props.append(options(el("select","parts"),[[-1,"Gesamtes Bild"],...parts.map((p,i)=>[i,
            (i+1)+" · "+(p.textContent.trim().slice(0,30)||({line:"Linie",rect:"Rahmen",path:"Pfad"}[p.localName]||"Form"))])],
            part,value=>{part=Number(value);mark();inspect();}));
          if (part>=0) {
            const shape=parts[part], key=part;
            const update=patch=>{
              it.parts ||= {};
              it.parts[key]={x:0,y:0,...it.parts[key],...patch};
              commit();part=key;mark();inspect();
            };
            const data=it.parts?.[key] || {x:0,y:0};
            const text=shape.querySelector(".tb");
            props.querySelector("h3").textContent=text?"Bildbeschriftung":shape.matches("line,path")?"Pfeil / Linie":"Form";
            const angle=el("input");
            angle.type="number";angle.min=-180;angle.max=180;angle.value=data.angle || 0;
            angle.onchange=()=>update({...rotationCenter(shape,data),angle:normalized(Number(angle.value))});
            const angleLabel=el("label","","Winkel °");angleLabel.append(angle);props.append(angleLabel);
            if (text) {
              const input=el("textarea");
              input.className="partText";
              input.value=data.text ?? text.innerText;
              const size=el("input");
              size.type="number";size.min=4;size.max=120;size.value=data.size || parseFloat(getComputedStyle(text).fontSize);
              size.onchange=()=>update({size:clamp(Number(size.value),4,120)});
              const sizeLabel=el("label","","Schriftgrad");sizeLabel.append(size);props.append(sizeLabel);
              input.onchange=()=>update({text:input.value});
              props.append(input);
            }
            button(props,data.hidden?"Einblenden":"Ausblenden",()=>update({hidden:!data.hidden}));
            button(props,"Form zurücksetzen",()=>{delete it.parts[key];commit();},!it.parts?.[key]);
            button(props,"Gesamtes Bild auswählen",()=>{part=-1;mark();inspect();});
            props.append(el("div","hint","Direkt ziehen oder mit den Pfeiltasten fein verschieben."));
          }
        }
      } else if (!line && editable()) {
        const input=el("textarea");
        input.rows=3;
        input.value=editText(editable());
        input.onchange=()=>{it.text=input.value;commit();};
        props.append(input);
        field(props,"Schriftgrad",it,"size",12,96,parseInt(getComputedStyle(editable()).fontSize));
        const formatting=el("div","tools");
        props.append(formatting);
        for (const [key,title] of [["bold","Fett"],["italic","Kursiv"]])
          button(formatting,title,()=>{it[key]=!it[key];commit();}).classList.toggle("selected",!!it[key]);
        props.append(options(el("select"),[["left","Linksbündig"],["center","Zentriert"],["right","Rechtsbündig"]],
          it.align || "left",value=>{it.align=value;commit();}));
      }
      if (part<0) {
        field(props,"Winkel °",it,"angle",-180,180,0);
        if (it.origin) button(props,"Ausgangsposition",()=>{
          for (const key of ["x","y","w","h","angle"]) it[key]=it.origin[key];
          delete it.origin;commit();
        });
      }
      if (page.mode==="free" && part<0) {
        for (const [key,title,max] of [["x","X",1240],["y","Y",616],["w","Breite",1240],["h","Höhe",616]])
          field(props,title,it,key,["w","h"].includes(key)?12:0,max,0);
      }
      const actions=el("div","tools");
      if (part<0) props.append(actions);
      button(actions,"Umbruch davor",()=>{
        pages.splice(n+1,0,{...page,items:page.items.splice(selected)});commit(0,n+1);
      },selected===0);
      button(actions,"Kopieren",()=>{
        const cloned=copy(page.items.slice(selected,selected+range(selected)));
        if (page.mode==="free") {
          delete cloned[0].origin;
          cloned[0].x=clamp(cloned[0].x+24,0,1240-cloned[0].w);
          cloned[0].y=clamp(cloned[0].y+24,0,616-cloned[0].h);
        }
        page.items.push(...cloned);
        commit(page.items.length-cloned.length);
      },!!piece().querySelector("table"));
      button(actions,"Entfernen",()=>{page.items.splice(selected,range(selected));commit(-1);});
      if (page.mode==="free") {
        button(actions,"Nach vorne",()=>{
          const moved=page.items.splice(selected,range(selected));
          page.items.push(...moved);
          commit(page.items.length-moved.length);
        });
        button(actions,"Nach hinten",()=>{
          const moved=page.items.splice(selected,range(selected));
          page.items.unshift(...moved);
          commit(0);
        });
      }
      if (pages.length>1 && part<0) props.append(options(el("select"),pages.map((_,i)=>[i,"Auf Seite "+(i+1)]),n,
        value=>moveItem(Number(value))));
    }
    const layers=group("Objekte auf dieser Seite");
    const picker=el("select");
    picker.setAttribute("aria-label","Objekt auswählen");
    const objects=[...$("stage").querySelectorAll(".piece")].reverse().map(node=>{
      const index=Number(node.dataset.index), obj=page.items[index];
      const type={arrow:"Pfeil",line:"Linie",label:"Beschriftung",text:"Text"}[obj.kind] ||
        (node.matches(".photo")?"Bild":node.querySelector("table")?"Tabelle":"Text");
      return [index,(index+1)+" · "+type+" "+node.innerText.trim().slice(0,30)];
    });
    layers.append(options(picker,[[-1,"Objekt auswählen"],...objects],selected,value=>{
      selected=Number(value);part=-1;mark();inspect();inspector.scrollTop=0;
    }));
    inspector.append(el("div","hint","Änderungen gelten für alle Maschinen mit diesem Baustein in "+ctx.lang.toUpperCase()+". Word und PDF bleiben unverändert."));
    inspector.scrollTop=scroll;
  }

  function editText(field) {
    if (item().text!=null) return item().text;
    if (!field.querySelector("[data-variable]")) return field.innerText;
    const template=field.cloneNode(true);
    for (const span of template.querySelectorAll("[data-variable]"))
      span.textContent="{{"+span.dataset.variable+"}}";
    return template.textContent;
  }
  function editable() {
    const node=piece()?.firstElementChild;
    if (!node || node.matches(".pic,.tablewrap,.stroke,button") || node.querySelector("img,svg,table")) return null;
    return node.querySelector("li") || node;
  }
  $("view").addEventListener("dblclick",e=>{
    if (!e.target.closest(".piece")) return;
    if (part>=0) {
      const input=$("inspector").querySelector(".partText");
      if (input) {input.focus();input.select();}
      return;
    }
    const field=editable();
    if (!field) return;
    if (editing) return;
    const old=editText(field), it=item();
    if (old!==field.innerText) field.textContent=old;
    field.contentEditable="plaintext-only";
    field.tabIndex=0;
    editing=field;
    field.focus();
    document.getSelection().selectAllChildren(field);
    field.oninput=state;
    field.onblur=()=>{
      field.onblur=null;
      editing=null;
      field.removeAttribute("contenteditable");
      if (old!==field.innerText) {it.text=field.innerText;commit();}
      else render();
    };
  });

  function stageBox(node) {
    const bounds=$("stage").getBoundingClientRect(), r=node.getBoundingClientRect();
    return {x:(r.left-bounds.left)/scale,y:(r.top-bounds.top)/scale,w:r.width/scale,h:r.height/scale};
  }
  function guide(axis,position) {
    const line=el("div","guide "+axis);
    line.style[axis==="x"?"left":"top"]=position+"px";
    $("stage").append(line);
  }
  function snapAxis(axis,delta,gesture) {
    const size=axis==="x"?"w":"h", extent=axis==="x"?1240:616;
    const anchors=r=>[r[axis],r[axis]+r[size]/2,r[axis]+r[size]];
    const start=gesture.box[axis], tolerance=Math.min(9,5/scale);
    const origin=gesture.home[axis];
    // Prefer the original position, then edges and centres, then the optional grid.
    if (Math.abs(start+delta-origin)<tolerance) {
      gesture.guides.push([axis,origin]);
      return origin-start;
    }
    const targets=[0,extent/2,extent,...gesture.targets.flatMap(anchors)];
    let distance=tolerance, best=delta, line;
    for (const anchor of anchors(gesture.box)) for (const pos of targets) {
      const error=pos-anchor-delta;
      if (Math.abs(error)<distance) {distance=Math.abs(error);best=pos-anchor;line=pos;}
    }
    if (line==null && enabled("grid")) {
      line=Math.round((start+delta)/20)*20;
      best=line-start;
    }
    if (line!=null) gesture.guides.push([axis,line]);
    return best;
  }
  function remember(it) {
    if (!it.origin) it.origin={x:it.x,y:it.y,w:it.w,h:it.h,angle:it.angle || 0};
  }
  function vector(matrix,x,y) {
    return new DOMPoint(x,y,0,0).matrixTransform(matrix.inverse());
  }
  function startGesture(g) {
    const shape=selectedShape(), target=shape || piece();
    g.before=copy(pages);
    g.box=stageBox(target);
    g.center=center(target.getBoundingClientRect());
    g.targets=[...$("stage").querySelectorAll(".piece,svg.fig > foreignObject")]
      .filter(node=>node!==target && !target.contains(node) && node.style.display!=="none").map(stageBox);
    if (shape) {
      const data=partData();
      g.matrix=shape.ownerSVGElement.getScreenCTM();
      g.shapeMatrix=shape.getScreenCTM();
      g.start=copy(data);
      g.pivot=rotationCenter(shape,data);
      const shift=new DOMPoint(data.x,data.y,0,0).matrixTransform(g.matrix);
      g.home={...g.box,x:g.box.x-shift.x/scale,y:g.box.y-shift.y/scale};
    } else {
      freeze();
      remember(item());
      g.start=copy(item());
      g.home={...g.box,x:g.box.x+item().origin.x-item().x,y:g.box.y+item().origin.y-item().y};
      if (g.dir?.startsWith("end")) {
        const opposite=$("stage").querySelector(g.dir==="end1"?".end2":".end1");
        g.fixed=center(opposite.getBoundingClientRect());
      }
    }
  }

  $("view").addEventListener("pointerdown",e=>{
    if (e.button!==0 || e.target.isContentEditable || !e.target.closest("#stage")) return;
    if (editing) {editing.blur(); return;}
    const dir=e.target.dataset.dir;
    const node=dir ? piece() : e.target.closest(".piece");
    drag=null;
    if (!node) {selected=part=-1;mark();inspect();return;}
    const idx=Number(node.dataset.index);
    if (!dir) {
      const hit=e.target.closest("[data-hit]");
      part=hit?Number(hit.dataset.hit):shapes(node.querySelector("svg.fig")).findIndex(shape=>shape.contains(e.target));
      selected=idx;
    }
    $("stage").focus({preventScroll:true});
    mark();inspect();
    $("inspector").scrollTop=0;
    drag={x:e.clientX,y:e.clientY,dir};
    e.preventDefault();
  });

  function moveEndpoint(g,e,obj) {
    const k=g.dir.slice(-1);
    if (g.shapeMatrix) {
      let pointer=new DOMPoint(e.clientX,e.clientY);
      if (e.shiftKey) {
        const other=k==="1"?"2":"1", shape=selectedShape();
        const fixed=new DOMPoint(shape["x"+other].baseVal.value,shape["y"+other].baseVal.value).matrixTransform(g.shapeMatrix);
        const angle=Math.round(degrees(fixed,pointer)/15)*Math.PI/12;
        const length=Math.hypot(pointer.x-fixed.x,pointer.y-fixed.y);
        pointer=new DOMPoint(fixed.x+length*Math.cos(angle),fixed.y+length*Math.sin(angle));
      }
      const p=local(pointer,g.shapeMatrix);
      obj["x"+k]=p.x; obj["y"+k]=p.y;
      return;
    }
    const bounds=$("stage").getBoundingClientRect();
    const length=Math.max(24,Math.hypot(e.clientX-g.fixed.x,e.clientY-g.fixed.y)/scale);
    let angle=degrees(g.fixed,new DOMPoint(e.clientX,e.clientY));
    if (e.shiftKey) angle=Math.round(angle/15)*15;
    const rad=angle*Math.PI/180;
    obj.w=length;
    obj.x=(g.fixed.x-bounds.left)/scale+(Math.cos(rad)-1)*length/2;
    obj.y=(g.fixed.y-bounds.top)/scale+Math.sin(rad)*length/2-obj.h/2;
    obj.angle=normalized(angle+(k==="1"?180:0));
  }
  function resize(obj,from,dir,dx,dy) {
    const rad=(from.angle || 0)*Math.PI/180, cos=Math.cos(rad), sin=Math.sin(rad);
    const sx=dir.includes("w")?-1:1, sy=dir.includes("n")?-1:1;
    obj.w=clamp(Math.round(from.w+sx*(dx*cos+dy*sin)),24,1240);
    obj.h=clamp(Math.round(from.h+sy*(dy*cos-dx*sin)),24,616);
    const mx=(obj.w-from.w)*sx/2, my=(obj.h-from.h)*sy/2;
    obj.x=from.x+(from.w-obj.w)/2+mx*cos-my*sin;
    obj.y=from.y+(from.h-obj.h)/2+mx*sin+my*cos;
  }
  document.addEventListener("pointermove",e=>{
    const g=drag;
    if (!g || !item()) return;
    let dx=(e.clientX-g.x)/scale, dy=(e.clientY-g.y)/scale;
    if (!g.start) {
      if (Math.hypot(dx,dy)*scale<3) return;
      startGesture(g);
    }
    const obj=part>=0?partData():item(), a=g.start;
    g.guides=[];
    if (g.dir==="rotate") {
      let angle=(a.angle || 0)+degrees(g.center,new DOMPoint(e.clientX,e.clientY))-degrees(g.center,g);
      if (e.shiftKey) angle=Math.round(angle/15)*15;
      else if (enabled("snap") && !e.altKey && Math.abs(angle-Math.round(angle/45)*45)<3)
        angle=Math.round(angle/45)*45;
      Object.assign(obj,g.pivot,{angle:normalized(angle)});
    } else if (g.dir?.startsWith("end")) moveEndpoint(g,e,obj);
    else if (g.dir) resize(obj,a,g.dir,dx,dy);
    else {
      if (enabled("snap") && !e.altKey) {
        dx=snapAxis("x",dx,g);dy=snapAxis("y",dy,g);
      }
      if (part>=0) {
        const d=vector(g.matrix,dx*scale,dy*scale);
        obj.x=a.x+d.x;obj.y=a.y+d.y;
      } else {
        // A rotated line can have a negative layout X while both ends are visible.
        obj.x=a.x+clamp(dx,-g.box.x,1240-g.box.x-g.box.w);
        obj.y=a.y+clamp(dy,-g.box.y,616-g.box.y-g.box.h);
        const thumb=document.elementFromPoint(e.clientX,e.clientY)?.closest(".thumb");
        document.querySelectorAll(".target").forEach(t=>t.classList.remove("target"));
        thumb?.classList.add("target");
        g.target=thumb?Number(thumb.dataset.page):n;
      }
    }
    $("stage").replaceChildren(draw(current(),blocks));
    mark();
    if (!g.dir) {
      const ghost=el("div","guide ghost");
      Object.assign(ghost.style,{left:g.home.x+"px",top:g.home.y+"px",width:g.home.w+"px",height:g.home.h+"px"});
      $("stage").append(ghost);
      g.guides.forEach(pair=>guide(...pair));
    }
  });
  function keepSelection() {
    const key=part;
    commit();
    if (key>=0) {part=key;mark();inspect();}
  }
  function drop() {
    const gesture=drag;
    drag=null;
    if (!gesture?.start) return;
    if (gesture.target!=null && gesture.target!==n) moveItem(gesture.target);
    else keepSelection();
  }
  function cancelDrag() {
    if (drag?.before) {pages=drag.before;render();}
    drag=null;
  }
  function escape() {
    if (drag) cancelDrag();
    else if (editing) editing.blur();
    else if (!$("results").hidden) $("results").hidden=true;
    else if (selected>=0) {selected=part=-1;mark();inspect();}
    else if ($("search").value) {$("search").value="";outline();}
    else return false;
    return true;
  }
  document.addEventListener("pointerup",drop);
  document.addEventListener("pointercancel",cancelDrag);
  window.addEventListener("blur",drop);
  $("inspector").addEventListener("input",e=>{
    e.target.dataset.modified="true";
    document.title="Panel-Designer *";
  });
  document.addEventListener("keydown",e=>{
    if (e.key==="Escape") {escape();return;}
    if (editing || e.target.matches("textarea,input:not([type=range]):not([type=number])")) return;
    if (e.target.matches("input[type=number]") && e.target.dataset.modified) return;
    if ((e.ctrlKey || e.metaKey) && ["z","y"].includes(e.key.toLowerCase())) {
      e.preventDefault();
      if (drag) {cancelDrag();return;}
      (e.shiftKey || e.key.toLowerCase()==="y" ? $("redo") : $("undo")).click();
      return;
    }
    if (selected<0 || e.target.matches("input,select") || drag || !$("results").hidden) return;
    if (["Backspace","Delete"].includes(e.key)) {
      e.preventDefault();
      if (part>=0) {partData().hidden=true;keepSelection();}
      else {current().items.splice(selected,range(selected));commit(-1);}
    }
    const step=e.shiftKey?10:1;
    const delta={ArrowLeft:[-step,0],ArrowRight:[step,0],ArrowUp:[0,-step],ArrowDown:[0,step]}[e.key];
    if (!delta) return;
    e.preventDefault();
    if (part>=0) {
      const d=vector(selectedShape().ownerSVGElement.getScreenCTM(),delta[0]*scale,delta[1]*scale);
      const obj=partData();obj.x+=d.x;obj.y+=d.y;
    } else {
      freeze(); const obj=item();remember(obj);
      obj.x+=delta[0];obj.y+=delta[1];
    }
    keepSelection();
  });

  $("check").onclick=()=>{
    const results=$("results");
    results.hidden=!results.hidden;
    if (results.hidden) return;
    const issues=audit(chapters);
    results.replaceChildren(el("h3","ui",issues.length+" Seiten mit Hinweisen · alle Sprachen"));
    button(results,"Zur Bearbeitung",()=>{results.hidden=true;});
    for (const {c,i,warnings} of issues)
      button(results,description({c,i,warnings}),()=>open(c,i));
  };
  window.designer={
    escape,
    collect(review) {
      editing?.blur();
      document.activeElement?.blur();
      const changes=Object.create(null);
      for (const c of chapters.filter(changed)) {
        const languages=changes[c.c.id] ||= Object.create(null);
        const edits=languages[c.lang] ||= Object.create(null);
        edits[c.p.key]=c.layout;
      }
      return JSON.stringify({changes,warnings:review?audit(chapters).length:0});
    },
    saved() {
      for (const c of chapters.filter(changed)) {
        c.p.layout=c.layout;
        c.p.stale=false;
        c.reset=false;
      }
      state();
    }
  };
  open(chapters.find(c=>c.lang===api.language) || chapters[0]);
};
