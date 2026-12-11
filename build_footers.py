#!/usr/bin/env python3
"""Build footers.json (regulatory wording + footer line, per region) from the footers Word document.

Usage:
    python3 build_footers.py [path/to/Footers Privacy Policy - Reorganised.docx]

The wording is read straight from the document's tables and is never retyped:
  Part 2 table  = regulatory wording (English, plus the translation where the market has one)
  Part 3 table  = footer line (data processing | Unsubscribe | Privacy Policy, then copyright)
  Links table   = the few links that sit inside the regulatory wording (US, Canada, NZ)
The result is footers.json, which refresh_library.py puts into index.html.
Run refresh_library.py afterwards.
"""
import html, json, re, sys, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DOC = Path("/Users/rohit.c/Documents/RentalCover Footers Privacy Policy/Footers Privacy Policy - Reorganised.docx")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

TERMS_URL, UNSUB_URL, PRIVACY_URL = "https://rentalcover.com/terms", "{{unsubscribe}}", "https://rentalcover.com/privacy"
LINK_STYLE = "color:#3C5F80;text-decoration:underline;"

# Region name in the document -> (code, name shown in the dropdown)
REGIONS = {
    "US": ("US", "United States"), "Canada": ("CA", "Canada"), "Australia": ("AU", "Australia"),
    "New Zealand": ("NZ", "New Zealand"), "UK": ("UK", "United Kingdom"), "France": ("FR", "France"),
    "Portugal": ("PT", "Portugal"), "Spain": ("ES", "Spain"), "Singapore": ("SG", "Singapore"),
    "Thailand": ("TH", "Thailand"), "Mexico": ("MX", "Mexico"), "Brazil": ("BR", "Brazil"), "Argentina": ("AR", "Argentina"),
}
# Words in each footer line that carry the Terms link. Thai has a trailing word ("of ours") after the link text.
TERMS_PHRASE = {
    "en": ("Terms and conditions", ""), "FR": ("Conditions générales", ""), "PT": ("Termos e condições", ""),
    "ES": ("Términos y condiciones", ""), "MX": ("Términos y condiciones", ""), "BR": ("Termos e condições", ""),
    "AR": ("Términos y condiciones", ""), "TH": ("ข้อกำหนดและเงื่อนไข", "ของเรา"),
}


def cell_paras(tc):
    out = []
    for p in tc.iter(W + "p"):
        t = "".join(n.text or "" for n in p.iter(W + "t"))
        if t.strip():
            out.append(t.strip())
    return out


def tables(doc):
    z = zipfile.ZipFile(doc)
    root = ET.fromstring(z.read("word/document.xml"))
    res = []
    for tbl in root.iter(W + "tbl"):
        res.append([[cell_paras(tc) for tc in tr.findall(W + "tc")] for tr in tbl.findall(W + "tr")])
    return res


def esc(s):
    """Plain text -> HTML text. Everything outside ASCII becomes an entity so no mail client can garble it."""
    out = []
    for ch in html.escape(s, quote=False):
        if ord(ch) < 128:
            out.append(ch)
        else:
            named = {"’": "rsquo", "‘": "lsquo", "©": "copy", "—": "mdash", "–": "ndash"}.get(ch)
            out.append("&%s;" % named if named else "&#%d;" % ord(ch))
    return "".join(out)


def link(text, url):
    return '<a href="%s" target="_blank" style="%s">%s</a>' % (url, LINK_STYLE, esc(text))


def main():
    doc = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DOC
    tabs = tables(doc)
    reg_t = next(t for t in tabs if t[0][0] == ["Region"] and len(t[0]) == 4 and t[0][2] == ["Links intact (English source)"] and t[0][3] == ["Translation, if any"] and any("Policy terms" in " ".join(r[2]) or "plan is provided" in " ".join(r[2]) for r in t[1:]))
    links_t = next(t for t in tabs if t[0] == [["Region"], ["Link text"], ["URL"]])
    foot_t = next(t for t in tabs if t[0][0] == ["Region"] and any(r[0] == ["All regions"] for r in t[1:]))
    in_links = {r[0][0]: (r[1][0], r[2][0]) for r in links_t[1:]}
    foot_rows = {r[0][0]: r for r in foot_t[1:]}

    regions = []
    for row in reg_t[1:]:
        key = row[0][0]
        code, name = REGIONS[key]
        english, translation = row[2], row[3]
        translated = translation != ["n/a (English only)"]
        paras = translation if translated else english
        lang = row[1][0]
        frow = foot_rows.get(key)
        ftrans = bool(frow) and frow[3] != ["n/a (source text)"]
        fparas = frow[3] if ftrans else foot_rows["All regions"][2]
        assert len(fparas) == 2, (key, fparas)
        line, copyright_ = fparas
        parts = [p.strip() for p in line.split(" | ")]
        assert len(parts) == 3, (key, parts)
        lead_terms, unsub, privacy = parts
        phrase, tail = TERMS_PHRASE[code] if ftrans else TERMS_PHRASE["en"]
        assert lead_terms.count(phrase) == 1 and lead_terms.endswith(phrase + tail), (key, lead_terms, phrase)
        lead = lead_terms[: lead_terms.index(phrase)]

        reg_html = []
        for p in paras:
            h = esc(p)
            if key in in_links:
                text, url = in_links[key]
                if text in p:
                    assert p.count(text) == 1, (key, text)
                    h = h.replace(esc(text), link(text, url), 1)
            reg_html.append(h)
        if key in in_links:
            assert any(in_links[key][0] in p for p in paras), (key, "link text not found")
        foot_html = (esc(lead) + link(phrase, TERMS_URL) + esc(tail) + " | " + link(unsub, UNSUB_URL) + " | " + link(privacy, PRIVACY_URL)
                     + "<br>" + esc(copyright_))
        regions.append({
            "code": code, "name": name, "lang": lang, "translated": translated or ftrans,
            "reg": "<br><br>".join(reg_html), "foot": foot_html,
            "regText": paras, "footText": [line, copyright_],
        })
    out = {"source_file": doc.name, "regions": regions}
    (HERE / "footers.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Wrote footers.json:", ", ".join(r["code"] for r in regions))


if __name__ == "__main__":
    main()
