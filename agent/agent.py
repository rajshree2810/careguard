"""CareGuard agent: a tool-calling loop with a logged trace and a human approval gate.
The planner here is rule-based so it runs offline and is fully testable; the Planner interface
is where an LLM planner can be plugged in."""
import json
from pathlib import Path
from . import tools as T

ROOT = Path(__file__).resolve().parents[1]
# Simulated mapping of engine units to hospital assets (C-MAPSS has no real device data).
ASSET_KINDS = [("ventilator", "ICU Ventilator", "ICU", 3), ("infusion_pump", "Infusion Pump", "Ward B", 2),
               ("patient_monitor", "Patient Monitor", "Cardiac Unit", 2)]
RUL_CAP = 125


def asset_for(unit):
    kind, name, ward, crit = ASSET_KINDS[unit % 3]
    return {"id": f"{kind[:3].upper()}-{unit:03d}", "kind": kind, "name": name, "ward": ward, "criticality": crit}


def risk_score(rul, asset, evidence_strength=0.0):
    urgency = 1 - min(rul["pred_rul"], RUL_CAP) / RUL_CAP
    unc = min(rul["sd"] / 20, 0.5) * 0.1
    s = (urgency + unc) * (0.6 + 0.2 * asset["criticality"]) + 0.05 * evidence_strength
    level = "Critical" if rul["pred_rul"] <= 30 else "Warning" if rul["pred_rul"] <= 60 else "Normal"
    return {"score": round(float(s), 3), "level": level}


def run(unit, fleet):
    asset, trace = asset_for(unit), []

    def call(name, fn, **kw):
        try:
            out = fn(**kw)
            trace.append({"tool": name, "args": {k: v for k, v in kw.items() if k != "fleet"}, "ok": True, "result": out})
            return out
        except Exception as e:  # logged, never swallowed
            trace.append({"tool": name, "args": {k: v for k, v in kw.items() if k != "fleet"}, "ok": False, "error": str(e)})
            raise

    rul = call("get_rul", T.get_rul, unit=unit, fleet=fleet)
    risk = risk_score(rul, asset)
    if risk["level"] == "Normal":  # no action needed: agent stops early
        return {"unit": unit, "asset": asset, "rul": rul, "risk": risk, "trace": trace, "work_order": None}
    insp = call("inspect_sensors", T.inspect_sensors, unit=unit, fleet=fleet)
    ev = call("search_maude", T.search_maude, device=asset["kind"], query=insp["query"])
    man = call("search_manual", T.search_manual, symptom=insp["symptom"])
    ids = [h["id"] for h in ev["hits"] if h["score"] > 0] or [ev["hits"][0]["id"]]
    strength = max(h["score"] for h in ev["hits"])
    risk = risk_score(rul, asset, strength)
    wo = call("draft_work_order", T.draft_work_order, asset=asset["id"], rul=rul, symptom=insp["symptom"],
              steps=man["steps"], evidence_ids=ids, risk=risk)
    return {"unit": unit, "asset": asset, "rul": rul, "risk": risk, "symptom": insp, "trace": trace, "work_order": wo}
