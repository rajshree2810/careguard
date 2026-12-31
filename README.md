# CareGuard: hospital equipment reliability agent

**Predict which machine fails next. Find similar real FDA failure reports. Draft the work order. A human approves.**

Live demo: https://careguard-demo.vercel.app (see the repo description for the current link)

![status](https://img.shields.io/badge/demo-decision%20support%20only-orange)

## What it does
1. **Forecast.** PyTorch models (1D-CNN, LSTM) and baselines (Ridge, XGBoost) predict remaining useful life (RUL) from sensor history on NASA C-MAPSS. A 3-seed LSTM ensemble gives an uncertainty range.
2. **Inspect.** The agent finds the most drifted sensor against the asset's own baseline and names a suspected issue.
3. **Find evidence.** It retrieves similar malfunction reports from the real FDA MAUDE database (openFDA API) for the same device type and cites report IDs.
4. **Draft.** It writes a work order (priority, time window, checklist, evidence).
5. **Human decides.** Nothing is scheduled until an engineer approves in the UI.

## Results (all produced by the code in this repo)
Test RMSE in cycles, lower is better (window 30, life capped at 125):

| Model | FD001 | FD002 | FD003 | FD004 |
|---|---|---|---|---|
| Ridge | 17.8 | 20.8 | 21.1 | 22.9 |
| XGBoost | **15.5** | **16.7** | 17.7 | 18.4 |
| 1D-CNN | 16.3 | 17.4 | 20.0 | 18.1 |
| LSTM | 19.8 | 17.4 | **15.6** | **15.0** |

Agent evaluation on the 100 FD001 test engines (`python -m agent.evaluate`):
- Ranking: 6 of the 10 truly most-at-risk assets are in the agent's top 10. An age-based schedule gets 4, random gets 1.
- 244 tool calls, all succeeded. Every cited report was one the agent retrieved.
- Evidence retrieval: precision@3 is 0.5 for TF-IDF and also 0.5 for a keyword baseline, on only 8 queries over 16 hand-labelled reports. No clear gain at this size.

## Honest limits
- C-MAPSS simulates aircraft engines. It stands in for medical device telemetry, and the mapping of engines to ventilators, pumps and monitors is simulated. No public medical-device sensor time series was found.
- MAUDE reports cannot be used to estimate event rates or compare devices, so they are shown only as examples of failure patterns.
- The agent's planner is rule-based, so it runs offline and is testable. The tool interface is ready for an LLM planner.
- The work-order checklists are illustrative, not manufacturer manual text.
- Decision support for a demo, not a certified medical tool.

## Run it
```bash
pip install -r requirements.txt
python ml/download_data.py        # NASA C-MAPSS
python ml/train_rul.py 20         # trains all models, writes data/results/
python -m agent.evaluate          # agent metrics
python -m agent.build_demo        # bundles web/data/demo.json
python -m http.server -d web      # open http://localhost:8000
```

## Layout
`ml/` training and data download · `agent/` tools, agent loop, evaluation · `data/evidence/` MAUDE snapshot (retrieved 2026-12-29) · `web/` static hospital-style UI.

Data: NASA C-MAPSS (Saxena and Goebel); FDA MAUDE via openFDA.
