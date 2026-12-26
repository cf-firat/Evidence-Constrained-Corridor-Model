"""Trans-Mediterranean policy-neutral corridor screening model v3.0.
Run: python corridor_model_v3_policy.py --out TransMed_v3_results
Colab: !python /content/corridor_model_v3_policy.py --out /content/TransMed_v3_results
All rates are real, all monetary inputs constant euros (price year unverified).
Inputs inherited from existing v2 are scenario assumptions, not validated project data.
No hourly dispatch, AC/DC power-flow, adequacy or country intent scoring.
"""
from dataclasses import dataclass, replace
from pathlib import Path
import argparse, csv, math, json, itertools

H = 25                 # operating years AFTER commercial operation
T_PLAN = 5.0
RISK_PER_YEAR = 0.005   # assumed, not empirical
OPEX_RATE = 0.025
ETA_STORAGE = 1 - 0.40*(1-0.90)
COMMON_WACC = 0.08      # illustrative common baseline, sensitivity 6–10%
COMMON_D = (1.0, 1.2, 1.4)
PRICE = 100.0           # scenario offtake, not an observed contract
LIFE = dict(generation=27, storage=15, grid=40, hvdc=40, converter=30, development=25,
            pipeline=30, electrolyser=25)

@dataclass(frozen=True)
class Segment:
    name: str
    capex: float
    wacc: float
    life: int
    opex_rate: float = OPEX_RATE

@dataclass(frozen=True)
class Corridor:
    name: str
    mw: float
    cf: float
    eta: float
    segments: tuple
    delays: tuple

def make(name, mw, cf, eta, capex, shares, rates, delays):
    assert abs(sum(shares.values())-1)<1e-10
    return Corridor(name,mw,cf,eta,tuple(Segment(k,capex*v,rates[k],LIFE[k])
                    for k,v in shares.items()),delays)

def raw_corridors():
    br=dict(generation=.075,storage=.08,grid=.05,hvdc=.10,converter=.10,development=.08)
    return (
        make("Bypass P1",1000,.565,.906,4e9,
         dict(generation=.22,storage=.07,grid=.03,hvdc=.40,converter=.23,development=.05),br,(1.2,1.3,1.4)),
        make("Bypass P2",2000,.565,.906,6e9,
         dict(generation=.28,storage=.08,grid=.03,hvdc=.35,converter=.21,development=.05),br,(1.2,1.3,1.4)),
        make("GREGY",3000,.635,.930,10e9,
         dict(generation=.40,storage=.09,grid=.04,hvdc=.30,converter=.14,development=.03),
         dict(generation=.10,storage=.11,grid=.05,hvdc=.075,converter=.075,development=.08),(1.1,1.2,1.3)),
        make("Türkiye inclusion",2000,.600,.975,5.5e9,
         dict(generation=.45,storage=.12,grid=.20,hvdc=.03,converter=.07,pipeline=.10,development=.03),
         dict(generation=.07,storage=.08,grid=.085,hvdc=.10,converter=.085,pipeline=.09,development=.08),(1,1.1,1.2))
    )

def electricity_only(c):
    # Remove absolute pipeline CAPEX; do NOT redistribute its cost to other assets.
    return replace(c,segments=tuple(s for s in c.segments if s.name!="pipeline"))

def capex(c): return sum(s.capex for s in c.segments)
def blended(segs): return sum(s.capex*s.wacc for s in segs)/sum(s.capex for s in segs)
def annuity(r,n): return -math.expm1(-n*math.log1p(r))/r if r else float(n)
def drawdown_pv_factor(r,T):
    # Continuous uniform base CAPEX spent from t=0 to t=T at effective annual rate r.
    x=T*math.log1p(r)
    return -math.expm1(-x)/x if x else 1.0
def idc_factor(r,T): return drawdown_pv_factor(r,T)*(1+r)**T
def pv_factor(r,T): return (1+r)**(-T)

def asset_pv(s,r,T,horizon=H,salvage=True):
    # Initial project costs at financial close, then instantaneous overnight
    # replacement after each useful life; residual economic value at terminal date.
    initial=s.capex*drawdown_pv_factor(r,T)
    replacements=0.; last_age=horizon; last_cost=s.capex*idc_factor(r,T)
    for yr in range(s.life,horizon,s.life):
        replacements+=s.capex*pv_factor(r,T+yr)
        last_age=horizon-yr; last_cost=s.capex
    remaining=max(s.life-last_age,0)
    # Economic residual from remaining capital-recovery annuity, not market value.
    residual=last_cost*annuity(r,remaining)/annuity(r,s.life) if salvage and remaining else 0.
    return initial,replacements,residual*pv_factor(r,T+horizon)

def financial(segs,D,common_wacc=None,spread=0.,risk_per_year=RISK_PER_YEAR,
              additional_annual_cost=0.,salvage=True):
    assert D>=1 and spread>=0
    assert all(s.capex>0 and s.life>0 for s in segs)
    r0=blended(segs) if common_wacc is None else common_wacc
    T=T_PLAN*D; r=r0+spread+risk_per_year*(T-T_PLAN)
    assert r>=0
    cap=sum(s.capex for s in segs)
    init,repl,residual=map(sum,zip(*(asset_pv(s,r,T,salvage=salvage) for s in segs)))
    annual_opex=sum(s.capex*s.opex_rate for s in segs)
    pv_year=pv_factor(r,T)*annuity(r,H)
    pv_cost=init+repl-residual+(annual_opex+additional_annual_cost)*pv_year
    return dict(r_base=r0,r_effective=r,construction_years=T,capex_eur=cap,
                idc_eur=cap*(idc_factor(r,T)-1),pv_initial_eur=init,pv_replacement_eur=repl,
                pv_residual_eur=residual,annual_opex_eur=annual_opex,
                pv_cost_eur=pv_cost,pv_year_factor=pv_year,
                equivalent_annual_cost_eur=pv_cost/pv_year)

def electricity(c,D,common_wacc=None,spread=0.,risk_per_year=RISK_PER_YEAR,
                export_reliability=1.,technical_availability=1.,demand_utilisation=1.,
                border_mw=None,guarantee_fee_rate=0.,extra_grid_capex=0.,price=PRICE,
                salvage=True):
    assert all(0<=x<=1 for x in (export_reliability,technical_availability,demand_utilisation))
    assert border_mw is None or border_mw>=0
    assert guarantee_fee_rate>=0 and extra_grid_capex>=0
    assert all(s.name!="pipeline" for s in c.segments), "Electricity must exclude hydrogen infrastructure"
    segs=c.segments
    if extra_grid_capex:
        grid=next(s for s in segs if s.name=="grid")
        segs=tuple(replace(s,capex=s.capex+extra_grid_capex) if s.name=="grid" else s for s in segs)
    fee=sum(s.capex for s in segs)*guarantee_fee_rate
    f=financial(segs,D,common_wacc,spread,risk_per_year,fee,salvage)
    gross=c.mw*8760*c.cf; after_storage=gross*ETA_STORAGE; potential=after_storage*c.eta
    # border_mw is an illustrative receiving-end-equivalent upper limit.
    # Annual cap is optimistic: it does not resolve coincident hours, dispatch, or N-1.
    border_energy=potential if border_mw is None else min(potential,border_mw*8760)
    available=border_energy*technical_availability
    deliver=available*export_reliability*demand_utilisation
    pv_mwh=deliver*f["pv_year_factor"]
    cost=f["pv_cost_eur"]
    lcoe=cost/pv_mwh if pv_mwh>0 else math.inf
    return dict(corridor=c.name,D=D,common_base_wacc=common_wacc,
                risk_spread=spread,delay_premium_per_year=risk_per_year,
                gross_mwh=gross,storage_loss_mwh=gross-after_storage,
                transmission_loss_mwh=after_storage-potential,
                potential_mwh=potential,border_mw=border_mw,
                border_limited_mwh=border_energy,technical_availability=technical_availability,
                export_reliability=export_reliability,demand_utilisation=demand_utilisation,
                delivered_mwh=deliver,delivery_ratio=deliver/potential,
                guarantee_fee_rate=guarantee_fee_rate,guarantee_fee_eur_per_year=fee,
                extra_grid_capex_eur=extra_grid_capex,price_eur_mwh=price,
                lcoe_eur_mwh=lcoe,npv_eur=price*pv_mwh-cost,**f)

def legacy(c,D):
    # EXACT original screening formula for audit only, including original pipeline.
    r=blended(c.segments)+RISK_PER_YEAR*(D-1)*T_PLAN
    T=D*T_PLAN; mult=idc_factor(r,T)
    annual=sum(s.capex*mult/annuity(r,s.life) for s in c.segments)+OPEX_RATE*capex(c)
    return annual/(c.mw*8760*c.cf*ETA_STORAGE*c.eta)

def hydrogen_standalone(D=1.0,source_price=30.,aux_kwh_kg=3.,retention=.99,
                        retrofit_multiplier=1.,common_wacc=None,spread=0.):
    # Standalone PURCHASED electricity pathway: not co-dispatched with the electricity
    # corridor; scale set at 30% of original gross generation as a sizing assumption.
    # No generation/hydro pipeline CAPEX duplicated in electricity alternative.
    # Aux energy is counted as electricity use; retention is physical mass scenario.
    annual_input=2000*8760*.6*.30
    process_kwh=52.4; total_kwh=process_kwh+aux_kwh_kg
    h2_produced=annual_input*1000/total_kwh
    h2_delivered=h2_produced*retention
    el_mw=(h2_produced*process_kwh/1000)/4650
    segs=(Segment("electrolyser",el_mw*1000*1800,.078,25,.015),
          Segment("pipeline",550e6*retrofit_multiplier,.09,30,.025))
    f=financial(segs,D,common_wacc,spread,additional_annual_cost=annual_input*source_price)
    return dict(D=D,source_price_eur_mwh=source_price,process_kwh_kg=process_kwh,
                auxiliary_kwh_kg=aux_kwh_kg,mass_retention=retention,
                retrofit_multiplier=retrofit_multiplier,annual_purchased_mwh=annual_input,
                electrolyser_mw=el_mw,produced_kg=h2_produced,delivered_kg=h2_delivered,
                lcoh_eur_kg=f["pv_cost_eur"]/(h2_delivered*f["pv_year_factor"]),**f)

def write_csv(path,rows):
    rows=list(rows)
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        cols=list(dict.fromkeys(k for row in rows for k in row))
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(rows)

def run(out):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    raw=raw_corridors(); cs=tuple(map(electricity_only,raw)); tr=cs[-1]
    index={c.name:c for c in cs}
    audit=[]
    expected=(150.66,111.69,101.89,75.84)
    for c,e,old in zip(cs,expected,raw):
        v=legacy(old,old.delays[0]); assert abs(v-e)<.015,(c.name,v,e)
        corrected=legacy(c,c.delays[0])
        audit.append(dict(corridor=c.name,legacy_lcoe=v,legacy_reproduced=True,
                          legacy_electricity_boundary_corrected_lcoe=corrected,
                          revised_dcf_lcoe=electricity(c,c.delays[0])["lcoe_eur_mwh"],
                          removed_pipeline_capex_eur=capex(old)-capex(c)))
    write_csv(out/"00_legacy_reconciliation.csv",audit)
    params=[]
    for c in cs:
        for s in c.segments:
            params.append(dict(corridor=c.name,nominal_mw=c.mw,cf=c.cf,transmission_efficiency=c.eta,
                               total_capex_eur=capex(c),segment=s.name,segment_capex_eur=s.capex,
                               share=s.capex/capex(c),assigned_base_wacc=s.wacc,lifetime=s.life,
                               opex_rate=s.opex_rate,default_D=c.delays[0],moderate_D=c.delays[1],
                               severe_D=c.delays[2],blended_base_wacc=blended(c.segments)))
    write_csv(out/"01_electricity_parameters.csv",params)
    main=[]
    for c in cs:
        for label,d in zip(("default","moderate","severe"),c.delays):
            main.append(dict(analysis="A_reference",case=label,**electricity(c,d)))
        for d in COMMON_D:
            main.append(dict(analysis="B_equal_delay",case=f"D={d}",**electricity(c,d)))
            main.append(dict(analysis="C_equal_finance_delay",case=f"D={d}",**electricity(c,d,COMMON_WACC)))
    write_csv(out/"02_ABC_comparison.csv",main)
    common=[electricity(c,d,r) for c,d,r in itertools.product(cs,COMMON_D,(.06,.08,.10))]
    write_csv(out/"03_common_wacc_delay_sensitivity.csv",common)
    # Symmetric stresses across *all* corridors. Border fraction is relative to
    # potential annual delivery, not the physical transmission nameplate.
    stresses=[]
    for c,spread,q,bfrac,fee in itertools.product(cs,(0,.01,.02,.04),(.60,.75,.90,1.),(.50,.75,1.),(0,.005,.01)):
        p=electricity(c,1.2,COMMON_WACC)["potential_mwh"]
        stresses.append(dict(border_fraction_of_annual_potential=bfrac,
                            **electricity(c,1.2,COMMON_WACC,spread=spread,export_reliability=q,
                                          border_mw=p*bfrac/8760,guarantee_fee_rate=fee)))
    write_csv(out/"04_symmetric_policy_stress.csv",stresses)
    # Türkiye specific grid capacity and delivery thresholds: not current actual
    # transfer capacity values, all illustrative receiving-end annual upper bounds.
    trgrid=[electricity(tr,1.2,COMMON_WACC,spread=spread,export_reliability=q,border_mw=b,
                        extra_grid_capex=extra,guarantee_fee_rate=fee)
            for spread,q,b,extra,fee in itertools.product((0,.02,.04),(.6,.75,.9,1.),(250,500,1000,1500,2000),
                                                         (0,0.5e9,1e9),(0,.005))]
    write_csv(out/"05_Turkiye_grid_export_stress.csv",trgrid)
    thresholds=[]
    # Compare the candidate and competitor with explicitly stated reference
    # assumptions: full comparator delivery, matched base finance and delay.
    # required q may exceed 1 => no feasible export assurance alone.
    for candidate,competitor,d,r,spread,bfrac,fee in itertools.product(
            cs,cs,COMMON_D,(.06,.08,.10),(0,.01,.02,.04),(.50,.75,1.),(0,.005)):
        if candidate.name==competitor.name: continue
        comparator=electricity(competitor,d,r)
        potential=electricity(candidate,d,r)["potential_mwh"]
        candidate_full=electricity(candidate,d,r,spread=spread,border_mw=potential*bfrac/8760,
                                   guarantee_fee_rate=fee)
        q_req=candidate_full["lcoe_eur_mwh"]/comparator["lcoe_eur_mwh"]
        q_banking=candidate_full["lcoe_eur_mwh"]/PRICE
        annual_cost=candidate_full["equivalent_annual_cost_eur"]
        min_mwh=annual_cost/comparator["lcoe_eur_mwh"]
        thresholds.append(dict(candidate=candidate.name,comparator=competitor.name,D=d,
                               common_base_wacc=r,candidate_risk_spread=spread,border_fraction=bfrac,
                               guarantee_fee_rate=fee,comparator_lcoe=comparator["lcoe_eur_mwh"],
                               candidate_lcoe_at_full_export=candidate_full["lcoe_eur_mwh"],
                               required_export_reliability=q_req,feasible_vs_comparator=q_req<=1,
                               required_export_reliability_npv_nonnegative_at_100=q_banking,
                               minimum_delivery_mwh=min_mwh,
                               minimum_border_mw_at_full_export=min_mwh/8760))
    write_csv(out/"06_break_even_thresholds.csv",thresholds)
    # Policy package scenarios: no automatic benefit credited to guarantee fees.
    # They are hypothetical bundles, not statements about any country's behaviour.
    market=[]
    for c,(label,price,u,extraD) in itertools.product(cs,(
            ("high_electrification",110,1,0),("low_gas_price",85,.95,.05),
            ("stagnation_fragmentation",70,.8,.20))):
        market.append(dict(market=label,**electricity(c,c.delays[0]+extraD,
                                                    demand_utilisation=u,price=price)))
    write_csv(out/"07_market_NPV_scenarios.csv",market)
    h2=[hydrogen_standalone(D=d,source_price=p,aux_kwh_kg=a,retention=ret,retrofit_multiplier=m)
        for d,p,a,ret,m in itertools.product(COMMON_D,(30,50,70),(0,3,6),(.99,1.),(.75,1,1.5,2))]
    write_csv(out/"08_standalone_hydrogen_sensitivity.csv",h2)
    # Governance counterfactual, change finance OR delay separately, then both.
    c=cs[0]; lower=replace(c,segments=tuple(replace(s,wacc=.06) if s.name in ("hvdc","converter") else s for s in c.segments))
    govt=[dict(case=k,**electricity(a,d)) for k,a,d in (
        ("reference",c,1.2),("finance_only",lower,1.2),("delay_only",c,1.0),("finance_and_delay",lower,1.0))]
    write_csv(out/"09_governance_counterfactual.csv",govt)
    # Architectural COST vs RESOURCE confounding diagnostic: fixed 60% CF.
    diag=[electricity(replace(c,cf=.60),d,COMMON_WACC) for c,d in itertools.product(cs,COMMON_D)]
    write_csv(out/"10_equal_cf_diagnostic.csv",diag)
    # terminal value sensitivity; no actual end-of-horizon liquidation assumed.
    terminal=[dict(salvage=sv,**electricity(c,1.2,COMMON_WACC,salvage=sv)) for c,sv in itertools.product(cs,(True,False))]
    write_csv(out/"11_terminal_value_sensitivity.csv",terminal)
    tests(cs,main)
    config=dict(operating_horizon=H,planned_duration=T_PLAN,delay_premium_per_year=RISK_PER_YEAR,
                default_common_wacc=COMMON_WACC,common_D=COMMON_D,opex_rate=OPEX_RATE,
                storage_routed_fraction=.4,storage_round_trip_efficiency=.9,
                reference_price=PRICE,price_year="not established in inherited inputs",
                interpretation="Deterministic screening; no empirically calibrated probabilities; no hourly adequacy or congestion model.")
    (out/"config.json").write_text(json.dumps(config,indent=2),encoding="utf-8")
    try:
        plot(out,main,cs)
    except ImportError:
        print("Matplotlib unavailable; CSV outputs still complete.")
    print("PASS: legacy values reproduced; energy/cost/NPV monotonicity and boundary checks.")
    for row in audit:
        print(row)
    print("Outputs:",out.resolve())

def tests(cs,main):
    assert len(main)==36
    for c in cs:
        assert all(s.name!="pipeline" for s in c.segments)
        x=electricity(c,1.2,.08)
        assert abs(x["gross_mwh"]-x["storage_loss_mwh"]-x["transmission_loss_mwh"]-x["potential_mwh"])<1e-6
        assert x["potential_mwh"] <= x["gross_mwh"]
        assert abs(electricity(c,1.2,.08,price=x["lcoe_eur_mwh"])["npv_eur"])<1e-3
        assert electricity(c,1.4,.08)["lcoe_eur_mwh"]>x["lcoe_eur_mwh"]
        assert electricity(c,1.2,.10)["lcoe_eur_mwh"]>x["lcoe_eur_mwh"]
        assert electricity(c,1.2,.08,spread=.02)["lcoe_eur_mwh"]>x["lcoe_eur_mwh"]
        assert abs(electricity(c,1.2,.08,export_reliability=.75)["lcoe_eur_mwh"]-x["lcoe_eur_mwh"]/.75)<1e-8
        assert electricity(c,1.2,.08,border_mw=0)["delivered_mwh"]==0
        assert electricity(c,1.2,.08,guarantee_fee_rate=.01)["lcoe_eur_mwh"]>x["lcoe_eur_mwh"]
        assert electricity(c,1.2,.08,salvage=False)["lcoe_eur_mwh"]>x["lcoe_eur_mwh"]
        assert abs(x["r_effective"]-.085)<1e-10
    # fraction-of-year, zero-rate and IDC checks
    assert drawdown_pv_factor(0,5)==1
    assert abs(idc_factor(.08,5)*pv_factor(.08,5)-drawdown_pv_factor(.08,5))<1e-12
    assert hydrogen_standalone(aux_kwh_kg=6)["delivered_kg"]<hydrogen_standalone(aux_kwh_kg=0)["delivered_kg"]
    assert hydrogen_standalone(retrofit_multiplier=2)["lcoh_eur_kg"]>hydrogen_standalone(retrofit_multiplier=1)["lcoh_eur_kg"]

def plot(out,main,cs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,"savefig.dpi":220})
    colors=("#AA6B3E","#D49C66","#527EA7","#187A75")
    fig,axs=plt.subplots(1,3,figsize=(13,4.5),sharey=True,layout="constrained")
    for ax,key,title in zip(axs,("A_reference","B_equal_delay","C_equal_finance_delay"),
                           ("A | Corridor-specific","B | Common delay","C | Common base WACC (8%) and delay")):
        for c,clr in zip(cs,colors):
            rs=[r for r in main if r["analysis"]==key and r["corridor"]==c.name]
            ax.plot(range(3),[r["lcoe_eur_mwh"] for r in rs],marker="o",label=c.name,color=clr,linewidth=2)
        ax.set_xticks(range(3),["Default","Moderate","Severe"] if key=="A_reference" else ["1.0","1.2","1.4"])
        ax.set_title(title); ax.grid(axis="y",alpha=.25); ax.set_xlabel("Scenario" if key=="A_reference" else "Geopolitical delay factor")
    axs[0].set_ylabel("Delivered electricity cost (€/MWh)")
    axs[-1].legend(loc="upper left",fontsize=8)
    fig.savefig(out/"Fig_ABC_comparison.png"); plt.close(fig)
    tr=cs[-1]; gregy=cs[2]
    fig,ax=plt.subplots(figsize=(7.5,5),layout="constrained")
    q=[i/100 for i in range(50,101)]
    for spread,clr in zip((0,.01,.02,.04),colors):
        ax.plot(q,[electricity(tr,1.2,.08,spread=spread,export_reliability=x)["lcoe_eur_mwh"] for x in q],
                color=clr,label=f"Türkiye: +{spread*100:.0f} pp spread",linewidth=2)
    ax.axhline(electricity(gregy,1.2,.08)["lcoe_eur_mwh"],color="#262626",linestyle="--",label="GREGY: full export, common WACC/delay")
    ax.xaxis.set_major_formatter(PercentFormatter(1));ax.set_xlabel("Retained export delivery share");ax.set_ylabel("Delivered electricity cost (€/MWh)")
    ax.grid(alpha=.25);ax.legend(fontsize=8);fig.savefig(out/"Fig_export_risk_thresholds.png");plt.close(fig)
    fig,ax=plt.subplots(figsize=(7.5,5),layout="constrained")
    for q,clr in zip((.6,.75,.9,1),colors):
        b=[250,500,750,1000,1250,1500,1750,2000]
        ax.plot(b,[electricity(tr,1.2,.08,export_reliability=q,border_mw=x)["lcoe_eur_mwh"] for x in b],
                marker="o",color=clr,label=f"Retained exports {q:.0%}")
    ax.axhline(electricity(gregy,1.2,.08)["lcoe_eur_mwh"],color="#262626",linestyle="--",label="GREGY reference")
    ax.set_xlabel("Illustrative receiving-end transfer ceiling (MW)");ax.set_ylabel("Delivered electricity cost (€/MWh)")
    ax.grid(alpha=.25);ax.legend(fontsize=8);fig.savefig(out/"Fig_grid_export_ceiling.png");plt.close(fig)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",default="TransMed_v3_results")
    run(parser.parse_args().out)
