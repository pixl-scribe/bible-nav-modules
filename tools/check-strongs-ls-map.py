#!/usr/bin/env python3
"""
Checks the Strong's to Liddell and Scott table independently of
tools/make-strongs-ls-map.py: it shares no code with it, and reads the TEI
sources (with xml.dom.minidom) where the tool reads the generated modules.

    tools/venv/bin/python -I tools/check-strongs-ls-map.py dist/strongs-to-middle-liddell-2.0.0.tsv

Every Strong's Greek number must have rows; the (number, entry) pairs must
be exactly the Strong's numbers the Liddell and Scott TEI file gives its
entries (bn:strong on an entry, or on a form of type lookup); each entry's
headword must be the TEI file's (as corrected); the pairs from
tr-lookups.yaml, and only they, are "reviewed", with its relations.
"""
import csv
import sys
from pathlib import Path
from xml.dom import minidom

import yaml

LS_TEI = Path('assets') / 'eng_middle_liddell' / 'eng_middle_liddell.tei.xml'
SG_TEI = Path('assets') / 'eng_strongs_grc' / 'eng_strongs_grc.tei.xml'
TR_LOOKUPS = Path('assets') / 'eng_middle_liddell' / 'tr-lookups.yaml'


def plain(node):
    """Text of a node, taking a correction's reading."""
    if node.nodeType == node.TEXT_NODE:
        return node.data
    if node.nodeType == node.ELEMENT_NODE and node.tagName == 'sic':
        return ''
    return ''.join(plain(c) for c in node.childNodes)


def main():
    table = list(csv.DictReader(open(sys.argv[1], encoding='utf-8', newline=''), delimiter='\t',
                                quoting=csv.QUOTE_NONE))
    problems = []

    expected, heads = set(), {}
    for e in minidom.parse(str(LS_TEI)).getElementsByTagName('entry'):
        key = e.getAttribute('xml:id')
        forms = [f for f in e.childNodes if f.nodeType == f.ELEMENT_NODE and f.tagName == 'form']
        heads[key] = ' '.join(plain(forms[0]).split())
        for n in e.getAttribute('bn:strong').split():
            expected.add((n, key))
        for f in forms:
            if f.getAttribute('type') == 'lookup':
                expected.add((f.getAttribute('bn:strong'), key))

    numbers = {e.getAttribute('xml:id') for e in minidom.parse(str(SG_TEI)).getElementsByTagName('entry')}

    reviewed = {}
    for row in yaml.safe_load(TR_LOOKUPS.read_text(encoding='utf-8')):
        for entry, relation in zip(row['entries'], row['relations'], strict=True):
            reviewed.setdefault((row['strong'], entry), set()).add(relation)

    got = set()
    seen_numbers = set()
    for r in table:
        seen_numbers.add(r['strong'])
        if not r['ls_entry']:
            if r['relation'] != 'none':
                problems.append(f'{r["strong"]}: no entry but relation {r["relation"]}')
            continue
        pair = (r['strong'], r['ls_entry'])
        if pair in got:
            problems.append(f'{pair} listed twice')
        got.add(pair)
        if heads.get(r['ls_entry']) != r['ls_headword']:
            problems.append(f'{pair}: headword {r["ls_headword"]!r}, TEI has {heads.get(r["ls_entry"])!r}')
        if pair in reviewed:
            if r['checked'] != 'reviewed' or set(r['relation'].split()) != reviewed[pair]:
                problems.append(f'{pair}: {r["checked"]} {r["relation"]}, tr-lookups.yaml says {sorted(reviewed[pair])}')
        elif r['checked'] != 'automatic' or r['relation'] != 'same':
            problems.append(f'{pair}: {r["checked"]} {r["relation"]}, but tr-lookups.yaml doesn\'t list it')
    for r in table:
        if not r['ls_entry'] and any(p[0] == r['strong'] for p in expected):
            problems.append(f'{r["strong"]}: listed with no entry, but the TEI file links it')
    for pair in sorted(expected - got):
        problems.append(f'{pair}: in the TEI file, not in the table')
    for pair in sorted(got - expected):
        problems.append(f'{pair}: in the table, not in the TEI file')
    if seen_numbers != numbers:
        problems.append(f'numbers differ from Strong\'s Greek: {sorted(numbers ^ seen_numbers)[:10]}')

    for p in problems[:40]:
        print(p)
    if problems:
        sys.exit(f'{len(problems)} problems')
    print(f'{len(table)} rows match the TEI files: {len(numbers)} numbers, {len(got)} links, '
          f'{sum(1 for p in got if p in reviewed)} of them reviewed.')


if __name__ == '__main__':
    main()
