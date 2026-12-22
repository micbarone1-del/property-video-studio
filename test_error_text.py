"""2026-12-19 (F8 D5, register 294): the dashboard shows server errors as readable text, never "[object Object]". Runs detailText from ui.html in node.
E1 a string detail is shown as it is
E2 a FastAPI 422 list for missing photos -> "foto non ricevute ..."
E3 a 422 list for another field -> "Dato mancante o non valido: <field> (<msg>)"
E4 an object / null / number never gives "[object Object]"
E5 every place in ui.html that shows a server `detail` goes through detailText (no raw e.detail / data.detail / d.detail left)
E6 (2026-12-21, register 307) showError writes the message as TEXT: markup typed by a user is shown, never run; one box, the old one replaced
"""
import json, re, subprocess, sys
ui = open("ui.html", encoding="utf-8").read()
fn = ui[ui.index("function detailText(d)"):]
fn = fn[:fn.index("\n}\n") + 3]
cases = {
    "E1": "Brano sconosciuto: x",
    "E2": [{"loc": ["body", "images"], "msg": "Field required", "type": "missing"}], "E2b": [{"loc": ["body", "images", 0], "msg": "x"}, {"loc": ["body", "images", 1], "msg": "x"}],
    "E4d": {"detail": {"detail": [{"loc": ["body", "x"], "msg": "m"}]}},
    "E3": [{"loc": ["body", "property_name"], "msg": "Field required", "type": "missing"}, {"loc": ["body", "property_name"], "msg": "Field required", "type": "missing"}],
    "E4a": {"message": "boom"}, "E4b": None, "E4c": 404,
}
js = fn + "\nconst C = " + json.dumps(cases) + ";\nconst out = {}; for (const k in C) out[k] = detailText(C[k]); console.log(JSON.stringify(out));"
out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
ok = True
def chk(n, c, info=""):
    global ok
    print(("PASS " if c else "FAIL ") + n + ("" if c else f"  [{info}]")); ok = ok and c
chk("E1 string as is", out["E1"] == "Brano sconosciuto: x", out["E1"])
chk("E2 missing photos (field images, as in the 2026-12-17 upload) -> foto non ricevute, once", out["E2"].startswith("foto non ricevute") and out["E2b"] == out["E2"], (out["E2"], out["E2b"]))
chk("E3 other field named once, with the message", out["E3"] == "Dato mancante o non valido: property_name (Field required)", out["E3"])
chk("E4 object / null / number never [object Object]", out["E4a"] == "boom" and out["E4b"] == "" and out["E4c"] == "404" and out["E4d"] == "Dato mancante o non valido: x (m)" and "[object Object]" not in json.dumps(out), out)
raw = [l for l in ui.splitlines() if re.search(r"\b(e|data|d)\.detail\b", l) and "detailText(" not in l and "function detailText" not in l and "d.message || d.msg || d.detail" not in l]
raw += [l for l in ui.splitlines() if re.search(r"\(await (r|res)\.json\(\)\)\.detail", l) and "detailText(" not in l]
chk("E5 no raw server detail left in ui.html", not raw, raw[:3])
se = ui[ui.index("function showError(msg)"):]
se = se[:se.index("\n}\n") + 3]
dom = """
class El { constructor(t){ this.tag=t; this.children=[]; this.textContent=''; this.className=''; }
  set innerHTML(v){ throw new Error('innerHTML used'); }
  replaceChildren(...c){ this.children=c; } }
const document = { createElement: t => new El(t) };
const errorMsg = new El('div');
"""
js6 = dom + se + """
showError('old'); showError('Brano sconosciuto: <img src=x onerror=alert(1)>');
const b = errorMsg.children;
console.log(JSON.stringify({n: b.length, cls: b[0].className, text: b[0].textContent}));
showError(null); console.log(JSON.stringify({t: errorMsg.children[0].textContent}));
"""
o6 = [json.loads(x) for x in subprocess.run(["node", "-e", js6], capture_output=True, text=True, check=True).stdout.strip().splitlines()]
chk("E6 showError writes text, not HTML; one box; null shows nothing after the sign",
    o6[0] == {"n": 1, "cls": "alert alert-error", "text": "⚠ Brano sconosciuto: <img src=x onerror=alert(1)>"} and o6[1]["t"] == "⚠ ", o6)
print("ALL PASS" if ok else "SOME FAIL"); sys.exit(0 if ok else 1)
