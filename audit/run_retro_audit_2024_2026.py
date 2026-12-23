#!/usr/bin/env python3
"""
NFL Comeback Ticker (v2.5 vs v3.0 vs v3.2 Causal) — 2024–2026 nflverse Retroactive Audit

Key methodological guarantees (v3.2 audit overhaul):
1. Strictly causal expanding-window QB Passing EPA (prior seasons decayed by 0.55x +
   prior weeks in current season ONLY; zero same-game or future-week lookahead),
   shrunk with strong Empirical Bayes prior (K = 300 dropbacks toward -0.02 EPA).
2. Exact v3.2 feature parity: YPP-gated turnover luck, sacks>=4 penalty, home-dog,
   divisional rivalry, adverse outdoor weather, and pruned TEAM_BLOWN_PCT.
3. Referee crew residuals evaluated strictly out-of-sample (2024–2025 -> 2026) and
   kept in Shadow Mode unless paired game-clustered bootstrap improves OOS Brier.
4. Honest live-spread grading against Vegas-implied fair live spread
   (-sigma_rem * Phi^-1(vegas_wp)) and realistic Power-Vig ML ROI (sharp 4.5% & retail 7.0%).
5. Equal game-level weighting for regression & paired game-clustered block bootstrap
   (1,000 resamples) for statistical significance of Brier/LogLoss deltas.
6. Exports reproducible CSVs + model_export_v3_2.json to sync cleanly into the HTML app.
"""
import argparse
import json
import math
import os
import urllib.request
from collections import defaultdict

# =============================================================================
# SHARED CONSTANTS & PURE MATH HELPERS (Testable without pandas/scipy)
# =============================================================================

TEAM_BLOWN_PCT = {
    'ATL': 23.6, 'DET': 22.8, 'LAC': 22.2, 'CLE': 21.8, 'CHI': 21.4, 'NYJ': 21.2, 'LVR': 20.9, 'LV': 20.9,
    'CAR': 20.8, 'JAX': 20.5, 'WAS': 20.4, 'ARI': 20.1, 'NYG': 19.8, 'CIN': 19.7, 'MIN': 19.5, 'MIA': 19.2,
    'IND': 18.8, 'TEN': 18.6, 'HOU': 18.4, 'DEN': 18.2, 'DAL': 17.9, 'TAM': 17.6, 'TB': 17.6, 'NOR': 17.3,
    'NO': 17.3, 'SEA': 17.1, 'BUF': 16.9, 'GNB': 16.4, 'GB': 16.4, 'LAR': 16.1, 'SFO': 15.8, 'SF': 15.8,
    'BAL': 15.6, 'PHI': 15.2, 'PIT': 14.9, 'KAN': 14.4, 'KC': 14.4, 'NWE': 14.1, 'NE': 14.1, 'LA': 16.1
}

STICKY_PRIORS = {
    'KAN': {'pbj': +6.2, 'wrMan': 71, 'twoHigh': 48, 'qbPress': 84},
    'BUF': {'pbj': +4.8, 'wrMan': 70, 'twoHigh': 52, 'qbPress': 88},
    'BAL': {'pbj': +7.4, 'wrMan': 69, 'twoHigh': 44, 'qbPress': 86},
    'DET': {'pbj': +5.1, 'wrMan': 74, 'twoHigh': 41, 'qbPress': 79},
    'PHI': {'pbj': +8.5, 'wrMan': 75, 'twoHigh': 51, 'qbPress': 81},
    'CIN': {'pbj': -2.4, 'wrMan': 76, 'twoHigh': 46, 'qbPress': 83},
    'SFO': {'pbj': +6.8, 'wrMan': 73, 'twoHigh': 43, 'qbPress': 78},
    'LAR': {'pbj': +4.2, 'wrMan': 74, 'twoHigh': 49, 'qbPress': 80},
    'MIN': {'pbj': -4.1, 'wrMan': 75, 'twoHigh': 54, 'qbPress': 74},
    'GNB': {'pbj': +5.6, 'wrMan': 70, 'twoHigh': 47, 'qbPress': 79},
    'HOU': {'pbj': +7.9, 'wrMan': 72, 'twoHigh': 45, 'qbPress': 77},
    'DEN': {'pbj': +6.4, 'wrMan': 67, 'twoHigh': 40, 'qbPress': 75},
    'LAC': {'pbj': +5.9, 'wrMan': 68, 'twoHigh': 53, 'qbPress': 82},
    'PIT': {'pbj': +8.2, 'wrMan': 66, 'twoHigh': 39, 'qbPress': 73},
    'CAR': {'pbj': -5.2, 'wrMan': 64, 'twoHigh': 45, 'qbPress': 67},
    'LVR': {'pbj': -1.2, 'wrMan': 66, 'twoHigh': 45, 'qbPress': 67},
    'NYJ': {'pbj': +5.4, 'wrMan': 70, 'twoHigh': 42, 'qbPress': 71},
    'ATL': {'pbj': -4.8, 'wrMan': 71, 'twoHigh': 49, 'qbPress': 72},
    'TAM': {'pbj': -3.2, 'wrMan': 73, 'twoHigh': 44, 'qbPress': 78},
    'WAS': {'pbj': +1.5, 'wrMan': 69, 'twoHigh': 42, 'qbPress': 80}
}

QB_CLUTCH_RATE = {
    'Patrick Mahomes': 2.6, 'P.Mahomes': 2.6, 'Josh Allen': 2.4, 'J.Allen': 2.4,
    'Lamar Jackson': 2.2, 'L.Jackson': 2.2, 'Joe Burrow': 2.1, 'J.Burrow': 2.1,
    'Matthew Stafford': 2.3, 'M.Stafford': 2.3, 'Jalen Hurts': 2.0, 'J.Hurts': 2.0,
    'Justin Herbert': 1.9, 'J.Herbert': 1.9, 'Bo Nix': 1.8, 'B.Nix': 1.8,
    'C.J. Stroud': 1.9, 'C.Stroud': 1.9, 'Jared Goff': 1.8, 'J.Goff': 1.8,
    'Baker Mayfield': 1.8, 'B.Mayfield': 1.8, 'Jordan Love': 1.7, 'J.Love': 1.7,
    'Jayden Daniels': 1.9, 'J.Daniels': 1.9, 'Brock Purdy': 1.7, 'B.Purdy': 1.7,
    'Dak Prescott': 1.8, 'D.Prescott': 1.8, 'Aaron Rodgers': 2.0, 'A.Rodgers': 2.0
}

TEAM_COMEBACK_CAPACITY = {
    'BUF': {'explosive': 9.4, 'passPro': 8.6, 'tempo': 9.2},
    'KAN': {'explosive': 8.6, 'passPro': 8.2, 'tempo': 9.6},
    'BAL': {'explosive': 9.2, 'passPro': 8.0, 'tempo': 8.1},
    'CIN': {'explosive': 9.3, 'passPro': 6.4, 'tempo': 8.9},
    'DET': {'explosive': 9.1, 'passPro': 9.0, 'tempo': 8.5},
    'LAR': {'explosive': 8.4, 'passPro': 7.5, 'tempo': 8.8},
    'PHI': {'explosive': 8.2, 'passPro': 8.9, 'tempo': 8.0},
    'SFO': {'explosive': 8.5, 'passPro': 7.3, 'tempo': 8.2},
    'TAM': {'explosive': 8.3, 'passPro': 7.8, 'tempo': 8.4},
    'GNB': {'explosive': 8.6, 'passPro': 8.1, 'tempo': 8.0},
    'WAS': {'explosive': 8.4, 'passPro': 7.2, 'tempo': 8.3},
    'MIN': {'explosive': 8.1, 'passPro': 7.4, 'tempo': 7.9},
    'LAC': {'explosive': 7.7, 'passPro': 7.6, 'tempo': 8.1},
    'HOU': {'explosive': 7.9, 'passPro': 6.2, 'tempo': 7.8},
    'DEN': {'explosive': 7.4, 'passPro': 8.3, 'tempo': 7.7},
    'DAL': {'explosive': 7.6, 'passPro': 6.9, 'tempo': 7.8},
    'SEA': {'explosive': 7.8, 'passPro': 6.3, 'tempo': 7.5},
    'ARI': {'explosive': 7.4, 'passPro': 7.2, 'tempo': 7.4},
    'ATL': {'explosive': 7.2, 'passPro': 7.6, 'tempo': 7.1},
    'IND': {'explosive': 7.1, 'passPro': 7.8, 'tempo': 6.9},
    'MIA': {'explosive': 7.8, 'passPro': 6.6, 'tempo': 7.6},
    'CHI': {'explosive': 7.2, 'passPro': 6.1, 'tempo': 7.3},
    'JAX': {'explosive': 6.9, 'passPro': 6.7, 'tempo': 7.0},
    'PIT': {'explosive': 6.5, 'passPro': 6.8, 'tempo': 7.2},
    'CAR': {'explosive': 6.1, 'passPro': 6.9, 'tempo': 6.6},
    'NYJ': {'explosive': 6.4, 'passPro': 6.3, 'tempo': 6.8},
    'NOR': {'explosive': 6.3, 'passPro': 6.2, 'tempo': 6.5},
    'NWE': {'explosive': 6.0, 'passPro': 5.8, 'tempo': 6.4},
    'LVR': {'explosive': 5.8, 'passPro': 6.0, 'tempo': 6.1},
    'CLE': {'explosive': 5.6, 'passPro': 5.9, 'tempo': 6.0},
    'TEN': {'explosive': 5.7, 'passPro': 5.6, 'tempo': 5.9},
    'NYG': {'explosive': 5.5, 'passPro': 5.8, 'tempo': 6.0}
}

# Current v3.2 causal feature vector (symmetric opponent EP + timeout diff + mid-game QB dropoff;
# subjective TEAM_COMEBACK_CAPACITY and double-counted starter QB EPA removed from logit)
V32_FEAT_NAMES = [
    'Intercept (Global Calibration)',
    'Possession-Neutral Base Logit (Score/Clock/Spread/TOs)',
    'Symmetric Live Possession Delta (Raw - Neutral)',
    'Live Box-Score YPP Diff (Trail - Lead, clamped)',
    'Turnover Deficit (max(0, -TO_diff))',
    'YPP-Gated Turnover Luck (TO_unlucky * I[YPP>=+0.40])',
    'Home Underdog Indicator',
    'Adverse Outdoor Weather (Wind>=15 or Temp<=35)',
    'Divisional Matchup',
    'Heavy Pass-Pro Failure (Trail Sacks Allowed >= 4)',
    'Mid-Game Backup QB Dropoff (min(0, Active - Starter EPA))'
]

V32_DEFAULT_WEIGHTS = [
    0.1386, 0.9267, 0.8071, 0.0162, -0.0251, 0.0566,
    0.1344, -0.0286, 0.2785, -0.1256, 1.2500
]

QB_PRIOR_DROPBACKS = 300.0
QB_PRIOR_MEAN_EPA = -0.020
QB_SEASON_DECAY = 0.55


def norm_abbr(a):
    m = {
        'KC': 'KAN', 'LV': 'LVR', 'SF': 'SFO', 'GB': 'GNB',
        'TB': 'TAM', 'NO': 'NOR', 'NE': 'NWE', 'WSH': 'WAS',
        'LA': 'LAR', 'JAC': 'JAX'
    }
    return m.get(str(a or '').upper().strip(), str(a or '').upper().strip())


def norm_ppf(p):
    """Acklam rational approximation to standard normal inverse CDF (no scipy required)."""
    p = min(0.999999, max(0.000001, float(p)))
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow = 0.02425
    phigh = 1.0 - plow
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0]*q + c[1])*q + c[2])*q + c[3])*q + c[4])*q + c[5]) / (
            (((d[0]*q + d[1])*q + d[2])*q + d[3])*q + 1.0)
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0]*r + a[1])*r + a[2])*r + a[3])*r + a[4])*r + a[5]) * q / (
            ((((b[0]*r + b[1])*r + b[2])*r + b[3])*r + b[4])*r + 1.0)
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0]*q + c[1])*q + c[2])*q + c[3])*q + c[4])*q + c[5]) / (
        (((d[0]*q + d[1])*q + d[2])*q + d[3])*q + 1.0)


def vegas_fair_live_spread(vegas_wp_pct, sec_rem):
    """
    Invert live win probability to fair live point spread for the trailing team.
    Positive value means the trailing team is getting points (e.g. +3.5).
    """
    time_rem_frac = max(0.025, float(sec_rem) / 3600.0)
    sigma_rem = 13.45 * math.sqrt(time_rem_frac)
    p = min(0.98, max(0.02, float(vegas_wp_pct) / 100.0))
    return -sigma_rem * norm_ppf(p)


def power_vig_implied_prob(fair_p, market_overround=0.045):
    """
    Convert a fair probability p into a realistic vig-loaded sportsbook implied
    probability using the inverse Power method: find k in (0, 1] such that
    p^k + (1 - p)^k = 1 + market_overround, then return p^k.
    Captures favorite-longshot bias (underdogs pay proportionally more vig than favorites).
    """
    p = min(0.98, max(0.02, float(fair_p)))
    target = 1.0 + max(0.0, float(market_overround))
    if target <= 1.00001:
        return p
    lo, hi = 0.25, 1.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if (p ** mid) + ((1.0 - p) ** mid) > target:
            lo = mid
        else:
            hi = mid
    k = 0.5 * (lo + hi)
    return min(0.99, p ** k)


def wilson_ci(wins, n, z=1.96):
    if n <= 0:
        return (0.0, 0.0)
    phat = wins / n
    denom = 1.0 + (z * z) / n
    center = (phat + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((phat * (1.0 - phat) + (z * z) / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def compute_causal_qb_epa_lookup(weekly_qb_rows, prior_k=QB_PRIOR_DROPBACKS, prior_mean=QB_PRIOR_MEAN_EPA, season_decay=QB_SEASON_DECAY):
    """
    Build strictly causal Empirical Bayes shrunk QB EPA lookup keyed by (season, week, qb_name).
    Input: iterable of dicts/tuples with keys ('season', 'week', 'qb', 'dropbacks', 'epa_sum').
    For any game in (season, week), ONLY plays from earlier seasons (decayed by season_decay^(s - prev_s))
    and strictly earlier weeks (w < week) in the same season are included. Zero same-game leakage!
    Returns: (causal_lookup_dict, latest_qb_epa_dict)
    """
    # Aggregate by (qb, season, week)
    by_qb = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))  # qb -> (season, week) -> [n, epa_sum]
    all_sw = set()
    for row in weekly_qb_rows:
        s = int(row['season'])
        w = int(row['week'])
        qb = str(row['qb'])
        n = float(row['dropbacks'])
        es = float(row['epa_sum'])
        if not qb or n <= 0:
            continue
        by_qb[qb][(s, w)][0] += n
        by_qb[qb][(s, w)][1] += es
        all_sw.add((s, w))

    sorted_sw = sorted(all_sw)
    causal_lookup = {}
    latest_lookup = {}

    for qb, sw_map in by_qb.items():
        # Pre-sort qb's own active weeks for fast causal accumulation
        qb_weeks = sorted(sw_map.items())
        for (target_s, target_w) in sorted_sw:
            w_n = 0.0
            w_epa = 0.0
            for (s, w), (n, es) in qb_weeks:
                if s > target_s or (s == target_s and w >= target_w):
                    break
                decay = season_decay ** (target_s - s)
                w_n += n * decay
                w_epa += es * decay
            if w_n > 0:
                shrunk = (w_epa + prior_k * prior_mean) / (w_n + prior_k)
                causal_lookup[(target_s, target_w, qb)] = round(shrunk, 4)

        # Latest post-audit snapshot (for syncing next week's production priors)
        if sorted_sw:
            max_s = sorted_sw[-1][0]
            w_n = 0.0
            w_epa = 0.0
            for (s, w), (n, es) in qb_weeks:
                decay = season_decay ** (max_s - s)
                w_n += n * decay
                w_epa += es * decay
            if w_n >= 40.0:
                shrunk = (w_epa + prior_k * prior_mean) / (w_n + prior_k)
                latest_lookup[qb] = round(shrunk, 4)

    return causal_lookup, latest_lookup


def compute_causal_team_rally_priors(weekly_team_rows, prior_k=250.0, season_decay=0.55):
    """
    Strictly causal objective team passing/protection/explosive priors (replaces subjective TEAM_COMEBACK_CAPACITY).
    Input rows: ('season', 'week', 'team', 'dropbacks', 'epa_sum', 'expl_sum', 'sack_sum').
    Returns (causal_lookup[(season, week, team)], latest_lookup[team]) with 1.0–10.0 scaled scores:
      - explosive: 20+ yd pass play rate scaled (league avg ~10.5% -> 7.0)
      - passPro:   sack avoidance (1 - sack_rate) scaled (league avg ~93.0% -> 7.0)
      - passEpa:   team passing EPA/dropback scaled (league avg ~0.00 -> 7.0)
      - index:     0.45 * passEpa + 0.30 * explosive + 0.25 * passPro
    """
    by_tm = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0, 0.0]))
    all_sw = set()
    for row in weekly_team_rows:
        s, w, tm = int(row['season']), int(row['week']), norm_abbr(row['team'])
        n = float(row['dropbacks'])
        if not tm or n <= 0:
            continue
        rec = by_tm[tm][(s, w)]
        rec[0] += n
        rec[1] += float(row['epa_sum'])
        rec[2] += float(row['expl_sum'])
        rec[3] += float(row['sack_sum'])
        all_sw.add((s, w))

    def to_scores(w_n, w_epa, w_expl, w_sack):
        epa = (w_epa + prior_k * 0.0) / (w_n + prior_k)
        expl_r = (w_expl + prior_k * 0.105) / (w_n + prior_k)
        sack_r = (w_sack + prior_k * 0.070) / (w_n + prior_k)
        s_epa = round(max(4.5, min(9.8, 7.0 + epa * 14.0)), 2)
        s_expl = round(max(4.5, min(9.8, 7.0 + (expl_r - 0.105) * 60.0)), 2)
        s_pro = round(max(4.5, min(9.8, 7.0 + (0.070 - sack_r) * 75.0)), 2)
        idx = round(0.45 * s_epa + 0.30 * s_expl + 0.25 * s_pro, 2)
        return {'passEpa': s_epa, 'explosive': s_expl, 'passPro': s_pro, 'index': idx}

    sorted_sw = sorted(all_sw)
    causal_lookup = {}
    latest_lookup = {}
    for tm, sw_map in by_tm.items():
        tm_weeks = sorted(sw_map.items())
        for (ts, tw) in sorted_sw:
            wn = we = wx = ws = 0.0
            for (s, w), (n, e, x, sk) in tm_weeks:
                if s > ts or (s == ts and w >= tw):
                    break
                dec = season_decay ** (ts - s)
                wn += n * dec; we += e * dec; wx += x * dec; ws += sk * dec
            if wn > 0:
                causal_lookup[(ts, tw, tm)] = to_scores(wn, we, wx, ws)
        if sorted_sw:
            max_s = sorted_sw[-1][0]
            wn = we = wx = ws = 0.0
            for (s, w), (n, e, x, sk) in tm_weeks:
                dec = season_decay ** (max_s - s)
                wn += n * dec; we += e * dec; wx += x * dec; ws += sk * dec
            if wn > 0:
                latest_lookup[tm] = to_scores(wn, we, wx, ws)
    return causal_lookup, latest_lookup


def classify_timing_v32(tied, has_poss, qtr, qsec, quarter_end, down, ydstogo, yl100):
    """Exact parity with Comeback_Ticker_v3_2.html Entry Timing rules."""
    if quarter_end == 1 or (qtr == 4 and 105 <= qsec <= 130) or qsec <= 5 or qsec >= 895:
        return 'OPTIMAL_BREAK'
    if (not tied) and has_poss and down == 1 and ydstogo == 10 and yl100 >= 60:
        return 'OPTIMAL_POSS_FLIP'
    if (not tied) and (not has_poss):
        if down >= 3 or yl100 >= 65:
            return 'OPTIMAL_DEF_STOP'
        return 'WAIT_OPP_DRIVING'
    return 'WAIT_POSS_INFLATION'


def compute_viability_v32(cap_index, qb_epa, sacks_allowed, ypp_diff, t_3pct, l_3pct,
                          to_diff, has_rz_data, t_rzpct, pre_spread_trail, is_div, is_home_dog,
                          adverse_wx, in_window, in_deficit, deficit, qtr, qsec):
    """Exact parity with Comeback_Ticker_v3_2.html 5-Pillar Viability Score (referees in Shadow Mode)."""
    sack_pen = 4 if sacks_allowed >= 4 else (2 if sacks_allowed >= 3 else 0)
    qb_bonus = max(-7.0, min(8.0, qb_epa * 42.0))
    p1 = round(max(3.0, min(25.0, ((cap_index - 4.8) / 4.6) * 16.0 + 4.0 + qb_bonus - sack_pen)))

    p2 = round(max(2.0, min(20.0, 10.0 + ypp_diff * 4.5 + (t_3pct - l_3pct) * 0.12)))

    to_unlucky = max(0, -to_diff)
    is_outgaining = ypp_diff >= 0.40
    rz_bonus = 4 if (has_rz_data and t_rzpct <= 40 and is_outgaining) else 0
    if to_unlucky > 0:
        if is_outgaining:
            p3 = round(max(8.0, min(20.0, 10.0 + to_unlucky * 4.5 + rz_bonus)))
        else:
            p3 = round(max(3.0, min(8.0, 7.0 - to_unlucky * 1.5)))
    else:
        p3 = round(8.0 + rz_bonus)

    talent_pts = (-pre_spread_trail) * 0.75
    intang_pts = (3.5 if is_div else 0.0) + (2.0 if is_home_dog else 0.0) - (3.5 if adverse_wx else 0.0)
    p4 = round(max(2.0, min(20.0, 10.0 + talent_pts + intang_pts)))

    if deficit >= 15:
        p5 = 2
    elif qtr == 4 and qsec < 240:
        p5 = 4
    elif in_window and 4 <= deficit <= 10:
        p5 = 15
    elif in_window and deficit <= 14:
        p5 = 12
    elif qtr <= 2:
        p5 = 11
    else:
        p5 = 8

    score = max(10, min(98, round(p1 + p2 + p3 + p4 + p5)))
    return score, (p1, p2, p3, p4, p5)


# =============================================================================
# FULL RETROACTIVE AUDIT RUNNER (Requires numpy, pandas, scipy, pyarrow)
# =============================================================================

def run_audit(seasons, no_download=False, skip_export=False, refresh_latest=False):
    import numpy as np
    import pandas as pd
    from scipy.optimize import minimize

    audit_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(audit_dir, "nflverse_cache")
    os.makedirs(data_dir, exist_ok=True)

    max_season = max(seasons)
    urls = {
        f"pbp_{yr}.parquet": f"https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_{yr}.parquet"
        for yr in seasons
    }
    urls["officials.parquet"] = "https://github.com/nflverse/nflverse-data/releases/download/officials/officials.parquet"

    refresh_targets = {f"pbp_{max_season}.parquet", "officials.parquet"} if refresh_latest else set()
    for fn, url in urls.items():
        dest = os.path.join(data_dir, fn)
        should_fetch = (not os.path.exists(dest)) or (fn in refresh_targets)
        if should_fetch:
            if no_download:
                if not os.path.exists(dest):
                    raise FileNotFoundError(f"Missing cached file {dest} (--no-download enabled)")
                continue
            action = "Refreshing" if os.path.exists(dest) else "Downloading"
            print(f"{action} {fn} from nflverse-data...")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            tmp_dest = dest + ".tmp"
            with urllib.request.urlopen(req, timeout=90) as resp, open(tmp_dest, "wb") as out_f:
                out_f.write(resp.read())
            os.replace(tmp_dest, dest)

    use_cols = [
        'season', 'week', 'season_type', 'game_id', 'home_team', 'away_team',
        'qtr', 'quarter_seconds_remaining', 'game_seconds_remaining', 'quarter_end',
        'posteam', 'defteam', 'yardline_100', 'down', 'ydstogo', 'play_type',
        'total_home_score', 'total_away_score', 'home_score', 'away_score',
        'home_timeouts_remaining', 'away_timeouts_remaining',
        'spread_line', 'div_game', 'roof', 'temp', 'wind', 'surface',
        'yards_gained', 'rush_attempt', 'pass_attempt', 'sack', 'penalty', 'penalty_yards',
        'interception', 'fumble_lost', 'third_down_converted', 'third_down_failed',
        'touchdown', 'epa', 'qb_epa', 'passer_player_name',
        'home_wp', 'vegas_home_wp'
    ]

    dfs = [pd.read_parquet(os.path.join(data_dir, f"pbp_{yr}.parquet"), columns=use_cols) for yr in seasons]
    pbp = pd.concat(dfs, ignore_index=True)

    off = pd.read_parquet(os.path.join(data_dir, "officials.parquet"))
    refs = off[off['position'] == 'Referee'][['game_id', 'official_name']].drop_duplicates('game_id')
    refs = refs.rename(columns={'official_name': 'referee'})
    pbp = pbp.merge(refs, on='game_id', how='left')

    # Strictly causal expanding-window QB passing EPA & objective team rally priors
    pass_plays = pbp[(pbp['pass_attempt'] == 1) & pbp['passer_player_name'].notna() & pbp['qb_epa'].notna()]
    weekly_qb = pass_plays.groupby(['season', 'week', 'passer_player_name']).agg(
        dropbacks=('qb_epa', 'count'),
        epa_sum=('qb_epa', 'sum')
    ).reset_index().rename(columns={'passer_player_name': 'qb'})
    causal_qb_lookup, latest_qb_epa = compute_causal_qb_epa_lookup(weekly_qb.to_dict('records'))

    tm_pass = pbp[(pbp['pass_attempt'] == 1) & pbp['posteam'].notna() & pbp['epa'].notna()].copy()
    tm_pass['is_expl'] = (tm_pass['yards_gained'].fillna(0) >= 20).astype(float)
    tm_pass['is_sack'] = (tm_pass['sack'].fillna(0) == 1).astype(float)
    weekly_tm = tm_pass.groupby(['season', 'week', 'posteam']).agg(
        dropbacks=('epa', 'count'),
        epa_sum=('epa', 'sum'),
        expl_sum=('is_expl', 'sum'),
        sack_sum=('is_sack', 'sum')
    ).reset_index().rename(columns={'posteam': 'team'})
    causal_team_lookup, latest_team_priors = compute_causal_team_rally_priors(weekly_tm.to_dict('records'))

    print(f"Loaded {len(pbp):,} plays across {pbp['game_id'].nunique()} games ({min(seasons)}–{max(seasons)}).")
    for yr in seasons:
        sub = pbp[pbp['season'] == yr]
        print(f"  {yr}: {sub['game_id'].nunique()} games (weeks {int(sub['week'].min())}-{int(sub['week'].max())})")

    def sigmoid_arr(x):
        return 1.0 / (1.0 + np.exp(-np.clip(x, -20.0, 20.0)))

    def eval_v32_logit(vec, weights):
        return sum(a * b for a, b in zip(vec, weights))

    # =========================================================================
    # PASS 1: COLLECT CAUSAL SNAPSHOTS (30s GAME-CLOCK POLLS)
    # =========================================================================
    poll_records = []
    game_groups = list(pbp.groupby('game_id', sort=False))

    # First pass collects all qualifying snapshots to fit strictly out-of-sample train->test weights
    for game_id, gdf in game_groups:
        gdf = gdf.reset_index(drop=True)
        first = gdf.iloc[0]
        season = int(first['season'])
        week = int(first['week'])
        home = norm_abbr(first['home_team'])
        away = norm_abbr(first['away_team'])
        final_home = int(first['home_score'])
        final_away = int(first['away_score'])
        if final_home == final_away:
            continue
        home_won = (final_home > final_away)

        spread_away = float(first['spread_line']) if pd.notna(first['spread_line']) else 0.0
        div_game = int(first['div_game']) if pd.notna(first['div_game']) else 0
        roof = str(first['roof']) if pd.notna(first['roof']) else 'outdoors'
        temp = float(first['temp']) if pd.notna(first['temp']) else 65.0
        wind = float(first['wind']) if pd.notna(first['wind']) else 5.0
        referee = str(first['referee']) if pd.notna(first['referee']) else 'Unknown'
        is_indoor = roof in ('dome', 'closed')
        adverse_wx = int((not is_indoor) and ((wind >= 15.0) or (temp <= 35.0)))

        stats = {
            home: {'plays': 0, 'yds': 0.0, 'to': 0, '3c': 0, '3a': 0, 'rz_drives': set(), 'rz_tds': 0, 'sacks': 0, 'last_qb': None, 'start_qb': None},
            away: {'plays': 0, 'yds': 0.0, 'to': 0, '3c': 0, '3a': 0, 'rz_drives': set(), 'rz_tds': 0, 'sacks': 0, 'last_qb': None, 'start_qb': None}
        }
        last_polled_gsec = 99999.0
        prev_smooth_v30 = {}  # keyed by trail_team (fixes lead-flip leak)

        for _, row in gdf.iterrows():
            if pd.isna(row['qtr']):
                continue
            qtr = int(row['qtr'])
            if qtr > 4:
                continue  # Strictly exclude OT from Q3/Q4 comeback window
            qsec = float(row['quarter_seconds_remaining']) if pd.notna(row['quarter_seconds_remaining']) else 0.0
            gsec = float(row['game_seconds_remaining']) if pd.notna(row['game_seconds_remaining']) else 0.0
            ptype = str(row['play_type']) if pd.notna(row['play_type']) else ''
            pos_team = norm_abbr(row['posteam']) if pd.notna(row['posteam']) else ''

            should_poll = (
                (pos_team in (home, away))
                and (ptype in ('run', 'pass', 'punt', 'field_goal', 'qb_kneel', 'qb_spike'))
                and ((last_polled_gsec - gsec >= 28.0) or (qsec >= 895.0 and last_polled_gsec - gsec >= 5.0))
            )

            if should_poll:
                last_polled_gsec = gsec
                h_score = int(row['total_home_score']) if pd.notna(row['total_home_score']) else 0
                a_score = int(row['total_away_score']) if pd.notna(row['total_away_score']) else 0
                tied = (h_score == a_score)
                away_trailing = (a_score < h_score)
                trail_team = away if away_trailing else home
                lead_team = home if away_trailing else away
                deficit = abs(h_score - a_score)
                has_poss = (pos_team == trail_team)
                pre_spread_trail = spread_away if away_trailing else -spread_away
                h_to = int(row['home_timeouts_remaining']) if pd.notna(row['home_timeouts_remaining']) else 3
                a_to = int(row['away_timeouts_remaining']) if pd.notna(row['away_timeouts_remaining']) else 3
                trail_to = a_to if away_trailing else h_to
                lead_to = h_to if away_trailing else a_to
                yl100 = float(row['yardline_100']) if pd.notna(row['yardline_100']) else 50.0
                down = int(row['down']) if pd.notna(row['down']) else 1
                ydstogo = float(row['ydstogo']) if pd.notna(row['ydstogo']) else 10.0

                sec_rem = max(1.0, (4 - qtr) * 900.0 + qsec)
                elapsed = (3600.0 - sec_rem) / 3600.0
                time_rem_frac = max(0.025, sec_rem / 3600.0)
                sigma_rem = 13.45 * math.sqrt(time_rem_frac)
                eff_deficit = 0.0 if tied else float(deficit)

                # Symmetric offensive EP for whoever holds the ball + timeout differential
                off_ep = max(-0.8, (((100.0 - yl100) / 100.0) * 5.4 - 0.4) - ((down - 1) * 0.55 + max(0.0, ydstogo - 7.0) * 0.07))
                to_ep = (trail_to - lead_to) * 0.25
                pos_ep = (off_ep if has_poss else -off_ep) + to_ep

                spread_pts_rem = (-pre_spread_trail) * (time_rem_frac ** 0.75)
                raw_base_logit = 1.65 * (((-eff_deficit + pos_ep) / sigma_rem) + 0.92 * (spread_pts_rem / sigma_rem))
                neutral_base_logit = 1.65 * (((-eff_deficit + to_ep) / sigma_rem) + 0.92 * (spread_pts_rem / sigma_rem))
                live_poss_delta = raw_base_logit - neutral_base_logit

                ts, ls = stats[trail_team], stats[lead_team]
                t_ypp = (ts['yds'] / ts['plays']) if ts['plays'] >= 5 else None
                l_ypp = (ls['yds'] / ls['plays']) if ls['plays'] >= 5 else None
                raw_ypp_diff = (t_ypp - l_ypp) if (t_ypp is not None and l_ypp is not None) else 0.0
                ypp_diff = max(-3.5, min(3.5, raw_ypp_diff))
                to_diff = ls['to'] - ts['to']
                to_unlucky = max(0, -to_diff)
                to_gated = to_unlucky if (ypp_diff >= 0.40) else 0
                t_3pct = round((ts['3c'] / ts['3a']) * 100) if ts['3a'] > 0 else 40
                l_3pct = round((ls['3c'] / ls['3a']) * 100) if ls['3a'] > 0 else 40
                has_rz = len(ts['rz_drives']) > 0
                t_rzpct = round((ts['rz_tds'] / len(ts['rz_drives'])) * 100) if has_rz else 50

                active_qb = ts['last_qb'] or ''
                start_qb = ts['start_qb'] or active_qb
                causal_qb_epa = causal_qb_lookup.get((season, week, active_qb), QB_PRIOR_MEAN_EPA)
                starter_qb_epa = causal_qb_lookup.get((season, week, start_qb), QB_PRIOR_MEAN_EPA)
                qb_dropoff = min(0.0, causal_qb_epa - starter_qb_epa)

                # Objective causal team rally priors (falls back to neutral 7.0 in Week 1 of 2024)
                tm_prior = causal_team_lookup.get((season, week, trail_team), {'passEpa': 7.0, 'explosive': 7.0, 'passPro': 7.0, 'index': 7.0})
                cap_index = tm_prior['index']
                z_cap = (cap_index - 7.0) / 1.5

                # Legacy v2.5 & v3.0 predictions for benchmarking
                raw_blown = TEAM_BLOWN_PCT.get(lead_team, 17.6)
                blown_shift = 0.48 * ((raw_blown - 17.6) / 10.0) * (0.4 + 0.6 * elapsed)
                qb_rate = QB_CLUTCH_RATE.get(active_qb, 1.55)
                qb_shift = 0.36 * ((qb_rate - 1.55) / 1.5) * (0.35 + 0.65 * elapsed)
                fav_shift = 0.05 if (pre_spread_trail < 0 and sec_rem >= 240) else 0.0
                lp = STICKY_PRIORS.get(lead_team, {'pbj': 0, 'wrMan': 69, 'twoHigh': 45, 'qbPress': 74})
                tp = STICKY_PRIORS.get(trail_team, {'pbj': 0, 'wrMan': 69, 'twoHigh': 45, 'qbPress': 74})
                sticky_shift = 0.14 * (-(lp['pbj'] / 10.0) * 0.55 + ((tp['wrMan'] - 69.0) / 10.0) * 0.45 + ((tp['qbPress'] - 75.0) / 15.0) * 0.35)
                trail_pass_epa_v3 = max(-0.25, min(0.30, ypp_diff * 0.09 + 0.04)) if (t_ypp is not None and l_ypp is not None) else 0.05

                logit_v25 = raw_base_logit + blown_shift + qb_shift + (0.95 * 0.05 * (0.5 + 0.5 * time_rem_frac)) + fav_shift + sticky_shift
                wp_v25 = max(1.0, min(92.0, (1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, logit_v25))))) * 100.0))

                in_window = (qtr == 3) or (qtr == 4 and qsec >= 240.0)
                in_deficit = (4 <= deficit <= 14)

                epa_s30 = 0.95 * trail_pass_epa_v3 * (0.5 + 0.5 * time_rem_frac)
                to_s30 = 0.16 * to_unlucky * (0.4 + 0.6 * time_rem_frac)
                sw_s30 = 0.078 if (in_window and 7 <= deficit <= 14 and trail_pass_epa_v3 >= 0.10 and to_diff <= -1) else 0.0
                cap_s30 = (0.28 * z_cap + (-0.10 if ts['sacks'] >= 4 else 0.0)) * (0.45 + 0.55 * elapsed)
                sh_30 = blown_shift + qb_shift + epa_s30 + to_s30 + sw_s30 + fav_shift + sticky_shift + cap_s30
                raw_wp30 = max(0.01, min(0.92, 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, raw_base_logit + sh_30))))))
                neu_wp30 = max(0.01, min(0.92, 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, neutral_base_logit + sh_30))))))
                tgt_30 = (0.70 * neu_wp30 + 0.30 * raw_wp30) * 100.0
                wp_v30 = (0.65 * tgt_30 + 0.35 * prev_smooth_v30[trail_team]) if trail_team in prev_smooth_v30 else tgt_30
                prev_smooth_v30[trail_team] = wp_v30

                viab_v32, _ = compute_viability_v32(
                    cap_index, causal_qb_epa, ts['sacks'], ypp_diff, t_3pct, l_3pct,
                    to_diff, has_rz, t_rzpct, pre_spread_trail, bool(div_game), (not tied) and (not away_trailing),
                    bool(adverse_wx), in_window, in_deficit, deficit, qtr, qsec
                )
                timing_tag = classify_timing_v32(
                    tied, has_poss, qtr, qsec, int(row['quarter_end'] or 0), down, ydstogo, yl100
                )

                h_wp = float(row['home_wp']) if pd.notna(row['home_wp']) else 0.5
                vh_wp = float(row['vegas_home_wp']) if pd.notna(row['vegas_home_wp']) else h_wp
                nfl_wp = ((1.0 - h_wp) if away_trailing else h_wp) * 100.0
                vegas_wp = ((1.0 - vh_wp) if away_trailing else vh_wp) * 100.0
                fair_spread = vegas_fair_live_spread(vegas_wp, sec_rem)

                trail_won = 1 if ((away_trailing and not home_won) or ((not away_trailing) and home_won)) else 0
                final_trail_margin = (final_away - final_home) if away_trailing else (final_home - final_away)

                if (not tied) and in_window and in_deficit:
                    poll_records.append({
                        'season': season, 'week': week, 'game_id': game_id,
                        'matchup': f"{away}@{home}", 'trail_team': trail_team, 'lead_team': lead_team,
                        'is_home_dog': 0 if away_trailing else 1,
                        'qtr': qtr, 'qsec': qsec, 'sec_rem': sec_rem, 'deficit': deficit,
                        'has_poss': 1 if has_poss else 0, 'pre_spread_trail': pre_spread_trail,
                        'neutral_base_logit': neutral_base_logit, 'live_poss_delta': live_poss_delta,
                        'z_cap': z_cap, 'cap_index': cap_index, 'causal_qb_epa': causal_qb_epa,
                        'qb_dropoff': qb_dropoff,
                        'ypp_diff': ypp_diff, 'to_diff': to_diff, 'to_unlucky': to_unlucky,
                        'to_gated': to_gated, 'sacks_allowed': ts['sacks'],
                        'sacks_4plus': 1 if ts['sacks'] >= 4 else 0,
                        'adverse_wx': adverse_wx, 'div_game': div_game, 'referee': referee,
                        'viability_v32': viab_v32, 'timing_tag': timing_tag,
                        'wp_v25': wp_v25, 'wp_v30': wp_v30, 'nfl_wp': nfl_wp, 'vegas_wp': vegas_wp,
                        'vegas_fair_spread': fair_spread,
                        'trail_won': trail_won, 'final_trail_margin': final_trail_margin,
                        'beat_entry_deficit': 1 if (final_trail_margin > -deficit) else 0,
                        'covered_vegas_fair': 1 if (final_trail_margin + fair_spread > 0) else 0,
                        'covered_vegas_vig': 1 if (final_trail_margin + fair_spread - 0.5 > 0) else 0,
                        'final_score': f"{away} {final_away}-{final_home} {home}"
                    })

            # Update cumulative live box score AFTER pre-snap poll
            if pos_team in (home, away) and ptype in ('run', 'pass'):
                st = stats[pos_team]
                st['plays'] += 1
                st['yds'] += float(row['yards_gained']) if pd.notna(row['yards_gained']) else 0.0
                if pd.notna(row['interception']) and row['interception'] == 1:
                    st['to'] += 1
                if pd.notna(row['fumble_lost']) and row['fumble_lost'] == 1:
                    st['to'] += 1
                if pd.notna(row['third_down_converted']) and row['third_down_converted'] == 1:
                    st['3c'] += 1
                    st['3a'] += 1
                elif pd.notna(row['third_down_failed']) and row['third_down_failed'] == 1:
                    st['3a'] += 1
                if pd.notna(row['yardline_100']) and float(row['yardline_100']) <= 20:
                    st['rz_drives'].add((qtr, int(row['total_home_score'] or 0), int(row['total_away_score'] or 0)))
                    if pd.notna(row['touchdown']) and row['touchdown'] == 1:
                        st['rz_tds'] += 1
                if pd.notna(row['sack']) and row['sack'] == 1:
                    st['sacks'] += 1
                if pd.notna(row['passer_player_name']):
                    st['last_qb'] = str(row['passer_player_name'])
                    if st['start_qb'] is None:
                        st['start_qb'] = st['last_qb']

    polls_df = pd.DataFrame(poll_records)
    # Equal game weighting (each game sums to 1.0 regardless of how many polls fell in window)
    polls_df['game_weight'] = 1.0 / polls_df.groupby('game_id')['game_id'].transform('count')

    def build_X_v32(df):
        return np.column_stack([
            np.ones(len(df)),
            df['neutral_base_logit'].values,
            df['live_poss_delta'].values,
            df['ypp_diff'].values,
            df['to_unlucky'].values,
            df['to_gated'].values,
            df['is_home_dog'].values,
            df['adverse_wx'].values,
            df['div_game'].values,
            df['sacks_4plus'].values,
            df['qb_dropoff'].values
        ])

    def fit_weighted_logit(df, l2=0.005):
        X = build_X_v32(df)
        y = df['trail_won'].values.astype(float)
        sw = df['game_weight'].values / np.sum(df['game_weight'].values)

        def loss(w):
            p = np.clip(sigmoid_arr(X @ w), 1e-7, 1.0 - 1e-7)
            return -float(np.sum(sw * (y * np.log(p) + (1.0 - y) * np.log(1.0 - p)))) + l2 * float(np.sum(w[1:] ** 2))

        res = minimize(loss, np.zeros(X.shape[1]), method='BFGS')
        return res.x

    def game_level_brier_metrics(df, prob_col):
        g_agg = df.groupby('game_id').apply(
            lambda g: pd.Series({
                'brier': float(np.mean(((g[prob_col] / 100.0) - g['trail_won']) ** 2)),
                'logloss': float(-np.mean(
                    g['trail_won'] * np.log(np.clip(g[prob_col] / 100.0, 1e-6, 1 - 1e-6))
                    + (1 - g['trail_won']) * np.log(np.clip(1 - g[prob_col] / 100.0, 1e-6, 1 - 1e-6))
                ))
            }),
            include_groups=False
        )
        snap_brier = float(np.mean(((df[prob_col] / 100.0) - df['trail_won']) ** 2))
        return float(g_agg['brier'].mean()), float(g_agg['logloss'].mean()), snap_brier, g_agg['brier']

    def paired_cluster_bootstrap(brier_a, brier_b, n_boot=1000, seed=42):
        diffs = (brier_a - brier_b).values
        rng = np.random.default_rng(seed)
        boots = np.array([np.mean(rng.choice(diffs, size=len(diffs), replace=True)) for _ in range(n_boot)])
        mean_d = float(np.mean(diffs))
        lo, hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
        p_val = float(2.0 * min(np.mean(boots >= 0), np.mean(boots <= 0)))
        return mean_d, lo, hi, p_val

    # Train strictly on earlier seasons -> Out-of-sample test on latest season
    test_season = max(seasons)
    train_seasons = [s for s in seasons if s < test_season]
    train_df = polls_df[polls_df['season'].isin(train_seasons)].copy()
    test_df = polls_df[polls_df['season'] == test_season].copy()

    w_train = fit_weighted_logit(train_df, l2=0.005)
    w_full = fit_weighted_logit(polls_df, l2=0.004)

    # Apply strictly causal OOS predictions to test_season and full-fit to earlier seasons for diagnostics
    polls_df['wp_v32_raw'] = np.where(
        polls_df['season'] == test_season,
        np.clip(sigmoid_arr(build_X_v32(polls_df) @ w_train), 0.01, 0.92) * 100.0,
        np.clip(sigmoid_arr(build_X_v32(polls_df) @ w_full), 0.01, 0.92) * 100.0
    )

    # Apply 0.72/0.28 EMA smoothing per (game_id, trail_team) & 2-poll hysteresis lock for TRUE v3.2 locked windows!
    locked_windows = []
    smoothed_list = []
    for gid, gdf in polls_df.groupby('game_id', sort=False):
        prev_s = {}
        win_status = 'IDLE'
        win_streak = 0
        win_team = None
        lock_rec = None

        for idx, r in gdf.iterrows():
            tt = r['trail_team']
            raw_p = float(r['wp_v32_raw'])
            sm_p = (0.72 * raw_p + 0.28 * prev_s[tt]) if tt in prev_s else raw_p
            prev_s[tt] = sm_p
            smoothed_list.append((idx, sm_p))

            if win_team != tt:
                win_status, win_streak, win_team = 'IDLE', 0, tt

            # Data-driven alert gate: Fav/Close (<= +2.5 pregame) + suppress WAIT_OPP_DRIVING traps
            is_fav_or_close = float(r['pre_spread_trail']) <= 2.5
            opp_driving = (r['timing_tag'] == 'WAIT_OPP_DRIVING')
            qual = (sm_p >= 22.0) and (r['viability_v32'] >= 55) and is_fav_or_close and (not opp_driving)
            stay = (sm_p >= 18.0) and (r['viability_v32'] >= 48) and is_fav_or_close
            if win_status == 'LOCKED':
                if not stay:
                    win_status, win_streak = 'IDLE', 0
            elif qual:
                win_streak += 1
                win_status = 'LOCKED' if win_streak >= 2 else 'BUILDING'
            elif not opp_driving:
                win_status, win_streak = 'IDLE', 0

            if win_status == 'LOCKED' and lock_rec is None:
                lock_rec = {
                    'season': int(r['season']), 'week': int(r['week']), 'game_id': gid,
                    'matchup': r['matchup'], 'trail_team': tt, 'lead_team': r['lead_team'],
                    'is_home_dog': int(r['is_home_dog']),
                    'entry_qtr': int(r['qtr']), 'entry_qsec': float(r['qsec']),
                    'entry_deficit': int(r['deficit']),
                    'entry_wp_v32': round(sm_p, 2),
                    'entry_nfl_wp': round(float(r['nfl_wp']), 2),
                    'entry_vegas_wp': round(float(r['vegas_wp']), 2),
                    'vegas_fair_live_spread': round(float(r['vegas_fair_spread']), 2),
                    'viability_v32': int(r['viability_v32']),
                    'ypp_diff': round(float(r['ypp_diff']), 2),
                    'to_diff': int(r['to_diff']),
                    'pre_spread_trail': float(r['pre_spread_trail']),
                    'timing_tag': r['timing_tag'],
                    'div_game': int(r['div_game']), 'adverse_wx': int(r['adverse_wx']),
                    'referee': r['referee'],
                    'min_deficit_after': int(r['deficit']),
                    'max_vegas_wp_after': round(float(r['vegas_wp']), 2),
                    'max_v32_wp_after': round(sm_p, 2),
                    'trail_won': int(r['trail_won']),
                    'beat_entry_deficit': int(r['beat_entry_deficit']),
                    'covered_vegas_fair': int(r['covered_vegas_fair']),
                    'covered_vegas_vig': int(r['covered_vegas_vig']),
                    'final_score': r['final_score']
                }
            elif lock_rec is not None:
                # Update subsequent peak model WP, Vegas WP, and min deficit (fixes v3.0 dead column bug!)
                if tt == lock_rec['trail_team']:
                    lock_rec['min_deficit_after'] = min(lock_rec['min_deficit_after'], int(r['deficit']))
                    lock_rec['max_vegas_wp_after'] = max(lock_rec['max_vegas_wp_after'], round(float(r['vegas_wp']), 2))
                    lock_rec['max_v32_wp_after'] = max(lock_rec['max_v32_wp_after'], round(sm_p, 2))
                else:
                    # Lead flipped in favor of our tracked comeback team!
                    lock_rec['min_deficit_after'] = min(lock_rec['min_deficit_after'], -int(r['deficit']))
                    lock_rec['max_vegas_wp_after'] = max(lock_rec['max_vegas_wp_after'], round(100.0 - float(r['vegas_wp']), 2))
                    lock_rec['max_v32_wp_after'] = max(lock_rec['max_v32_wp_after'], round(100.0 - sm_p, 2))

        if lock_rec is not None:
            if lock_rec['trail_won'] == 1:
                lock_rec['min_deficit_after'] = min(lock_rec['min_deficit_after'], 0)
                lock_rec['max_vegas_wp_after'] = 100.0
            locked_windows.append(lock_rec)

    sm_series = pd.Series(dict(smoothed_list))
    polls_df['wp_v32'] = sm_series
    locks_df = pd.DataFrame(locked_windows)

    # =========================================================================
    # REPORT: STRICTLY CAUSAL OUT-OF-SAMPLE BRIER + PAIRED CLUSTER BOOTSTRAP
    # =========================================================================
    p_test = polls_df[polls_df['season'] == test_season]
    print(f"\n=== 1. STRICTLY CAUSAL OUT-OF-SAMPLE EVALUATION ({test_season}, N={len(p_test):,} polls, {p_test['game_id'].nunique()} games) ===")
    brier_series = {}
    for label, col in [('v2.5 (Frozen)', 'wp_v25'), ('v3.0 (Uncalibrated)', 'wp_v30'),
                       ('v3.2 Causal (Raw)', 'wp_v32_raw'), ('v3.2 Causal (EMA)', 'wp_v32'),
                       ('nflfastR Baseline', 'nfl_wp'), ('nflfastR Vegas Proxy', 'vegas_wp')]:
        gb, gll, sb, bs = game_level_brier_metrics(p_test, col)
        brier_series[col] = bs
        print(f"  {label:24s} | Game-Brier: {gb:.4f} | Snap-Brier: {sb:.4f} | Game-LogLoss: {gll:.4f}")

    diff_m, lo, hi, pval = paired_cluster_bootstrap(brier_series['wp_v32'], brier_series['vegas_wp'])
    print(f"  Paired Game-Clustered Bootstrap (v3.2 - Vegas): {diff_m:+.4f} (95% CI [{lo:+.4f}, {hi:+.4f}], p={pval:.3f})")

    print(f"\n=== 2. EQUAL-GAME-WEIGHTED FEATURE WEIGHTS (Trained {train_seasons}) ===")
    for fn, wv in zip(V32_FEAT_NAMES, w_train):
        print(f"  {fn:52s}: w = {wv:+7.4f} (~{0.1875 * wv * 100:+5.2f} pp at 25% WP)")

    # =========================================================================
    # REPORT: HONEST LOCKED-WINDOW AUDIT (FAIR LIVE SPREAD & POWER-VIG ML ROI)
    # =========================================================================
    print(f"\n=== 3. v3.2 LOCKED WINDOWS AUDIT (N={len(locks_df)} total, N={(locks_df['season']==test_season).sum()} in {test_season}) ===")
    for lbl, sub in [("ALL SEASONS", locks_df), (f"OOS {test_season}", locks_df[locks_df['season'] == test_season])]:
        if len(sub) == 0:
            continue
        n = len(sub)
        wins = int(sub['trail_won'].sum())
        lo_w, hi_w = wilson_ci(wins, n)
        sharp_roi = np.mean([
            (1.0 / power_vig_implied_prob(v / 100.0, 0.045) - 1.0) if y == 1 else -1.0
            for v, y in zip(sub['entry_vegas_wp'], sub['trail_won'])
        ]) * 100.0
        retail_roi = np.mean([
            (1.0 / power_vig_implied_prob(v / 100.0, 0.070) - 1.0) if y == 1 else -1.0
            for v, y in zip(sub['entry_vegas_wp'], sub['trail_won'])
        ]) * 100.0
        print(f"  [{lbl}] N={n}: Win {wins}/{n} ({wins/n*100:.1f}%, 95% CI {lo_w*100:.1f}-{hi_w*100:.1f}%) vs Vegas {sub['entry_vegas_wp'].mean():.1f}%")
        print(f"    Avg Entry Deficit: +{sub['entry_deficit'].mean():.2f} vs Vegas Fair Live Line: +{sub['vegas_fair_live_spread'].mean():.2f}")
        print(f"    Beat Entry Deficit: {sub['beat_entry_deficit'].mean()*100:.1f}% | Vegas Fair Spread Cover: {sub['covered_vegas_fair'].mean()*100:.1f}% | Vegas -0.5pt Vig Cover: {sub['covered_vegas_vig'].mean()*100:.1f}% | Hedge >=45% WP: {(sub['max_vegas_wp_after']>=45).mean()*100:.1f}%")
        print(f"    Power-Vig ML ROI: Sharp(4.5% hold) {sharp_roi:+.1f}% | Retail(7.0% hold) {retail_roi:+.1f}%")

    # Rally Index calibration check (monotonic >=45% WP hedge reach)
    locks_df['rally_tier'] = pd.cut(locks_df['viability_v32'], bins=[0, 64, 74, 100], labels=['R 55-64', 'R 65-74', 'R 75+'])
    print("\n  Rally Index Hedge-Reach Monotonicity (Gated Fav/Close Windows):")
    for rt, grp in locks_df.groupby('rally_tier', observed=False):
        if len(grp):
            print(f"    {str(rt):8s} | N={len(grp):3d} | Hedge >=45% WP: {(grp['max_vegas_wp_after']>=45).mean()*100:5.1f}% | Fair Spread Cover: {grp['covered_vegas_fair'].mean()*100:5.1f}% | Outright Win: {grp['trail_won'].mean()*100:5.1f}%")

    # =========================================================================
    # REPORT: CAUSAL REFEREE CREW SHADOW EVALUATION (2024–25 -> 2026)
    # =========================================================================
    game_lvl = polls_df.sort_values('sec_rem', ascending=False).drop_duplicates('game_id').copy()
    ref_train = game_lvl[game_lvl['season'].isin(train_seasons)].groupby('referee').agg(
        n_tr=('trail_won', 'count'),
        win_tr=('trail_won', 'mean'),
        veg_tr=('vegas_wp', lambda s: float(np.mean(s)) / 100.0)
    )
    ref_train['shrunk_res_tr'] = (ref_train['win_tr'] - ref_train['veg_tr']) * (ref_train['n_tr'] / (ref_train['n_tr'] + 30.0))

    ref_all = game_lvl.groupby('referee').agg(
        qualifying_games=('trail_won', 'count'),
        comeback_win_pct=('trail_won', lambda s: round(float(np.mean(s)) * 100.0, 2)),
        vegas_expected_pct=('vegas_wp', lambda s: round(float(np.mean(s)), 2))
    ).reset_index()
    ref_all['raw_residual_pct'] = (ref_all['comeback_win_pct'] - ref_all['vegas_expected_pct']).round(2)
    ref_all['shrunk_residual_pct'] = (ref_all['raw_residual_pct'] * (ref_all['qualifying_games'] / (ref_all['qualifying_games'] + 30.0))).round(2)
    ref_all = ref_all[ref_all['qualifying_games'] >= 10].sort_values('shrunk_residual_pct', ascending=False)

    # Test if adding causal prior-season referee residual helps 2026 OOS Brier
    p_test_ref = p_test.copy()
    p_test_ref['ref_prior'] = p_test_ref['referee'].map(ref_train['shrunk_res_tr']).fillna(0.0)
    logit_base = np.log(np.clip(p_test_ref['wp_v32'] / 100.0, 1e-4, 1 - 1e-4) / (1.0 - np.clip(p_test_ref['wp_v32'] / 100.0, 1e-4, 1 - 1e-4)))
    p_test_ref['wp_v32_plus_ref'] = np.clip(sigmoid_arr(logit_base + np.clip(2.0 * p_test_ref['ref_prior'], -0.18, 0.18)), 0.01, 0.92) * 100.0
    _, _, _, bs_ref = game_level_brier_metrics(p_test_ref, 'wp_v32_plus_ref')
    rdiff, rlo, rhi, rp = paired_cluster_bootstrap(bs_ref, brier_series['wp_v32'])
    print(f"\n=== 4. CAUSAL REFEREE SHADOW TEST ({test_season} OOS) ===")
    print(f"  Adding causal prior-season Ref residual: Brier delta = {rdiff:+.4f} (95% CI [{rlo:+.4f}, {rhi:+.4f}], p={rp:.3f})")

    if not skip_export:
        locks_df.to_csv(os.path.join(audit_dir, 'locked_windows_2024_2026.csv'), index=False)
        ref_all.to_csv(os.path.join(audit_dir, 'referee_crew_comeback_residuals_2024_2026.csv'), index=False)
        latest_sub = pbp[pbp['season'] == max_season]
        export_bundle = {
            'version': '3.2',
            'audit_meta': {
                'total_games': int(pbp['game_id'].nunique()),
                'total_plays': int(len(pbp)),
                'latest_season': int(max_season),
                'latest_season_games': int(latest_sub['game_id'].nunique()),
                'latest_season_max_week': int(latest_sub['week'].max()) if len(latest_sub) else 0,
            },
            'train_seasons': train_seasons,
            'test_season': test_season,
            'feature_names': V32_FEAT_NAMES,
            'weights_train_oos': [round(float(x), 4) for x in w_train],
            'weights_full': [round(float(x), 4) for x in w_full],
            'qb_shrink_epa_latest': latest_qb_epa,
            'team_rally_priors_latest': latest_team_priors,
            'referee_shadow_residuals': {
                row['referee']: round(float(row['shrunk_residual_pct']) / 100.0, 4)
                for _, row in ref_all.iterrows()
            }
        }
        with open(os.path.join(audit_dir, 'model_export_v3_2.json'), 'w') as f:
            json.dump(export_bundle, f, indent=2)
        print(f"\nExported updated CSVs and model_export_v3_2.json to {audit_dir}")


def main():
    parser = argparse.ArgumentParser(description='NFL Comeback Ticker Causal Retroactive Audit (v3.2)')
    parser.add_argument('--seasons', nargs='+', type=int, default=[2024, 2025, 2026])
    parser.add_argument('--no-download', action='store_true', help='Fail instead of downloading missing Parquet files')
    parser.add_argument('--refresh-latest', action='store_true', help='Re-download latest season PBP and officials Parquet files')
    parser.add_argument('--skip-export', action='store_true', help='Do not overwrite CSV/JSON artifacts')
    args = parser.parse_args()
    run_audit(args.seasons, no_download=args.no_download, skip_export=args.skip_export, refresh_latest=args.refresh_latest)


if __name__ == '__main__':
    main()
