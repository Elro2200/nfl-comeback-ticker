#!/usr/bin/env node
/**
 * Fixture-based unit & regression test suite for Comeback_Ticker_v3_2.html.
 * Extracts the exact embedded <script> from Comeback_Ticker_v3_2.html and runs it
 * inside an isolated Node vm context with a minimal DOM/localStorage stub.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const HTML_PATH = path.resolve(__dirname, '..', 'Comeback_Ticker_v3_2.html');

function loadEngine() {
  const html = fs.readFileSync(HTML_PATH, 'utf8');
  const scriptMatches = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
  assert.ok(scriptMatches.length === 1, 'Expected exactly one inline <script> block in Comeback_Ticker_v3_2.html');

  // Verify zero external CDN script/stylesheet links
  assert.ok(!/cdn\.tailwindcss\.com/i.test(html), 'Must not depend on Tailwind Play CDN');
  assert.ok(!/unpkg\.com\/lucide/i.test(html), 'Must not depend on Lucide CDN');

  const store = new Map();
  let chimeCount = 0;

  const makeEl = () => ({
    textContent: '',
    innerHTML: '',
    value: '',
    className: '',
    style: {},
    classList: { add() {}, remove() {}, toggle() {} },
    addEventListener() {},
    querySelectorAll: () => [],
    appendChild() {},
    remove() {},
    select() {}
  });

  const elements = new Map();
  const getEl = id => {
    if (!elements.has(id)) elements.set(id, makeEl());
    return elements.get(id);
  };

  class FakeAudioContext {
    constructor() { this.state = 'running'; this.currentTime = 0; this.destination = {}; }
    resume() {}
    createOscillator() {
      return {
        type: 'sine',
        frequency: { value: 0 },
        connect() {},
        start() { chimeCount += 1; },
        stop() {}
      };
    }
    createGain() {
      return {
        gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} },
        connect() {}
      };
    }
  }

  const sandbox = {
    console,
    Math,
    Date,
    Number,
    String,
    Boolean,
    Array,
    Object,
    JSON,
    RegExp,
    Set,
    Map,
    parseInt,
    parseFloat,
    isNaN,
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
    encodeURIComponent,
    CSS: { escape: s => s },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: k => store.delete(k)
    },
    document: {
      documentElement: { classList: { toggle() {} } },
      body: { classList: { add() {}, remove() {} }, appendChild() {} },
      getElementById: getEl,
      querySelector: () => null,
      querySelectorAll: () => [],
      createElement: makeEl,
      addEventListener() {}
    },
    navigator: {},
    window: {
      addEventListener() {},
      AudioContext: FakeAudioContext
    }
  };
  sandbox.window.window = sandbox.window;
  sandbox.window.document = sandbox.document;
  sandbox.window.localStorage = sandbox.localStorage;

  vm.createContext(sandbox);
  vm.runInContext(scriptMatches[0][1], sandbox, { filename: 'Comeback_Ticker_v3_2.html' });

  const eng = sandbox.window.__COMEBACK_ENGINE__;
  assert.ok(eng, '__COMEBACK_ENGINE__ export missing');
  return { eng, getChimeCalls: () => chimeCount, resetChimeCalls: () => { chimeCount = 0; }, store };
}

function makeEspnEvent({
  id = '401671999', away = 'BUF', home = 'DET', awayId = '2', homeId = '8',
  awayScore = 17, homeScore = 24, period = 3, clock = '12:00', state = 'in',
  spreadDetails = 'BUF -3.5', situation = {}, indoor = true
} = {}) {
  return {
    id,
    status: {
      period,
      displayClock: clock,
      type: { state, name: state === 'in' ? 'STATUS_IN_PROGRESS' : (state === 'post' ? 'STATUS_FINAL' : 'STATUS_SCHEDULED') }
    },
    competitions: [{
      venue: { indoor },
      odds: spreadDetails ? [{ details: spreadDetails }] : [],
      competitors: [
        { id: homeId, homeAway: 'home', score: String(homeScore), team: { abbreviation: home } },
        { id: awayId, homeAway: 'away', score: String(awayScore), team: { abbreviation: away } }
      ],
      situation
    }]
  };
}

let passed = 0;
function test(name, fn) {
  fn();
  passed += 1;
  console.log(`  PASS: ${name}`);
}

console.log('Running Comeback Ticker v3.2 Engine & Fixture Tests...\n');

test('1. normalizeAbbr & parseEspnSpread handle LA -> LAR, WSH -> WAS, KC -> KAN', () => {
  const { eng } = loadEngine();
  assert.equal(eng.normalizeAbbr('LA'), 'LAR');
  assert.equal(eng.normalizeAbbr('WSH'), 'WAS');
  assert.equal(eng.normalizeAbbr('KC'), 'KAN');
  assert.equal(eng.parseEspnSpread('LA -3.5', 'LAR', 'SEA'), -3.5);
  assert.equal(eng.parseEspnSpread('LA -3.5', 'SEA', 'LAR'), +3.5);
  assert.equal(eng.parseEspnSpread('EVEN', 'BUF', 'KAN'), 0);
});

test('2. ESPN yardLine inversion bug is fixed (yardsToEndzone & possessionText parsing)', () => {
  const { eng } = loadEngine();
  // Case A: Red zone payload where yardLine=86, yardsToEndzone=14
  assert.equal(eng.resolveYardsToEndzone({ yardLine: 86, yardsToEndzone: 14, possessionText: 'DET 14' }, 'BUF'), 14);
  // Case B: Scoreboard missing yardsToEndzone — BUF at own 25 ("BUF 25") -> 75 yds to endzone
  assert.equal(eng.resolveYardsToEndzone({ yardLine: 25, possessionText: 'BUF 25' }, 'BUF'), 75);
  // Case C: Scoreboard missing yardsToEndzone — BUF at DET 14 ("DET 14") -> 14 yds to endzone
  assert.equal(eng.resolveYardsToEndzone({ yardLine: 86, possessionText: 'DET 14' }, 'BUF'), 14);

  // Verify timing & WP behavior when leading DET is driving at BUF 14 vs pinned at own 15
  const evOppRedZone = makeEspnEvent({
    situation: { possession: '8', down: 1, distance: 10, yardLine: 86, yardsToEndzone: 14, possessionText: 'BUF 14', isRedZone: true }
  });
  const gOppRz = eng.mapEspnEventToGame(evOppRedZone);
  assert.equal(gOppRz.yardline100, 14);
  const resOppRz = eng.evaluateGame(gOppRz, 'none');
  assert.equal(resOppRz.timing.label, 'WAIT · OPP DRIVING', 'Leader in red zone MUST NOT be labeled OPTIMAL DEF STOP');

  const evOppPinned = makeEspnEvent({
    situation: { possession: '8', down: 1, distance: 10, yardLine: 15, yardsToEndzone: 85, possessionText: 'DET 15', isRedZone: false }
  });
  const gOppPin = eng.mapEspnEventToGame(evOppPinned);
  assert.equal(gOppPin.yardline100, 85);
  const resOppPin = eng.evaluateGame(gOppPin, 'none');
  assert.equal(resOppPin.timing.label, 'OPTIMAL · DEF STOP');
  // Symmetric opponent EP: BUF WP must be much higher when DET is pinned at DET 15 vs driving at BUF 14!
  assert.ok(resOppPin.wpPct > resOppRz.wpPct + 6, `Symmetric opp EP failed: pinned WP (${resOppPin.wpPct}%) vs opp-RZ WP (${resOppRz.wpPct}%)`);

  // Verify trailing BUF WP is much higher at opp 14 than own 14
  const gDogRz = eng.mapEspnEventToGame(makeEspnEvent({
    situation: { possession: '2', down: 1, distance: 10, yardLine: 86, yardsToEndzone: 14, possessionText: 'DET 14' }
  }));
  const gDogOwn = eng.mapEspnEventToGame(makeEspnEvent({
    situation: { possession: '2', down: 1, distance: 10, yardLine: 14, yardsToEndzone: 86, possessionText: 'BUF 14' }
  }));
  const wpRz = eng.evaluateGame(gDogRz, 'none').wpPct;
  const wpOwn = eng.evaluateGame(gDogOwn, 'none').wpPct;
  assert.ok(wpRz > wpOwn + 8, `Expected red zone WP (${wpRz}) to strongly exceed own 14 WP (${wpOwn})`);
});

test('3. 2-poll hysteresis lock cannot be bypassed on Poll #1 by enrichLiveSummaries', () => {
  const { eng } = loadEngine();
  eng.state.liveWatchActive = true;
  eng.state.windowState = {};
  eng.state.smoothedWpMap = {};
  eng.state.lastStateSigMap = {};
  eng.state.wpHistoryMap = {};

  const g = eng.mapEspnEventToGame(makeEspnEvent({
    away: 'BUF', home: 'CAR', awayScore: 13, homeScore: 20, period: 3, clock: '10:00', spreadDetails: 'BUF -7.0',
    situation: { possession: '8', down: 3, distance: 10, yardsToEndzone: 75, possessionText: 'CAR 25' }
  }));
  eng.state.games = [g];

  // Poll #1
  eng.pushWpHistory();
  assert.equal(eng.state.windowState[g.id].status, 'BUILDING');
  assert.equal(eng.state.windowState[g.id].streak, 1);
  assert.equal(eng.evaluateGame(g, 'none').betAngle.kind, 'watch', 'BUILDING spot must show WATCH, not premature ML/Hedge');

  // Enrichment arrives on SAME play -> MUST NOT advance streak to 2 / LOCKED!
  g.boxStats = {
    liveVerified: true, espnHomeWpPct: 60.0,
    away: { ypp: 6.8, turnovers: 1, thirdPct: 50, rzPct: 33, sacksAllowed: 1, activeQB: 'Josh Allen', qbSource: 'drive_pbp' },
    home: { ypp: 5.0, turnovers: 0, thirdPct: 35, sacksAllowed: 2, activeQB: 'Bryce Young', qbSource: 'drive_pbp' }
  };
  eng.applyEnrichment([g]);
  assert.equal(eng.state.windowState[g.id].status, 'BUILDING', 'Enrichment on same play MUST NOT bypass 2-poll lock!');
  assert.equal(eng.state.windowState[g.id].streak, 1);

  // Poll #2 (clock advances 30s) -> NOW locks!
  g.clockSec -= 30;
  eng.pushWpHistory();
  assert.equal(eng.state.windowState[g.id].status, 'LOCKED');
  assert.equal(eng.state.windowState[g.id].streak, 2);
});

test('4. Mid-game backup QB injury replacement is detected immediately via drive PBP', () => {
  const { eng } = loadEngine();
  const summaryFixture = {
    boxscore: {
      teams: [
        { team: { abbreviation: 'BUF' }, statistics: [{ name: 'yardsPerPlay', displayValue: '6.1' }, { name: 'turnovers', displayValue: '1' }] },
        { team: { abbreviation: 'DET' }, statistics: [{ name: 'yardsPerPlay', displayValue: '5.5' }, { name: 'turnovers', displayValue: '0' }] }
      ],
      players: [
        {
          team: { abbreviation: 'BUF' },
          statistics: [{
            name: 'passing',
            athletes: [
              { athlete: { displayName: 'Josh Allen' }, stats: ['18/24', '220', '2', '0'] },
              { athlete: { displayName: 'Mitch Trubisky' }, stats: ['2/3', '14', '0', '0'] }
            ]
          }]
        }
      ]
    },
    drives: {
      previous: [{
        team: { abbreviation: 'BUF' },
        plays: [{ type: { text: 'Pass Reception' }, text: 'J.Allen pass deep right to K.Shakir for 22 yards.' }]
      }],
      current: {
        team: { abbreviation: 'BUF' },
        plays: [
          { type: { text: 'Rush' }, text: 'J.Cook left guard for 4 yards.' },
          {
            type: { text: 'Pass Incompletion' },
            text: 'M.Trubisky pass incomplete short middle to D.Kincaid.',
            participants: [{ type: 'passer', athlete: { displayName: 'Mitch Trubisky' } }]
          }
        ]
      }
    }
  };

  const parsed = eng.parseEspnSummaryPayload(summaryFixture, 'BUF', 'DET');
  assert.equal(parsed.away.activeQB, 'Mitch Trubisky');
  assert.equal(parsed.away.qbSource, 'drive_pbp');

  const gBackup = eng.mapEspnEventToGame(makeEspnEvent({ awayScore: 17, homeScore: 24 }));
  gBackup.boxStats = parsed;
  const wpBackup = eng.evaluateGame(gBackup, 'none').wpPct;

  const gStarter = { ...gBackup, boxStats: { ...parsed, away: { ...parsed.away, activeQB: 'Josh Allen' } } };
  const wpStarter = eng.evaluateGame(gStarter, 'none').wpPct;
  assert.ok(wpStarter > wpBackup + 4, `Backup QB should reduce WP significantly (Starter ${wpStarter}% vs Backup ${wpBackup}%)`);
});

test('5. Lead-flip resets EMA/history/hysteresis; ties, OT & missing possession handled cleanly', () => {
  const { eng } = loadEngine();
  eng.state.liveWatchActive = true;
  eng.state.windowState = {};
  eng.state.smoothedWpMap = {};
  eng.state.wpHistoryMap = {};
  eng.state.lastStateSigMap = {};

  // Missing possession (e.g., commercial/pregame) -> null, NOT 'away'
  const gNoPoss = eng.mapEspnEventToGame(makeEspnEvent({ situation: {} }));
  assert.equal(gNoPoss.possession, null);
  const gPre = eng.mapEspnEventToGame(makeEspnEvent({ state: 'pre', situation: {} }));
  assert.equal(gPre.possession, null);

  // Overtime (period=5, 10:00 clock) must NOT enter Q3/Q4 comeback window
  const gOT = eng.mapEspnEventToGame(makeEspnEvent({ period: 5, clock: '10:00', awayScore: 24, homeScore: 30 }));
  assert.equal(gOT.isOT, true);
  const resOT = eng.evaluateGame(gOT, 'poll');
  assert.equal(resOT.windowStatus, 'IDLE');
  assert.equal(resOT.timing.label, 'OVERTIME');

  // Lead-flip: BUF trails, builds streak; then BUF takes lead so DET trails -> state resets cleanly
  const gFlip = eng.mapEspnEventToGame(makeEspnEvent({ awayScore: 17, homeScore: 24, period: 3, clock: '10:00', spreadDetails: 'BUF -4.0' }));
  eng.state.games = [gFlip];
  eng.pushWpHistory();
  assert.equal(eng.state.smoothedWpMap[gFlip.id].trailTeam, 'BUF');
  assert.equal(eng.state.windowState[gFlip.id].trailTeam, 'BUF');

  // Flip score so DET is now trailing
  gFlip.awayScore = 28;
  gFlip.homeScore = 24;
  gFlip.clockSec = 540;
  eng.pushWpHistory();
  assert.equal(eng.state.smoothedWpMap[gFlip.id].trailTeam, 'DET');
  assert.equal(eng.state.wpHistoryMap[gFlip.id].trailTeam, 'DET');
  assert.equal(eng.state.wpHistoryMap[gFlip.id].points.length, 1, 'Sparkline history must reset on lead flip');
});

test('6. Shadow Mode governance: referees & eye-test notes have 0% WP/Viability weight; indoor weather guarded', () => {
  const { eng } = loadEngine();
  const gIndoor = eng.mapEspnEventToGame(makeEspnEvent({
    id: 'indoor-test', away: 'CIN', home: 'DET', awayScore: 17, homeScore: 24, period: 3, clock: '08:00', indoor: true
  }));
  gIndoor.referee = 'Adrian Hill';
  const baseEval = eng.evaluateGame(gIndoor, 'none');

  // Changing referee from top dog-friendly (+7.9%) to top lead-friendly (-8.1%) must have 0% model weight
  gIndoor.referee = 'Clay Martin';
  const refEval = eng.evaluateGame(gIndoor, 'none');
  assert.equal(baseEval.wpPct, refEval.wpPct, 'Referee shadow residual must not mutate WP');
  assert.equal(baseEval.viabilityScore, refEval.viabilityScore, 'Referee shadow residual must not mutate Viability');

  // Logging weather_spike & oline_collapse chips on indoor game must NOT alter WP, Viability, or adverseWx
  eng.state.games = [gIndoor];
  eng.voteReport(gIndoor.id, 'weather_spike', 'confirm');
  eng.voteReport(gIndoor.id, 'oline_collapse', 'confirm');
  const noteEval = eng.evaluateGame(gIndoor, 'none');
  assert.equal(noteEval.contextMeta.adverseWx, false, 'Indoor dome must remain immune to weather_spike drag');
  assert.equal(noteEval.wpPct, baseEval.wpPct, 'Shadow eye-test notes must have 0% WP weight');
  assert.equal(noteEval.viabilityScore, baseEval.viabilityScore, 'Shadow eye-test notes must have 0% Viability weight');
  assert.equal(noteEval.cautions.length, 2, 'Negative eye-test notes must still surface as cautions');
});

test('7. 2-Way Power Devig, negative ML support, t+5 LLV bps & slice(0, 150) persistence fix', () => {
  const { eng } = loadEngine();
  // Exact 2-way power devig check: q1^a + q2^a = 1 and fairDog < multiplicative fair (favorite-longshot bias)
  const fairDog = eng.devigPower(280, -360);
  const fairFav = eng.devigPower(-360, 280);
  assert.ok(Math.abs(fairDog + fairFav - 1.0) < 1e-6, `Power devig sides must sum to 1: ${fairDog} + ${fairFav}`);
  const multDog = eng.americanToImplied(280) / (eng.americanToImplied(280) + eng.americanToImplied(-360));
  assert.ok(fairDog < multDog && fairDog > 0.22, `Power devig (${fairDog}) must discount longshot more than multiplicative (${multDog})`);
  // Supports negative live ML (-115) for heavy pregame fav trailing by 4!
  const g = eng.state.games[0];
  const rec = eng.logPriceNote(g.id, { sideML: -115, oppML: -105, liveSpread: 1.5 });
  assert.ok(rec, 'Must accept negative American odds');
  assert.equal(rec.devigMode, '2-way');
  assert.equal(rec.liveSpread, 1.5);
  assert.ok(rec.fairT0 > 50 && rec.fairT0 < 53, `Expected ~51.1% fair for -115/-105, got ${rec.fairT0}`);

  // Record t+5 move in our favor (-115 -> -160) -> positive LLV bps
  const updated = eng.recordT5Line(rec.id, -160, +140);
  assert.ok(updated.llvBps > 500, `Expected strong positive LLV bps, got ${updated.llvBps}`);

  // Verify slice(0, 150) keeps NEWEST entries after 160 logs
  eng.state.personalLog = [];
  for (let i = 1; i <= 160; i++) {
    eng.state.personalLog.unshift({ id: `log-${i}`, mlT0: 200 + i });
  }
  eng.savePersonalLog();
  eng.state.personalLog = [];
  eng.loadPersonalLog();
  assert.equal(eng.state.personalLog.length, 150);
  assert.equal(eng.state.personalLog[0].id, 'log-160', 'Newest entry MUST be preserved');
  assert.equal(eng.state.personalLog[149].id, 'log-11', 'Oldest 10 entries should be pruned');
});

test('8. Multi-game alert chimes, Audit TIE grading, and XSS/CSV injection escaping', () => {
  const { eng, getChimeCalls, resetChimeCalls } = loadEngine();
  // Multi-game chime: Game 1 locked (chimes), then Game 2 locks at lower WP (MUST also chime!)
  const g1 = eng.mapEspnEventToGame(makeEspnEvent({ id: 'g1', away: 'BUF', home: 'CAR', awayScore: 14, homeScore: 20, period: 3, clock: '10:00', spreadDetails: 'BUF -7.0' }));
  const g2 = eng.mapEspnEventToGame(makeEspnEvent({ id: 'g2', away: 'KAN', home: 'TEN', awayScore: 10, homeScore: 20, period: 3, clock: '09:00', spreadDetails: 'KAN -6.5' }));
  eng.state.liveWatchActive = false;
  eng.state.windowState = {
    [g1.id]: { status: 'LOCKED', streak: 2, lockedAt: Date.now(), trailTeam: 'BUF', lastCommitSig: 'a' },
    [g2.id]: { status: 'IDLE', streak: 0, lockedAt: null, trailTeam: 'KAN', lastCommitSig: 'b' }
  };
  eng.state.games = [g1, g2];
  eng.state.alertedKeys = {};
  resetChimeCalls();
  eng.evaluateAlerts(true);
  const chimesAfterG1 = getChimeCalls();
  assert.ok(chimesAfterG1 > 0, 'Game 1 lock should chime');

  // Now Game 2 locks with lower WP than Game 1
  eng.state.windowState[g2.id] = { status: 'LOCKED', streak: 2, lockedAt: Date.now(), trailTeam: 'KAN', lastCommitSig: 'c' };
  eng.evaluateAlerts(true);
  assert.ok(getChimeCalls() > chimesAfterG1, 'Game 2 locking beneath Game 1 must STILL trigger chime!');

  // Audit TIE grading excludes ties from binary Brier score
  eng.state.auditLedger = [];
  eng.syncAuditLedger();
  g2.awayScore = 20; g2.homeScore = 20; g2.finished = true; g2.gameState = 'post';
  eng.syncAuditLedger();
  const tieRec = eng.state.auditLedger.find(r => r.gameId === g2.id);
  assert.equal(tieRec.status, 'TIE');
  const stats = eng.computeAuditStats([tieRec]);
  assert.equal(stats.graded, 0, 'Ties should be excluded from binary Win/Loss Brier denominator');
  assert.equal(stats.ties, 1);

  // XSS & CSV escaping
  assert.equal(eng.escHtml('<script>alert("x")</script>'), '&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;');
  assert.equal(eng.csvEscape('=SUM(A1:A2)'), "'=SUM(A1:A2)");
  assert.equal(eng.csvEscape('Hill, Adrian'), '"Hill, Adrian"');
});

test('9. Data-driven alert gating: blocks >= +3.0 longshot dogs & suppresses WAIT OPP DRIVING chimes', () => {
  const { eng, getChimeCalls, resetChimeCalls } = loadEngine();
  eng.state.liveWatchActive = true;
  eng.state.windowState = {};
  eng.state.smoothedWpMap = {};
  eng.state.wpHistoryMap = {};
  eng.state.lastStateSigMap = {};

  // Case A: Pregame +6.5 underdog trailing by 4 in Q3 -> qualifies WP/Rally but MUST NOT lock!
  const gLongshot = eng.mapEspnEventToGame(makeEspnEvent({
    id: 'ls-1', away: 'NYJ', home: 'BUF', awayScore: 17, homeScore: 21, period: 3, clock: '10:00', spreadDetails: 'BUF -6.5',
    situation: { possession: '2', down: 1, distance: 10, yardsToEndzone: 70, possessionText: 'NYJ 30' }
  }));
  gLongshot.boxStats = {
    liveVerified: true,
    away: { ypp: 6.5, turnovers: 1, thirdPct: 50, rzPct: 33, sacksAllowed: 0, activeQB: 'Geno Smith' },
    home: { ypp: 5.0, turnovers: 0, thirdPct: 35, sacksAllowed: 2, activeQB: 'Josh Allen' }
  };
  eng.state.games = [gLongshot];
  eng.pushWpHistory();
  gLongshot.clockSec -= 30;
  eng.pushWpHistory();
  const evalLs = eng.evaluateGame(gLongshot, 'none');
  assert.equal(evalLs.isFavOrClose, false);
  assert.equal(evalLs.windowStatus, 'IDLE', 'Pregame +3+ underdog must not lock');
  assert.equal(evalLs.betAngle.kind, 'longshot');

  // Case B: Fav/Close team while leader is driving at trailing 35 (1st & 10) -> HOLD & no chime!
  const gOppDrive = eng.mapEspnEventToGame(makeEspnEvent({
    id: 'od-1', away: 'BUF', home: 'CAR', awayScore: 14, homeScore: 20, period: 3, clock: '10:00', spreadDetails: 'BUF -7.0',
    situation: { possession: '8', down: 1, distance: 10, yardsToEndzone: 35, possessionText: 'BUF 35' }
  }));
  eng.state.games = [gOppDrive];
  eng.pushWpHistory();
  assert.equal(eng.evaluateGame(gOppDrive, 'none').windowStatus, 'IDLE', 'Must not start building during WAIT OPP DRIVING');
  assert.equal(eng.evaluateGame(gOppDrive, 'none').betAngle.kind, 'hold');

  // If already LOCKED from an earlier drive and opponent starts driving -> chime MUST be suppressed!
  eng.state.windowState[gOppDrive.id] = { status: 'LOCKED', streak: 2, lockedAt: Date.now(), trailTeam: 'BUF', lastCommitSig: 'old' };
  eng.state.alertedKeys = {};
  resetChimeCalls();
  eng.evaluateAlerts(true);
  assert.equal(getChimeCalls(), 0, 'Chime must be suppressed while WAIT OPP DRIVING is active');

  // Once leader faces 3rd down (OPTIMAL DEF STOP), chime fires!
  gOppDrive.down = 3;
  eng.evaluateAlerts(true);
  assert.ok(getChimeCalls() > 0, 'Chime must fire once opponent faces 3rd-down stop');
});

test('10. Price Edge & Break-Even ML cleanly separated from Rally Index', () => {
  const { eng } = loadEngine();
  assert.equal(eng.probToAmericanML(0.40), 150);
  assert.equal(eng.probToAmericanML(0.60), -150);

  const goodEdge = eng.computePriceEdge(42.0, 200, -250);
  assert.ok(goodEdge.edgePct > 8, `Expected large positive edge, got ${goodEdge.edgePct}`);
  assert.ok(goodEdge.evPct > 20, `Expected strong positive EV, got ${goodEdge.evPct}`);
  assert.equal(goodEdge.verdict, 'POSITIVE EV');

  const badEdge = eng.computePriceEdge(28.0, 180, -220);
  assert.ok(badEdge.edgePct < 0, `Expected negative edge, got ${badEdge.edgePct}`);
  assert.ok(badEdge.evPct < 0, `Expected negative EV, got ${badEdge.evPct}`);
  assert.equal(badEdge.verdict, 'NO PRICE EDGE');

  const rec = eng.logPriceNote(eng.state.games[0].id, { sideML: 240, oppML: -300, liveSpread: 4.5 });
  assert.equal(typeof rec.edgePct, 'number');
  assert.equal(typeof rec.evPct, 'number');
});

test('11. Real-time ESPN Injury Scanner parses drive-PBP injuries directionally (caution vs. tailwind)', () => {
  const { eng } = loadEngine();
  const summaryWithInjuries = {
    boxscore: {
      teams: [
        { team: { abbreviation: 'BUF' }, statistics: [{ name: 'yardsPerPlay', displayValue: '6.2' }, { name: 'turnovers', displayValue: '1' }] },
        { team: { abbreviation: 'DET' }, statistics: [{ name: 'yardsPerPlay', displayValue: '5.5' }, { name: 'turnovers', displayValue: '0' }] }
      ]
    },
    drives: {
      previous: [{
        team: { abbreviation: 'DET' },
        plays: [
          { period: { number: 3 }, clock: { displayValue: '9:10' }, text: 'J.Gibbs rush up the middle for 4 yards.' },
          { period: { number: 3 }, clock: { displayValue: '8:42' }, text: 'DET-A.Hutchinson was injured on the play and ruled out to return.' }
        ]
      }],
      current: {
        team: { abbreviation: 'BUF' },
        plays: [
          { period: { number: 3 }, clock: { displayValue: '6:15' }, text: 'BUF-D.Dawkins was injured during the play. Injury timeout.' }
        ]
      }
    }
  };

  const parsed = eng.parseEspnSummaryPayload(summaryWithInjuries, 'BUF', 'DET');
  assert.equal(parsed.liveInjuries.length, 2);
  assert.equal(parsed.liveInjuries[0].team, 'BUF');
  assert.equal(parsed.liveInjuries[0].player, 'D.Dawkins');
  assert.equal(parsed.liveInjuries[0].status, 'INJURED');
  assert.equal(parsed.liveInjuries[1].team, 'DET');
  assert.equal(parsed.liveInjuries[1].player, 'A.Hutchinson');
  assert.equal(parsed.liveInjuries[1].status, 'OUT');

  // Verify directional classification when BUF trails DET (BUF = neg caution, DET = pos tailwind)
  const g = eng.mapEspnEventToGame(makeEspnEvent({ away: 'BUF', home: 'DET', awayScore: 17, homeScore: 24, period: 3, clock: '6:10', spreadDetails: 'BUF -3.5' }));
  g.boxStats = parsed;
  eng.state.windowState[g.id] = { status: 'LOCKED', streak: 2, lockedAt: Date.now(), trailTeam: 'BUF', lastCommitSig: 'x' };
  const ev = eng.evaluateGame(g, 'none');
  assert.equal(ev.liveInjuries[0].dir, 'neg');
  assert.equal(ev.liveInjuries[1].dir, 'pos');
  assert.equal(ev.betAngle.kind, 'caution', 'Trailing-team live injury on a locked spot should trigger caution angle');
});

test('12. Live Hedge / Cashout & Free-Roll Calculator math verification', () => {
  const { eng } = loadEngine();
  // Bet $100 at +240 (total return $340, profit $240); opponent drops to -120 (dec 1.8333)
  const plan = eng.computeHedgePlan(240, 100, -120);
  assert.ok(plan, 'Valid hedge inputs must return a plan');
  assert.equal(plan.totalReturn, 340);
  // Equal-profit hedge: 340 / (1 + 100/120) = 185.45 -> locked profit = 340 - 100 - 185.45 = +54.55!
  assert.ok(Math.abs(plan.equalHedgeStake - 185.45) < 0.05, `Unexpected equal hedge stake: ${plan.equalHedgeStake}`);
  assert.ok(Math.abs(plan.lockedProfit - 54.55) < 0.05, `Unexpected locked profit: ${plan.lockedProfit}`);
  assert.ok(Math.abs(plan.lockedRoiPct - 54.5) < 0.2, `Unexpected locked ROI: ${plan.lockedRoiPct}`);
  // Free-roll: H_free = 100 / (100/120) = $120 -> if trail wins: $240 - $120 = +$120 profit; if opp wins: $0!
  assert.equal(plan.freeRollStake, 120);
  assert.equal(plan.freeRollWinProfit, 120);

  // Invalid odds rejected
  assert.equal(eng.computeHedgePlan(50, 100, -120), null);
  assert.equal(eng.computeHedgePlan(240, 0, -120), null);
});

test('13. Adaptive Polling cadence & Dual-Snapshot Optimal-Timing Audit capture', () => {
  const { eng } = loadEngine();
  // Adaptive polling: 0 live -> 300s; Q1/Q2 only -> 90s; Q3/Q4 or OT -> 30s
  assert.equal(eng.computeAdaptivePollMs([]), 300000);
  assert.equal(eng.computeAdaptivePollMs([{ gameState: 'pre', finished: false, qtr: 1 }]), 300000);
  assert.equal(eng.computeAdaptivePollMs([{ gameState: 'in', finished: false, qtr: 2, isOT: false }]), 90000);
  assert.equal(eng.computeAdaptivePollMs([{ gameState: 'in', finished: false, qtr: 3, isOT: false }]), 30000);
  assert.equal(eng.computeAdaptivePollMs([{ gameState: 'in', finished: false, qtr: 5, isOT: true }]), 30000);

  // Dual-Snapshot Audit: game locks during WAIT · POSS INFLATION, later hits OPTIMAL · DEF STOP, then finishes!
  eng.state.liveWatchActive = false;
  eng.state.auditLedger = [];
  const g = eng.mapEspnEventToGame(makeEspnEvent({
    id: 'dual-1', away: 'BUF', home: 'CAR', awayScore: 14, homeScore: 20, period: 3, clock: '10:00', spreadDetails: 'BUF -7.0',
    situation: { possession: '2', down: 2, distance: 7, yardsToEndzone: 45, possessionText: 'CAR 45' }
  }));
  eng.state.windowState[g.id] = { status: 'LOCKED', streak: 2, lockedAt: Date.now(), trailTeam: 'BUF', lastCommitSig: 'd1' };
  eng.state.games = [g];

  // Snapshot 1: First Lock during WAIT · POSS INFLATION (optTimingLabel empty)
  eng.syncAuditLedger();
  const rec = eng.state.auditLedger.find(r => r.gameId === g.id);
  assert.ok(rec, 'Audit record should be created on LOCKED');
  assert.equal(rec.entryTimingLabel, 'WAIT · POSS INFLATION');
  assert.equal(rec.optTimingLabel, '');

  // Snapshot 2: Possession flips and leader faces 3rd down (OPTIMAL · DEF STOP)
  g.possession = 'home';
  g.down = 3;
  g.yardline100 = 72;
  g.clockSec = 480;
  eng.syncAuditLedger();
  assert.equal(rec.optTimingLabel, 'OPTIMAL · DEF STOP');
  assert.equal(typeof rec.optFairSpread, 'number');

  // Snapshot 3: Game concludes with BUF winning 27-23 -> both first-lock and optimal-entry graded!
  g.awayScore = 27; g.homeScore = 23; g.finished = true; g.gameState = 'post';
  eng.syncAuditLedger();
  assert.equal(rec.status, 'WON');
  assert.equal(rec.coveredFairSpread, true);
  assert.equal(rec.optCoveredFairSpread, true);
});

console.log(`\nALL ${passed} TEST SUITES PASSED!`);
