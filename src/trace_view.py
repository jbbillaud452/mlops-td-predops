"""Render a run's trace (traces/<run>.jsonl) as one HTML page: lineage graph + call trees.

    python -m src.trace_view                    # trace of $LAB_RUN_ID (default: traces/local.jsonl)
    python -m src.trace_view traces/<run>.jsonl
"""
import html
import json
import sys
from pathlib import Path

from src.tracer import call_tree, run_file

MAX_DEPTH = 2  # graph shows the job's main functions; the call trees below show everything


def lineage(calls: list) -> list[str]:
    """Mermaid graph: function -> data it returned -> functions that took it as input."""
    lines, seen = ["flowchart LR"], set()

    def add(line):
        if line not in seen:
            seen.add(line)
            lines.append("  " + line)

    for c in calls:
        if c["depth"] > MAX_DEPTH:
            continue
        fn = f'f_{c["step"]}_{c["fn"]}'.replace(".", "_").replace("-", "_")
        add(f'{fn}["{c["step"]}: {c["fn"]}"]')
        for side, fps in (("in", c["args"].values()), ("out", [c["result"]])):
            for fp in fps:
                for o in [fp, *fp.get("items", [])]:  # tuples of DataFrames count too
                    if "hash" in o:
                        add(f'd_{o["hash"]}[("{o["type"]} {"x".join(map(str, o["shape"]))}<br/>#{o["hash"]}")]')
                        add(f'd_{o["hash"]} --> {fn}' if side == "in" else f'{fn} --> d_{o["hash"]}')
    return lines


def render(path: Path) -> Path:
    events = [json.loads(line) for line in path.read_text().splitlines()]
    calls = call_tree(events)
    rows, step = [], None
    for c in calls:
        if c["step"] != step:
            step = c["step"]
            rows.append(f'<tr><th colspan="4">task: {html.escape(step)}</th></tr>')
        args = ", ".join(f"{k}={v}" for k, v in c["args"].items())
        rows.append(f'<tr><td style="padding-left:{c["depth"]}em">{c["fn"]}</td><td>{c["ms"]}</td>'
                    f'<td>{html.escape(args)}</td><td>{html.escape(json.dumps(c["result"]))}</td></tr>')
    out = path.with_suffix(".html")
    out.write_text(f"""<!doctype html><meta charset="utf-8"><title>Trace {path.stem}</title>
<style>body{{font:14px sans-serif;margin:2em}} td,th{{border-bottom:1px solid #ddd;padding:3px 8px;
vertical-align:top;font-size:12px}} th{{text-align:left;background:#eef}} td:nth-child(n+3){{font-family:monospace}}</style>
<h1>Run {path.stem}</h1>
<h2>Data lineage</h2><p>Rectangles are functions, cylinders are data objects (same #hash = same content).</p>
<pre class="mermaid">{html.escape(chr(10).join(lineage(calls)))}</pre>
<h2>Call trees</h2><table><tr><th>function</th><th>ms</th><th>arguments</th><th>returned</th></tr>
{"".join(rows)}</table>
<script type="module">import m from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";m.initialize({{}});</script>
""", encoding="utf-8")
    return out


if __name__ == "__main__":
    print(f"written {render(Path(sys.argv[1]) if len(sys.argv) > 1 else run_file())}")
