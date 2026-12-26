# Eastern Mediterranean Electricity Corridors — reproducibility package

**Model:** Evidence-Constrained Corridor Model v4.0  
**Associated manuscript:** Eastern Mediterranean Electricity Corridors: Techno-Economic Competitiveness, Institutional Credibility and Conditions for Türkiye’s Participation  
**Author:** Coskun Firat, Energy Institute, Istanbul Technical University, Türkiye (ORCID 0000-0002-2853-8940)  
**Package date:** 26 December 2026  
**Release status:** private staging for author review; not yet licensed or deposited. See RELEASE_REVIEW.md.

## Scope

The archive reproduces the scenario-based electricity corridor screening model used for the manuscript. It contains the exact v4 code and numerical snapshots, source evidence and processing script, tables and figures. All corridors are stylised scenarios, not actual project engineering designs. The model is deterministic and uses synthetic hourly renewable profiles and a common January–September 2026 (273-day) directional NTC publication window. The annual-equivalent model outputs are conditional extrapolations, not observed exports. The geopolitical schedule factor D is an assumed schedule multiplier, institutional q is an assumed retention share, and financing spread is varied separately in the central analysis; none is an empirical estimate of national intentions, reliability or financing conditions. No hourly operational network model or bankability assessment is implied.

## Reproduce the results

Extract the ZIP to a writable folder. Open a terminal in the extracted package root. Tested with Python 3.12.16, NumPy 2.3.5 and Matplotlib 3.10.8. No live data downloads, credentials, Colab or Google Drive access are required once the inputs are available.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python verify_archive.py --manifest
python corridor_model_v4_evidence.py --audit-dir inputs --out reproduced_results
python verify_archive.py --results reproduced_results
```

The explicit path arguments override the original Colab defaults. Do not overwrite the archived results. All computations use standard Python, NumPy and Matplotlib. Exact binary agreement is expected in the tested environment. Different platform/library/font builds can change PNG rendering; the verification script reports PNG matches separately and uses numeric tolerance for CSV output if exact bytes differ. JSON provenance should match exactly as parsed. Do not interpret a matching rerun as independent empirical validation.

To independently regenerate the daily NTC series from the interval transcription, copy the script and interval CSV into a separate working directory before running the original preprocessing script (it writes beside itself).

```bash
mkdir ntc_rebuild
cp inputs/recompute_ntc.py inputs/ntc_2026_TEIAS_intervals.csv ntc_rebuild/
python ntc_rebuild/recompute_ntc.py
```

Compare the generated daily and summary files with the snapshots in inputs/. The main script also independently expands the interval transcription and asserts entry-by-entry agreement with the daily series. Use the original snapshots for the model to retain exact provenance hashes.

## Archive inventory

- `corridor_model_v4_evidence.py`: exact model for the paper.
- `Evidence_Constrained_Corridor_Model_v4_Methodology.md`: detailed mathematical specification, assumptions and limitations.
- `inputs/Corridor_Infrastructure_and_Institutional_Evidence_Audit.md`: original infrastructure and institutional audit with source URLs and interpretation limits.
- `inputs/evidence_ledger.csv`: 30-row evidence-class and parameter ledger; source URLs, retrieval dates and bounds.
- `inputs/ntc_2026_TEIAS_intervals.csv`: numerical transcription of TEİAŞ directional NTC tables, including intervals outside the common analysis window when transcribed; third-party source reuse review required.
- `inputs/ntc_2026_daily_JanSep.csv`: expanded 273-day common-window series, MW; arithmetic sum is not guaranteed simultaneous transfer.
- `inputs/ntc_2026_summary_JanSep.csv`: window minimum, maximum, mean and capacity-time integral; not delivered MWh.
- `inputs/recompute_ntc.py`: original interval-to-daily and summary preprocessing.
- `inputs/corridor_model_v3_policy.py`, `inputs/v3_break_even_recomputed.csv`: legacy reference for v3 reconciliation; not a second central model.
- `results/`: archived model output files, described below.
- `requirements.txt`, `verify_archive.py`, `SHA256SUMS.txt`: execution and integrity checks.
- `REPRODUCTION_REPORT.txt`: standalone rerun result and tested environment.
- `ZENODO_METADATA_DRAFT.md`, `RELEASE_REVIEW.md`: author-review items for the deposit.

### Numerical outputs

| File | Contents |
|---|---|
| 00_NTC_window_validation.csv | Directional NTC and arithmetic-sum checks |
| 01_v3_reconciliation.csv | Legacy financial kernel reconciliation |
| 02_matched_design_comparison.csv | 12 cases: 4 configurations × 3 profiles |
| 03_symmetric_risk_matrix.csv | 2,592 stress evaluations across 648 common combinations |
| 04_policy_scenarios.csv | 40 policy/design evaluations |
| 05_symmetric_assurance_stress.csv | 576 institutional/assurance stress evaluations |
| 06_TR_break_even_thresholds.csv | 486 conditional break-even cases |
| 07_TR_NTC_access_sensitivity.csv | 162 transfer access cases |
| 08_resource_sizing_sensitivity.csv | 108 resource/sizing cases |
| 09_grant_scope_sensitivity.csv | 13 grant-scope cases |
| 10_model_parameters.csv | Core parameter snapshot |
| 11_evidence_ledger_snapshot.csv | Evidence ledger snapshot written with results |
| 12_delay_finance_independence.csv | Independent schedule and financing sensitivity |
| 13_validation_and_provenance.json | Assertions, source hashes, row counts, limits |
| 14_equal_energy_service_sensitivity.csv | 153 equal-energy service/backfill scenarios |

### Figure crosswalk

Original output filenames are retained for exact reproducibility; the manuscript orders the figures differently.

| Manuscript | Archived PNG |
|---|---|
| Figure 1 | Fig2_matched_design_LCOE.png |
| Figure 2 | Fig1_NTC_envelopes.png |
| Figure 3 | Fig3_TR_policy_scenarios.png |
| Figure 4 | Fig4_TR_break_even.png |

## Source attribution and reuse

The primary NTC sources are TEİAŞ (Greece: https://www.teias.gov.tr/yunanistan; Bulgaria: https://www.teias.gov.tr/bulgaristan), retrieved 25 December 2026 per the evidence audit. Other evidence sources are cited in the ledger and audit report. No full source reports or third-party PDF copies are bundled. Public accessibility does not itself establish authorization to redistribute; see the separate release review before depositing.

## Citation

Firat, C. (2026). Evidence-Constrained Corridor Model v4.0: code, input data and reproducibility materials for Eastern Mediterranean Electricity Corridors. Zenodo. DOI to be assigned upon deposit.

The article is not included in this package. Repository DOI, article DOI and final publication date should be added when available.
