"""Reproduce the supplementary OPUS glossary screen in the ElCon study.

Counts are per corpus (deduplication within each corpus, not across corpora).
The initial screen checked raw strings for literal hits before normalization.
Do not confuse the hit count with validated translations or compare it directly
to the three-corpus A2 experiment, which normalizes before term matching.
"""
import argparse
import csv
import html
import io
import json
import re
import unicodedata
import zipfile
from itertools import zip_longest
from pathlib import Path

from expand_tm import download


def normalize(s):
    return re.sub(r'\s+', ' ', re.sub(r'</?[A-Za-z][^>]*>', ' ',
                  unicodedata.normalize('NFC', html.unescape(s)))).strip()


def valid(s, t):
    return bool(s and t and len(s) <= 1500 and len(t) <= 2000
                and .2 <= len(t) / len(s) <= 5
                and re.search('[A-Za-z]', s) and re.search('[А-Яа-яЁё]', t))


def screen(glossary_manifest, expansion_manifest, cache):
    glossary = json.loads(Path(glossary_manifest).read_text())
    cfg = json.loads(Path(expansion_manifest).read_text())
    cache = Path(cache)
    cache.mkdir(exist_ok=True, parents=True)
    terms = glossary['english_terms'] + glossary['russian_terms']
    pattern = re.compile(r'(?<!\w)(?:' + '|'.join(
        re.escape(x) for x in sorted(terms, key=len, reverse=True)) + r')(?!\w)', re.I)
    for rec in cfg['prior_glossary_screen']:
        corpus = rec['corpus']
        meta = cfg['opus_sources'][corpus]
        path = download(meta, cache / (corpus + '.zip'))
        seen = set()
        count = 0
        with zipfile.ZipFile(path) as archive:
            en = next(n for n in archive.namelist() if n.endswith('.en'))
            ru = next(n for n in archive.namelist() if n.endswith('.ru'))
            with io.TextIOWrapper(archive.open(en), encoding='utf8') as f, \
                 io.TextIOWrapper(archive.open(ru), encoding='utf8') as g:
                for src, tgt in zip_longest(f, g):
                    if src is None or tgt is None:
                        raise ValueError(f'Parallel files differ: {corpus}')
                    count += 1
                    if not (pattern.search(src) or pattern.search(tgt)):
                        continue
                    src, tgt = normalize(src), normalize(tgt)
                    if not valid(src, tgt) or not (pattern.search(src) or pattern.search(tgt)):
                        continue
                    seen.add((src.casefold(), tgt.casefold()))
        result = dict(corpus=corpus, input_pairs=count, unique_candidates=len(seen), sha256=meta['sha256'])
        if count != int(rec['input_pairs']) or len(seen) != int(rec['unique_candidates']):
            raise ValueError(f'Counts differ from frozen supplementary screen: {result}')
        print(result, flush=True)
        yield result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--glossary-manifest', default='results/manifest.json')
    p.add_argument('--expansion-manifest', default='data/expansion_manifest.json')
    p.add_argument('--cache', default='screen_cache')
    p.add_argument('--output', default='extended_opus_screen_reproduced.csv')
    a = p.parse_args()
    rows = list(screen(a.glossary_manifest, a.expansion_manifest, a.cache))
    with open(a.output, 'w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=['corpus','input_pairs','unique_candidates','sha256'])
        w.writeheader()
        w.writerows(rows)
