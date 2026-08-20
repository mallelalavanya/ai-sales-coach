#!/usr/bin/env python3
import json
import os
from collections import Counter


def find_results_file():
    # Try a few likely locations relative to this script (executed from backend/)
    candidates = [
        os.path.join(os.getcwd(), 'test_results.json'),
        os.path.join(os.getcwd(), '..', 'test_results.json'),
        os.path.join(os.path.dirname(__file__), '..', 'test_results.json'),
    ]
    for p in candidates:
        try:
            if os.path.exists(p):
                return os.path.abspath(p)
        except Exception:
            continue
    return None


def load_results(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def analyze(results):
    total = len(results)
    commitments_count = 0
    stage_counts = Counter()
    objections = Counter()
    dup_rates = []

    for call in results:
        summary = call.get('summary', {})
        commitments = summary.get('commitments') or []
        if any(c and 'no clear commitment' not in c.lower() for c in commitments):
            commitments_count += 1

        coach = call.get('coach') or {}
        stage_counts[coach.get('stage') or 'unknown'] += 1

        key_points = summary.get('key_points') or []
        if key_points:
            uniq = len(set(key_points))
            dup = 1.0 - (uniq / len(key_points))
            dup_rates.append(dup)

        for ob in summary.get('objections') or []:
            objections[ob] += 1

    avg_dup_pct = (sum(dup_rates) / len(dup_rates) * 100.0) if dup_rates else 0.0
    commitment_pct = (commitments_count / total * 100.0) if total else 0.0

    return {
        'total_calls': total,
        'commitments_count': commitments_count,
        'commitment_pct': commitment_pct,
        'avg_dup_pct': avg_dup_pct,
        'stage_counts': stage_counts.most_common(),
        'top_objections': objections.most_common(15),
    }


def write_report(stats, outpath):
    lines = []
    lines.append('# Test Results Report')
    lines.append('')
    lines.append(f"Total calls analyzed: {stats['total_calls']}")
    lines.append(f"Calls with explicit commitments: {stats['commitments_count']} ({stats['commitment_pct']:.1f}%)")
    lines.append(f"Average key-point duplication: {stats['avg_dup_pct']:.1f}% (0% = no duplication)")
    lines.append('')
    lines.append('## Coach stage distribution')
    for stage, count in stats['stage_counts']:
        lines.append(f"- {stage}: {count}")
    lines.append('')
    lines.append('## Top objections (by frequency)')
    for ob, count in stats['top_objections']:
        lines.append(f"- {count}x — {ob}")
    lines.append('')
    lines.append('## Notes')
    lines.append('- Summaries show significant duplication of key points; consider improving the summarization prompt to deduplicate and prioritize unique facts.')
    lines.append('- Many calls include the "Would you like to schedule a viewing this weekend?" commitment; extraction is working when present but often there is "No clear commitment captured".')
    lines.append('')

    with open(outpath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def main():
    src = find_results_file()
    if not src:
        print('No test_results.json found in expected locations.')
        return 2
    print('Loading results from', src)
    results = load_results(src)
    stats = analyze(results)
    outpath = os.path.join(os.getcwd(), 'test_report.md')
    write_report(stats, outpath)
    print('Wrote report to', outpath)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
