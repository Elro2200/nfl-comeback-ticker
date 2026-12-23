#!/usr/bin/env python3
"""
One-command prior & weight sync utility (stdlib only).
Reads audit/model_export_v3_2.json and injects updated causal weights,
K=300 QB shrunk EPA priors, K=250 objective 32-team rally priors, and
K=30 Shadow-Mode referee residuals into Comeback_Ticker_v3_2.html via
explicit // SYNC:START ... / // SYNC:END markers.

Usage:
  python3 scripts/sync_priors.py           # Sync latest export into HTML
  python3 scripts/sync_priors.py --check   # Dry-run drift check (CI-friendly)
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_EXPORT = os.path.join(ROOT, 'audit', 'model_export_v3_2.json')
DEFAULT_HTML = os.path.join(ROOT, 'Comeback_Ticker_v3_2.html')
DEFAULT_PAGES_HTML = os.path.join(ROOT, 'docs', 'index.html')


def fmt_signed(val, digits=4):
    return f"{'+' if val >= 0 else ''}{val:.{digits}f}"


def extract_existing_qb_aliases(html_text):
    """Preserve full-name aliases (e.g. 'B.Purdy' -> ['Brock Purdy']) from existing QB_SHRINK_EPA block."""
    m = re.search(r'// SYNC:START QB_SHRINK_EPA([\s\S]*?)// SYNC:END QB_SHRINK_EPA', html_text)
    aliases = {}
    if not m:
        return aliases
    for line in m.group(1).splitlines():
        keys = re.findall(r"""(['"])([^'"]+)\1\s*:""", line)
        names = [k[1] for k in keys]
        if len(names) >= 2:
            aliases[names[0]] = names[1:]
    return aliases


def render_model_weights(weights, qb_dropoff_guard=1.6500):
    # Matches V32_FEAT_NAMES order (first 10 causal weights + structural mid-game QB injury guard)
    if len(weights) < 10:
        raise ValueError(f"Expected at least 10 weights in export, got {len(weights)}")
    fields = [
        ('intercept', weights[0]),
        ('neutralBase', weights[1]),
        ('livePossDelta', weights[2]),
        ('yppDiff', weights[3]),
        ('toUnlucky', weights[4]),
        ('toGated', weights[5]),
        ('homeDog', weights[6]),
        ('adverseWx', weights[7]),
        ('divGame', weights[8]),
        ('sacks4Plus', weights[9]),
        ('qbDropoffGuard', qb_dropoff_guard),
    ]
    lines = ["    const MODEL_WEIGHTS = {"]
    for i, (k, v) in enumerate(fields):
        comma = "," if i < len(fields) - 1 else ""
        lines.append(f"      {k}: {fmt_signed(float(v), 4)}{comma}")
    lines.append("    };")
    return "\n".join(lines)


def render_referee_block(ref_map):
    items = sorted(ref_map.items(), key=lambda kv: (-float(kv[1]), kv[0]))
    lines = ["    const REFEREE_SHADOW_RESIDUAL = {"]
    for i in range(0, len(items), 4):
        chunk = items[i:i + 4]
        parts = [f"{json.dumps(k).replace(chr(34), chr(39))}: {fmt_signed(float(v), 4)}" for k, v in chunk]
        comma = "," if (i + 4) < len(items) else ""
        lines.append(f"      {', '.join(parts)}{comma}")
    lines.append("    };")
    return "\n".join(lines)


def js_quote(s):
    if "'" in s:
        return f'"{s}"'
    return f"'{s}'"


def render_qb_block(qb_map, aliases):
    items = sorted(qb_map.items(), key=lambda kv: (-float(kv[1]), kv[0]))
    lines = ["    const QB_SHRINK_EPA = {"]
    for i, (short_k, val) in enumerate(items):
        vstr = fmt_signed(float(val), 4)
        extra = aliases.get(short_k, [])
        entries = [f"{js_quote(short_k)}: {vstr}"] + [f"{js_quote(al)}: {vstr}" for al in extra]
        comma = "," if i < len(items) - 1 else ""
        lines.append(f"      {', '.join(entries)}{comma}")
    lines.append("    };")
    return "\n".join(lines)


def render_team_rally_block(team_map):
    items = sorted(team_map.items(), key=lambda kv: (-float(kv[1]['index']), kv[0]))
    lines = ["    const TEAM_RALLY_PRIORS = {"]
    for i, (tm, obj) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        lines.append(
            f"      {tm}: {{ passEpa: {float(obj['passEpa']):.2f}, explosive: {float(obj['explosive']):.2f}, "
            f"passPro: {float(obj['passPro']):.2f}, index: {float(obj['index']):.2f} }}{comma}"
        )
    lines.append("    };")
    return "\n".join(lines)


def replace_sync_block(html_text, tag, body):
    pattern = re.compile(rf'(// SYNC:START {re.escape(tag)}\n)([\s\S]*?)(\n    // SYNC:END {re.escape(tag)})')
    if not pattern.search(html_text):
        raise RuntimeError(f"Missing // SYNC:START {tag} ... // SYNC:END {tag} markers in HTML")
    return pattern.sub(rf'\g<1>{body}\g<3>', html_text, count=1)


def sync_html_with_export(html_text, export_data, use_full_weights=False):
    weights = export_data['weights_full'] if use_full_weights else export_data['weights_train_oos']
    aliases = extract_existing_qb_aliases(html_text)
    out = replace_sync_block(html_text, 'MODEL_WEIGHTS', render_model_weights(weights))
    out = replace_sync_block(out, 'REFEREE_SHADOW_RESIDUAL', render_referee_block(export_data['referee_shadow_residuals']))
    out = replace_sync_block(out, 'QB_SHRINK_EPA', render_qb_block(export_data['qb_shrink_epa_latest'], aliases))
    out = replace_sync_block(out, 'TEAM_RALLY_PRIORS', render_team_rally_block(export_data['team_rally_priors_latest']))
    return out


def main():
    parser = argparse.ArgumentParser(description='Sync audit/model_export_v3_2.json into Comeback_Ticker_v3_2.html (and docs/index.html)')
    parser.add_argument('--export', default=DEFAULT_EXPORT, help='Path to model_export_v3_2.json')
    parser.add_argument('--html', action='append', help='Target HTML file(s); defaults to Comeback_Ticker_v3_2.html and docs/index.html if present')
    parser.add_argument('--use-full-weights', action='store_true', help='Use full 2024-2026 weights instead of OOS train weights')
    parser.add_argument('--check', action='store_true', help='Check whether HTML matches export without modifying files')
    args = parser.parse_args()

    with open(args.export, 'r', encoding='utf-8') as f:
        export_data = json.load(f)

    if args.html:
        targets = args.html
    else:
        targets = [DEFAULT_HTML]
        if os.path.exists(DEFAULT_PAGES_HTML):
            targets.append(DEFAULT_PAGES_HTML)

    drifted = []
    for target in targets:
        with open(target, 'r', encoding='utf-8') as f:
            orig_html = f.read()
        synced_html = sync_html_with_export(orig_html, export_data, use_full_weights=args.use_full_weights)
        rel = os.path.relpath(target, ROOT)
        if args.check:
            if synced_html != orig_html:
                drifted.append(rel)
            continue
        with open(target, 'w', encoding='utf-8') as f:
            f.write(synced_html)
        print(f"Synced MODEL_WEIGHTS, {len(export_data['referee_shadow_residuals'])} referees, "
              f"{len(export_data['qb_shrink_epa_latest'])} QBs, and {len(export_data['team_rally_priors_latest'])} teams into {rel}.")

    if args.check:
        if drifted:
            print(f"DRIFT DETECTED in {', '.join(drifted)}. Run: python3 scripts/sync_priors.py")
            sys.exit(1)
        rels = ', '.join(os.path.relpath(t, ROOT) for t in targets)
        print(f"OK: HTML priors and weights match audit/model_export_v3_2.json exactly ({rels}).")
        return


if __name__ == '__main__':
    main()
