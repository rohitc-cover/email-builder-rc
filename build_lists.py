#!/usr/bin/env python3
"""Build lists.json from the UTM Tracker spreadsheet's 'Lists' sheet and embed it in index.html.

Usage: python3 build_lists.py ["/path/to/RentalCover_UTM_Tracker.xlsx"] [--check]
Needs only the Python standard library (an .xlsx is a zip of XML files).
"""
import json, re, sys, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_XLSX = Path("/Users/rohit.c/Downloads/RentalCover_UTM_Tracker (1).xlsx")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
M = "{%s}" % NS["m"]


def read_sheet(z, name):
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rid = next(s.get("{%s}id" % NS["r"]) for s in wb.iter(M + "sheet") if s.get("name") == name)
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target = next(r.get("Target") for r in rels if r.get("Id") == rid)
    path = "xl/" + target.lstrip("/").replace("xl/", "")
    ss = [''.join(t.text or '' for t in si.iter(M + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS)]
    cells = {}
    for c in ET.fromstring(z.read(path)).iter(M + "c"):
        v = c.find("m:v", NS)
        if v is None:
            continue
        cells[c.get("r")] = ss[int(v.text)] if c.get("t") == "s" else v.text
    return cells


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src = Path(args[0]) if args else DEFAULT_XLSX
    cells = read_sheet(zipfile.ZipFile(src), "Lists")
    g = lambda ref: (cells.get(ref) or "").strip()
    col = lambda letter: [g(f"{letter}{r}") for r in range(4, 24) if g(f"{letter}{r}")]
    regions = [{"code": g(f"A{r}"), "landing": g(f"B{r}"), "market": g(f"C{r}")} for r in range(4, 24) if g(f"A{r}")]
    lists = {
        "source_file": src.name,
        "regions": regions,
        "sources": col("E"),
        "mediums": col("F"),
        "positions": col("I"),
        "rules": [g(f"K{r}") for r in range(4, 40) if g(f"K{r}")],
    }
    print(f"{len(regions)} regions, {len(lists['sources'])} sources, {len(lists['mediums'])} mediums, {len(lists['positions'])} positions, {len(lists['rules'])} rules")
    (HERE / "lists.json").write_text(json.dumps(lists, indent=1, ensure_ascii=False), encoding="utf-8")
    if "--check" in sys.argv:
        return
    idx = HERE / "index.html"
    html = idx.read_text(encoding="utf-8")
    pat = re.compile(r"(<!--BEGIN_LISTS-->).*?(<!--END_LISTS-->)", re.S)
    assert pat.search(html), "markers <!--BEGIN_LISTS--> / <!--END_LISTS--> not found in index.html"
    blob = json.dumps(lists, ensure_ascii=False).replace("<", "\\u003c")
    idx.write_text(pat.sub(lambda m: m.group(1) + '<script id="lists-data" type="application/json">' + blob + "</script>" + m.group(2), html), encoding="utf-8")
    print("Wrote lists into index.html and lists.json")


if __name__ == "__main__":
    main()
