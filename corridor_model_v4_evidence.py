"""Evidence-Constrained Corridor Model v4.0 — conditional screening, not feasibility.
Standalone model based on v3 financial kernel; requires numpy and matplotlib.
Run: python corridor_model_v4_evidence.py --audit-dir PATH --out PATH
Read the companion methodology report for source status and limitations.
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

# ===== v4.0 evidence-constrained model =====
import datetime as dt
import hashlib
import numpy as np
from functools import lru_cache

DAYS = 273
WINDOW_H = DAYS * 24
ANNUAL_SCALE = 8760 / WINDOW_H  # conditional repeat of the modelled window, NOT observed annual data
BASE_WIND_CF = .34            # IRENA Turkish new onshore wind 2024 benchmark, used here as COMMON stylised input
BASE_PV_CF = .20              # illustrative, not measured anywhere
WIND_SHARE = .50              # fraction of target gross energy, not installed capacity
PLANNED_GR_INCREMENT = 600.   # IPTO information document (Aug 2026); planned, not existing
BASE_DIR = Path('/content/drive/MyDrive/Makaleler/Makale-Trans-Mediterranean Green Bridge/Evidence_Audit')
DEFAULT_AUDIT = BASE_DIR / 'Corridor_Infrastructure_and_Institutional_Evidence_Audit'
DEFAULT_OUT = BASE_DIR / 'Model_v4' / 'TransMed_v4_evidence_results'
BASE = dict(D=1.2, common_wacc=.08, spread=0., delay_premium=0., q=1., availability=1.,
            demand=1., simultaneous=1., rights=1., fee=0., extra_grid=0., grant=0.,
            profile='flat', wind_cf=BASE_WIND_CF, pv_cf=BASE_PV_CF,
            wind_share=WIND_SHARE, unit_cost_factor=1.)
# Main analysis has no mechanically added WACC/delay premium; v3 explicit reconciliation retains it.

def csv_write(path, rows):
    rows=list(rows)
    if not rows: return
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader();w.writerows(rows)

def read_evidence(audit):
    audit=Path(audit); names=['ntc_2026_daily_JanSep.csv','ntc_2026_TEIAS_intervals.csv','evidence_ledger.csv','v3_break_even_recomputed.csv']
    for n in names:
        if not (audit/n).is_file(): raise FileNotFoundError(audit/n)
    with (audit/names[0]).open(encoding='utf-8-sig',newline='') as f:
        daily=list(csv.DictReader(f))
    dates=[dt.date.fromisoformat(r['date']) for r in daily]
    expected=[dt.date(2026,1,1)+dt.timedelta(days=i) for i in range(DAYS)]
    assert dates==expected, 'Need exactly the complete ordered 2026 Jan-Sep window'
    gr=np.array([float(r['TR_to_GR_export_NTC_MW']) for r in daily])
    bg=np.array([float(r['TR_to_BG_export_NTC_MW']) for r in daily])
    reported=np.array([float(r['arithmetic_sum_MW']) for r in daily])
    assert np.all(gr>=0) and np.all(bg>=0) and np.allclose(gr+bg,reported)
    # Independent expansion from TEIAS intervals, ignoring months outside common window.
    raw={}
    with (audit/names[1]).open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            m=int(r['month'])
            if m>9: continue
            for part in r['days'].split('/'):
                ends=list(map(int,part.split('-')))
                for day in range(ends[0],ends[-1]+1):
                    key=(r['border'],dt.date(2026,m,day))
                    assert key not in raw, f'Duplicate date: {key}'
                    raw[key]=float(r['export_mw'])
    assert len(raw)==2*DAYS
    assert np.allclose(gr,[raw['GR',d] for d in dates]) and np.allclose(bg,[raw['BG',d] for d in dates])
    with (audit/names[2]).open(encoding='utf-8-sig',newline='') as f: ledger=list(csv.DictReader(f))
    assert len(ledger)==30, 'Evidence ledger changed; review before use'
    return dates,gr,bg,ledger,{n:hashlib.sha256((audit/n).read_bytes()).hexdigest() for n in names}

def capacity(gr,bg,kind,rating,future_mw=None):
    """Border publication arithmetic, not secure simultaneous rights.
    Constant cap cases are assumed receiving-border ceilings, not operating data."""
    if kind=='existing':
        return np.repeat(gr+bg,24)
    if kind=='planned_increment':
        return np.repeat(gr+bg+PLANNED_GR_INCREMENT,24)
    if kind=='rating':
        return np.full(WINDOW_H,float(rating))
    if kind=='future':
        if future_mw is None: raise ValueError('future_mw required')
        return np.full(WINDOW_H,float(future_mw))
    raise ValueError(kind)

def normalise_cf(raw,target):
    """Nonnegative bounded synthetic profile with exact sample CF, not measured weather."""
    if not (0<target<1): raise ValueError('CF must lie in (0,1)')
    raw=np.maximum(raw,0)
    if target>=np.mean(raw>0): raise ValueError('Target CF infeasible for profile daylight support')
    lo,hi=0.,1.
    while np.minimum(raw*hi,1).mean()<target: hi*=2
    for _ in range(60):
        mid=(lo+hi)/2
        if np.minimum(raw*mid,1).mean()<target: lo=mid
        else: hi=mid
    ans=np.minimum(raw*(lo+hi)/2,1)
    assert abs(ans.mean()-target)<1e-10 and np.max(ans)<=1.
    return ans

@lru_cache(maxsize=24)
def profiles(wind_cf,pv_cf):
    h=np.arange(WINDOW_H)
    d=h//24; hour=h%24 + .5
    # Common synthetic resource shape, no country-specific weather inferred.
    wind_raw=.6+.20*np.sin(2*np.pi*h/(24*5.3))+.15*np.sin(2*np.pi*d/34)+.10*np.cos(2*np.pi*hour/24)
    daylength=12+2.0*np.sin(2*np.pi*(d-80)/365)
    daylight=np.maximum(0,np.cos(np.pi*(hour-12)/daylength))
    daylight=np.where(abs(hour-12)<daylength/2,daylight,0)
    cloud=.85+.12*np.sin(2*np.pi*d/9.2)
    return normalise_cf(wind_raw,wind_cf),normalise_cf(daylight*cloud,pv_cf)

def resource(c,wind_cf,pv_cf,wind_share,profile,unit_cost_factor=1.):
    """Size generation separately from cable rating, from annual energy target.
    CFs are illustrative; v3 generation CAPEX imputed per MW of this reference sizing.
    Default alternative CFs resize generation to retain energy target.
    No dispatch storage model: common v3 energy haircut only."""
    assert 0<=wind_share<=1 and unit_cost_factor>0
    target_mwh=c.mw*8760*c.cf
    w_mw=target_mwh*wind_share/(8760*wind_cf)
    p_mw=target_mwh*(1-wind_share)/(8760*pv_cf)
    ref_mw=target_mwh/8760*(WIND_SHARE/BASE_WIND_CF+(1-WIND_SHARE)/BASE_PV_CF)
    # Reference cost is inherited, not external per-MW estimate.
    old=next(s for s in c.segments if s.name=='generation')
    implied_unit=old.capex/ref_mw
    new_gen=(w_mw+p_mw)*implied_unit*unit_cost_factor
    segs=tuple(replace(s,capex=new_gen) if s.name=='generation' else s for s in c.segments)
    if profile=='flat':
        gross=np.full(WINDOW_H,w_mw*wind_cf+p_mw*pv_cf)
    elif profile=='variable':
        w,p=profiles(wind_cf,pv_cf); gross=w_mw*w+p_mw*p
    elif profile=='perfect_pool':
        # Perfect unconstrained reallocation is handled at energy level, not an hourly dispatch.
        gross=np.full(WINDOW_H,w_mw*wind_cf+p_mw*pv_cf)
    else: raise ValueError(profile)
    assert abs(gross.sum()*ANNUAL_SCALE-target_mwh)<1e-5
    return gross,segs,w_mw,p_mw,implied_unit

def evaluate(c,cap,**kw):
    p=BASE|kw
    for k in ('q','availability','demand','simultaneous','rights'):
        if not 0<=p[k]<=1: raise ValueError(k)
    gross,segs,wind_mw,pv_mw,unit=resource(c,p['wind_cf'],p['pv_cf'],p['wind_share'],p['profile'],p['unit_cost_factor'])
    if p['extra_grid']:
        segs=tuple(replace(s,capex=s.capex+p['extra_grid']) if s.name=='grid' else s for s in segs)
    # Convention: model energy at receiving border after v3 loss haircut; NTC is not an onward EU delivery right.
    storage=gross*ETA_STORAGE
    potential=storage*c.eta
    cap=np.asarray(cap,dtype=float); assert cap.shape==(WINDOW_H,) and np.all(cap>=0)
    usable=cap*p['simultaneous']*p['rights']
    ideal=min(potential.sum(),usable.sum())  # optimistic perfect temporal pooling envelope
    clipped=ideal if p['profile']=='perfect_pool' else np.minimum(potential,usable).sum()
    # Multiplicative conditional retention, not independent observed outage probabilities.
    available=clipped*p['availability']; contracted=available*p['q']; delivered=contracted*p['demand']
    assert -1e-7<=delivered<=clipped+1e-6<=ideal+2e-6<=potential.sum()+3e-6
    assert abs((gross.sum()-storage.sum())+(storage.sum()-potential.sum())+
               (potential.sum()-clipped)+(clipped-available)+(available-contracted)+(contracted-delivered)+delivered-gross.sum())<1e-5
    gross_total=sum(s.capex for s in segs)
    f=financial(segs,p['D'],p['common_wacc'],p['spread'],p['delay_premium'],gross_total*p['fee'])
    # Resource cost (gross capex including explicitly modelled assurance fee) vs sponsor cost,
    # grant assumed a financial-close transfer with no effect on true resource requirement.
    # No observed grant is used in main rankings.
    assert 0<=p['grant']<f['pv_cost_eur']
    ea=f['equivalent_annual_cost_eur']; sponsor_ea=(f['pv_cost_eur']-p['grant'])/f['pv_year_factor']
    annual=delivered*ANNUAL_SCALE
    return dict(corridor=c.name,nominal_corridor_MW=c.mw,gross_utilisation_proxy=c.cf,
        **p,wind_generation_MW=wind_mw,pv_generation_MW=pv_mw,total_generation_MW=wind_mw+pv_mw,
        imputed_generation_unit_EUR_per_MW=unit,initial_CAPEX_EUR=gross_total,
        generation_CAPEX_EUR=next(s.capex for s in segs if s.name=='generation'),
        window_hours=WINDOW_H,publication_or_scenario_ceiling_mean_MW=float(cap.mean()),
        allocated_ceiling_mean_MW=float(usable.mean()),window_capacity_envelope_MWh=float(usable.sum()),
        window_gross_MWh=float(gross.sum()),window_storage_loss_MWh=float((gross-storage).sum()),
        window_transmission_loss_MWh=float((storage-potential).sum()),window_potential_MWh=float(potential.sum()),
        window_perfect_pool_envelope_MWh=float(ideal),window_transfer_clipped_MWh=float(clipped),
        window_transfer_shortfall_MWh=float(potential.sum()-clipped),window_technical_shortfall_MWh=float(clipped-available),
        window_institutional_shortfall_MWh=float(available-contracted),window_demand_shortfall_MWh=float(contracted-delivered),
        window_delivered_MWh=float(delivered),conditional_annual_equivalent_MWh=float(annual),
        delivery_fraction_of_potential=float(delivered/potential.sum()),
        schedule_retention_not_observed=p['q'],effective_real_WACC=f['r_effective'],
        construction_years=f['construction_years'],gross_cost_PV_EUR=f['pv_cost_eur'],
        annual_equivalent_cost_EUR=ea,sponsor_annual_equiv_cost_EUR=sponsor_ea,
        delivered_LCOE_EUR_MWh=ea/annual if annual>0 else math.inf,
        sponsor_LCOE_EUR_MWh=sponsor_ea/annual if annual>0 else math.inf,
        scenario_NPV_EUR=PRICE*annual*f['pv_year_factor']-f['pv_cost_eur'])

def main(audit,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    dates,gr,bg,ledger,hashes=read_evidence(audit)
    cs=list(map(electricity_only,raw_corridors())); tr=cs[-1]; gregy=cs[-2]
    cap=lambda c,kind='rating',f=None:capacity(gr,bg,kind,c.mw,f)
    summary=[]
    for name,values in [('GR',gr),('BG',bg),('arithmetic sum',gr+bg),('sum + planned 600 MW',gr+bg+600)]:
        summary.append(dict(border=name,classification='C/D hypothetical arithmetic' if 'planned' in name else 'A publication; arithmetic not simultaneous',
          days=DAYS,min_MW=float(values.min()),max_MW=float(values.max()),mean_MW=float(values.mean()),
          window_NTC_x_24h_TWh=float(values.sum()*24/1e6)))
    csv_write(out/'00_NTC_window_validation.csv',summary)
    # Exactly reproduce v3 DCF reference (annual unrestricted, delay premium 0.5 pp/year).
    reconcile=[]
    for c in cs:
        old=electricity(c,1.2,.08)
        new=evaluate(c,cap(c),delay_premium=.005,profile='perfect_pool')
        assert math.isclose(old['lcoe_eur_mwh'],new['delivered_LCOE_EUR_MWh'],rel_tol=1e-11)
        reconcile.append(dict(corridor=c.name,v3_LCOE=old['lcoe_eur_mwh'],v4_legacy_equivalent_LCOE=new['delivered_LCOE_EUR_MWh'],
            absolute_difference=abs(old['lcoe_eur_mwh']-new['delivered_LCOE_EUR_MWh'])))
    with (Path(audit)/'v3_break_even_recomputed.csv').open(encoding='utf-8-sig',newline='') as f:
        audit_thresholds=list(csv.DictReader(f))
    for r in audit_thresholds:
        spread=float(r['incremental_WACC_bp'])/10000
        a=evaluate(tr,cap(tr),delay_premium=.005,spread=spread,profile='perfect_pool')
        b=evaluate(gregy,cap(gregy),delay_premium=.005,profile='perfect_pool')
        req=a['annual_equivalent_cost_EUR']/b['delivered_LCOE_EUR_MWh']
        assert math.isclose(req,float(r['required_MWh']),rel_tol=1e-11)
    csv_write(out/'01_v3_reconciliation.csv',reconcile)
    # Independent common-finance comparison, rating case is design scenario, not an observed operating point.
    central=[]
    for c in cs:
        for profile in ('perfect_pool','flat','variable'):
            central.append(dict(case='matched_design_rating',**evaluate(c,cap(c),profile=profile)))
    csv_write(out/'02_matched_design_comparison.csv',central)
    # Symmetric risk matrix: same relative rating fraction, timing, retained delivery, rights and finance.
    stress=[]
    for c,D,wacc,spread,q,frac,profile in itertools.product(cs,[1.,1.2,1.4],[.06,.08,.10],[0.,.02,.04],[.6,.75,.9,1.],[.5,.75,1.],['flat','variable']):
        stress.append(dict(case='symmetric_design_stress',rating_fraction=frac,
          **evaluate(c,cap(c,'future',c.mw*frac),D=D,common_wacc=wacc,spread=spread,q=q,profile=profile)))
    csv_write(out/'03_symmetric_risk_matrix.csv',stress)
    # Compare TR scenarios and fair counterpart design packages.
    policy=[]
    for profile in ('flat','variable','perfect_pool'):
        for c in cs[:-1]:
            policy.append(dict(case='T0_design_comparator',evidence_status='B/D specification or D scale; not in operation',
                         **evaluate(c,cap(c),profile=profile)))
        for name,kind,f,extra,fee,q,avail,rights,spread,sim,status in [
            ('T1_publication_current','existing',None,0,0,1,1,1,0,1,'A NTC publication; D full-project cost and arithmetic envelope'),
            ('T2_planned_increment','planned_increment',None,0,0,1,1,1,0,1,'C planned +600 MW; D arithmetic; zero extra cost optimistic'),
            ('T2_planned_costed_stress','planned_increment',None,.5e9,0,1,1,1,0,1,'C/D +600 MW; extra cost illustrative, not project estimate'),
            ('T3_future_assurance','future',1500,.5e9,.005,.95,1,1,0,1,'D hypothetical capacity and assurance, not secured rights'),
            ('T4_future_stressed','future',1500,.5e9,.005,.75,.90,.80,.02,.90,'D hypothetical adverse stress, not predicted conduct')]:
            policy.append(dict(case=name,evidence_status=status,**evaluate(tr,cap(tr,kind,f),extra_grid=extra,fee=fee,
                          q=q,availability=avail,rights=rights,spread=spread,simultaneous=sim,profile=profile)))
    # Apply exact same relative transfer rating, incremental grid fraction, guarantee fee and q to every design.
    # TR T3/T4 at 1.5 GW = 75% of 2 GW; +0.5bn = 10.101% of 4.95bn.
    for c,profile in itertools.product(cs,['flat','variable']):
        extra=capex(c)*(.5e9/capex(tr))
        for label,q,avail,rights,spread,sim in [('matched_assurance',.95,1,1,0,1),('matched_adverse',.75,.9,.8,.02,.9)]:
            policy.append(dict(case=label,evidence_status='D symmetric relative-capacity and cost stress',
              **evaluate(c,cap(c,'future',c.mw*.75),extra_grid=extra,fee=.005,q=q,
                availability=avail,rights=rights,spread=spread,simultaneous=sim,profile=profile)))
    csv_write(out/'04_policy_scenarios.csv',policy)
    # All-corridor assurance and risk cost sensitivities, not indicative market premiums.
    assurance=[]
    for c,fee,q,avail,rights,sim,extra in itertools.product(cs,[0,.005,.01],[.75,.90,1.],[.9,1.],[.8,1.],[.75,1.],[0,.1]):
        assurance.append(dict(case='common_assurance_grid_stress',extra_grid_fraction=extra,
           **evaluate(c,cap(c,'future',c.mw*.75),fee=fee,q=q,availability=avail,rights=rights,simultaneous=sim,
                     extra_grid=capex(c)*extra,profile='variable')))
    csv_write(out/'05_symmetric_assurance_stress.csv',assurance)
    # Thresholds: compare both against GREGY and GSI P1/P2 at same base WACC/D, same profile, full comparator delivery.
    thresholds=[]
    for comp,profile,spread,q,extra,fee in itertools.product(cs[:-1],['flat','variable','perfect_pool'],[0,.02,.04],[.75,.9,1.],[0,.5e9,1e9],[0,.005]):
        comparator=evaluate(comp,cap(comp),profile=profile)
        candidate=evaluate(tr,cap(tr,'future',tr.mw),profile=profile,spread=spread,q=q,extra_grid=extra,fee=fee)
        req=candidate['annual_equivalent_cost_EUR']/comparator['delivered_LCOE_EUR_MWh']
        feasible=bool(candidate['conditional_annual_equivalent_MWh']+1e-6>=req)
        # Required *constant* receiving-border cap with other factors fixed; max tested nominal line rating.
        mw=None
        if feasible:
            lo,hi=0.,tr.mw
            for _ in range(30):
                mid=(lo+hi)/2
                a=evaluate(tr,cap(tr,'future',mid),profile=profile,spread=spread,q=q,extra_grid=extra,fee=fee)
                if a['conditional_annual_equivalent_MWh']>=req: hi=mid
                else: lo=mid
            mw=hi
        thresholds.append(dict(comparator=comp.name,profile=profile,spread=spread,q=q,extra_grid_EUR=extra,
          fee=fee,comparator_LCOE_EUR_MWh=comparator['delivered_LCOE_EUR_MWh'],
          min_delivered_annual_equivalent_MWh=req,required_mean_delivered_MW=req/8760,
          minimum_constant_receiving_border_MW=mw,feasible_within_2000_MW=feasible,
          candidate_LCOE_at_2000_MW=candidate['delivered_LCOE_EUR_MWh']))
    csv_write(out/'06_TR_break_even_thresholds.csv',thresholds)
    # Existing/planned profile derating; no inference of simultaneous feasibility or reserved rights.
    ntc_stress=[]
    for kind,sim,rights,q,profile in itertools.product(['existing','planned_increment'],[.5,.75,1.],[.5,.8,1.],[.75,.9,1.],['flat','variable','perfect_pool']):
        ntc_stress.append(dict(case=kind,**evaluate(tr,cap(tr,kind),simultaneous=sim,rights=rights,q=q,profile=profile)))
    csv_write(out/'07_TR_NTC_access_sensitivity.csv',ntc_stress)
    # CF/oversizing sensitivity, reference generation unit cost imputed from v3; change cost independently too.
    resources=[]
    for c,(wcf,pcf),share,uc in itertools.product(cs,[(.25,.15),(.34,.20),(.45,.25)],[.25,.5,.75],[.75,1.,1.25]):
        resources.append(dict(case='common_resource_sizing',**evaluate(c,cap(c),profile='variable',wind_cf=wcf,pv_cf=pcf,wind_share=share,unit_cost_factor=uc)))
    csv_write(out/'08_resource_sizing_sensitivity.csv',resources)
    # Equal grant shares for sensitivity, separate from cost-based LCOE; known study grant not construction support.
    grants=[]
    for c,frac in itertools.product(cs,[0,.10,.20]):
        grants.append(dict(case='hypothetical_equal_grant_share',grant_fraction_of_overnight_CAPEX=frac,
          **evaluate(c,cap(c),profile='variable',grant=capex(c)*frac)))
    # Specification-specific GSI CEF award: conditional bookkeeping only, scope/timing not verified for full archetype.
    grants.append(dict(case='GSI_documented_657m_grant_illustrative_allocation',grant_fraction_of_overnight_CAPEX=657e6/capex(cs[0]),
         **evaluate(cs[0],cap(cs[0]),profile='variable',grant=657e6)))
    csv_write(out/'09_grant_scope_sensitivity.csv',grants)
    # Inputs and evidence classification
    inputs=[]
    for c in cs:
        for seg in c.segments:
            inputs.append(dict(corridor=c.name,segment=seg.name,overnight_CAPEX_EUR=seg.capex,life_years=seg.life,
              legacy_assigned_WACC=seg.wacc,annual_OPEX_fraction=seg.opex_rate,
              classification='D inherited v3, price year and component scope unverified'))
    csv_write(out/'10_model_parameters.csv',inputs)
    csv_write(out/'11_evidence_ledger_snapshot.csv',ledger)
    # Selected comparison of independent delay/finance; v3 historical correlated premium separately.
    tests=[]
    for c,d,r,premium in itertools.product(cs,[1.,1.2,1.4],[.06,.08,.10],[0.,.005]):
        tests.append(dict(case='delay_finance_independence_test',**evaluate(c,cap(c),D=d,common_wacc=r,delay_premium=premium)))
    csv_write(out/'12_delay_finance_independence.csv',tests)
    # Matched service: fixed annual-equivalent energy target, full project cost,
    # no credit for surplus, alternative purchases only as transparent what-if.
    # No claim that purchased backup is available in scarcity or equally firm.
    services=[]
    for x,target,backup in itertools.product(
        [r for r in central if r['profile']=='variable']+
        [r for r in policy if r['profile']=='variable' and r['case']!='T0_design_comparator'],
        [5e6,7.5e6,10e6],[100.,150.,250.]):
        delivery=x['conditional_annual_equivalent_MWh']
        gap=max(0.,target-delivery)
        services.append(dict(case=x['case'],corridor=x['corridor'],target_MWh=target,
           corridor_delivered_MWh=delivery,shortfall_MWh=gap,surplus_MWh=max(0.,delivery-target),
           corridor_meets_target=bool(gap<1e-6),backup_price_EUR_MWh=backup,
           full_corridor_annual_cost_EUR=x['annual_equivalent_cost_EUR'],
           hypothetical_backfill_cost_EUR=gap*backup,
           cost_with_backfill_no_surplus_credit_EUR_MWh=(x['annual_equivalent_cost_EUR']+gap*backup)/target,
           status='D; hypothetical energy replacement, not assured capacity or firm service'))
    csv_write(out/'14_equal_energy_service_sensitivity.csv',services)
    # Physical/statistical sanity checks
    assert math.isclose(summary[2]['window_NTC_x_24h_TWh'],1.2132,rel_tol=1e-10)
    assert math.isclose(summary[2]['mean_MW'],185.16483516483515,rel_tol=1e-10)
    assert all(x['window_delivered_MWh']<=x['window_capacity_envelope_MWh']+1e-5 for x in policy)
    assert all(x['delivered_LCOE_EUR_MWh']>=x['sponsor_LCOE_EUR_MWh']-1e-8 for x in grants)
    zero=evaluate(tr,cap(tr,'future',0))
    assert zero['window_delivered_MWh']==0 and math.isinf(zero['delivered_LCOE_EUR_MWh'])
    assert evaluate(tr,cap(tr),q=0)['window_delivered_MWh']==0
    assert evaluate(tr,cap(tr),q=.75)['window_delivered_MWh'] < evaluate(tr,cap(tr),q=1)['window_delivered_MWh']
    assert evaluate(tr,cap(tr,'future',1000),profile='variable')['window_delivered_MWh'] <= evaluate(tr,cap(tr,'future',1500),profile='variable')['window_delivered_MWh']
    assert math.isclose(grants[0]['delivered_LCOE_EUR_MWh'],grants[1]['delivered_LCOE_EUR_MWh'],rel_tol=1e-12)
    checks={'all_v3_reconciled':True,'all_v3_threshold_rows_reconciled':True,'edge_and_monotonicity_checks':True,'NTC_unique_dates_and_interval_crosscheck':True,
      'energy_balance_and_capacity_constraints':True,'grant_separation':True,
      'window_days':DAYS,'annual_scaling_not_observed':ANNUAL_SCALE,
      'sources_sha256':hashes,'rows':{'central':len(central),'symmetric_risk':len(stress),'policy':len(policy),
      'assurance':len(assurance),'thresholds':len(thresholds),'ntc_access':len(ntc_stress),'resources':len(resources),'grants':len(grants),'equal_energy_service':len(services)},
      'limitations':['No actual dispatch or delivered energy measured','No empirical probability, country intent or project financing inference',
          'No N-1 AC/DC or simultaneous transfer feasibility','Annual equivalent assumes repeat of the modelled 273-day window',
          'PV/wind profiles synthetic, storage haircut only (no SOC/dispatch), all CAPEX cost-year unverified',
          'No hydrogen in electricity comparison; standalone v3 H2 not evidence calibrated']}
    (out/'13_validation_and_provenance.json').write_text(json.dumps(checks,indent=2))
    make_plots(out,central,policy,thresholds,gr,bg,dates)
    print(json.dumps(checks,indent=2))
    for x in policy:
        if x['profile']=='variable' and (x['case'].startswith('T') or x['case']=='matched_adverse'):
            print(x['case'],x['corridor'],round(x['window_delivered_MWh']/1e6,4), round(x['conditional_annual_equivalent_MWh']/1e6,4),round(x['delivered_LCOE_EUR_MWh'],2))

def make_plots(out,central,policy,thresholds,gr,bg,dates):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':160})
    fig,ax=plt.subplots(figsize=(10,4.5),layout='constrained')
    ax.step(dates,gr+bg,where='mid',label='Arithmetic published TR–EU NTC',color='#336b94',lw=1.4)
    ax.step(dates,gr+bg+600,where='mid',label='Hypothetical +600 MW planned increment',color='#b87928',lw=1.4)
    ax.axhline(2000,ls=':',color='#444',label='Nominal 2 GW corridor scenario')
    ax.set(ylabel='Capacity envelope (MW)',title='Published NTC and hypothetical increment | Jan–Sep 2026')
    ax.legend(loc='upper left',fontsize=9);ax.grid(alpha=.2);fig.savefig(out/'Fig1_NTC_envelopes.png',dpi=200);plt.close(fig)
    rows=[x for x in central if x['profile']=='flat']; var=[x for x in central if x['profile']=='variable']
    fig,ax=plt.subplots(figsize=(8.5,4.7),layout='constrained'); pos=np.arange(len(rows))
    for i,(rr,label,color) in enumerate([(rows,'Flat gross flow','#527da8'),(var,'Synthetic variable resource','#3c9278')]):
        bs=ax.bar(pos+(i-.5)*.34,[x['delivered_LCOE_EUR_MWh'] for x in rr],.34,label=label,color=color)
        ax.bar_label(bs,fmt='%.1f',padding=2,fontsize=8)
    ax.set_xticks(pos,[x['corridor'] for x in rows]);ax.set_ylabel('Delivered LCOE (EUR/MWh)')
    ax.set_title('Matched design rating | common WACC and construction duration');ax.legend();ax.margins(y=.14)
    fig.savefig(out/'Fig2_matched_design_LCOE.png',dpi=200);plt.close(fig)
    rows=[x for x in policy if x['profile']=='variable' and x['corridor']=='Türkiye inclusion' and x['case'].startswith('T')]
    labels=['Existing NTC','Planned +600','Planned + cost stress','Future assurance','Future adverse']
    fig,axs=plt.subplots(1,2,figsize=(12,5),layout='constrained')
    y=np.arange(len(rows)); colors=['#527da8','#b87928','#b87928','#3c9278','#aa5a52']
    for ax,field,scale,xlabel in [(axs[0],'conditional_annual_equivalent_MWh',1e6,'Conditional annual-equivalent delivery (TWh)'),(axs[1],'delivered_LCOE_EUR_MWh',1,'Delivered LCOE (EUR/MWh)')]:
        bars=ax.barh(y,[x[field]/scale for x in rows],color=colors)
        ax.bar_label(bars,fmt='%.2f' if scale>1 else '%.0f',padding=3,fontsize=9)
        ax.set_yticks(y,labels if ax==axs[0] else ['']*len(y));ax.invert_yaxis();ax.set_xlabel(xlabel);ax.margins(x=.2)
    ref=next(x for x in central if x['corridor']=='GREGY' and x['profile']=='variable')
    axs[1].axvline(ref['delivered_LCOE_EUR_MWh'],ls='--',color='#333',label='GREGY design reference')
    axs[1].legend(fontsize=8,loc='lower right')
    fig.suptitle('Türkiye scenarios | modelled, not actual exports');fig.savefig(out/'Fig3_TR_policy_scenarios.png',dpi=200);plt.close(fig)
    r=[x for x in thresholds if x['comparator']=='GREGY' and x['profile']=='variable' and x['extra_grid_EUR']==0 and x['fee']==0]
    fig,ax=plt.subplots(figsize=(8,4.8),layout='constrained')
    for spread,color in [(0,'#336b94'),(.02,'#b87928'),(.04,'#a75b52')]:
        rr=sorted([x for x in r if x['spread']==spread],key=lambda x:x['q'])
        xx=[100*x['q'] for x in rr]; yy=[x['minimum_constant_receiving_border_MW'] if x['feasible_within_2000_MW'] else np.nan for x in rr]
        ax.plot(xx,yy,marker='o',label=f'+{spread*10000:.0f} bp',color=color)
        for x,v in zip(xx,yy):
            if np.isnan(v):ax.scatter(x+(spread/.02-1)*.48,2050,marker='x',color=color,s=55)
    ax.axhline(2000,color='#444',ls=':',label='Nominal rating (2 GW)')
    ax.text(75,2125,'× = infeasible within rating (offset for visibility)',fontsize=8)
    ax.set(xlabel='Retained delivery share q (%)',ylabel='Required constant border capacity (MW)',title='Break-even vs GREGY | variable profile, no extra cost/fee',ylim=(0,2200),xlim=(73,102))
    ax.legend();ax.grid(alpha=.2);fig.savefig(out/'Fig4_TR_break_even.png',dpi=200);plt.close(fig)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-dir',type=Path,default=DEFAULT_AUDIT)
    parser.add_argument('--out',type=Path,default=DEFAULT_OUT)
    a=parser.parse_args();main(a.audit_dir,a.out)
