"""Bundle fleet, agent runs, metrics and evidence into one JSON file for the static demo UI."""
import json
from pathlib import Path
from . import agent as A

ROOT = Path(__file__).resolve().parents[1]
fleet_list = json.loads((ROOT / "data/results/fleet_fd001.json").read_text())
fleet = {u["unit"]: u for u in fleet_list}
units = sorted(fleet)[::2]  # 50 assets shown in the demo
items = []
for u in units:
    r = A.run(u, fleet)
    r.update({"curve": fleet[u]["curve"], "curve_sd": fleet[u]["curve_sd"], "sensors": fleet[u]["sensors"],
              "true_rul": fleet[u]["true_rul"]})
    items.append(r)
items.sort(key=lambda r: -r["risk"]["score"])
out = {"fleet": items,
       "metrics": json.loads((ROOT / "data/results/metrics.json").read_text()),
       "agent_eval": json.loads((ROOT / "data/results/agent_eval.json").read_text()),
       "evidence": json.loads((ROOT / "data/evidence/maude_snapshot.json").read_text())}
(ROOT / "web/data/demo.json").write_text(json.dumps(out, separators=(",", ":")))
print(len(items), "assets", (ROOT / "web/data/demo.json").stat().st_size // 1024, "KB")
