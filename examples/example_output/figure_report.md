# Figure report — case `SYN-VIZ-01`

## 1. Questions and figures

### Figure 1 — `fig1` (bar)

**Question:** Does compressive strength differ across curing ages?

- Files: `figure.svg`, `figure_data.csv`, `figure_caption.md`, `stats.json`
- Data: `concrete.csv`, rows used 89 / 91, preparation steps 2

**Figure 1.** Compressive strength (MPa) by Curing age (days).

Bars show the mean with error bars (± 1 SD).

n = 29 to 30 per group (shown under the axis labels).

one-way ANOVA: F(2, 86) = 7.7, p <0.001, η² = 0.15.

Pairwise Welch t-tests (holm-adjusted): 7 vs 28: p_adj = 0.162; 7 vs 90: p_adj = <0.001; 28 vs 90: p_adj = 0.034.

Normality screen: skewness = -0.29, excess kurtosis = -0.81 (passed).

Data: `concrete.csv`; 89 of 91 rows used after logged data preparation (missing/duplicate/outlier rules are recorded in the cleaning log).

Synthetic demo data; strengths are illustrative only.

### Figure 2 — `fig2` (scatter)

**Question:** Is cement content associated with compressive strength?

- Files: `correlation.svg`, `correlation_data.csv`, `correlation_caption.md`, `correlation_stats.json`
- Data: `concrete.csv`, rows used 89 / 91, preparation steps 2

**Figure 2.** Relationship between Cement content (kg/m3) and Compressive strength (MPa).

Points are individual observations; the line is the ordinary least-squares fit (y = 25.9 + 0.059·x, R² = 0.5).

n = 89 observations.

Pearson r = 0.71, p <0.001 (n = 89).

Spearman ρ = 0.67, p <0.001.

Data: `concrete.csv`; 89 of 91 rows used after logged data preparation (missing/duplicate/outlier rules are recorded in the cleaning log).

## 2. Data provenance and cleaning

| input file | bytes | sha256 |
|---|---:|---|
| `concrete.csv` | 1668 | `03e5197f6f963929e8276a1d8919731e995100c867ba744d798eebd4d00eba95` |
| `task.md` | - | `d5b54cbe4b8bb3e72e3c3f9518108ac3110c60c415af418e2e501b394599e4ce` |

### Cleaning log — fig1 (`concrete.csv`)

Rows in: 91 → rows out: 89 (removed 2); steps: 2

| # | rule | detail | before | after | removed |
|---:|---|---|---:|---:|---:|
| 1 | duplicates | drop_exact on ['Curing age (days)', 'Compressive strength (MPa)'] keep=first | 91 | 90 | 1 |
| 2 | missing_default | drop rows with missing values in used columns ['Cement (kg/m3)', 'Curing age (days)', 'Compressive strength (MPa)', '混合类型'] | 90 | 89 | 1 |

No row is dropped or modified outside these logged rules; `figure_data.csv` lists the plotted values.

### Cleaning log — fig2 (`concrete.csv`)

Rows in: 91 → rows out: 89 (removed 2); steps: 2

| # | rule | detail | before | after | removed |
|---:|---|---|---:|---:|---:|
| 1 | duplicates | drop_exact on ['Cement (kg/m3)', 'Compressive strength (MPa)'] keep=first | 91 | 90 | 1 |
| 2 | missing_default | drop rows with missing values in used columns ['Cement (kg/m3)', 'Curing age (days)', 'Compressive strength (MPa)', '混合类型'] | 90 | 89 | 1 |

No row is dropped or modified outside these logged rules; `figure_data.csv` lists the plotted values.

## 3. Chart choice and encoding

| figure | intent | chart | rationale |
|---|---|---|---|
| fig1 | comparison | bar | categorical groups compared on a numeric outcome; length encodes the group summary with error bars and n; pie charts are not used for comparing unordered categories |
| fig2 | correlation | scatter | two continuous variables: position encodes the pair; fit line and r summarise association without binning information away; means-only bars are avoided for correlation questions |

Encoding rules applied: single-series bars use one colour; multi-series figures use the Okabe-Ito colour-blind-safe palette **and** a second cue (direct value labels, marker shapes or dash patterns) so that greyscale printing remains readable; bars start at zero; axes carry variable names and units; error bars are defined in the caption; per-group n is shown; figure width/height are fixed in millimetres with fonts >= 7 pt at base size.

## 4. Results

### fig1 — bar

| x | series | n | mean | sd | median | q1 | q3 | min | max |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 7 | - | 29 | 42.8 | 8.767 | 43.04 | 37.56 | 50.22 | 26.18 | 55.95 |
| 28 | - | 30 | 46.09 | 9.113 | 48.74 | 37.56 | 52.88 | 26.22 | 61.02 |
| 90 | - | 30 | 51.71 | 8.621 | 51.23 | 46.16 | 58.86 | 30.87 | 64.47 |

- one-way ANOVA: statistic = 7.696, df = 2, p = 0.0008417
- pairwise 7 vs 28: difference = -3.295, p = 0.1624, p_adj = 0.1624
- pairwise 7 vs 90: difference = -8.914, p = 0.0002281, p_adj = 0.0006843
- pairwise 28 vs 90: difference = -5.619, p = 0.01719, p_adj = 0.03438
- normality screen: skewness = -0.2853, excess kurtosis = -0.8137, passed = True (screen only, not a formal test)

### fig2 — scatter

- Pearson correlation: rho/r = 0.7075, p = 9.103e-15, n = 89
- Spearman rank correlation: rho/r = 0.672, p = 5.632e-13, n = 89
- OLS fit: y = 25.86 + 0.05865·x; R² = 0.5006; slope p = 9.103e-15

## 5. Reproducibility

- Commands: see `reproduce.sh` (probe → discover → profile → compute_stats → render → audit → assemble).
- All statistics are recomputed from the raw input rows; `audit_figure.py` re-runs preparation and statistics before comparing them with the drawn figure.
- Output files and sha256:

| file | bytes | sha256 |
|---|---:|---|
| `figure.svg` | - | - |
| `figure_data.csv` | - | - |
| `figure_caption.md` | - | - |
| `stats.json` | - | - |
| `correlation.svg` | - | - |
| `correlation_data.csv` | - | - |
| `correlation_caption.md` | - | - |
| `correlation_stats.json` | - | - |

(Exact hashes are recorded in `result.json` under `artifacts`.)

## 6. Quality checks

Audit: **PASS** — pass=29, warn=0, fail=0. See `figure_audit.md` for the check list and any warnings.

## 7. Uncertainty and limitations

- `fig1`: 2 of 91 rows excluded by logged rules — conclusions refer to the 89 included rows.
- `fig2`: 2 of 91 rows excluded by logged rules — conclusions refer to the 89 included rows.
- Synthetic demo case (not an official/hidden case).
- Local verification uses the bundled deterministic renderer (stdlib only); PNG previews use an embedded bitmap font, so non-ASCII glyphs appear only in the SVG. The vector SVG is the publication deliverable.
- The audit checks internal consistency (data ↔ statistics ↔ figure ↔ caption) and layout conventions; it cannot replace a domain reviewer's judgement of whether the chosen comparison answers the scientific question.

## 8. Outputs and contract

- `result.json`: case_id + every `output_contract` field (relative filenames) + artifacts/provenance/uncertainty.
- `figure_plan.json`: the exact figure specification used (data rules, encodings, style, export).
- `reproduce.sh`: exact command sequence.
