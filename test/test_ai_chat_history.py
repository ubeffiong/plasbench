#!/usr/bin/env python3
"""AI help chat history (plasbench/data/ui.html): a new chat keeps the old one, which can be opened and continued; nothing is written to the browser unless "Remember chats" is ticked.
The history functions are cut out of the page and run in node with a stand-in page and storage (skipped without node)."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
page = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8").replace("\r\n", "\n")
failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


check("the drawer has a history button and a history list", 'id="ai_hist"' in page and 'id="ai_histbox"' in page and '$("#ai_new").onclick = aiNewChat;' in page)
node = shutil.which("node")
if not node:
    print("  skip  node is not installed: the history functions are not run")
else:
    code = page[page.index("const aiSlim = "):page.index("function aiError(e)")]
    harness = r"""
const store = {}; const aiLS = (k, v) => { if (v === undefined) return k in store ? store[k] : null; store[k] = v; return null; };
const el = () => ({hidden: true, innerHTML: "", scrollTop: 0, scrollHeight: 0, setAttribute() {}, focus() {}});
const nodes = {}; const $ = s => (nodes[s] = nodes[s] || el());
const esc = s => String(s); const aiRender = () => {};
const AI = {msgs: [], remember: false, ctl: null};
""" + code + r"""
const out = []; const t = (name, ok) => out.push((ok ? "ok" : "FAIL") + " " + name);
const ask = (q, a) => { AI.msgs.push({role: "user", content: q}); AI.msgs.push({role: "bot", content: a}); aiSaveChat(); };
ask("how do I install", "like this");
aiNewChat();
t("a new chat starts empty and the old one is listed", AI.msgs.length === 0 && AI.chats.length === 1 && AI.chats[0].title === "how do I install");
t("without Remember chats nothing is written to the browser", Object.keys(store).length === 0);
ask("second question", "second answer");
const first = AI.chats.find(c => c.title === "how do I install").id;
aiOpenChat(first);
t("an earlier chat opens with its messages", AI.msgs.length === 2 && AI.msgs[1].content === "like this" && AI.chatId === first);
t("the chat that was open is kept", AI.chats.some(c => c.title === "second question"));
ask("and then?", "then that");
aiKeep();
t("it can be continued, and stays one chat", AI.chats.length === 2 && AI.chats.find(c => c.id === first).msgs.length === 4 && AI.chats[0].id === first);
aiNewChat(); aiNewChat();
t("empty chats are never listed", AI.chats.length === 2);
AI.remember = true; aiSaveChat();
const saved = JSON.parse(store.chats);
t("with Remember chats the list is stored", saved.length === 2 && saved.every(c => c.id && c.title && c.msgs.length));
AI.chats = []; AI.msgs = []; AI.chatId = null; aiLoadChat();
t("and comes back after the window is reopened", AI.chats.length === 2);
aiDropChat(first);
t("one chat can be deleted", AI.chats.length === 1 && JSON.parse(store.chats).length === 1);
aiDropChat("*");
t("every chat can be deleted", AI.chats.length === 0 && JSON.parse(store.chats).length === 0 && AI.msgs.length === 0);
for (let i = 0; i < 40; i++) { ask("q" + i, "a"); aiNewChat(); }
t("the list is capped", AI.chats.length === 30);
console.log(out.join("\n"));
"""
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "history.js"
        script.write_text(harness, encoding="utf-8")
        done = subprocess.run([node, str(script)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    check("the history functions run", done.returncode == 0, done.stderr[-600:])
    for line in done.stdout.splitlines():
        state, _, name = line.partition(" ")
        check(name, state == "ok")

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("AI CHAT HISTORY TESTS PASSED")
