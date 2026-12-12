"""Find Liddell and Scott entries for the TR's dictionary forms that LS
can't be looked up by.

Bible Nav looks a TR word up in the Middle Liddell by its dictionary form
(lemma), then by its Strong's number. About a fifth of the TR's lemmas
match neither: LS defines some words inside another entry ("μακροθυμέω, to
be long-suffering; and μακροθυμία, long-suffering"), spells others the
Attic way (γίγνομαι for γίνομαι), and lacks many names. This tool proposes
an LS entry for each such lemma, with the evidence, for a person to review.
Nothing it finds is used until reviewed: accepted pairs go into
assets/eng_middle_liddell/tr-lookups.yaml.

Ways a candidate is found, strongest first:
  strong     Strong's Greek's headword for the number is an LS headword
  abbott-smith  with --abbott: a headword, other spelling or cross-reference
             that Abbott-Smith's Manual Greek Lexicon of the New Testament
             (1922; the public-domain TEI of the Translatable Exegetical
             Tools project) gives for the number is an LS headword. A review
             aid only: nothing of Abbott-Smith goes into a module.
  lsj        with --lsj: a headword STEPBible's TFLSJ (Strong's numbers
             linked to full LSJ entries, CC BY 4.0, Tyndale House and
             STEPBible.org; its terms ask that the file not be reposted, so
             it is never committed) prints in bold at the start of the LSJ
             entry for the number. LSJ's headword is usually the form the
             Middle Liddell, its abridgement, uses. A review aid only.
  spelling   a known spelling difference between the New Testament's Greek
             and LS (γιν/γιγν, σσ/ττ, ρσ/ρρ, -ύω/-υμι, the middle -ομαι for
             active -ω and back), on the bare letters, gives an LS headword
  run-in     the lemma is written, as Greek, inside the entry (LS marks the
             words it defines in passing this way; a mere mention counts
             too, so these need the most care)
  letters    the same letters with accents and breathings set aside give
             an LS headword (names often meet a common noun this way)

Usage (from bible-nav-modules):
  tools/venv/bin/python -I tools/find-ls-tr-lookups.py \\
      assets/grc_scrivener exports/eng_middle_liddell-1.0.0.db \\
      exports/eng_strongs_grc-1.0.0.db --out <report.json> \\
      [--abbott <abbott-smith.tei.xml>] [--lsj <TFLSJ 0-5624 ... .txt>]
"""

import argparse
import difflib
import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

MACRON = '̄'
BREVE = '̆'


def plain(text):
    """NFC without LS's vowel-length marks, as LS's lemma lookups are."""
    nfd = unicodedata.normalize('NFD', text)
    return unicodedata.normalize('NFC', ''.join(c for c in nfd if c not in (MACRON, BREVE)))


def letters(text):
    """Only the letters, lower case, final sigma as sigma: accents,
    breathings, iota subscript and length marks set aside."""
    nfd = unicodedata.normalize('NFD', text.lower())
    kept = ''.join(c for c in nfd if not unicodedata.combining(c))
    return kept.replace('ς', 'σ')


def normal_strong(raw):
    match = re.fullmatch(r'([GH])0*(\d+)([a-z]?)', raw.strip(), re.I)
    return f'{match[1].upper()}{match[2]}{match[3].lower()}' if match else None


def tr_lemmas(usx_folder):
    """Each single-word lemma in the TR with its Strong's number and how
    many words carry it."""
    found = {}
    pattern = re.compile(r'<char style="w" lemma="([^"]*)" strong="([^"]*)"')
    for path in sorted(Path(usx_folder).glob('*.usx')):
        for lemma, strong in pattern.findall(path.read_text(encoding='utf-8')):
            lemmas, numbers = lemma.split(' '), strong.split(' ')
            if len(lemmas) != 1:
                continue
            number = normal_strong(numbers[0])
            key = (unicodedata.normalize('NFC', lemmas[0]), number)
            found[key] = found.get(key, 0) + 1
    return found


def text_of(items):
    out = []
    for item in items:
        if isinstance(item, str):
            out.append(item)
        elif 'children' in item:
            out.append(text_of(item['children']))
        elif 'txt' in item:
            out.append(item['txt'])
    return ''.join(out)


def greek_written_in(items, into):
    """Every Greek word written inside an entry (its `foreign` Greek)."""
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get('style') == 'foreign' and item.get('lang') == 'grc':
            for word in re.split(r'[\s,;.:·]+', text_of(item['children'])):
                if word:
                    into.add(plain(word))
        if 'children' in item:
            greek_written_in(item['children'], into)


def context(text, word, width=110):
    """The part of an entry's text around a word, for the reviewer."""
    flat = plain(text)
    at = flat.find(word)
    if at < 0:
        return flat[: width * 2]
    start = max(0, at - width)
    end = min(len(flat), at + len(word) + width)
    return ('…' if start else '') + flat[start:end] + ('…' if end < len(flat) else '')


# Spelling differences between the New Testament's Greek and LS's
# headwords, as rules on the bare letters (letters()), so an accent between
# the letters doesn't hide a match: γίνομαι is γινομαι, LS's γίγνομαι.
SPELLINGS = [
    (r'γιν', 'γιγν'),         # γίνομαι, γινώσκω: Attic γίγνομαι, γιγνώσκω
    (r'σσ', 'ττ'),            # Attic ττ
    (r'ττ', 'σσ'),
    (r'ρσ', 'ρρ'),            # Attic ρρ
    (r'ρρ', 'ρσ'),
    (r'υω$', 'υμι'),          # δεικνύω: δείκνυμι
    (r'ομαι$', 'ω'),          # a middle or passive lemma, an active headword
    (r'ω$', 'ομαι'),
    (r'ραυ', 'ραο'),          # πραΰτης, πραΰς: πρᾳότης, πρᾶος
    (r'ννατ', 'νατ'),         # ἔννατος: ἔνατος
    (r'^ελκυω$', 'ελκω'),     # ἑλκύω: ἕλκω
]


def spelling_variants(lemma):
    """The bare letters LS may spell the lemma with."""
    bare = letters(lemma)
    out = set()
    for pattern, replacement in SPELLINGS:
        changed = re.sub(pattern, replacement, bare)
        if changed != bare:
            out.add(changed)
    return out


def abbott_words(path):
    """Abbott-Smith's words for each Strong's number: each entry's headword,
    the other spellings on its headword line ("οὕτως, rarely οὕτω"), and the
    headwords of short entries that send the reader to it ("εἶδον, v.s.
    ὁράω"). Entries are `<entry n="headword|G1234">`, sometimes with
    several numbers."""
    text = Path(path).read_text(encoding='utf-8')
    entries = re.findall(r'<entry n="([^"]*)">(.*?)</entry>', text, re.S)
    words = {}
    numbers_of = {}

    def clean(word):
        word = re.sub(r'[-*\s,.;:()]', '', word)
        return plain(word) if word and not word.endswith('-') else ''

    for name, body in entries:
        head, *numbers = name.split('|')
        numbers = [n for n in (normal_strong(n) for n in numbers) if n]
        if numbers:
            numbers_of.setdefault(clean(head), numbers)
        form = re.search(r'<form>(.*?)</form>', body, re.S)
        found = {clean(head)}
        if form:
            for orth in re.findall(r'<orth>(.*?)</orth>', form.group(1)):
                found.add(clean(orth))
            # Other Greek on the headword line counts only when it looks
            # like a spelling of the headword (οὕτως, rarely οὕτω), not an
            # article (Βάαλ, ὁ) or a translation (Γολγοθᾶ = κρανίον).
            for other in re.findall(r'<foreign xml:lang="grc">([^<]*)</foreign>', form.group(1)):
                if other.strip().endswith('-') or other.strip().startswith('-'):
                    continue
                for w in other.split(','):
                    w = clean(w)
                    if len(letters(w)) >= 3 and difflib.SequenceMatcher(
                        None, letters(w), letters(clean(head))
                    ).ratio() >= 0.6:
                        found.add(w)
        found.discard('')
        for number in numbers:
            words.setdefault(number, set()).update(found)
    # A short entry naming another headword gives that headword's numbers
    # its own headword as another spelling.
    for name, body in entries:
        head, *numbers = name.split('|')
        if numbers:
            continue
        target = re.search(r'v\.(?:s\.)?\s*<foreign xml:lang="grc">(?:<ref>)?([^<]*)', body)
        if target:
            for number in numbers_of.get(clean(target.group(1)), []):
                words.setdefault(number, set()).add(clean(head))
    return words


def lsj_words(path):
    """The headwords the full LSJ prints in bold at the start of its entry
    for each Strong's number, from STEPBible's TFLSJ (tab-separated: the
    number first, the LSJ entry eighth)."""
    words = {}
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        row = line.split('\t')
        if len(row) < 8 or not re.fullmatch(r'G\d{4}\w?', row[0]):
            continue
        number = normal_strong(row[0][:5])
        for bold in re.findall(r'<b>\s*([^<]*?)\s*</b>', row[7][:400])[:2]:
            for word in re.split(r'[,\s]+', bold):
                word = plain(re.sub(r'[^\w]', '', word))
                if len(word) >= 2:
                    words.setdefault(number, set()).add(word)
    return words


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('usx', help='folder of the TR USX files')
    parser.add_argument('ls', help='the generated Middle Liddell module')
    parser.add_argument('sg', help="the generated Strong's Greek module")
    parser.add_argument('--out', required=True)
    parser.add_argument('--abbott', help="Abbott-Smith's TEI file, a review aid")
    parser.add_argument('--lsj', help="STEPBible's TFLSJ file, a review aid")
    args = parser.parse_args()

    def open_db(path):
        return sqlite3.connect(f'file:{path}?immutable=1&mode=ro', uri=True)

    ls, sg = open_db(args.ls), open_db(args.sg)
    lemma_entries = {}
    for value, key in ls.execute(
        "SELECT l.value, e.key FROM lookups l JOIN entries e ON e.id = l.entryId WHERE l.kind = 'lemma'"
    ):
        lemma_entries.setdefault(value, []).append(key)
    strongs = {v for (v,) in ls.execute("SELECT value FROM lookups WHERE kind = 'strong'")}
    entries = {}
    written = {}
    written_letters = {}
    by_letters = {}
    for key, headword, body in ls.execute('SELECT key, headword, body FROM entries'):
        items = json.loads(body)
        entries[key] = (headword, text_of(items))
        found = set()
        greek_written_in(items, found)
        for word in found:
            written.setdefault(word, []).append(key)
            written_letters.setdefault(letters(word), []).append(key)
        by_letters.setdefault(letters(headword), set()).add(key)
    sg_headwords = dict(sg.execute('SELECT key, headword FROM entries'))
    abbott = abbott_words(args.abbott) if args.abbott else {}
    lsj = lsj_words(args.lsj) if args.lsj else {}

    pairs = tr_lemmas(args.usx)
    missing = sorted(
        (lemma, strong, count)
        for (lemma, strong), count in pairs.items()
        if plain(lemma) not in lemma_entries and strong not in strongs
    )

    report = []
    for lemma, strong, count in missing:
        candidates = []
        seen = set()

        def add(key, how, note):
            if key in seen:
                return
            seen.add(key)
            headword, text = entries[key]
            candidates.append(
                {'entry': key, 'headword': headword, 'how': how, 'note': note,
                 'context': context(text, plain(lemma) if how == 'run-in' else plain(headword))}
            )

        sg_word = sg_headwords.get(strong)
        if sg_word and plain(sg_word) != plain(lemma):
            for key in lemma_entries.get(plain(sg_word), []):
                add(key, 'strong', f"Strong's headword for {strong} is {sg_word}")
        for word in sorted(abbott.get(strong, set())):
            if word == plain(lemma):
                continue
            for key in lemma_entries.get(word, []):
                add(key, 'abbott-smith', f'Abbott-Smith gives {strong} as {word}')
        for word in sorted(lsj.get(strong, set())):
            if word == plain(lemma):
                continue
            for key in lemma_entries.get(word, []):
                add(key, 'lsj', f'the full LSJ heads {strong} {word}')
        for variant in sorted(spelling_variants(lemma)):
            for key in sorted(by_letters.get(variant, set()))[:4]:
                add(key, 'spelling', f'LS spells it {entries[key][0]}')
        for key in written.get(plain(lemma), [])[:3]:
            add(key, 'run-in', 'the lemma is written inside this entry')
        if not any(c['how'] == 'run-in' for c in candidates):
            for key in written_letters.get(letters(lemma), [])[:3]:
                add(key, 'run-in', 'written inside this entry, with other accents')
        same = sorted(by_letters.get(letters(lemma), set()))
        for key in same[:3]:
            add(key, 'letters', 'the same letters, accents and breathings aside')
        report.append(
            {'lemma': lemma, 'strong': strong, 'words': count,
             'name': lemma[:1].isupper(), 'candidates': candidates}
        )

    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    with_candidates = [r for r in report if r['candidates']]
    print(f'{len(pairs)} TR lemma/number pairs; {len(report)} reach no LS entry; '
          f'{len(with_candidates)} have a candidate')
    hows = {}
    for r in with_candidates:
        hows[r['candidates'][0]['how']] = hows.get(r['candidates'][0]['how'], 0) + 1
    print('best candidate by kind:', hows)


if __name__ == '__main__':
    sys.exit(main())
