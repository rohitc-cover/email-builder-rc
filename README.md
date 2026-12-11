# RentalCover Email Builder

Internal drag-and-drop builder that assembles emails from the approved HTML blocks in the newsletter build guide. No backend, no build step.

**Open:** double-click `index.html` (works from `file://`). Needs internet only for the Murecho font and the hosted images.

## Files

| File | Purpose |
|---|---|
| `index.html` | The whole app, with the built-in module library embedded between `<!--BEGIN_LIBRARY-->` and `<!--END_LIBRARY-->` |
| `module-config.json` | Which editable slots each guide section has (mirrors each section's "What you can change" table), plus tile names and groups |
| `refresh_library.py` | Rebuilds the embedded block library from the guide's Markdown |
| `build_lists.py` | Rebuilds `lists.json` (regions, sources, mediums, link positions, naming rules) from the UTM Tracker spreadsheet and embeds it in `index.html` |
| `lists.json` | Output of `build_lists.py` |

## How it keeps the approved code intact

- Each module is the guide's code, verbatim, with `%%slot%%` tokens only where the guide allows edits.
- Export is string substitution only. The DOM is never used to build the output, so `&` in links, `<!--[if mso]>` lines and every `<style>` block stay exactly as approved.
- Editing happens in a sandboxed iframe per module. Typing is converted to text with only `<strong>` and `<br>`, curly quotes become `&rsquo;` etc., and `&` becomes `&amp;` in text only (never in URLs).
- Dark and phone previews change the preview copy only.
- The starter email must equal the guide's Appendix byte for byte. The top-bar badge runs that self-test (plus 11 more) every time the page loads.

## When the guide changes

```bash
python3 refresh_library.py            # uses the guide path baked into the script
python3 refresh_library.py "/path/to/guide.md" --check   # verify only, write nothing
```

The script refuses to write if any module's defaults differ from the guide, or if the starter differs from the Appendix. A new guide section with no entry in `module-config.json` is added with no editable slots and reported; add its slots to the config and run again (or use "Add custom module").

## Tracking links

The Links tab builds every link with the same formulas as the spreadsheet's Generator sheet (campaign, content, landing, full URL, Duplicate / Has space check). No UTM values live in the block templates. Edits to the lists are stored in this browser only; `python3 build_lists.py` re-reads the spreadsheet. Nothing is added to the email automatically. For each button the tool shows the link it would create, you open and check it, tick the box, then click "Add to email". utm_source is always `newsletter`. "Copy rows for UTM Tracker" gives tab-separated rows (added links only) for columns C:J.

## Custom modules

Build tab, "+ Add custom module": paste approved HTML, tick the detected links/images/alt text, select text in the preview and click "Make selection a text slot". Saved to localStorage.

## Known limits

- Tips in the body block cannot be added or removed in the UI (the guide says copy or delete a row). Use a custom module for a different number of tips.
- Not tested in the real email editor or real mail clients. Always preview and send a test.


## Footer, header, dividers and footer logo

These blocks are not in the build guide. Their specs come from `Email Builder.docx` and the footers document.

- `extra-blocks.json` holds the header image, two dividers (32px and 16px), the footer logo and the footer.
- `footers.json` holds the regulatory wording and footer line for 13 regions. Do not edit it by hand. Run `python3 build_footers.py` to rebuild it straight from the Word document, then `python3 refresh_library.py` to put it into `index.html`.
- **Footer block:** pick the region in the dropdown on the block's toolbar. A new footer starts on the region set in the Links tab and follows it until you pick a region yourself. The Terms, Unsubscribe (`{{unsubscribe}}`) and Privacy links are fixed and never get UTM tags. The US, Canada and NZ wording carries its extra link.
- **Footer logo:** its link is a tracked link in the Links tab (position `Footer-Logo`), added by hand like the others.
- Checks warn when a footer's region differs from the email region.
