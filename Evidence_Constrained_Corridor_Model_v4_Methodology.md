# Evidence-Constrained Corridor Model v4.0
**Technical methodology and results | 25 December 2026**

## Purpose, boundaries and provenance
The model is a conditional policy-screening tool for three corridor archetypes (four size configurations: GSI-inspired P1 and P2, GREGY-inspired, Türkiye-inclusive). It does not predict government intentions, project construction success or actual exports. Electricity-only boundary; hydrogen is excluded rather than treating speculative pipeline retrofit as part of electricity cost. Actual projects have narrower asset boundaries than these system-wide designs. P2 is a scale scenario, not an approved GSI expansion. GREGY and GSI ratings are documented project specifications, not operating transfer capacities. All CAPEX, OPEX, asset life, losses and financing in the inherited v3 kernel remain scenario assumptions with unverified common price year. No claim of bankability.

Source inputs: user’s Google Drive folder Evidence_Audit/Corridor_Infrastructure_and_Institutional_Evidence_Audit, complete daily NTC table and source interval table, 30-item evidence ledger, v3 break-even CSV (all copied as snapshots). v3 Python source in the accompanying audit folder matches the audited Library file by SHA-256 `7a8d648643c9b873740ae767e10fae05edf4b5d75c2e580a6dbeacfbf4b40582` (verified against Google Drive metadata). The independent interval expansion verifies every GR/BG daily observation from Jan 1 to Sep 30, 2026 (273 days). Dates outside the common complete window are not used. Source URLs and caveats are in evidence_ledger.csv and the input audit report. No new factual claims beyond that audit.

## Mathematical specification

1. Source generation (MW): for reference annual energy E0 = 8760 P_nom u, set wind and PV nominal generation capacities as P_w = E0 f_w/(8760 CF_w), P_s = E0 (1-f_w)/(8760 CF_s). Here u is v3 gross utilisation proxy, not plant CF. Reference CF_w=0.34 (IRENA Turkish new onshore wind benchmark, applied as common stylised input), CF_s=0.20, f_w=0.50 (illustrative energy share). Use bounded normalized synthetic wind and solar profiles g_w(t), g_s(t) with sample means equal to target CFs; they are common to all archetypes, not actual meteorology. An alternative flat gross-output case and a perfect temporal pooling upper envelope are supplied. No explicit SOC storage dispatch; the v3 storage-energy haircut remains (0.96). The synthetic profile must not be called an observed dispatch trace.

2. Receiving-border potential (MW): P_pot(t)=eta_trans eta_storage [P_w g_w(t)+P_s g_s(t)]. Capacity B(t) is nominal rating for hypothetical design configurations, actual published daily arithmetic NTC for Türkiye-current, or NTC arithmetic + planned incremental 600 MW for the hypothetical future GR project. The latter is not a verified simultaneous future NTC. All profiles are 6,552 hours; the published daily values are assumed constant over each day (24 hours). NTC is not an allocated right; usable scenario capacity B_eff(t) = B(t) s r, where s is simultaneous-access derating and r is capacity-rights fraction. Neither is estimated from observed flows. Destination is receiving border, not firm delivery to downstream EU load.

3. Time-step transfer (MWh): E_clip = sum_t min(P_pot(t),B_eff(t)) Delta t, Delta t = 1 h. Perfect-pooling bound E_upper = min(sum_t P_pot(t) Delta t, sum_t B_eff(t) Delta t). This bound would require ideal temporal reallocation and is not physically dispatchable by assumption. Delivered energy E_del = E_clip a q d, where a = technical-retention stress, q = conditional institutional/export-obligation retention stress, d = demand-utilisation stress. Sequential bookkeeping separates technical, institutional and demand shortfalls without interpreting those factors as statistically independent probabilities. No q is inferred from NTC. Annual-equivalent scenario E_ann = E_del * 8760/6552, explicitly a conditional repetition of the modelled window, NOT observed annual exports. No claims about power-system reliability, N-1 or secure simultaneous transfer.

4. Cost: the validated v3 financial kernel retains 25 operating years, uniform construction drawdown, component replacement/residual economic value, and annual OPEX at 2.5% of overnight component CAPEX. Effective real discount rate r = common base WACC + spread + delay premium per extra construction year. v4 main case uses 8% common real WACC, D=1.2 (six-year construction) and zero mechanical delay premium; v3 reconciliation retains its 0.5 percentage point/extra year adder. Delay and WACC stresses are separately varied; no estimated relationship. Generation CAPEX is imputed per MW from v3 reference hybrid sizing—not independently costed. Alternative CF/energy shares resize generation while maintaining target gross energy and vary that imputed unit cost. Extra grid CAPEX is scenario-only, not estimated from the planned line. Guarantee fee is an illustrative annual fraction of full overnight CAPEX, not an insurance quote; fee and q are independent scenario knobs. LCOE = equivalent annual discounted cost / E_ann. The project resource/gross cost includes modelled assurance cost; sponsor LCOE deducts grant at financial close as a transfer (not actual drawdown or economic cost reduction). Common hypothetical grant fractions and a separate scope-conditional GSI EUR 657m grant bookkeeping case; GREGY final-study grant is not treated as construction funding. No definitive comparison of sponsor costs.

5. Target-equivalent service sensitivity: fixed target E_target = 5/7.5/10 TWh/year equivalent; unmet volume = max(0,E_target - E_ann). Hypothetical backfill price 100/150/250 EUR/MWh, no surplus credit. Cost = (full corridor annual equivalent cost + price * shortfall)/E_target. This is a deliberately transparent energy-procurement stress, not assured backup supply or firm power equivalence. Larger projects may appear expensive on a smaller target because full capital cost is charged and surplus ignored; report physical shortfall alongside cost. No backup market or time-resolved adequacy model.

## Decision scenarios
- T0: alternatives at design rating, none assumed operational.
- T1: Türkiye full hypothetical 2 GW project, constrained by observed publication arithmetic, no extra investment or assurance costs. This is not current national export LCOE.
- T2: add planned +600 MW GR capacity increment to published daily arithmetic. Report no extra cost (optimistic) and illustrative +EUR 500m cost stress; no claim of actual entire project cost or simultaneously feasible transfer.
- T3: assumed constant 1.5 GW receiving-border ceiling, +EUR 500m grid CAPEX, 0.5% annual CAPEX assurance fee, q=95%, no added finance spread, rights and simultaneous factors =1. Not a guarantee or forecast.
- T4: same nominal future ceiling and cost/fee as T3, q=75%, availability=90%, rights=80%, simultaneous factor=90%, +200 bp WACC spread. Stress bundle, not prediction of Turkish conduct. Matched assurance/adverse cases apply 75% of design rating and identical relative grid cost (10.101% of overnight CAPEX), fee, retention, rights and finance stress to all four configurations.
- Fully symmetric design sensitivities cover D, base WACC, incremental WACC, transfer-rating fractions, retention, flat/variable profiles and separate assurance scenarios for all designs.

## Reproduced results
Run completed successfully. Reference v3 values reproduced to absolute difference under 6e-14 EUR/MWh for all four configurations when restoring the v3 0.5 percentage-point/year delay premium and assuming unrestricted perfect pooling. Source NTC: 185.1648 MW arithmetic average, 1.2132 TWh arithmetic integral for the 273-day window; not actual exports.

Common 8% real WACC, D=1.2, zero premium and variable synthetic profile:

| Design rating configuration | Conditional TWh/year equivalent | LCOE EUR/MWh |
|---|---:|---:|
| GSI-inspired P1 | 4.286 | 129.06 |
| Bypass P2 scale scenario | 8.571 | 97.36 |
| GREGY-inspired | 14.493 | 96.53 |
| Türkiye inclusive | 9.594 | 73.30 |

Different scales and underlying CAPEX assumptions mean this is not a project ranking. Türkiye full hypothetical 2 GW project, with actual publication-constrained T1, cannot be compared to national electricity generation costs:

| Türkiye scenario (variable profile) | 273-day modelled delivery TWh | Conditional annual equivalent TWh | LCOE EUR/MWh |
|---|---:|---:|---:|
| T1 | 1.2124 | 1.6210 | 433.81 |
| T2 optimistic | 4.5248 | 6.0496 | 116.24 |
| T2 +0.5bn cost | 4.5248 | 6.0496 | 127.11 |
| T3 | 6.1136 | 8.1738 | 97.41 |
| T4 | 3.6733 | 4.9111 | 195.54 |

T3 approximately matches unstressed GREGY (97.41 vs 96.53 EUR/MWh), but is slightly higher under the stated assumptions. Matched-assurance LCOEs P1/P2/GREGY/TR = 165.73/124.94/128.79/97.41; matched adverse = 330.80/249.01/259.61/195.54. These illustrate the importance of symmetric comparison and are not probabilities or a policy endorsement.

Break-even against unstressed GREGY under the variable profile and no extra grid/fee, for TR: 0 bp, q=100% -> 1082.49 MW constant cap; 0 bp, q=90% -> 1324.28 MW; +200 bp, q=100% -> 1584.43 MW; +200 bp/q=90% or +400 bp/q=100% infeasible within nominal 2 GW for this profile. The variable profile thresholds exceed mean energy-equivalent requirements because hourly coincidence matters. This is a synthetic timing test, not validated hourly grid adequacy.

Matched energy target example (7.5 TWh/year equivalent, 150 EUR/MWh backfill, no surplus credit): T1 shortfall 5.879 TWh, cost 211.34 EUR/MWh; T2 cost stress shortfall 1.450 TWh, cost 131.54; T3 meets energy target, cost 106.17; T4 shortfall 2.589 TWh, cost 179.82. No delivery guarantee can be inferred. The target design is an analysis choice, not a contractual requirement.

## Evidence gaps and gate before publication
Replace synthetic generation and storage haircut with hourly site-specific resource, generation/storage sizing and dispatch; verify simultaneous allocated cross-border capacity, direction, onshore and onward European constraints, N-1, technical availability, actual supply obligations and delivery records with curtailment cause codes; verify common price year, system-wide CAPEX scope, eligible grant timing, financing and regulatory tariff contracts. A country score is deliberately absent. A political commitment should be tested via measurable enforceability and delivery evidence, not presumed intention. The outputs support conditional Section 4 results only; do not present them as project engineering forecasts.

## Reproduction
Python 3 with numpy and matplotlib. In Colab mount Google Drive, then run:
```python
from google.colab import drive
drive.mount('/content/drive')
from pathlib import Path
import subprocess, sys
base = Path('/content/drive/MyDrive/Makaleler/Makale-Trans-Mediterranean Green Bridge/Evidence_Audit')
subprocess.run([sys.executable, str(base/'Model_v4'/'corridor_model_v4_evidence.py'),
    '--audit-dir', str(base/'Corridor_Infrastructure_and_Institutional_Evidence_Audit'),
    '--out', str(base/'Model_v4'/'TransMed_v4_evidence_results')], check=True)
```
Or unpack the supplied archive and run `python corridor_model_v4_evidence.py --audit-dir inputs --out results`.
The source snapshots and result checks are included. Outputs 00–14 (14 CSV + one JSON), four figures, and the methodology file are generated/provided.
