# NFL Comeback Ticker — Complete Session Context, Architecture & Backtest Charter

**Last Updated:** December 14, 2026 (v3.2 Hardening, Causal Audit Overhaul & Shadow-Mode Governance)  
**Owner:** Lee Ortega

---

## 1. Folder Inventory

- **`Comeback_Ticker_v3_2.html`** — Latest production single-file interactive web app (mobile- & desktop-optimized, **genuinely zero external JS/CSS CDN dependencies** — embedded responsive CSS and inline SVGs). Double-click to run directly in Chrome or Safari on macOS, or AirDrop to iOS and open in Safari/Chrome.
- **`SESSION_CONTEXT_AND_ARCHITECTURE.md`** — This master reference covering the evolution (v2.5 → v3.0 → v3.1 → v3.2), mathematical formulas, empirical audit findings (including corrected fair-spread & sample-size caveats), Shadow-Mode governance, and weekly recursive self-improvement protocol.
- **`research/NFL_Comeback_Engine_Deep_Research.html`** — Standalone editorial deep-research report covering NFL live market efficiency, year-over-year scheme stability, Waze-style crowd perception gating, power devigging, and officiating crew dynamics.
- **`research/comeback_engine_architecture.jpg`** — Visual architecture diagram of the Comeback Engine pipeline.
- **`audit/run_retro_audit_2024_2026.py`** — Portable, strictly causal Python backtest script that fetches 2024–2026 `nflverse` Play-by-Play & Officials Parquet releases, computes expanding-window causal QB EPA (`K = 300`), replays 30-second polls with exact v3.2 parity, evaluates Vegas-implied fair live spreads & Power-Vig ML ROI, runs paired game-clustered Brier bootstraps, and exports updated CSVs + `model_export_v3_2.json`.
- **`audit/requirements.txt`** — Python dependencies (`numpy`, `pandas`, `scipy`, `pyarrow`) required to run the full Parquet backtest.
- **`audit/locked_windows_2024_2026.csv`** — Regenerated strictly causal, data-gated v3.2 ledger of **199 hysteresis-locked Fav/Close (`≤ +2.5`) comeback windows** from 2024 through 2026 Week 14 (including Vegas-implied fair live spread, fair/vig spread cover, peak model WP, peak Vegas WP, and min deficit).
- **`audit/referee_crew_comeback_residuals_2024_2026.csv`** — Regenerated comeback win-rate residuals across active NFL referee crews (`K = 30` shrinkage, 2024–2026; **Shadow Mode only** in v3.2).
- **`audit/model_export_v3_2.json`** — Machine-generated JSON artifact containing strictly causal feature weights (`weights_train_oos` & `weights_full`), `K = 300` shrunk QB passing EPA priors, objective `K = 250` 32-team rally priors (`team_rally_priors_latest`), and Shadow-Mode referee residuals synced into `Comeback_Ticker_v3_2.html`.
- **`scripts/sync_priors.py`** — One-command stdlib Python sync utility that reads `audit/model_export_v3_2.json` and updates `MODEL_WEIGHTS`, `REFEREE_SHADOW_RESIDUAL`, `QB_SHRINK_EPA` (preserving full-name aliases), and `TEAM_RALLY_PRIORS` inside `Comeback_Ticker_v3_2.html` via `// SYNC:START` / `// SYNC:END` markers (`--check` for CI drift verification).
- **`tests/test_comeback_engine.mjs`** — Node.js fixture test suite (13 suites) validating ESPN parsing, `yardsToEndzone`, drive-PBP mid-game backup QB detection, single-commit hysteresis, alert gating, Price Edge, Live Hedge Calculator, Adaptive Polling, Dual-Snapshot Audit, live ESPN injury scanning, and XSS/CSV escaping directly against `Comeback_Ticker_v3_2.html`.
- **`tests/test_audit_helpers.py`** — Stdlib Python unit tests (6 tests) verifying zero same-week QB/team prior leakage, Vegas fair live spread inversion, Power-Vig pricing, Python/JS parity, and `scripts/sync_priors.py` idempotency.
- **`archive/Comeback_Ticker_v3_1.html`** & **`archive/Comeback_Ticker_v3_0.html`** — Prior production snapshots preserved for reference.
- **`archive/initial_v2_5_spec.md`** — Initial Policy v2.5 specification document.

---

## 2. Evolution Across Versions (v2.5 → v3.0 → v3.1 → v3.2)

### Plain-English Overview
Although **Comeback Ticker** looks like a clean, minimal financial stock ticker on screen, every row runs a live NFL probability and execution engine under the hood. Rather than echoing raw scoreboard win probabilities—which swing wildly on every change of possession—the app blends pregame market talent priors, live ESPN box-score efficiency (yards per play, 3rd-down conversion rate, red-zone stalls, sacks allowed, and YPP-verified turnover luck), live drive-PBP active quarterback detection, divisional rivalry compression, and outdoor stadium weather.

On top of the probability engine, the app enforces strict execution and behavioral guardrails: it filters out 15+ point blowout mirages, overtime sudden-death states, and sub-4:00 fourth-quarter clock cliffs; locks alerts only after 2 distinct consecutive scoreboard updates; keeps Referee Crew residuals and local Eye-Test Field Notes strictly in **Shadow Mode (`0%` probability/viability weight)** with instant negative Caution Flags; and tracks 2-way Power-devigged `t₀ → t+5` Live Line Value (LLV) so any future weight update is backed by real live market evidence.

### Key Milestones Completed
1. **v2.5 (4-Track Deep Research & Ticker UX):** Minimal stock-ticker UI hiding backend math; structured Field Report chips (15m decay, 2-strike prune, 10m cooldown); inline SVG sparklines; Power-devigged Personal Live Line logger.
2. **v3.0 (Sustained Rate, 5-Pillar Viability & Auto-Audit):** Addressed the Wharton "Paradox of Blown Leads" touch-probability trap via possession-neutral smoothing, 2-poll hysteresis locking, background `summary?event=` enrichment, and an auto-graded **Weekly Performance Audit** sheet.
3. **v3.1 (777-Game Retroactive Audit):** Pruned franchise blown-lead reputation (`TEAM_BLOWN_PCT`), gated turnover luck on `+0.40` YPP advantage, added active QB / referee / weather parsing and consumer bet-angle tags.
4. **v3.2 (Critical Live Bug Fixes, Causal Backtest Integrity & Zero-CDN Hardening):**
   - **Fixed ESPN `yardLine` inversion:** Now reads `situation.yardsToEndzone` directly (with `possessionText` fallback), preventing ~4 EP errors and inverted `OPTIMAL · DEF STOP` vs `WAIT · OPP DRIVING` timing signals.
   - **Fixed 2-poll hysteresis bypass:** Decoupled `enrichLiveSummaries()` from hysteresis streak advancement (`commitMode: 'poll'` vs `'enrich'`) so Poll #1 enrichment refines WP without double-incrementing streak or double-smoothing EMA.
   - **Fixed mid-game backup QB detection:** Parses most recent pass/sack play from `summary.drives` play-by-play instead of highest cumulative attempts, catching mid-game QB injuries on the backup's very first snap.
   - **Fixed lead-flip, tied-game, unknown-possession & OT bugs:** Keyed EMA/sparklines/hysteresis by `(gameId, trailTeam)`; stored `boxStats` per side (`away`/`home`) to eliminate tie-state mismatches; defaulted unknown possession to `null` (neutral logit, no phantom pregame possession dots); excluded OT from Q3/Q4 comeback windows; added `LA → LAR` / `JAC → JAX` aliases.
   - **Enforced Shadow Mode & statistical honesty:** Returned Referee Crew residuals and Eye-Test Field Notes to strict `0%` WP/Viability weight; guarded indoor domes from `weather_spike`; removed unverified `+{deficit}.5` live-cover and small-sample (`N=16`) ML ROI claims; gated active Bet-Angle tags strictly on `LOCKED` spots (`BUILDING` shows `WATCH`).
   - **Upgraded 2-Way Power Devig + `t+5` LLV Logger:** Accepts negative live MLs, optional opposite-side ML for true 2-way Power devigging, optional live spread, `t+5` LLV bps tracking, and fixed the `slice(-150)` vs `unshift()` persistence bug.
   - **Data-Driven Alert Gating + Objective Rally Index vs. Price Edge:** Replaced subjective `TEAM_COMEBACK_CAPACITY` with strictly causal `nflverse` 32-team passing/explosive/pass-pro priors (`TEAM_RALLY_PRIORS`); gated `LOCKED` spots on `pregameSpread ≤ +2.5` (demoting `≥ +3.0` pregame underdogs to `LONGSHOT DOG (+3+)`); suppressed alert chimes during `WAIT · OPP DRIVING` (`-5.41 pp` historical trap); repurposed Viability cleanly as an **Objective Rally Index** (predicts `≥45%` WP hedge reach: `81.2%` on `R 75+`); and separated **Price Edge** (`Model WP − Power-Devigged Book Fair Prob`, Break-Even ML, and live EV%) inside the Game Inspector Drawer.
   - **Real-Time ESPN Injury Scanner:** Scans the latest plays from `summary.drives` (zero extra API calls) for live play-by-play injury notices (`was injured`, `ruled out`, `concussion`, `questionable`, `locker room`, `blue tent`) and surfaces directional badges inline (trailing-team injury = caution; leading-team injury = potential unpriced tailwind).
   - **Live Hedge / Cashout Calculator, Adaptive Polling & Dual-Snapshot Audit:** Added a collapsible **Equal-Profit Hedge & Free-Roll Calculator** inside the Game Inspector Drawer; upgraded Live Watch to **adaptive polling** (`30s` Q3/Q4 live → `90s` Q1/Q2 → `5m` idle) with opt-in **Browser Notifications** and **Screen Wake Lock**; upgraded the Audit Ledger to capture both **First Lock** and **First Optimal-Timing Entry** (`OPTIMAL · POSS FLIP` / `DEF STOP` / `BREAK`); and added **`scripts/sync_priors.py`** for one-command prior/weight syncing from `audit/model_export_v3_2.json`.
   - **Live Watch resilience & zero-CDN packaging:** Replaced Tailwind Play CDN and Lucide CDN with embedded CSS + inline SVGs; preserved stale slate on transient fetch failures; prioritized Q3/Q4 close games during enrichment; added shared `AudioContext` (iOS unlock), multi-game chimes, `localStorage` session persistence, `Escape` key & Audit Reset controls, and XSS/CSV escaping.

---

## 3. Strictly Causal Empirical Audit Findings (2024–2026, 777 Games, 134,334 Plays)

### A. Strictly Causal Out-of-Sample Brier & LogLoss (2026 Weeks 1–14, N = 4,053 polls, 190 games)
Trained strictly on 2024–2025 with equal game weighting and expanding-window causal QB EPA (`K = 300`, zero same-game/future leakage):

| Model | 2026 Game-Brier | 2026 Snap-Brier | 2026 Game-LogLoss |
| :--- | ---: | ---: | ---: |
| `v2.5` (Frozen Priors) | 0.1520 | 0.1459 | 0.4802 |
| `v3.0` (Uncalibrated) | 0.1540 | 0.1473 | 0.4835 |
| `nflfastR` Spread-Blind Baseline (ESPN proxy) | 0.1522 | 0.1469 | 0.4716 |
| **`v3.2` Causal (Raw, Symmetric Opponent EP)** | **0.1485** | **0.1415** | **0.4624** |
| **`v3.2` Causal (EMA Smoothed)** | **0.1487** | **0.1416** | **0.4625** |
| `nflfastR` Vegas Proxy (XGBoost + Closing Spread) | 0.1481 | 0.1409 | 0.4583 |

- **Paired Game-Clustered Bootstrap (`v3.2 EMA - Vegas`, 1,000 resamples):** **`+0.0006`** (95% CI `[-0.0033, +0.0045]`, $p = 0.768$) — statistically indistinguishable from `nflfastR`'s full XGBoost Vegas model while beating spread-blind ESPN/nflfastR baseline by **`-0.0053` Snap-Brier / `-0.0091` Game-LogLoss**.
- **Key Physics Discovery:** Fixing the `!has_poss` blind spot (replacing constant `-1.8` EP with symmetric `-offEP + (trailTO - leadTO) * 0.25`) and pruning subjective `TEAM_COMEBACK_CAPACITY` / double-counted starter QB EPA cut 2026 OOS Game-Brier from `0.1519` down to **`0.1487`**. Because pregame spread already prices the starting QB, v3.2 uses `qbDropoff = min(0, activeQbEpa - starterQbEpa)` in the logit to price **unpriced mid-game backup QB injuries** without double-counting starters.

### B. Regenerated Data-Gated v3.2 Locked Windows (`Fav/Close ≤ +2.5` & Suppress `WAIT · OPP DRIVING`; N = 199 total, N = 51 in 2026)
- **All Seasons (N = 199, vs. N = 276 ungated):**
  - Outright Comeback Win Rate: **40.7%** (`81/199`, 95% CI `34.1%–47.6%`) vs. Vegas **38.0%** (up from `36.2%` ungated).
  - Avg Entry Deficit: **`+6.70`** pts vs. Avg Vegas-Implied Fair Live Spread: **`+2.62`** pts.
  - Beat Entry Deficit: `72.9%` | **Vegas Fair Live Spread Cover: `54.8%`** | **Vegas `-0.5` pt Vig Cover: `51.8%`** | **Hedge Reach (`≥45%` WP): `67.8%`** (`81.2%` on `R 75+`).
  - Power-Vig ML ROI: Sharp (`4.5%` hold) **`+1.0%`** | Retail (`7.0%` hold) **`-2.9%`** (up from `-3.3%` / `-7.5%` ungated).
- **Out-of-Sample 2026 (N = 51, vs. N = 69 ungated):**
  - Outright Win Rate: **41.2%** (`21/51`, 95% CI `28.8%–54.8%`) vs. Vegas **36.7%** (up from `29.0%` ungated).
  - **Vegas Fair Live Spread Cover: `58.8%`** (`58.8%` at `-0.5` pt vig) | **Hedge Reach (`≥45%` WP): `72.5%`**.
  - Power-Vig ML ROI: Sharp `+11.9%` / Retail `+7.3%` *(note wide 51-game confidence interval; monitor via live `t₀ → t+5` LLV)*.
- **Alert Flicker Cut by 65%:** Hysteresis + EMA smoothing cuts alert toggles from `2.74/game` (`v2.5`) to `0.95/game`.

### C. Multi-Year Causal Referee Shadow Evaluation (2024 → 2025 → 2026)
- Adding strictly causal prior-season shrunk referee residuals (`K = 30`) yielded small positive out-of-sample Brier gains in every split (`2024 → 2025`: `-0.0002`, `r = +0.192`; `2025 → 2026`: `-0.0010`, `r = +0.325`; `2024–2025 → 2026`: `-0.0014` on v3.2 with $p = 0.016$ and `-0.0015` on Vegas with $p = 0.018$).
- Consistent with `NFL_Comeback_Engine_Deep_Research.html`, crews remain in **Shadow Mode (`0%` live weight)** pending another season of validation and live `t₀ → t+5` LLV verification (since referee assignments publish Tuesday, 5 days before kickoff).

---

## 4. Calibrated v3.2 Mathematical Specification

For a live regulation game (Q1–Q4; OT excluded from comeback window) with `secRem` seconds remaining (`timeRemFrac = max(0.025, secRem / 3600)`, `sigmaRem = 13.45 * sqrt(timeRemFrac)`), symmetric offensive EP `offEP` for whoever holds the ball, and timeout differential `toEP = (trailTO - leadTO) * 0.25`:

```text
Logit_v3.2 = +0.0886
           + 0.8539 * Z_neutral                     // Score, clock, pregame spread, timeout diff
           + 0.6671 * (Z_raw - Z_neutral)           // Symmetric offEP (0 when possession unknown)
           + 0.0365 * clamp(TrailYPP - LeadYPP, -3.5, +3.5)
           - 0.0375 * UnluckyTO
           + 0.0502 * (UnluckyTO * I[YPP_diff >= +0.40])
           + 0.1130 * I[HomeDog]
           - 0.0187 * I[AdverseOutdoorWeather]      // Strictly 0 for indoor domes
           + 0.2268 * I[DivisionalGame]
           - 0.0724 * I[TrailSacksAllowed >= 4]
           + 1.6500 * min(0, ActiveQB_EPA - StarterQB_EPA)  // Prices unpriced mid-game QB injuries
           // Referee Crew & Eye-Test Field Notes = 0.000 (Shadow Mode)
```

Followed by lead-flip-safe `0.72 / 0.28` EMA smoothing (committed once per distinct scoreboard state) and a 2-distinct-poll hysteresis lock (`Rate >= Threshold` and `Viability >= 55` in Q3 or Q4 with `>= 4:00` remaining and deficit `4–14` pts).

---

## 5. Verification, Testing & Weekly Audit Protocol

### Running Local Automated Tests
```bash
# 1. JS engine & ESPN fixture regression suite (tests exact embedded script in Comeback_Ticker_v3_2.html)
node tests/test_comeback_engine.mjs

# 2. Python causal math & parity unit tests (stdlib only)
python3 tests/test_audit_helpers.py
```

### Re-Running the Full Strictly Causal 2024–2026 Backtest & Syncing Priors
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r audit/requirements.txt
python3 audit/run_retro_audit_2024_2026.py
python3 scripts/sync_priors.py
python3 scripts/sync_priors.py --check
```
This regenerates `audit/locked_windows_2024_2026.csv`, `audit/referee_crew_comeback_residuals_2024_2026.csv`, and `audit/model_export_v3_2.json`, then injects the updated causal weights and priors directly into `Comeback_Ticker_v3_2.html`.

### Weekly Sunday Governance Protocol
1. **Sunday Live Capture:** Open `Comeback_Ticker_v3_2.html`, click **Live Watch** (also unlocks iOS Web Audio chimes), and log 2-way live sportsbook prices (`t₀` + `t+5`) in the Game Inspector Drawer whenever evaluating an entry.
2. **Post-Slate Debrief:** Open **Audit** → click **Copy Weekly Report** and/or **Export CSV**, and export the **LLV CSV** from any game drawer.
3. **Guarded Weight Updates (Anti-Overfitting Rules):**
   - **Weekly (5–15 live windows):** Diagnostic audits only (verify drive-PBP QB swaps, `yardsToEndzone` accuracy, live sportsbook pricing vs. fair spread, and `t+5` LLV). Never refit weights to a single Sunday.
   - **Every 25–40+ graded live windows / 50+ LLV snapshots:** Evaluate paired game-clustered Brier deltas and Shadow-Mode tag LLV before promoting any new factor.
   - **End-of-Season `nflverse` Refresh:** Re-run `audit/run_retro_audit_2024_2026.py` and sync `model_export_v3_2.json` into the app.
