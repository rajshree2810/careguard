"""Evaluate the agent: ranking quality, retrieval precision, tool-call success, groundedness."""
import json
from pathlib import Path
import numpy as np
from scipy.stats import spearmanr
from . import agent as A, tools as T

ROOT = Path(__file__).resolve().parents[1]
fleet_list = json.loads((ROOT / "data/results/fleet_fd001.json").read_text())
fleet = {u["unit"]: u for u in fleet_list}

# Small hand-labelled retrieval set: which failure category is each snapshot report?
CAT = {"10000491": "shutdown", "10000497": "shutdown", "10000611": "electronic", "10001004": "pressure",
       "10001204": "calibration", "10001210": "flow", "51501141": "mechanical", "51501146": "mechanical",
       "51501267": "electronic", "51501268": "electronic", "51501269": "mechanical", "51501258": "shutdown",
       "51503144": "calibration", "51503943": "calibration", "51504763": "software", "51505082": "calibration"}
QUERIES = [("ventilator", "decrease in pressure low pressure alarm", {"pressure"}),
           ("ventilator", "not delivering set volume flow", {"flow"}),
           ("ventilator", "failure to recalibrate incorrect readings sensor board", {"calibration"}),
           ("ventilator", "unexpected shutdown fault service required", {"shutdown"}),
           ("infusion_pump", "break latch casing detached corroded", {"mechanical"}),
           ("infusion_pump", "circuit failure electronic fault does not turn on", {"electronic"}),
           ("patient_monitor", "failure to recalibrate incorrect readings sensor board", {"calibration"}),
           ("patient_monitor", "unexpected shutdown fault service required", {"shutdown"})]


def keyword_baseline(device, query, k=3):
    reps, docs = T._docs(device)
    q = set(query.split())
    sc = [len(q & set(d.lower().replace(",", " ").split())) for d in docs]
    return [reps[i]["id"] for i in np.argsort(-np.array(sc), kind="stable")[:k]]


def p_at_k(ids, rel):
    return sum(CAT[i] in rel for i in ids) / len(ids)


def main():
    units = sorted(fleet)
    pred = np.array([fleet[u]["pred_rul"] for u in units]); true = np.array([fleet[u]["true_rul"] for u in units])
    cycles = np.array([fleet[u]["cycles"] for u in units])
    rmse = float(np.sqrt(np.mean((pred - true) ** 2)))
    runs = [A.run(u, fleet) for u in units]
    risk = np.array([r["risk"]["score"] for r in runs])
    k = 10
    truly = set(np.argsort(true)[:k])
    agent_top = set(np.argsort(-risk)[:k])
    age_top = set(np.argsort(-cycles)[:k])          # fixed-schedule baseline: oldest unit first
    rng = np.random.default_rng(0)
    rand = np.mean([len(truly & set(rng.permutation(len(units))[:k])) / k for _ in range(2000)])
    steps = [s for r in runs for s in r["trace"]]
    wos = [r for r in runs if r["work_order"]]
    grounded = [all(i in {h["id"] for s in r["trace"] if s["tool"] == "search_maude" for h in s["result"]["hits"]}
                    for i in r["work_order"]["evidence_report_ids"]) for r in wos]
    ours = np.mean([p_at_k([h["id"] for h in T.search_maude(d, q)["hits"]], rel) for d, q, rel in QUERIES])
    base = np.mean([p_at_k(keyword_baseline(d, q), rel) for d, q, rel in QUERIES])
    out = {
        "fleet": "C-MAPSS FD001 test engines (100)",
        "rul_rmse_ensemble": round(rmse, 2),
        "spearman_risk_vs_true_rul": round(float(spearmanr(-risk, true)[0]) * -1, 3),
        f"top{k}_recall_agent": len(truly & agent_top) / k,
        f"top{k}_recall_age_based_schedule": len(truly & age_top) / k,
        f"top{k}_recall_random": round(float(rand), 3),
        "tool_calls": len(steps), "tool_call_success_rate": round(sum(s["ok"] for s in steps) / len(steps), 3),
        "work_orders_drafted": len(wos), "groundedness_rate": round(float(np.mean(grounded)), 3),
        "retrieval_p_at_3_tfidf": round(float(ours), 3), "retrieval_p_at_3_keyword_baseline": round(float(base), 3),
        "retrieval_eval_note": "8 queries over 16 hand-labelled MAUDE reports; very small, indicative only",
    }
    (ROOT / "data/results/agent_eval.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
