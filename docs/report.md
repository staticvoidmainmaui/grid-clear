# Report kit

`python run.py report --zip` (also the last step of `python run.py all`) writes `out/report/`:

| Path | Contents |
|---|---|
| `figures/figA..figD.{pdf,png}` | vector figures sized for IEEE columns (3.5 in / 7.16 in), no titles |
| `tables/*.tex` | booktabs tables: parameters, prior, policies (mean ± CI, p95, max), fat tail, *W* sweep, held-out houses, scenarios, Nav2 parameters / calibration / comparison |
| `numbers.tex` | one `\newcommand` per number in the prose, so re-running the pipeline updates the paper |
| `results.json` | the same numbers for scripts |
| `main.tex` | IEEEtran draft (template: `report/ieee/main.tex`) |
| `main.pdf` | compiled draft (`pdflatex main.tex` twice, in WSL with `ros/setup_wsl.sh --tex`) |
| `overleaf.zip` | upload to Overleaf as a new project |

## Figures

| Figure | Shows |
|---|---|
| A | minimum battery needed to be in *W*, per room |
| B | size of *W* vs battery capacity *B* |
| C | fraction of held-out houses with a non-empty *W* vs *B* |
| D | response-time distribution, risk-aware vs risk-blind, under correct and misspecified priors |

## Raw outputs (`out/`)

`metrics.csv` (policies), `tails.csv` (fat tail), `sweep.csv`, `heldout.csv`, `scenarios.csv`, `prior.csv`,
`prior_hazards.csv`, and `nav2/` (calibration, graph-vs-Nav2 comparison, per-hop logs, clips).
