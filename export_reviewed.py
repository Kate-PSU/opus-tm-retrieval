"""Apply versioned review decisions to the original candidate TMX."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

LANG = '{http://www.w3.org/XML/1998/namespace}lang'
PLACEHOLDER = re.compile(r'(?<!%)%(L)?([1-9][0-9]*)(?![0-9])')


def pair_id(source, target):
    payload = json.dumps((source.casefold(), target.casefold()), ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(payload.encode()).hexdigest()[:20]


def export_reviewed(input_tmx, decisions_csv, output_tmx):
    with open(decisions_csv, encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    reviews = {row['id']: row for row in rows}
    if len(rows) != len(reviews):
        raise ValueError('Duplicate review ID')
    tree = ET.parse(input_tmx)
    body = tree.getroot().find('body')
    seen = set()
    pair_keys = set()
    report = Counter()
    for unit in list(body.findall('tu')):
        variants = {v.get(LANG): v.find('seg') for v in unit.findall('tuv')}
        source, target = variants['en'], variants['ru']
        pid = pair_id(source.text, target.text)
        if pid in seen or pid not in reviews:
            raise ValueError(f'Unexpected or duplicate candidate: {pid}')
        seen.add(pid)
        row = reviews[pid]
        decision = row['decision']
        if decision not in ('accept', 'hold', 'reject'):
            raise ValueError(f'Invalid decision: {pid}')
        if decision != 'accept':
            body.remove(unit)
            report[decision] += 1
            continue
        if (row['relevance'], row['alignment']) != ('1', '1'):
            raise ValueError(f'Accepted pair needs two positive labels: {pid}')
        # Explicit human edits are recorded in the CSV, preserving original ID.
        source.text = row['source_override'].strip() or source.text
        target.text = row['target_override'].strip() or target.text
        if not (source.text and target.text and len(source.text) <= 1500 and len(target.text) <= 2000):
            raise ValueError(f'Invalid edited segment length: {pid}')
        if Counter(PLACEHOLDER.findall(source.text)) != Counter(PLACEHOLDER.findall(target.text)):
            body.remove(unit)
            report['placeholder_rejected'] += 1
            continue
        key = (source.text.casefold(), target.text.casefold())
        if key in pair_keys:
            body.remove(unit)
            report['duplicate_after_edit'] += 1
            continue
        pair_keys.add(key)
        ET.SubElement(unit, 'prop', type='review-id').text = pid
        ET.SubElement(unit, 'prop', type='review-status').text = 'accepted'
        report['exported'] += 1
    if seen != set(reviews):
        raise ValueError('Review file does not match candidate TMX')
    output = Path(output_tmx)
    ET.indent(tree, space='  ')
    tree.write(output, encoding='utf-8', xml_declaration=True)
    parsed = ET.parse(output)
    assert len(parsed.findall('./body/tu')) == report['exported']
    return dict(report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input_tmx')
    parser.add_argument('decisions_csv')
    parser.add_argument('output_tmx')
    args = parser.parse_args()
    print(json.dumps(export_reviewed(args.input_tmx, args.decisions_csv, args.output_tmx), indent=2))
