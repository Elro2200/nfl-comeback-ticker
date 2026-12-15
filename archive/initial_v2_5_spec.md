# NFL Comeback Edge — Live Underdog +EV & Causality Dashboard Spec

## 1. User Request Alignment & Functional Scope
- **Core Objective**: Monitor live NFL games, aggregate play-by-play and historical team/QB comeback & blown-lead metrics, compute comeback win probabilities using an nflfastR-inspired situational model adjusted for historical team fragility and QB comeback pedigree, and compare model probabilities against live sportsbook underdog moneylines to surface exaggerated lines with positive expected value (+EV).
- **Navigation & Views (5 Tabs, Single Self-Contained HTML App)**:
  1. **Live +EV Scanner** (`#scanner`): Live scoreboard & edge detection grid. Supports two data modes:
     - **Simulated Week 12 Live Slate** (default, immediately active and rich): 6 real Week 12 2026 NFL matchups (Chiefs @ Bills, Bears @ Lions, Eagles @ Cowboys, Broncos @ Steelers, Patriots @ Chargers, Seahawks @ 49ers) mid-3rd/4th quarter with trailing underdogs, live American moneylines, play-by-play simulation controls (Play/Pause, Step Play, Speed 1x/2x/5x, Reset Slate), and live +EV alerts.
     - **Live ESPN Feed** (`https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard`): Public CORS-enabled `fetch()` wrapped in `try/catch` with graceful fallback notice if no games are currently live or if the request fails.
     - **Global Controls**: Bankroll input ($), Kelly Fraction selector (Quarter 0.25x, Half 0.50x, Full 1.0x), Minimum Edge filter (All, >= +2% Edge, >= +5% Strong +EV), and a **Paper Bet Slip Drawer/Panel** where clicking "Log +EV Bet" on any game adds a simulated wager and tracks total staked, expected profit, and simulated ROI.
  2. **Comeback & Odds Lab** (`#lab`): Interactive situational what-if calculator and line-mispricing engine.
     - Controls: Trailing Team (from 32 NFL teams), Leading Team (from 32 NFL teams), Trailing QB (from PFR active 4QC leaders), Quarter (Q1–Q4), Clock Remaining (slider 0:00–15:00), Score Deficit (1–24 pts), Possession toggle (Trailing vs Leading), Yard Line (1–99 yds to goal), Down (1–4), Yards to Go (1–20), Timeouts (0–3 each), Pregame Spread (-14 to +14), and **Live Sportsbook Underdog Moneyline** (e.g. +150 to +2500).
     - Outputs: Baseline Situational WP (nflfastR-style `diff_time_ratio` + `spread_time`), Historical Causality Adjustment (Leading Team Blown-Lead Index + Trailing QB 4QC Rate), Final Adjusted Comeback WP, Sportsbook Implied Probability, Model Edge (%), Expected Value (EV%), Fractional Kelly Stake ($), Potential Payout ($), and an interactive **Chart.js Win Probability vs. Implied Odds Curve** across the remaining clock.
  3. **Team Blown Leads & Causality** (`#teams`): Historical team fragility explorer and data science causality panel.
     - Dataset Toggle: **2000–2025 Century Index (All 32 Teams)** vs. **2025 Mid-Season Snapshot** (both verified from RotoWire/Stathead).
     - Search filter, sort controls (Blown Leads, Blown Lead %, Games Led Through 3Q, Team), interactive **Chart.js Scatter/Bar Chart** (Blown Lead % vs Games Led Through 3Q), and **Data Science Causality Breakdown** cards grounded in verified NFL analytics benchmarks (nflfastR WP calibration error 0.0055 / 0.0066 with spread, spread reducing log loss 0.52 -> 0.44 and error rate 27% -> 23%, Offensive EPA/play explaining 75.57% of points/drive vs QBR 63.09%, Turnover differential explaining 44% of win % variation).
  4. **QB Comeback Leaders** (`#qbs`): Active NFL Quarterbacks 4th Quarter Comebacks explorer.
     - Verified Pro-Football-Reference Active Leaders (updated Nov 18, 2026) with search, sort (Total 4QC, 4QC per Season, Years Active), and **Chart.js Horizontal Bar Chart** of top active comeback QBs.
  5. **MCP & Data Pipeline** (`#pipeline`): Production integration guide showing how to connect Sportradar NFL MCP Server (`sportradar-football`), ESPN public JSON endpoints, and live sportsbook odds feeds without fragile scraping loops, plus **Export Current +EV Signals (JSON / CSV)** buttons and **Import Custom Live Odds JSON** modal/input.

## 2. Grounded Data & Initial State Inventory
All real-world figures are strictly sourced from Step 1 tool outputs:
- **Week 12 2026 NFL Matchups (NFL.com / FantasyPros)**:
  - Kansas City Chiefs @ Buffalo Bills (Thu Nov 26, 2026)
  - Chicago Bears @ Detroit Lions (Thu Nov 26, 2026)
  - Philadelphia Eagles @ Dallas Cowboys (Thu Nov 26, 2026)
  - Denver Broncos @ Pittsburgh Steelers (Fri Nov 27, 2026)
  - New England Patriots @ Los Angeles Chargers (Sun Nov 29, 2026)
  - Seattle Seahawks @ San Francisco 49ers (Sun Nov 29, 2026)
- **32-Team Blown 4th-Quarter Leads Since 2000 (RotoWire / Stathead, 2000–Week 9 2025)**:
  - LAC: 209 led, 47 blown, 162 W, 22.5%
  - DET: 164 led, 45 blown, 119 W, 27.4%
  - CLE: 149 led, 43 blown, 106 W, 28.9%
  - WAS: 171 led, 40 blown, 131 W, 23.4%
  - CHI: 183 led, 40 blown, 143 W, 21.9%
  - CIN: 186 led, 38 blown, 148 W, 20.4%
  - DEN: 212 led, 38 blown, 174 W, 17.9%
  - BUF: 199 led, 37 blown, 162 W, 18.6%
  - JAX: 156 led, 36 blown, 120 W, 23.1%
  - HOU: 160 led, 36 blown, 124 W, 22.5%
  - DAL: 202 led, 36 blown, 166 W, 17.8%
  - CAR: 188 led, 35 blown, 153 W, 18.6%
  - SFO: 201 led, 35 blown, 166 W, 17.4%
  - NYG: 175 led, 33 blown, 142 W, 18.9%
  - TAM: 182 led, 33 blown, 149 W, 18.1%
  - LVR: 155 led, 32 blown, 123 W, 20.6%
  - MIA: 183 led, 32 blown, 151 W, 17.5%
  - KAN: 216 led, 32 blown, 184 W, 14.8%
  - BAL: 242 led, 32 blown, 210 W, 13.2%
  - NYJ: 160 led, 31 blown, 129 W, 19.4%
  - TEN: 182 led, 31 blown, 151 W, 17.0%
  - LAR: 186 led, 31 blown, 155 W, 16.7%
  - IND: 218 led, 31 blown, 187 W, 14.2%
  - PHI: 229 led, 31 blown, 198 W, 13.5%
  - SEA: 221 led, 30 blown, 191 W, 13.6%
  - ARI: 152 led, 29 blown, 123 W, 19.1%
  - ATL: 183 led, 27 blown, 156 W, 14.8%
  - PIT: 227 led, 27 blown, 200 W, 11.9%
  - GNB: 237 led, 27 blown, 210 W, 11.4%
  - NOR: 211 led, 25 blown, 186 W, 11.8%
  - MIN: 197 led, 23 blown, 174 W, 11.7%
  - NWE: 248 led, 16 blown, 232 W, 6.5%
- **2025 Mid-Season Blown Leads Snapshot (RotoWire / Stathead, through Week 9 2025)**:
  - ARI (6 led, 3 blown, 50%), NYJ (2, 2, 100%), LVR (4, 2, 50%), DEN (5, 2, 40%), DAL (5, 2, 40%), CLE (2, 1, 50%), CIN (3, 1, 33%), MIA (3, 1, 33%), NYG (3, 1, 33%), CHI (4, 1, 25%), GNB (4, 1, 25%), HOU (4, 1, 25%), BAL (4, 1, 25%), WAS (4, 1, 25%), PIT (5, 1, 20%), PHI (6, 1, 17%), SEA (6, 1, 17%), LAR (7, 1, 14%), NWE (7, 0, 0%), TAM (6, 0, 0%), BUF (5, 0, 0%), IND (5, 0, 0%), KAN (5, 0, 0%), LAC (5, 0, 0%), DET (4, 0, 0%), JAX (4, 0, 0%), SFO (4, 0, 0%), ATL (3, 0, 0%), CAR (3, 0, 0%), MIN (2, 0, 0%), NOR (1, 0, 0%).
- **Active NFL QB 4th-Quarter Comebacks Leaders (Pro-Football-Reference, updated Nov 18, 2026)**:
  - Matthew Stafford (40, 2009–2026, LAR), Kirk Cousins (28, 2012–2026, 4TM), Aaron Rodgers (27, 2005–2026, 3TM), Andy Dalton (25, 2011–2026, 6TM), Joe Flacco (23, 2008–2026, 6TM), Patrick Mahomes (21, 2017–2026, KAN), Dak Prescott (21, 2016–2026, DAL), Josh Allen (20, 2018–2026, BUF), Jared Goff (19, 2016–2026, DET), Justin Herbert (15, 2020–2026, LAC), Baker Mayfield (14, 2018–2026, TAM), Geno Smith (14, 2013–2026, 5TM), Carson Wentz (14, 2016–2026, 6TM), Bo Nix (13, 2024–2026, DEN — 2026 leader with 5), Deshaun Watson (13, 2017–2026, 2TM), Lamar Jackson (12, 2018–2026, BAL), Kyler Murray (12, 2019–2026, 2TM), Jalen Hurts (11, 2020–2026, PHI), Trevor Lawrence (9, 2021–2026, JAX), Jordan Love (9, 2021–2026, GNB), Tua Tagovailoa (9, 2020–2026, 2TM), Caleb Williams (8, 2024–2026, CHI — 2025 leader with 6), Bryce Young (8, 2023–2026, CAR), Sam Darnold (8, 2018–2026, 5TM), Joe Burrow (7, 2020–2026, CIN), Jayden Daniels (5, 2024–2026, WAS), Brock Purdy (5, 2022–2026, SFO), Drake Maye (2, 2024–2026, NWE), C.J. Stroud (2, 2023–2026, HOU).
- **Predictive Model Formulas**:
  - `diff_time_ratio = score_diff * exp(4 * (3600 - game_seconds_remaining) / 3600)` (from nflfastR WP model)
  - `spread_time = pregame_spread * exp(-4 * (3600 - game_seconds_remaining) / 3600)` (from nflfastR WP model)
  - Possession EP adjustment based on yardline_100, down, ydstogo, timeouts
  - Historical Causality Modifier: combines Leading Team's Blown Lead % deviation from league average (~17.6%) and Trailing QB's 4QC-per-season rate (capped symmetrically to realistic +/- 6.5% WP shift so outputs remain well-calibrated).
  - American Odds to Implied Prob: if odds > 0: `100 / (odds + 100)`; if odds < 0: `|odds| / (|odds| + 100)`.
  - Decimal Odds: if odds > 0: `1 + odds / 100`; if odds < 0: `1 + 100 / |odds|`.
  - EV% = `(modelWP * decimalOdds - 1) * 100`.
  - Kelly Fraction: `f* = max(0, ((decimalOdds - 1) * modelWP - (1 - modelWP)) / (decimalOdds - 1)) * kellyMultiplier`.

## 3. UI & Design Standards
- Dark sports-analytics terminal aesthetic: deep slate/obsidian background (`#0b0f19`), elevated glass cards (`#111827`), crisp hairline borders (`#1f2937`), emerald (`#10b981`) for +EV signals, amber (`#f59e0b`) for watchlist/alerts, rose (`#f43f5e`) for negative EV / high blown-lead fragility, cyan (`#06b6d4`) for model probability curves.
- Typography: Inter + tabular-nums (`font-variant-numeric: tabular-nums`) for all odds, probabilities, clocks, and dollar values.
- Responsive layout across mobile, tablet, and desktop; fixed-height containers (`relative h-72`) for all Chart.js canvases with `maintainAspectRatio: false`.
- Zero `alert()`/`confirm()`/`prompt()`; use clean in-page toast notifications and modals. Wrap `localStorage` in `try/catch`.

---
## v2.5 Platform Maturation Upgrade Spec (Upgrades 1–4 · Zero Dashboard Sprawl)

### Core UX Principle
Users scan a live position in <3 seconds: **Trailing Team (Position) + Comeback Score (0–100) + Model WP % + Entry Timing Badge + Top 2 Trending Field Report Chips**. All deeper configuration, 8-chip reporting, and Shadow LLV logging live inside the slide-over Game Inspector Drawer—keeping the 4-workspace layout clean and non-sprawling.

### 1. Sticky Pregame Priors (Policy v2.5)
- **Included (Verified YoY Stability):** Defensive Pressure-Blitz Jump (`pbj` = Pressure% − Blitz%), WR Corps Man/Zone Win Rate (`wrManWin`), Two-High Shell Rate (`twoHighPct`), and QB Sack Avoidance / Hot-Release score (`qbPressScore`).
- **Explicitly Excluded (Verified Noise):** QB Man-vs-Zone pregame splits (`r ≈ 0.00`) and raw referee ATS/O-U records.
- **Model Integration:** Adds `w_stickyPriors: 0.14` to `DEFAULT_POLICY` (`version: 2.5`), producing a bounded `stickyShiftPct` attribution line inside the Inspector Drawer and feeding into a unified `comebackScore` (`1–99`) on every card.

### 2. Execution-Timing Guardrails (`getExecutionWindow`)
- **Optimal Windows (Green):** `2-MIN / BREAK · OPTIMAL (NO LAG)`, `POSS CHANGE · OPTIMAL`, and `DOG ON DEF · OPTIMAL ENTRY` (exploiting live sportsbook possession inflation).
- **Caution Windows (Amber/Rose):** `DOG ON OFF · WAIT FOR BREAK` (possession-inflated price + 5–15s TV streaming lag).
- Surfaced directly on the Live Comeback Alert Banner, Hero Spotlight, and Actionable Cards.

### 3. Asymmetric Shadow-Mode "Trending Field Reports" ("Waze" Layer)
- **8 Fixed Structured Chips (`FIELD_REPORT_TAGS`):**
  - 4 Positive (`prevent`, `rush_gassed`, `db_limping`, `tempo_surge`) — locked at `0%` live WP weight (**Shadow Mode**).
  - 4 Negative (`oline_collapse`, `qb_rattled`, `weather_spike`, `run_drain`) — immediately trigger **Alert Caution Flags** on banner & cards without mutating Base WP.
- **Waze Consensus & Decay Rules:** 15-minute TTL decay, 1 vote per tag per 10-minute user cooldown, **2-strike fast prune** (2 consecutive "Not Seeing It" votes with 0 new confirms clear the chip).
- **UI Placement:** Only top 2 active trending chips render on cards (with one-tap `+1` / `×` buttons and `+ Tag` drawer trigger). Full 8-chip grid + Bounded Log-Odds Gate preview (`±4.5%` ceiling) live inside the Game Inspector Drawer.

### 4. Power-Devigged Live Line Value (LLV) & Shadow Snapshot Logger
- **Power Devigging (`devigPower`):** Solves $q_1^\alpha + q_2^\alpha = 1$ via bisection for 2-way NFL moneylines (avoids Shin's collapse to Additive on heavy live underdogs).
- **Shadow Logger (`state.shadowLog`):** Inside the Game Inspector Drawer, users click **Log t₀ Snapshot** (records Base WP, Power-devigged fair prob, live ML, and active chips) and later **Record t+5 Line** (computes Live Line Value in bps and tracks progress toward the `n ≥ 50` graduation gate), with one-click CSV export.
