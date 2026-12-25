"""Replace cases of one run with the same cases from a rerun (used when a case failed with a service error)
and recompute the summary.  Usage: python eval/merge_runs.py base.json rerun.json out_name"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from summarise import summarise  # noqa: E402

res = Path(__file__).resolve().parent / "results"
base = json.loads((res / sys.argv[1]).read_text(encoding="utf-8"))
redo = json.loads((res / sys.argv[2]).read_text(encoding="utf-8"))
fixed = {c["id"]: c for c in redo["cases"]}
rows = [fixed.get(c["id"], c) for c in base["cases"]]
summary = summarise(rows, base["summary"]["model"], base["summary"]["model_calls"] + redo["summary"]["model_calls"])
summary["reran_cases"] = sorted(fixed)
(res / f"{sys.argv[3]}.json").write_text(json.dumps({"summary": summary, "cases": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
md = [f"# Evaluation results ({sys.argv[3]})\n", "```", json.dumps(summary, indent=1, ensure_ascii=False), "```\n"]
for x in rows:
    md.append(f"## {x['id']}: expected {x['expected_level']} / {x['expected_agent']}, got {x['final_level']} / {x['final_agent']}\n")
    md += [f"- **{m['agent'] or m['role']}**: {m['text']}" for m in x["log"]] + [""]
(res / f"{sys.argv[3]}.md").write_text("\n".join(md), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False))
