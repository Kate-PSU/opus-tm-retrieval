"""Recompute article agreement and weighted usability from frozen sample labels."""
import csv
import json
from itertools import combinations
from pathlib import Path
root = Path(__file__).resolve().parent
with (root / 'data/sample_annotations.csv').open(encoding='utf-8') as f:
    rows = list(csv.DictReader(f))
manifest = json.loads((root / 'results/manifest.json').read_text())
sizes = manifest['strata_sizes']
raters = ('manual', 'assisted', 'pilot')


def label(row, rater, axis):
    if axis == 'usable':
        return label(row, rater, 'relevance') * label(row, rater, 'alignment')
    return int(row[f'{rater}_{axis}'])


for x, y in combinations(raters, 2):
    for axis in ('relevance', 'alignment', 'usable'):
        a = [label(row, x, axis) for row in rows]
        b = [label(row, y, axis) for row in rows]
        n = len(a)
        agreement = sum(u == v for u, v in zip(a, b)) / n
        expected = (sum(a) * sum(b) + (n-sum(a)) * (n-sum(b))) / n**2
        kappa = (agreement-expected)/(1-expected) if expected != 1 else None
        print(x, y, axis, f'agreement={agreement:.3f}', f'kappa={kappa:.3f}' if kappa is not None else 'kappa=undefined')

for mode, groups in [('A0', ('EN', 'RU_added', 'No_hit')), ('A1', ('EN',)), ('A2', ('EN', 'RU_added'))]:
    for rater in raters:
        estimates = {}
        for group in groups:
            sample = [row for row in rows if row['stratum'] == group]
            estimates[group] = sum(label(row, rater, 'usable') for row in sample)/len(sample)
        estimate = sum(sizes[g]*estimates[g] for g in groups)/sum(sizes[g] for g in groups)
        print(mode, rater, f'usable={estimate:.2%}')
