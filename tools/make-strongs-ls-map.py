#!/usr/bin/env python3
"""
Writes the Strong's to Liddell and Scott table: every Strong's Greek number,
with the entries of the Intermediate Liddell and Scott (the "Middle
Liddell", Perseus text 1999.04.0058) that Bible Nav opens for it, for other
Bible software to use.

    tools/venv/bin/python -I tools/make-strongs-ls-map.py \\
        exports/eng_middle_liddell-2.0.0.db exports/eng_strongs_grc-1.0.0.db \\
        --out dist/strongs-to-middle-liddell-2.0.0.tsv

It reads the signed modules (and refuses a module whose file isn't the one
its manifest names), assets/eng_middle_liddell/tr-lookups.yaml for the
reviewed links and how each word relates to its entry, and the Textus
Receptus (assets/grc_scrivener/*.usx) for the dictionary forms the TR uses
with each number. One row per number and entry; a number with no entry
gets one row saying why. README-strongs-to-middle-liddell.md, beside the
table, explains the columns.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

import yaml

TR_LOOKUPS = Path('assets') / 'eng_middle_liddell' / 'tr-lookups.yaml'
TR_USX = Path('assets') / 'grc_scrivener'
COLUMNS = ['strong', 'strongs_headword', 'tr_lemmas', 'ls_entry', 'ls_headword', 'relation', 'checked', 'note']
# Strong's own word for where a word comes from, when it isn't Greek.
ORIGINS = [
    ('of Hebrew origin', 'Hebrew'), ('of Chaldee origin', 'Aramaic'), ('of Latin origin', 'Latin'),
    ('of Egyptian origin', 'Egyptian'), ('of Persian origin', 'Persian'), ('of foreign origin', 'another language'),
    ('of Aramaic origin', 'Aramaic'),
]


README = """# Strong's Greek numbers to the Intermediate Liddell and Scott

`{table}` maps every Strong's Greek number to the entries of Liddell and
Scott's *Intermediate Greek-English Lexicon* (Oxford, 1889), the "Middle
Liddell", that Bible Nav opens for it. It is generated from Bible Nav's
signed module `{ls}` (Liddell and Scott {version}, SHA-256 `{ls_sha}`) and
`{sg}` (Strong's Greek, SHA-256 `{sg_sha}`).

**The entry ids are the Middle Liddell's**, from the Perseus Digital
Library's text 1999.04.0058 (`n105` and so on). They are *not* the ids of
the full Liddell-Scott-Jones (LSJ), which Perseus numbers separately.

## Columns

Tab-separated, UTF-8, one row per number and entry; a number with no
entry has one row with `ls_entry` empty.

| Column | What it holds |
|---|---|
| `strong` | Strong's Greek number, without leading zeros (`G25`) |
| `strongs_headword` | Strong's own headword for it |
| `tr_lemmas` | the dictionary forms the Textus Receptus (Scrivener 1894, as in `assets/grc_scrivener` of bible-nav-modules) uses with this number, space-separated; empty if the TR doesn't use it |
| `ls_entry` | the Middle Liddell's Perseus entry id |
| `ls_headword` | that entry's headword, as Bible Nav's module has it (nine misspelled headwords corrected against the 1889 printing) |
| `relation` | how the word relates to the entry (below) |
| `checked` | `reviewed` if a person checked this link, `automatic` if it was made by rule |
| `note` | for a reviewed link, the reason; for a number with no entry, why |

## Relations

| Relation | Links |
|---|---|
{counts}

- `same`: the entry's headword is Strong's headword (automatic).
- `spelling`: the same word, spelled, accented or capitalized otherwise
  (the TR's ginomai, LS's gignomai).
- `form`: a form of the word LS heads: a tense, a case, a comparison, the
  neuter used as an adverb.
- `within`: a related word LS defines inside the entry: an adverb in -ōs
  under its adjective, a feminine, a place under its people.
- `sister`: a word from the same root with the same meaning, which LS
  lacks.
- `parts`: a crasis or compound of particles, linked to its parts.
- `see`: the entry another listed entry points to ("= ...").
- `name`: the meaning of a name, as Strong's derives it (Petros: petros,
  "a stone").
- `none`: no entry.

## Counts

{rows} rows for {numbers} numbers: {linked} with at least one entry
({links} links, {reviewed} of them reviewed by hand), and {unlinked}
without.

## How it was made, and its limits

- **Automatic links** match Strong's headword to an LS headword (letters,
  accents and breathings; a diaeresis may differ). {homographs} rows land
  on several entries with the same headword (homographs) and were not
  checked one by one: some of those will be wrong.
- **Reviewed links** are for words of the TR that LS heads otherwise. They
  were proposed by a tool and judged by hand, with Strong's and Thayer's
  definitions as guides, in December 2026. The list, with reasons, is
  `assets/eng_middle_liddell/tr-lookups.yaml` in the bible-nav-modules
  repository.
- **Numbers with no entry** are mostly names and words from Hebrew,
  Aramaic or Latin, and words the Middle Liddell, a lexicon of classical
  Greek, doesn't have. A TR word's reviewed "no entry" isn't told apart
  from one no candidate was found for.
- Only numbers are matched: one Strong's number can cover several words
  (and the TR's dictionary form isn't always Strong's headword).

To check the table against the sources:
`tools/check-strongs-ls-map.py`, which shares no code with
`tools/make-strongs-ls-map.py`.

## Licence and credit

The table is Bible Nav's own work, given under MIT No Attribution (MIT-0):
copy and use it freely. It names material from others, credited here:

- Liddell and Scott's headwords and the entry ids: text provided by
  Perseus Digital Library, with funding from The Annenberg CPB/Project
  (text 1999.04.0058), in Benjamin Linskey's corrected copy, under
  CC BY-SA 3.0 United States.
- Strong's Greek dictionary: public domain (Ulrik Sandborg-Petersen's
  XML 1.9, 2019, from MorphGNT, CC0).
- The TR's dictionary forms come from STEPBible's TAGNT (Tyndale House,
  Cambridge, STEPBible.org), CC BY 4.0, as matched to the TR by Bible Nav.
"""


def open_module(path):
    """A module, read-only, after checking its SHA-256 against its manifest."""
    manifest = json.loads(Path(str(path).replace('.db', '.manifest.json')).read_text(encoding='utf-8'))
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest != manifest['file']['sha256']:
        sys.exit(f'{path}: SHA-256 {digest} is not the manifest\'s {manifest["file"]["sha256"]}')
    db = sqlite3.connect(f'file:{path}?immutable=1&mode=ro', uri=True)
    return db, manifest


def text(items):
    return ''.join(i if isinstance(i, str) else text(i.get('children', [])) for i in items)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('ls')
    parser.add_argument('sg')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    ls, ls_manifest = open_module(args.ls)
    sg, _ = open_module(args.sg)
    if ls_manifest['module']['id'] != 'eng_middle_liddell':
        sys.exit(f'{args.ls} is not the Middle Liddell')

    ls_head = dict(ls.execute('SELECT key, headword FROM entries'))
    by_number = {}
    for number, key in ls.execute(
            "SELECT l.value, e.key FROM lookups l JOIN entries e ON e.id = l.entryId "
            "WHERE l.kind = 'strong' ORDER BY e.id"):
        by_number.setdefault(number, []).append(key)

    reviewed = {}
    for row in yaml.safe_load(TR_LOOKUPS.read_text(encoding='utf-8')):
        for entry, relation in zip(row['entries'], row['relations'], strict=True):
            reviewed.setdefault((row['strong'], entry), []).append((row['lemma'], relation, row['why']))

    tr_lemmas = {}
    for usx in sorted(TR_USX.glob('*.usx')):
        for attrs in re.findall(r'<char style="w"([^>]*)>', usx.read_text(encoding='utf-8')):
            lemmas = re.search(r' lemma="([^"]*)"', attrs).group(1).split()
            numbers = re.search(r' strong="([^"]*)"', attrs).group(1).split()
            for number in numbers:
                number = re.sub(r'^G0+', 'G', number)
                for lemma in lemmas:
                    tr_lemmas.setdefault(number, set()).add(lemma)

    rows = []
    sg_entries = sg.execute('SELECT key, headword, body FROM entries ORDER BY CAST(substr(key, 2) AS INTEGER)').fetchall()
    for number, headword, body in sg_entries:
        lemmas = ' '.join(sorted(tr_lemmas.get(number, ())))
        entries = by_number.get(number, [])
        for entry in entries:
            found = reviewed.get((number, entry))
            if found:
                relation = ' '.join(sorted({r for _, r, _ in found}))
                note = ' | '.join(sorted({w for _, _, w in found}))
                checked = 'reviewed'
            else:
                relation, checked = 'same', 'automatic'
                note = "LS's headword is Strong's headword"
                automatic = [e for e in entries if (number, e) not in reviewed]
                if len(automatic) > 1:
                    note += f'; one of {len(automatic)} entries with that headword (homographs), not checked by hand'
            rows.append([number, headword, lemmas, entry, ls_head[entry], relation, checked, note])
        if not entries:
            deriv = next((text(p['children']) for p in json.loads(body) if p.get('style') == 'deriv'), '')
            origin = next((name for phrase, name in ORIGINS if phrase in deriv), None)
            if origin:
                note = f'Strong\'s gives it as of {origin} origin; the Middle Liddell has no entry for it'
            elif lemmas:
                note = ('no entry of the Middle Liddell found for this word of the TR (searched by spelling, '
                        'related headwords and words written inside entries; candidates were reviewed by hand)')
            else:
                note = 'not a word of the TR; no headword of the Middle Liddell matches Strong\'s'
            rows.append([number, headword, lemmas, '', '', 'none', 'automatic', note])

    for (number, entry) in reviewed:
        if entry not in by_number.get(number, []):
            sys.exit(f'tr-lookups.yaml links {number} to {entry}, but the module has no such lookup')
    for row in rows:
        for cell in row:
            if '\t' in cell or '\n' in cell:
                sys.exit(f'a tab or line break in {row}')
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\t'.join(COLUMNS) + '\n' + ''.join('\t'.join(r) + '\n' for r in rows), encoding='utf-8')
    numbers = {r[0] for r in rows}
    linked = {r[0] for r in rows if r[3]}
    counts = {}
    for r in rows:
        if r[3]:
            for relation in r[5].split():
                counts[relation] = counts.get(relation, 0) + 1
    readme = README.format(
        table=out.name, version=ls_manifest['module']['version'], ls=Path(args.ls).name,
        ls_sha=ls_manifest['file']['sha256'], sg=Path(args.sg).name,
        sg_sha=hashlib.sha256(Path(args.sg).read_bytes()).hexdigest(),
        rows=len(rows), numbers=len(numbers), linked=len(linked), unlinked=len(numbers) - len(linked),
        links=sum(1 for r in rows if r[3]), reviewed=sum(1 for r in rows if r[3] and r[6] == 'reviewed'),
        homographs=sum(1 for r in rows if 'homographs' in r[7]),
        counts='\n'.join(f'| `{k}` | {counts.get(k, 0)} |' for k in
                          ('same', 'spelling', 'form', 'within', 'sister', 'parts', 'see', 'name')))
    (out.parent / 'README-strongs-to-middle-liddell.md').write_text(readme, encoding='utf-8')
    print(f'{len(rows)} rows for {len(numbers)} numbers: {len(linked)} with an entry, '
          f'{len(numbers) - len(linked)} without; {sum(1 for r in rows if r[6] == "reviewed" and r[3])} links reviewed')


if __name__ == '__main__':
    main()
