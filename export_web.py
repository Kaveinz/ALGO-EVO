#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
export_web.py  --  Ekspor hasil Hibrida GA->SA CB-CTT ke JSON untuk web (Next.js).

TIDAK mengubah logic di `hibrida_ga_sa_cbctt.py`: skrip ini hanya memanggil fungsi yang
sudah ada (run_experiments, summarize, compare_to_reference, run_ga, run_sa, ...),
lalu merekam snapshot supaya halaman "Replay algoritma" bisa menggambar prosesnya.

Pakai (letakkan di folder yang sama dengan hibrida_ga_sa_cbctt.py):
    python export_web.py --mode menengah --out ../web/public/data
    python export_web.py --mode penuh    --out ../web/public/data     # sesuai proposal (lama)
    python export_web.py --mode demo --runs 3 --budget 200 --out /tmp/x   # uji cepat
    python export_web.py --itc-dir instances_itc --out ../web/public/data # + ITC-2007 nyata

Keluaran (folder --out):
    manifest.json, stats.json, itc.json, instances/<nama>.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hibrida_ga_sa_cbctt as H  # noqa: E402


# ----------------------------------------------------------------------------
# util JSON (NaN/inf -> null, numpy -> python)
# ----------------------------------------------------------------------------
def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.bool_, bool)):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return None if (math.isnan(v) or math.isinf(v)) else v
    return o


def dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean(obj), f, ensure_ascii=False, separators=(",", ":"))


def df_records(df):
    return clean(df.to_dict(orient="records")) if len(df) else []


# ----------------------------------------------------------------------------
# Tracker perekam (subclass; logic pencarian tidak disentuh)
# ----------------------------------------------------------------------------
class RecTracker(H.Tracker):
    """Tracker biasa + rekam (a) snapshot jadwal terbaik-sejauh-ini, (b) sampel
    solusi 'saat ini' per rantai SA, (c) sampel anak GA."""

    def __init__(self, budget, n_snap=70, n_cur=260):
        super().__init__(budget)
        self.phase = "GA"
        self.chain = -1
        self.snaps = []
        self.cur = []                    # [evals, H, S, chain]
        self.chain_best = {}
        self.snap_every = max(1, budget // n_snap)
        self.next_snap = 0
        self.cur_every = max(1, budget // n_cur)
        self.next_cur = 0

    def tick(self, n=1):
        super().tick(n)
        while self.evals >= self.next_snap:
            self.snap()
            self.next_snap += self.snap_every

    def snap(self, label=None, force=False):
        if self.best_sol is None:
            return
        per, room = self.best_sol
        if (not force) and self.snaps and self.snaps[-1]["per"] == per and self.snaps[-1]["room"] == room \
                and self.snaps[-1]["phase"] == self.phase:
            return
        self.snaps.append(dict(evals=int(self.evals), phase=label or self.phase,
                               H=int(self.bestH), S=int(self.bestS),
                               per=[int(x) for x in per], room=[int(x) for x in room]))

    def update(self, st):
        super().update(st)
        if self.evals >= self.next_cur:
            self.cur.append([int(self.evals), int(st.H), int(st.S), int(self.chain)])
            self.next_cur = self.evals + self.cur_every
        if self.chain >= 0:
            k = (st.H, st.S)
            if self.chain not in self.chain_best or k < self.chain_best[self.chain]:
                self.chain_best[self.chain] = k


def temperature_curve(info, start, n=70):
    """Suhu SA per evaluasi (turunan analitis dari T0, alpha, K, steps)."""
    out = []
    E = info["E"]
    for i in range(n + 1):
        done = int(round(E * i / n))
        level = min(info["K"] - 1, done // info["steps"])
        out.append([int(start + done), float(info["T0"] * (info["alpha"] ** level))])
    return out


def replay_hybrid(inst, B, seed, scn="C"):
    """Cermin persis `run_hybrid` (urutan pemakaian rng sama) dengan Tracker perekam."""
    cfg = H.SCENARIOS[scn]
    prm = {**H.PARAMS, **H.TUNED.get("hybrid", {})}
    rng = np.random.default_rng(seed)
    tr = RecTracker(B)
    split, k, diverse, mode = cfg["split"], cfg["k"], cfg["diverse"], cfg["mode"]
    B_GA = int(split * B)
    pop = H.run_ga(inst, tr, B_GA, prm, rng)
    tr.ga_feasible = any(s.H == 0 for s in pop)
    tr.snap(label="GA", force=True)
    ga_end = int(tr.evals)
    elites = H.select_elites(pop, k, diverse, prm["min_dist"])
    B_SA = B - tr.evals
    k_eff = max(1, len(elites))
    E = max(1, (B_SA - prm["n_calib"] * k_eff) // k_eff)
    chains = []
    for ci, el in enumerate(elites):
        st = H.State(inst, el.per, el.room)
        tr.phase, tr.chain = f"SA{ci + 1}", -1
        T0 = H.calibrate_T0(st, tr, rng, prm, cap=B)
        start = int(tr.evals)
        tr.chain = ci
        n_info = len(tr.sa_info)
        H.run_sa(st, tr, E, T0, prm, rng, mode)
        info = tr.sa_info[n_info]
        tr.snap(label=f"SA{ci + 1}", force=True)
        chains.append(dict(
            index=ci + 1, start=start, end=int(tr.evals),
            T0=float(T0), alpha=float(info["alpha"]), K=int(info["K"]), E=int(info["E"]), steps=int(info["steps"]),
            startH=int(el.H), startS=int(el.S),
            endH=int(st.H), endS=int(st.S),
            bestH=int(tr.chain_best.get(ci, (el.H, el.S))[0]), bestS=int(tr.chain_best.get(ci, (el.H, el.S))[1]),
            temperature=temperature_curve(info, start),
            per=[int(x) for x in el.per], room=[int(x) for x in el.room],
        ))
    tr.chain = -1
    tr.log.append((tr.evals, tr.bestH, tr.bestS))
    ham = [[int(H.hamming(a, b)) for b in elites] for a in elites]
    ids = {id(e): i for i, e in enumerate(elites)}
    return dict(
        scenario=scn, budget=int(B), gaEnd=ga_end, finalH=int(tr.bestH), finalS=int(tr.bestS),
        gaFeasible=bool(tr.ga_feasible),
        popFinal=[[int(s.H), int(s.S), ids.get(id(s), -1)] for s in pop],
        minDist=int(prm["min_dist"] * inst.L),
        hamming=ham, chains=chains, snapshots=tr.snaps, current=tr.cur,
        trace=[[int(a), float(b), float(c)] for a, b, c in tr.log],
    ), (tr.bestH, tr.bestS)


# ----------------------------------------------------------------------------
# ekspor satu instance
# ----------------------------------------------------------------------------
def instance_json(inst):
    n = H._names(inst)
    ids = inst.course_names
    curr_of = [[] for _ in range(inst.C)]
    for q, m in enumerate(inst.curricula):
        for c in m:
            curr_of[c].append(q)
    d = dict(
        name=inst.name, days=inst.D, slotsPerDay=inst.spd, periods=inst.P, lectures=inst.L,
        utilization=round(inst.utilization, 4), W=int(inst.W), SMax=int(inst.S_max),
        SBounds={k: int(v) for k, v in inst.S_bounds.items()},
        dayNames=H.DAY_NAMES[: inst.D], slotTimes=[H.SLOT_TIMES[i % len(H.SLOT_TIMES)] for i in range(inst.spd)],
        courses=[dict(
            idx=c, id=ids[c], title=n["titles"][c], program=n["progs"][c], lecturerId=inst.teacher[c],
            lecturer=n["lec"].get(inst.teacher[c], inst.teacher[c]), lectures=int(inst.l_c[c]),
            students=int(inst.n_c[c]), minDays=int(inst.m_c[c]), curricula=curr_of[c],
            unavailable=[int(p) for p in np.flatnonzero(inst.unav[c])],
        ) for c in range(inst.C)],
        rooms=[dict(idx=r, id=n["rooms"][r], name=n["room_names"][r], capacity=int(inst.cap[r])) for r in range(inst.R)],
        curricula=[dict(idx=q, id=n["cur_ids"][q], title=n["cur_titles"][q], courses=[int(c) for c in m])
                   for q, m in enumerate(inst.curricula)],
        lectureCourse=[int(c) for c in inst.lec_course],
    )
    if inst.hidden is not None:
        d["reference"] = dict(per=[int(x) for x in inst.hidden[0]], room=[int(x) for x in inst.hidden[1]])
    return d


def components(inst, per, room):
    return {k: int(v) for k, v in H.State(inst, per, room).comp.items()}


def curves(traces, B, scn_list, name):
    out = {}
    for scn in scn_list:
        tl = traces.get((name, scn))
        if not tl:
            continue
        g, Hs, Ss = H._grid_curves(tl, B)
        feas = (Hs == 0)
        s_feas = np.where(feas, Ss, np.nan)
        with np.errstate(all="ignore"):
            s_mean = np.nanmean(s_feas, axis=0)
        s_mean = np.where(feas.any(axis=0), s_mean, np.nan)
        out[scn] = dict(evals=[int(x) for x in g], feasFrac=feas.mean(axis=0).tolist(),
                        Smean=s_mean.tolist(), Hmean=np.where(np.isfinite(Hs), Hs, np.nan).mean(axis=0).tolist())
    return out


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Ekspor hasil CB-CTT ke JSON untuk web.")
    ap.add_argument("--mode", choices=list(H.MODES), default="menengah")
    ap.add_argument("--tightness", choices=list(H.TIGHTNESS), default=H.DEFAULT_TIGHTNESS)
    ap.add_argument("--runs", type=int, default=None)
    ap.add_argument("--budget", type=int, default=None)
    ap.add_argument("--scenarios", default=None)
    ap.add_argument("--out", default=os.path.join("..", "web", "public", "data"))
    ap.add_argument("--itc-dir", default=None, help="folder *.ctt ITC-2007 (default: instances_itc/ bila ada)")
    ap.add_argument("--itc-runs", type=int, default=10)
    ap.add_argument("--itc-scenarios", default="A,B1,B2,C")
    args = ap.parse_args()

    cfg = H.MODES[args.mode]
    sizes = cfg["sizes"]
    n_runs = args.runs if args.runs is not None else cfg["runs"]
    c_budget = args.budget if args.budget is not None else cfg["c"]
    scenarios = args.scenarios.split(",") if args.scenarios else list(H.SCENARIOS)
    t_start = time.time()

    insts, _, _ = H.prepare_data("data", args.tightness, sizes, export=False)
    print(f"{len(insts)} instance | {len(scenarios)} skenario | {n_runs} run | c={c_budget}", flush=True)

    df, traces, sols, sa_infos = H.run_experiments(insts, scenarios, n_runs, c_budget)
    summary = H.summarize(df)
    stats = H.compare_to_reference(df, ref="C") if "C" in scenarios else pd.DataFrame()
    rel = H.relative_improvement(summary) if {"A", "C"} <= set(scenarios) else pd.DataFrame()

    inst_list = []
    for ii, inst in enumerate(insts):
        B = int(c_budget * inst.L)
        d = instance_json(inst)
        d["budget"] = B
        # ---- solusi terbaik per skenario (run dengan (H,S) terkecil)
        d["solutions"] = {}
        d["runs"] = {}
        for scn in scenarios:
            rows = df[(df.instance == inst.name) & (df.scenario == scn)]
            d["runs"][scn] = df_records(rows[["run", "H", "S", "F", "feasible", "time", "first_feas_evals"]])
            best = min(rows.itertuples(), key=lambda r: (r.H, r.S))
            per, room = sols[(inst.name, scn, int(best.run))]
            d["solutions"][scn] = dict(run=int(best.run), H=int(best.H), S=int(best.S), F=float(best.F),
                                       per=[int(x) for x in per], room=[int(x) for x in room],
                                       comp=components(inst, per, room))
        d["curves"] = curves(traces, B, scenarios, inst.name)
        d["summary"] = df_records(summary[summary.instance == inst.name])
        d["stats"] = df_records(stats[stats.instance == inst.name]) if len(stats) else []
        # ---- replay skenario C pada run terbaik
        if "C" in scenarios:
            si = scenarios.index("C")
            run = d["solutions"]["C"]["run"]
            seed = [H.BASE_SEED, ii, si, run]
            rp, (rh, rs) = replay_hybrid(inst, B, seed, "C")
            ok = (rh == d["solutions"]["C"]["H"]) and (rs == d["solutions"]["C"]["S"])
            rp["run"] = run
            rp["matchesExperiment"] = bool(ok)
            for s in rp["snapshots"]:
                s["comp"] = components(inst, s["per"], s["room"])
            for ch in rp["chains"]:
                ch["comp"] = components(inst, ch["per"], ch["room"])
            d["replay"] = rp
            print(f"  replay {inst.name}: run {run} H={rh} S={rs} cocok dengan eksperimen: {ok}", flush=True)
        dump(d, os.path.join(args.out, "instances", f"{inst.name}.json"))
        inst_list.append(dict(name=inst.name, size=inst.name.split("-")[0], util=int(inst.name.split("-")[1]),
                              courses=inst.C, rooms=inst.R, lectures=inst.L, periods=inst.P,
                              curricula=inst.Q, utilization=round(inst.utilization, 3), budget=B))

    # ---- ITC-2007 (opsional / contoh)
    itc = dict(available=False, instances=[], summary=[], stats=[], bestKnown={}, note="")
    itc_dir = args.itc_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "instances_itc")
    if os.path.isdir(itc_dir):
        try:
            best = H.parse_best_map(H._default_best_path()) if os.path.isfile(H._default_best_path()) else {}
            itc_insts = H.load_itc(None, itc_dir)
            itc_scn = [s for s in args.itc_scenarios.split(",") if s in H.SCENARIOS]
            df_i, summ_i, tr_i, sols_i, _ = H.run_itc_experiments(itc_insts, itc_scn, args.itc_runs, c_budget,
                                                                 best_map=best, outdir=os.path.join(args.out, "_tmp_itc"),
                                                                 verbose=False)
            st_i = H.compare_to_reference(df_i, ref="C") if "C" in itc_scn else pd.DataFrame()
            itc.update(available=True, instances=[i.summary() for i in itc_insts], summary=df_records(summ_i),
                       stats=df_records(st_i), bestKnown=best,
                       isToy=all(i.name.lower() == "toy" for i in itc_insts),
                       runs=args.itc_runs, budgetC=c_budget)
            import shutil
            shutil.rmtree(os.path.join(args.out, "_tmp_itc"), ignore_errors=True)
        except SystemExit as e:  # tidak ada .ctt
            itc["note"] = str(e)
    else:
        itc["bestKnown"] = H.parse_best_map(H._default_best_path()) if os.path.isfile(H._default_best_path()) else {}
    dump(itc, os.path.join(args.out, "itc.json"))

    dump(dict(summary=df_records(summary), stats=df_records(stats), relImprovement=df_records(rel)),
         os.path.join(args.out, "stats.json"))
    dump(dict(
        generated=dt.datetime.now().isoformat(timespec="seconds"), generatorVersion=H.GENERATOR_VERSION,
        mode=args.mode, tightness=args.tightness, runs=n_runs, c=c_budget, baseSeed=H.BASE_SEED,
        elapsedSec=round(time.time() - t_start, 1),
        scenarios=[dict(code=s, desc=H.SCENARIOS[s]["desc"], kind=H.SCENARIOS[s]["kind"],
                        split=H.SCENARIOS[s].get("split"), k=H.SCENARIOS[s].get("k"),
                        diverse=H.SCENARIOS[s].get("diverse"), mode=H.SCENARIOS[s].get("mode"))
                   for s in scenarios],
        params={k: v for k, v in H.PARAMS.items()}, instances=inst_list,
    ), os.path.join(args.out, "manifest.json"))
    print(f"Selesai dalam {time.time() - t_start:.0f}s -> {args.out}")


if __name__ == "__main__":
    main()
