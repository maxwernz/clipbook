"""Run in a separate process so WebEngine initializes before QApplication."""
import sys
import time
from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from clipbook.gui import panel_designer, style
from clipbook.gui.main_window import MainWindow
from clipbook.library import Library, Machine

app = QApplication([])
style.apply(app)
root = Path(sys.argv[1])
lib = Library(root)
machine = Machine(name="Test", modules=["allgemein", "clipper", "wartung"], variables={"Maschinentyp": "M1"})
machine.save(root / "machines" / "test.yaml")
win = MainWindow(lib)
win.settings.setValue("output_dir", str(root / "export"))
win.show()


def wait_until(predicate):
    end = time.monotonic() + 20
    while not predicate():
        assert time.monotonic() < end, win.workspace.manual.log.toPlainText()
        QTest.qWait(20)


def js(code):
    result = []
    web.page().runJavaScript(code, result.append)
    wait_until(lambda: result)
    return result[0]


win.workspace.design_action.trigger()
wait_until(lambda: win.designer and win.designer.export_btn.isEnabled())
web = win.designer.web
web.setFocus()
QTest.qWait(250)
assert js('document.querySelector("#stage").clientHeight') == 616
assert js("""
const find = id => document.getElementById(id);
function choose(id, value) {find(id).value=value; find(id).onchange();}
document.querySelector('[data-module="clipper"]').click();
const first = () => document.querySelector("#stage .piece");
function pointer(type,x,y) {
  first().dispatchEvent(new PointerEvent("pointer"+type,{clientX:x,clientY:y,bubbles:true}));
}
pointer("down",20,10); pointer("move",40,50); pointer("up",40,50);
first().classList.contains("col-text")
""")
assert js("""
first().dispatchEvent(new MouseEvent("dblclick",{bubbles:true}));
document.activeElement.tagName
""") == "H2"
assert js("""
document.activeElement.innerText="Panel-Titel"; document.activeElement.blur();
find("undo").click(); !first().innerText.includes("Panel-Titel")
""")
assert js('find("redo").click(); first().innerText.includes("Panel-Titel")')
assert js("""
find("next").click(); choose("compare","en");
document.querySelectorAll("#compareBox .screen").length
""") == 1
assert js("""
let preset=find("inspector").querySelector("select");
preset.value="left"; preset.onchange();
document.querySelector("#stage .flow").firstElementChild.className
""") == "photos"
assert js("""
function photoEvent(type,x,y) {
  document.querySelector("#stage .photo").dispatchEvent(
    new PointerEvent("pointer"+type,{clientX:x,clientY:y,bubbles:true}));
}
photoEvent("down",10,10);photoEvent("up",10,10);
document.querySelector("#stage foreignObject").dispatchEvent(
  new PointerEvent("pointerdown",{clientX:10,clientY:10,bubbles:true}));
photoEvent("move",20,15);photoEvent("up",20,15);
document.querySelector("#stage .photo foreignObject").getAttribute("transform")
""").startswith("translate(")
# Direct hit testing should select an imported arrow with a single press.
assert js("""
const line = () => document.querySelector("#stage line:not([data-hit])");
const send = (target,type,x,y,extra={}) => target.dispatchEvent(
  new PointerEvent("pointer"+type,{clientX:x,clientY:y,bubbles:true,...extra}));
const middle = node => {const r=node.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]};
const clickLine = () => {
  const [x,y]=middle(line());
  send(document.elementFromPoint(x,y),"down",x,y);
  send(document,"up",x,y);
};
clickLine();
!!document.querySelector("#stage .end2")
""")
assert js("""
const turn = () => {
  const grip=document.querySelector("#stage .rotate");
  const [x,y]=middle(grip);
  const [cx,cy]=middle(line());
  send(grip,"down",x,y);
  send(document,"move",cx-(y-cy),cy+(x-cx),{shiftKey:true});
  send(document,"up",cx,cy);
};
turn();line().getAttribute("transform")
""").find("rotate(90 ") >= 0
# Exercise the real WebEngine keyboard route with a selector focused.
js('document.querySelector(".parts").focus()')
QTest.keyClick(web.focusProxy(), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
wait_until(lambda: js('!(line().getAttribute("transform") || "").includes("rotate(90 ")'))
QTest.keyClick(web.focusProxy(), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
wait_until(lambda: js('(line().getAttribute("transform") || "").includes("rotate(90 ")'))
assert js("""
clickLine();
const end=document.querySelector("#stage .end2");
const [ex,ey]=middle(end);
const originalEnd=line().getAttribute("x2");
send(end,"down",ex,ey);send(document,"move",ex+15,ey+20);send(document,"up",ex+15,ey+20);
line().getAttribute("x2")!==originalEnd
""")
assert js("""
const midpoint=middle(line());
turn();
const rotatedMidpoint=middle(line());
find("undo").click();
Math.hypot(midpoint[0]-rotatedMidpoint[0],midpoint[1]-rotatedMidpoint[1])<1
""")
assert js("""
find("grid").click();
const moveBlock=(x,y)=>{
  const [a,b]=middle(first());
  send(first(),"down",a,b);
  send(document,"move",a+x,b+y);
  const guides=document.querySelectorAll("#stage .guide:not(.ghost)").length;
  send(document,"up",a+x,b+y);
  return guides;
};
moveBlock(18,30)>0 && find("stage").classList.contains("gridOn")
""")
assert js("""
const undoPosition=[...find("inspector").querySelectorAll("button")].find(b=>b.textContent==="Ausgangsposition");
undoPosition.click();
find("undo").click();find("undo").click();find("grid").click();
!!document.querySelector("#stage .flow")
""")
assert js('find("check").click();find("results").innerText.includes("Übersetzung fehlt")')
js('find("check").click()')
wait_until(lambda: win.designer.dirty)
win.designer.save_btn.click()
wait_until(lambda: not win.designer.dirty and not win.designer.saving)
assert (root / "modules/clipper/panel-layout.json").exists()
win.designer.back()
win.workspace.export_action.trigger()
wait_until(lambda: win.workspace.last_result is not None)
wait_until(lambda: "Layout · " in win.workspace.manual.log.toPlainText())
assert "Übersetzung fehlt" in win.workspace.manual.log.toPlainText()
out = win.workspace.last_result.folder
assert not (out / "designer.js").exists()
web = panel_designer.QWebEngineView()
web.resize(1280, 800)
web.show()
url = QUrl.fromLocalFile(str(out / "index.html"))
url.setFragment("/component/clipper/1")
loaded = []
web.loadFinished.connect(loaded.append)
web.load(url)
wait_until(lambda: loaded)
assert loaded[0]
assert js('document.querySelector("#stage h2").innerText') == "Panel-Titel"
js('document.getElementById("next").click()')
wait_until(lambda: js('!!document.querySelector("#stage .photos")'))
assert js('document.querySelector("#stage .flow").firstElementChild.className') == "photos"
assert js('document.querySelector("#stage .photo foreignObject").getAttribute("transform")').startswith("translate(")
assert js('document.querySelector("#stage line").getAttribute("transform")').find("rotate(90 ") >= 0
assert js('!document.querySelector("#stage [data-hit]")')
assert js('document.querySelector("#stage .pic").click(); !document.getElementById("zoom").hidden')
web.close()
win.close()
