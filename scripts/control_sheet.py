"""Control sheet written at the top of a document read at the maximum level: what was read with what, what was
corrected, where to look. Italian text. Standard library only (Python 3.9)."""
from reconcile import THRESHOLDS

NAMES = {"mineru": "MinerU", "rapidocr": "RapidOCR", "lightonocr": "LightOnOCR-2", "marker": "Marker"}
GUIDE_ORDER = ("mineru", "lightonocr", "rapidocr")   # the same order as maximum.GUIDE


def _n(name):
    return NAMES.get(name, name)


def _cell(s, n=120):
    s = " ".join(str(s).split()).replace("|", "\\|")
    return s if len(s) <= n else s[:n - 1] + "…"


def _duration(sec):
    sec = int(round(sec or 0))
    return f"{sec // 60} min {sec % 60} s" if sec >= 60 else f"{sec} s"


def _pages(items_):
    return ", ".join(str(p) for p in items_) if items_ else "none"


def control_sheet(meta, outcome, figure_marks):
    """meta: engines, failed, excluded (left out at installation), seconds, mode, pages, guide. Returns Markdown
    ending with a '---' line."""
    corr = "applied" if meta.get("mode") == "fix" else "proposed, text not changed"
    controls = [_n(n) for n in meta.get("engines", {}) if n != meta.get("guide")]
    n_pages = len(meta.get("pages") or [])
    guide = meta.get("guide")
    before = GUIDE_ORDER[:GUIDE_ORDER.index(guide)] if guide in GUIDE_ORDER else ()
    fallback = f" instead of {' and '.join(_n(g) for g in before)}" if before else ""
    excluded = "".join(f" ({_n(x)} not installed)" for x in meta.get("excluded") or ())
    rows = ["## Control sheet", "",
             f"*Maximum-level reading of {n_pages} {'page' if n_pages == 1 else 'pages'} in {_duration(meta.get('seconds'))}, "
             f"mode “{'fix' if meta.get('mode') == 'fix' else 'flag only'}”: guide text "
             f"{_n(guide)}{fallback}; check readings {', '.join(controls) or 'none'}{excluded}. "
             "All read on this Mac.*", ""]
    if meta.get("failed"):
        rows += [f"**Readings that failed**: {', '.join(_n(m) for m in meta['failed'])}: corrections still "
                  "need two agreeing readings.", ""]
    low = sorted(p for p, q in outcome.agreement.items() if q < THRESHOLDS["low_page"])
    rows += [f"- Added passages: {len(outcome.additions)} · accent and letter corrections ({corr}): "
              f"{len(outcome.corrections)} · “⚠” marks in the text: {len(outcome.marks)}",
              f"- Pages with low agreement between the engines, to check in full: {_pages(low)}",
              f"- Passages read by only one check reading, not inserted: {len(outcome.seen_once)}", ""]
    if outcome.marks:
        rows += ["### Marks in the text", "", "| ⚠ | Page | Kind | In the text | Other readings |", "|---|---|---|---|---|"]
        for v in outcome.marks:
            others = " · ".join(f"{_n(k)}: {x}" for k, x in v.readings.items()) or "no reading confirms it"
            in_text = v.guide or (f"missing · around: {v.context}" if v.kind.endswith("missing") else v.context)
            rows.append(f"| {v.n} | {v.page or '?'} | {v.kind} | {_cell(in_text)} | {_cell(others)} |")
        rows.append("")
    for title, items_ in (("Added passages", outcome.additions), ("Passages read by only one reading", outcome.seen_once)):
        if items_:
            rows += [f"### {title}", ""]
            rows += [f"- p. {a.page} ({', '.join(_n(x) for x in a.readings)}): “{_cell(a.text, 200)}”" for a in items_]
            rows.append("")
    if outcome.corrections:
        rows += [f"### Corrections {corr}", ""]
        rows += [f"- p. {c.page}: {c.before} → {c.after} ({', '.join(_n(x) for x in c.readings)})" for c in outcome.corrections]
        rows.append("")
    if figure_marks:
        rows += ["### Figure", ""]
        for f in figure_marks:
            num = ", ".join(f.numbers) if f.numbers else "none"
            rows.append(f"- Figure {f.figure}: text from {_n(f.reading)} ({f.readings} readable readings); "
                         f"numbers read differently: {num}")
        rows.append("")
    return "\n".join(rows) + "\n---\n"
