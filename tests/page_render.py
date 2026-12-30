"""Draw the page (site_src/app.js) in Node against a stand-in for the browser's document, and return what each element
holds: {"reading": "<html>", ...}, with the details of every entry opened under its id. The page's own code runs
unchanged, on the snapshot and baseline it would fetch."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "site_src" / "app.js"
NODE = shutil.which("node")
BROWSER = """
const DATA = JSON.parse(require("fs").readFileSync(0, "utf8")), els = {}, opened = [];
const el = (id) => els[id] = els[id] || { id, innerHTML: "", textContent: "", value: "", clientWidth: 1000,
  append() {}, addEventListener(type, fn) { if (type === "toggle") { opened.push(fn); } } };
global.window = { innerWidth: 1440, addEventListener() {},
  console: { error(e) { process.stderr.write(String(e.stack || e)); } } };
global.document = { getElementById: el, createElement: () => ({}) };
global.fetch = (url) => Promise.resolve({ ok: DATA[url] !== null, json: () => Promise.resolve(DATA[url]) });
eval(DATA.app);
setTimeout(() => { const out = {};
  for (const id in els) { out[id] = els[id].innerHTML || els[id].textContent; }
  for (const it of DATA["data/snapshot.json"].items) { const body = {};
    const entry = { tagName: "DETAILS", open: true, id: it.id, getAttribute() {}, setAttribute() {}, querySelector: () => body };
    opened.forEach((fn) => fn({ target: entry }));
    out[it.id] = body.innerHTML; }
  process.stdout.write(JSON.stringify(out)); }, 0);
"""


def draw(snapshot: dict, baseline: dict | None) -> dict[str, str]:
    data = json.dumps({"app": APP.read_text(encoding="utf-8"), "data/snapshot.json": snapshot,
                       "data/baseline.json": baseline})
    r = subprocess.run([NODE, "-e", BROWSER], input=data, capture_output=True, text=True, encoding="utf-8", timeout=120)
    if r.returncode or r.stderr:
        raise AssertionError(f"the page did not draw: {r.stderr[:2000]}")
    return json.loads(r.stdout)
