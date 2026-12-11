#!/usr/bin/env python3
"""Regenerate the built-in module library inside index.html from the build guide.

Usage:
    python3 refresh_library.py [path/to/guide.md] [--check]

Reads the guide's Markdown, takes the first code block under each numbered
section (## 1. ... ## 6b. ...), applies the slot definitions from
module-config.json, and rewrites the region of index.html between
<!--BEGIN_LIBRARY--> and <!--END_LIBRARY-->.

The guide's code is never reformatted: each module template is the guide's code
with named %%slot%% tokens swapped in for the editable text. The script checks
that putting the default values back reproduces the guide byte for byte, and
that the starter template reproduces the Appendix byte for byte. It refuses to
write anything if either check fails.

A new guide section with no entry in module-config.json is still added to the
library (no editable slots, group "Other") and listed in the report, so you can
add slot definitions to the config afterwards.
"""
import hashlib, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_GUIDE = Path("/Users/rohit.c/Documents/2026-12-11 RentalCover Email Build Guide/2026-12-11 newsletter-3-build-guide.md")
CONFIG = HERE / "module-config.json"
EXTRA = HERE / "extra-blocks.json"
FOOTERS = HERE / "footers.json"
INDEX = HERE / "index.html"
TOKEN = re.compile(r"%%([a-z0-9_]+)%%")


def parse_guide(md):
    sections, appendix = {}, None
    cur, in_code, info, buf, titles = None, False, "", [], {}
    for line in md.split("\n"):
        if not in_code and line.startswith("## "):
            m = re.match(r"^## (\d+[a-z]?)\. (.+)$", line)
            if m:
                cur = m.group(1)
                titles[cur] = m.group(2).strip()
            elif line.startswith("## Appendix"):
                cur = "appendix"
            else:
                cur = None
            continue
        if line.startswith("```"):
            if not in_code:
                in_code, info, buf = True, line[3:].strip(), []
            else:
                in_code = False
                code = "\n".join(buf)
                if cur == "appendix" and appendix is None:
                    appendix = code
                elif cur and cur != "appendix" and cur not in sections:
                    sections[cur] = {"code": code, "info": info, "title": titles[cur]}
        elif in_code:
            buf.append(line)
    return sections, titles, appendix


def sort_key(sec):
    m = re.match(r"(\d+)([a-z]?)", sec)
    return (int(m.group(1)), m.group(2))


def fill(tpl, vals):
    return TOKEN.sub(lambda m: vals.get(m.group(1), m.group(0)), tpl)


def build_module(sec, data, cfg):
    source = data["code"]
    assert "%%" not in source, f"section {sec}: guide code already contains '%%'"
    tpl, slots = source, []
    for s in cfg.get("slots", []):
        value = s["value"]
        ctx = s.get("ctx", value)
        count = s.get("count", 1)
        assert ctx.count(value) == 1, f"section {sec} slot {s['name']}: ctx must contain value exactly once"
        n = tpl.count(ctx)
        assert n == count, f"section {sec} slot {s['name']}: expected {count} occurrence(s) of its text, found {n}"
        tpl = tpl.replace(ctx, ctx.replace(value, "%%" + s["name"] + "%%", 1))
        slot = {"name": s["name"], "label": s["label"], "type": s["type"], "default": value}
        if s["type"] == "link":
            # Landing page = the guide's href with the query string removed. UTM values are built by the app.
            slot["landing"] = s.get("landing", value.split("?")[0])
            slot["position"] = s["position"]
            slot["tag"] = s.get("tag", True)
        slots.append(slot)
    als = cfg.get("align")
    if isinstance(als, dict):
        als = [dict(als, name="align", label="Text")]
    for al in als or []:   # optional text alignment: each token's default reproduces the guide's code exactly
        for ed in al["edits"]:
            n = tpl.count(ed["find"])
            assert n == ed.get("count", 1), f"section {sec} align edit: expected {ed.get('count', 1)} occurrence(s), found {n}"
            tpl = tpl.replace(ed["find"], ed["repl"])
        slot = {"name": al["name"], "label": al["label"], "type": "align", "default": al.get("default", "")}
        if al.get("for"):
            slot["for"] = al["for"]
        if al.get("tbl"):
            slot["tbl"] = al["tbl"]   # the whole list is aligned by the table's own attribute; this is its approved default
        slots.append(slot)
    names = [s["name"] for s in slots]
    assert len(set(names)) == len(names), f"section {sec}: duplicate slot names"
    defaults = {s["name"]: s["default"] for s in slots}
    defaults.update({s["name"] + "_tbl": s["tbl"] for s in slots if s.get("tbl")})
    assert fill(tpl, defaults) == source, f"section {sec}: defaults do not reproduce the guide code"
    mod = {
        "id": cfg.get("id", "section_" + sec),
        "section": sec,
        "name": cfg.get("name", data["title"]),
        "group": cfg.get("group", "Other"),
        "desc": cfg.get("desc", ""),
        "alternative": bool(cfg.get("alternative") or "alt" in data["info"].split()),
        "template": tpl,
        "slots": slots,
        "source": source,
    }
    if cfg.get("alt_group"):
        mod["altGroup"] = cfg["alt_group"]
    if cfg.get("requires_asterisk"):
        mod["requiresAsterisk"] = True
    return mod


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check_only = "--check" in sys.argv
    guide = Path(args[0]) if args else DEFAULT_GUIDE
    md = guide.read_text(encoding="utf-8")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    sections, titles, appendix = parse_guide(md)
    assert appendix, "no Appendix code block found in the guide"

    wopen = sections[cfg["wrapper_open_section"]]["code"]
    wclose = sections[cfg["wrapper_close_section"]]["code"]
    wopen_guide = wopen
    for pt in cfg.get("wrapper_open_patch", []):
        assert wopen.count(pt["find"]) == 1, "wrapper_open_patch text not found exactly once in guide section 1"
        wopen = wopen.replace(pt["find"], pt["replace"])
    skip = {cfg["wrapper_open_section"], cfg["wrapper_close_section"]}

    modules, unconfigured = [], []
    for sec in sorted((s for s in sections if s not in skip), key=sort_key):
        scfg = cfg["sections"].get(sec)
        if scfg is None:
            unconfigured.append(sec)
            scfg = {}
        modules.append(build_module(sec, sections[sec], scfg))
    stale = [s for s in cfg["sections"] if s not in sections]

    by_sec = {m["section"]: m for m in modules}
    starter = [by_sec[s]["id"] for s in cfg["starter"]]
    # The starter template must reproduce the Appendix exactly.
    parts = [wopen_guide] + [by_sec[s]["source"] for s in cfg["starter"]] + [wclose]
    joined = "\n".join(parts)
    if joined != appendix:
        for i, (a, b) in enumerate(zip(joined, appendix)):
            if a != b:
                print(f"Starter differs from Appendix at char {i}: {joined[i-40:i+40]!r} vs {appendix[i-40:i+40]!r}")
                break
        else:
            print(f"Starter length {len(joined)} vs Appendix length {len(appendix)}")
        sys.exit("FAILED: starter template does not match the guide's Appendix. Nothing written.")

    # Blocks that are not in the guide (header, dividers, footer logo, footer). See extra-blocks.json.
    footers = json.loads(FOOTERS.read_text(encoding="utf-8")) if FOOTERS.exists() else None
    for x in json.loads(EXTRA.read_text(encoding="utf-8"))["modules"] if EXTRA.exists() else []:
        slots = []
        for sl in x.get("slots", []):
            slot = {"name": sl["name"], "label": sl["label"], "type": sl["type"], "default": sl["default"]}
            if sl["type"] == "link":
                slot.update({"landing": sl["landing"], "position": sl["position"], "tag": sl.get("tag", True)})
            slots.append(slot)
        mod = {"id": x["id"], "section": "extra", "extra": True, "name": x["name"], "group": x["group"], "desc": x.get("desc", ""),
               "alternative": False, "template": x["template"], "slots": slots}
        if x.get("regional"):
            assert footers, "footers.json is missing: run build_footers.py first"
            mod["regional"] = True
            first = footers["regions"][0]
            mod["source"] = fill(x["template"], {"reg": first["reg"], "foot": first["foot"]})
        else:
            mod["source"] = fill(x["template"], {s["name"]: s["default"] for s in slots})
        assert x["template"].count("<tr>") >= 1 and "%%" in x["template"] or not slots, x["id"]
        modules.append(mod)

    groups = list(cfg.get("groups", []))
    for m in modules:
        if m["group"] not in groups:
            groups.append(m["group"])

    lib = {
        "guide": {"file": guide.name, "sha256": hashlib.sha256(md.encode("utf-8")).hexdigest()},
        "wrapperOpen": wopen,
        "wrapperClose": wclose,
        "groups": groups,
        "starter": starter,
        "defaultOrder": [by_sec[x]["id"] if x in by_sec else x for x in cfg.get("default_order", cfg["starter"])],
        "modules": modules,
        "appendix": appendix,
        "appendixPatched": wopen + appendix[len(wopen_guide):],
    }
    ids = {m["id"] for m in modules}
    assert all(i in ids for i in lib["defaultOrder"]), "default_order names a block that does not exist"
    if footers:
        lib["footers"] = [{k: r[k] for k in ("code", "name", "lang", "reg", "foot")} for r in footers["regions"]]
    assert appendix.startswith(wopen_guide)
    blob = json.dumps(lib, ensure_ascii=False, indent=1).replace("<", "\\u003c")
    print(f"Guide: {guide.name}")
    print(f"Modules: {len(modules)}  ({', '.join(m['section'] for m in modules)})")
    print(f"Starter reproduces Appendix: OK ({len(appendix)} chars)")
    if unconfigured:
        print("NEW sections with no entry in module-config.json (added with no editable slots):", ", ".join(unconfigured))
    if stale:
        print("Config entries with no matching guide section (ignored):", ", ".join(stale))
    if check_only:
        return
    html = INDEX.read_text(encoding="utf-8")
    pat = re.compile(r"(<!--BEGIN_LIBRARY-->).*?(<!--END_LIBRARY-->)", re.S)
    assert pat.search(html), "markers <!--BEGIN_LIBRARY--> / <!--END_LIBRARY--> not found in index.html"
    new = pat.sub(lambda m: m.group(1) + '<script id="library-data" type="application/json">' + blob + "</script>" + m.group(2), html)
    INDEX.write_text(new, encoding="utf-8")
    print(f"Wrote library into {INDEX.name}")


if __name__ == "__main__":
    main()
