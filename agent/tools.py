"""CareGuard agent tools. Each tool returns plain dicts so every step can be logged and audited."""
import json, re
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
SNAP = json.loads((ROOT / "data/evidence/maude_snapshot.json").read_text())

# Illustrative mapping from C-MAPSS sensors to a failure symptom (C-MAPSS is an aircraft engine, so this is a stand-in).
SENSOR_SYMPTOM = {
    "s2": ("temperature rise", "circuit failure electronic fault does not turn on"),
    "s4": ("overheating", "unexpected shutdown fault service required"),
    "s7": ("pressure drop", "decrease in pressure low pressure alarm"),
    "s11": ("sensor drift", "failure to recalibrate incorrect readings sensor board"),
    "s12": ("flow loss", "not delivering set volume flow"),
    "s15": ("mechanical wear", "break latch casing detached corroded"),
}
CHECKLISTS = {  # CareGuard illustrative checklists, NOT manufacturer manual text
    "temperature rise": ["Inspect power supply and fuse", "Check cooling vents and fans", "Run electrical safety test"],
    "overheating": ["Check internal temperature log", "Clean vents and replace fan if worn", "Verify battery condition"],
    "pressure drop": ["Check tubing and connectors for leaks", "Run pressure calibration", "Replace pressure sensor if out of range"],
    "sensor drift": ["Run full sensor calibration", "Compare against a reference meter", "Replace sensor board if calibration fails"],
    "flow loss": ["Check flow path for blockage", "Verify delivered volume with a test lung or analyser", "Inspect valves and motor"],
    "mechanical wear": ["Inspect casing, latch and door", "Check for corrosion", "Replace worn mechanical parts"],
}
_vec = {}


def _docs(device):
    reps = SNAP["devices"][device]["reports"]
    return reps, [" ".join(r["problems"]) + " " + r["text"] for r in reps]


def get_rul(unit, fleet):
    u = fleet[unit]
    return {"unit": unit, "pred_rul": round(u["pred_rul"], 1), "sd": round(u["sd"], 1),
            "low": round(max(u["pred_rul"] - 2 * u["sd"], 0), 1), "cycles_run": u["cycles"]}


def inspect_sensors(unit, fleet):
    """Compare recent sensor values with the unit's own early baseline; return the most drifted sensor."""
    best = None
    for s, v in fleet[unit]["sensors"].items():
        n = max(len(v) // 5, 3)
        base, rec = np.array(v[:n]), np.array(v[-n:])
        sd = np.std(v[:n]) + 1e-6
        z = float((rec.mean() - base.mean()) / max(sd, 0.05))
        if best is None or abs(z) > abs(best[1]):
            best = (s, z)
    s, z = best
    return {"sensor": s, "drift_z": round(z, 1), "symptom": SENSOR_SYMPTOM[s][0], "query": SENSOR_SYMPTOM[s][1]}


def search_maude(device, query, k=3):
    """TF-IDF retrieval over real MAUDE malfunction reports for this device type (snapshot)."""
    reps, docs = _docs(device)
    v = TfidfVectorizer(stop_words="english").fit(docs + [query])
    sims = cosine_similarity(v.transform([query]), v.transform(docs))[0]
    order = np.argsort(-sims)[:k]
    return {"device": device, "query": query,
            "hits": [{"id": reps[i]["id"], "date": reps[i]["date"], "brand": reps[i]["brand"],
                      "problems": reps[i]["problems"], "text": reps[i]["text"], "score": round(float(sims[i]), 3)}
                     for i in order]}


def search_manual(symptom):
    return {"symptom": symptom, "source": "CareGuard illustrative checklist (not a manufacturer manual)",
            "steps": CHECKLISTS[symptom]}


def draft_work_order(asset, rul, symptom, steps, evidence_ids, risk):
    due = int(max(rul["low"] - 5, 1))
    return {"status": "DRAFT - awaiting engineer approval", "asset": asset, "priority": risk["level"],
            "service_within_cycles": due, "suspected_issue": symptom, "tasks": steps,
            "evidence_report_ids": evidence_ids,
            "note": "Decision support only. A biomedical engineer must review and approve."}
