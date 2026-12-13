#!/usr/bin/env python3
"""
Builds the Scrivener 1894 Textus Receptus (module grc_scrivener) as USX.

Decided with the maintainer 2026-11-28: the target edition is F. H. A.
Scrivener's 1894 Cambridge text, the one the Trinitarian Bible Society
still prints. No accented digital Scrivener 1894 with a known source
exists, so it is put together from two public-domain sources, both locked
in assets/grc_scrivener/:

- ebible/grctr_usfm.zip: eBible.org's grctr (Robert Adam Boyd, 2022), an
  accented text that follows the majority of Stephanus 1550, Elzevir 1624
  and Scrivener 1881 and footnotes the third edition's reading, naming it
  (ST, ELZ, SCR). tools/import-ebible.py checks eBible's PGP signature and
  converts it to USX; those files are kept unchanged in grctr/.
- robinson/*.UTR: Maurice A. Robinson's parsed Textus Receptus
  (github byztxt/greektext-textus-receptus, commit 33af6e9361f8, "Public
  Domain. Copy freely"), unaccented, with a Strong's number and a grammar
  tag on every word, marking Stephanus 1550 against Scrivener 1894 as
  | A | B |.

What this does, verse by verse:

1. Takes grctr's text and, wherever a footnote names SCR, puts in
   Scrivener's reading in place of the words it replaces. Every note is then
   left out (the others name only Stephanus or Elzevir, whose readings
   Scrivener doesn't share there).
2. Applies corrections.yaml: readings settled in the 1894 print.
3. Gives every word Robinson's Strong's number and grammar tag (his B
   side, Scrivener), matching words chapter by chapter after taking away
   accents, case, movable nu and the sigma of houto(s). Where the words
   don't match one for one, they are left untagged and listed.
   A word's tag is Robinson's code; where he gives two possible parsings
   they are joined with | (Mt 26:45 V-PAI-2P|V-PAM-2P), and where one word
   here is two of his, their tags are joined with + and their numbers
   listed in order (ouketi: G3756 G2089, PRT-N+ADV); where the 1894
   prints as two or three words one word of his (me pws), each part
   carries his whole word's numbers and tag (G3381, CONJ).
4. Gives every word its dictionary form (lemma) from STEPBible's TAGNT
   (tagnt/, CC BY 4.0; see tagnt/SOURCE.md), matched verse by verse: by
   spelling in TAGNT's TR words (accents and breathings kept apart, so
   aute/haute and ho/ho with an accent don't meet, unless TAGNT's number is
   Robinson's), then words joined or divided differently, then TAGNT's TR
   spelling or other editions in the verse, then the spelling or number
   elsewhere (a lemma found by spelling alone must be one TAGNT gives
   Robinson's number). A word TAGNT counts as two gets both lemmas, space
   separated. lemmas.yaml gives the rest, words only the TR has, and
   overrides TAGNT where its lemma is wrong; generate refuses a word
   without a lemma (config requireWordData).
5. Lays the text out in the KJV's paragraphs (whole verses only), as
   Webster's was: grctr's own layout is Boyd's (verses split across poetic
   lines), not Scrivener's. grctr's 14 subscriptions to the epistles
   ("Pros Rhomaious egraphe apo Korinthou ...") are left out: Scrivener's
   1894 doesn't print them (checked by the maintainer 2026-11-28 at the end
   of Romans, 1894 p. 418; the OCR of the whole book has none).

    tools/venv/bin/python -I tools/import-ebible.py convert grc_scrivener   # then move the USX into grctr/
    tools/venv/bin/python -I tools/build-scrivener.py
    tools/venv/bin/python -I tools/check-scrivener.py

Writes assets/grc_scrivener/<book>.usx, SHA256SUMS, and report.txt.
"""
import collections
import difflib
import hashlib
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

HERE = Path('assets/grc_scrivener')
KJV = Path('assets/eng_kjv')

BOOKS = [  # USX code, Robinson's file
    ('MAT', 'MT'), ('MRK', 'MR'), ('LUK', 'LU'), ('JHN', 'JOH'), ('ACT', 'AC'),
    ('ROM', 'RO'), ('1CO', '1CO'), ('2CO', '2CO'), ('GAL', 'GA'), ('EPH', 'EPH'),
    ('PHP', 'PHP'), ('COL', 'COL'), ('1TH', '1TH'), ('2TH', '2TH'), ('1TI', '1TI'),
    ('2TI', '2TI'), ('TIT', 'TIT'), ('PHM', 'PHM'), ('HEB', 'HEB'), ('JAS', 'JAS'),
    ('1PE', '1PE'), ('2PE', '2PE'), ('1JN', '1JO'), ('2JN', '2JO'), ('3JN', '3JO'),
    ('JUD', 'JUDE'), ('REV', 'RE')]

WORD = re.compile(r'[^\W\d_]+')
# Robinson's transliteration (v is final sigma; the stigma of Rev 13:18 is
# written as v too, after the letters chi and xi).
LATIN = dict(zip('αβγδεζηθικλμνξοπρσςτυφχψωϛ', 'abgdezhqiklmnxoprsvtufcywv'))


def fail(message):
    sys.exit(f'build-scrivener: {message}')


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def latin(word):
    """A Greek word as Robinson writes it: no accents, lower case."""
    bare = ''.join(c for c in unicodedata.normalize('NFD', word.lower())
                   if not unicodedata.combining(c))
    out = ''.join(LATIN.get(c, '') for c in bare)
    if len(out) != len(bare):
        fail(f'cannot transliterate {word!r}')
    return out


def key(latin_word):
    """What two spellings of one word share: movable nu and the sigma of
    houtos are left out, final sigma is sigma."""
    w = latin_word.replace('v', 's')
    if w == 'outws':
        return 'outw'
    return re.sub(r'(?<=[ei])n$', '', w)


# ---------------------------------------------------------------- grctr --

class Verse:
    def __init__(self, sid):
        self.sid = sid
        self.items = []     # ('w', text, strong or None) or ('t', text)
        self.notes = []     # (index into items where the note stood, text)
        self.subscription = None


def text_items(text):
    """Plain text split into words and the rest."""
    items, at = [], 0
    for m in WORD.finditer(text):
        if m.start() > at:
            items.append(('t', text[at:m.start()]))
        items.append(('w', m.group(), None))
        at = m.end()
    if at < len(text):
        items.append(('t', text[at:]))
    return items


def read_grctr(code):
    """[Verse] in order, and the book's front matter {style: [text]}."""
    root = ET.parse(HERE / 'grctr' / f'{code.lower()}.usx').getroot()
    verses, front = [], collections.defaultdict(list)
    current = None
    target = None       # where text goes: a Verse's items or a subscription

    def add_text(text):
        if text and target is not None:
            target.extend(text_items(text))
        elif text and text.strip():
            fail(f'{code}: text outside a verse: {text!r}')

    def walk(node):
        nonlocal current, target
        for child in node:
            tag, style = child.tag, child.get('style')
            if tag == 'verse' and child.get('sid'):
                current = Verse(child.get('sid'))
                verses.append(current)
                target = current.items
            elif tag == 'verse':
                target = None
            elif tag == 'char' and style == 'w':
                if target is None:
                    fail(f'{code}: a word outside a verse')
                words = WORD.findall(child.text or '')
                if words != [child.text]:
                    fail(f'{code}: a tagged word that is not one word: {child.text!r}')
                target.append(('w', child.text, child.get('strong')))
            elif tag == 'note':
                body = ''.join(child.itertext())
                current.notes.append((len(current.items), child))
            elif tag == 'char':
                fail(f'{code}: char style {style}')
            else:
                fail(f'{code}: element {tag}')
            add_text(child.tail)

    for node in root:
        style = node.get('style')
        if node.tag == 'book' or node.tag == 'chapter':
            continue
        if node.tag != 'para':
            fail(f'{code}: element {node.tag}')
        if style in ('h', 'toc1', 'toc2', 'toc3', 'mt1', 'mt2'):
            front[style].append(node.text or '')
            if style in ('mt1', 'mt2'):
                # The title's lines in reading order (larger and smaller
                # type alternate in the print).
                front['title'].append(node.text or '')
                front['title_styles'].append((style, node.text or ''))
            continue
        if style == 'b':
            continue
        if style == 'd':
            # A subscription: inside the last verse, as its own paragraph.
            if current is None or current.subscription is not None:
                fail(f'{code}: a subscription out of place')
            current.subscription = []
            saved, target = target, current.subscription
            add_text(node.text)
            walk(node)
            target = saved
            continue
        if style not in ('p', 'q1', 'm', 'nb'):
            fail(f'{code}: paragraph style {style}')
        # A verse that runs on into a new paragraph (a quotation set as
        # poetry) needs a space where the line broke.
        if target is not None and target and not target[-1][1].endswith(' '):
            target.append(('t', ' '))
        add_text(node.text)
        walk(node)
    return verses, front


NOTE = re.compile(r'(.*?)\s*¦\s*(.*?)\s+((?:ST|ELZ|SCR)(?:\s*,?\s*(?:ST|ELZ|SCR))*)')


def apply_scrivener(verse, log):
    """Puts in the readings grctr footnotes as Scrivener's, and drops all
    notes."""
    for at, note in reversed(verse.notes):
        parts = {c.get('style'): ''.join(c.itertext()).strip() for c in note}
        if set(parts) != {'fr', 'ft'}:
            fail(f'{verse.sid}: a note with parts {sorted(parts)}')
        m = NOTE.fullmatch(parts['ft'])
        if not m:
            fail(f'{verse.sid}: cannot read the note {parts["ft"]!r}')
        base, reading, editions = m.groups()
        if 'SCR' not in editions:
            continue
        # The note stands before the text it is about, and its two readings
        # are exact text, punctuation included ("γῆν ¦ γῆν, μὴ ..."): the
        # text after the note must start with the first, which the second
        # replaces. A dash alone means no words.
        DASH = '\u2014'
        after = render_items(verse.items[at:])
        if base == DASH:
            changed = reading + ' ' + after
        elif not after.startswith(base):
            fail(f'{verse.sid}: the note {parts["ft"]!r} does not match the text after it')
        elif reading == DASH:
            changed = after[len(base):].lstrip(' ')
        else:
            changed = reading + after[len(base):]
        verse.items[at:] = text_items(changed)
        log.append(f'{verse.sid}: {base} -> {reading}')
    verse.notes = []


# ------------------------------------------------------------- Robinson --

def read_robinson(name):
    """{chapter: [(latin word, [strong], morph, verse number)]} for the
    Scrivener side."""
    text = (HERE / 'robinson' / f'{name}.UTR').read_text('ascii')
    # Choose Scrivener's side of | A | B |.
    text = re.sub(r'\|([^|]*)\|([^|]*)\|', lambda m: f' {m.group(2)} ', text)
    if '|' in text:
        fail(f'{name}: an unpaired |')
    chapters = collections.defaultdict(list)
    tokens = text.split()
    chapter = verse = None
    word = None
    for tok in tokens:
        if m := re.fullmatch(r'(\d+):(\d+)', tok):
            chapter, verse = int(m.group(1)), int(m.group(2))
        elif re.fullmatch(r'\(\d+:\d+\)', tok):
            continue    # where Robinson's other edition starts a verse
        elif re.fullmatch(r'[a-z]+', tok):
            # [latin, [parsings], verse]; a parsing is [numbers, tag]. A
            # number after a tag starts another parsing of the same word
            # (Robinson gives two where a form is ambiguous, Mt 26:45).
            word = [tok, [[[], None]], verse]
            chapters[chapter].append(word)
        elif re.fullmatch(r'\d+', tok):
            if word[1][-1][1] is not None:
                word[1].append([[], None])
            word[1][-1][0].append(tok)
        elif m := re.fullmatch(r'\{([A-Z0-9-]+)\}', tok):
            if word[1][-1][1] is not None:
                fail(f'{name} {chapter}:{verse}: two tags in a row')
            word[1][-1][1] = m.group(1)
        else:
            fail(f'{name} {chapter}:{verse}: unexpected {tok!r}')
    out = {}
    for chapter, words in chapters.items():
        out[chapter] = []
        for latin_word, parsings, v in words:
            strongs, tags = [], []
            for numbers, tag in parsings:
                if tag is None or not numbers:
                    fail(f'{name} {chapter}:{v}: {latin_word} has no tag or number')
                # A verb has its Strong's number and then a tense-voice-mood
                # number, which the tag already says; drop it. A 0 marks a
                # word Strong's gives no number of its own (eanper).
                if tag.startswith('V-'):
                    if len(numbers) != 2:
                        fail(f'{name} {chapter}:{v}: verb {latin_word} with numbers {numbers}')
                    numbers = numbers[:1]
                for n in numbers:
                    g = 'G' + n.zfill(4)
                    if n != '0' and g not in strongs:
                        strongs.append(g)
                tags.append(tag)
            if not strongs:
                fail(f'{name} {chapter}:{v}: {latin_word} has no Strong\'s number')
            out[chapter].append((latin_word, strongs, '|'.join(tags), v))
    return out


# ---------------------------------------------------------- corrections --

def load_title_corrections():
    path = HERE / 'corrections.yaml'
    if not path.exists():
        return []
    return (yaml.safe_load(path.read_text('utf-8')) or {}).get('titles', [])


def apply_title_corrections(code, front, corrections, log):
    for c in corrections:
        if c['book'] != code:
            continue
        if c['field'] in ('mt1', 'mt2'):
            # One line of the title, in reading order.
            at = [i for i, (style, line) in enumerate(front['title_styles']) if style == c['field'] and line == c['text']]
            if len(at) != 1:
                fail(f'{code}: {c["field"]} line {c["text"]!r} found {len(at)} times')
            front['title'][at[0]] = c['corr']
            log.append(f'{code} {c["field"]}: {c["text"]} -> {c["corr"]} ({c["evidence"]})')
            continue
        if c['field'] not in ('h', 'toc1'):
            fail(f'{code}: title correction for unknown field {c["field"]!r}')
        if front[c['field']] != [c['text']]:
            fail(f'{code}: {c["field"]} is not {c["text"]!r}')
        front[c['field']] = [c['corr']]
        log.append(f'{code} {c["field"]}: {c["text"]} -> {c["corr"]} ({c["evidence"]})')


def load_corrections():
    path = HERE / 'corrections.yaml'
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text('utf-8')) or {}
    return data.get('corrections', [])


def apply_corrections(verses, corrections, log):
    by_sid = {v.sid: v for v in verses}
    used = 0
    for c in corrections:
        verse = by_sid.get(c['verse'])
        if verse is None:
            continue
        if c.get('move') == 'to_previous':
            # Words that begin this verse belong to the end of the one
            # before (where the print starts the verse); the text itself is
            # unchanged.
            at = verses.index(verse)
            if at == 0 or verses[at - 1].sid.split()[0] != verse.sid.split()[0]:
                fail(f'{c["verse"]}: no verse before it in the book')
            joined = render_items(verse.items)
            if not joined.lstrip().startswith(c['text']):
                fail(f'{c["verse"]}: does not start with {c["text"]!r}')
            prev = verses[at - 1]
            prev.items = text_items(render_items(prev.items).rstrip() + ' ' + c['text'])
            verse.items = text_items(joined.lstrip()[len(c['text']):].lstrip())
            log.append(f'{c["verse"]}: {c["text"]} moved to {prev.sid} ({c["evidence"]})')
            used += 1
            continue
        if c.get('move') == 'to_next':
            # Words that end this verse belong to the start of the next one.
            at = verses.index(verse)
            if at + 1 == len(verses) or verses[at + 1].sid.split()[0] != verse.sid.split()[0]:
                fail(f'{c["verse"]}: no verse after it in the book')
            joined = render_items(verse.items)
            if not joined.rstrip().endswith(c['text']):
                fail(f'{c["verse"]}: does not end with {c["text"]!r}')
            nxt = verses[at + 1]
            verse.items = text_items(joined.rstrip()[:-len(c['text'])].rstrip())
            nxt.items = text_items(c['text'] + ' ' + render_items(nxt.items).lstrip())
            log.append(f'{c["verse"]}: {c["text"]} moved to {nxt.sid} ({c["evidence"]})')
            used += 1
            continue
        if 'move' in c:
            fail(f'{c["verse"]}: unknown move {c["move"]!r}')
        old, new = c['text'], c['corr']
        joined = render_items(verse.items)
        if joined.count(old) != 1:
            fail(f'{c["verse"]}: correction text {old!r} found {joined.count(old)} times')
        verse.items = text_items(joined.replace(old, new))
        log.append(f'{c["verse"]}: {old} -> {new} ({c["evidence"]})')
        used += 1
    return used


def load_capitals():
    """{verse: [(word number, word, 'capital'|'small', evidence)]}"""
    out = collections.defaultdict(list)
    path = HERE / 'capitals.tsv'
    for line in path.read_text('utf-8').splitlines():
        if line.startswith('#') or line.startswith('verse\t'):
            continue
        sid, n, word, case, evidence = line.split('\t')
        if case not in ('capital', 'small'):
            fail(f'capitals.tsv: {sid} {n}: case {case!r}')
        out[sid].append((int(n), word, case, evidence))
    return out


def apply_capitals(verses, capitals):
    """Gives words the case Scrivener printed them with. A capital is the
    letter's title case, so a letter with iota subscript stays one letter."""
    used = 0
    for v in verses:
        changes = {n: (word, case) for n, word, case, _ in capitals.get(v.sid, [])}
        if not changes:
            continue
        n = -1
        for k, it in enumerate(v.items):
            if it[0] != 'w':
                continue
            n += 1
            if n not in changes:
                continue
            word, case = changes.pop(n)
            if it[1] != word:
                fail(f'{v.sid}: word {n} is {it[1]!r}, capitals.tsv expects {word!r}')
            first = it[1][0].title() if case == 'capital' else it[1][0].lower()
            if len(first) != 1 or first == it[1][0]:
                fail(f'{v.sid}: cannot make {it[1]!r} {case}')
            v.items[k] = (it[0], first + it[1][1:]) + tuple(it[2:])
            used += 1
        if changes:
            fail(f'{v.sid}: capitals.tsv names words {sorted(changes)} that are not there')
    return used


def render_items(items):
    return ''.join(i[1] for i in items)


# ---------------------------------------------------------------- align --

def tag_chapter(verses, robinson, report):
    """Gives each word of the chapter Robinson's number and tag."""
    ours = [(v, n) for v in verses for n, it in enumerate(v.items) if it[0] == 'w']
    a = [key(latin(v.items[n][1])) for v, n in ours]
    b = [key(w[0]) for w in robinson]
    tags = {}
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            for i, j in zip(range(i1, i2), range(j1, j2)):
                tags[i] = robinson[j]
            continue
        here = ' '.join(ours[i][0].items[ours[i][1]][1] for i in range(i1, i2))
        there = ' '.join(robinson[j][0] for j in range(j1, j2))
        if ''.join(a[i1:i2]) == ''.join(b[j1:j2]) and i2 - i1 == 1:
            # One word here for two or more in Robinson (ouketi, ek
            # perissou): keep every number, and the tags joined.
            j = range(j1, j2)
            tags[i1] = ('', [n for k in j for n in robinson[k][1]],
                        '+'.join(robinson[k][2] for k in j), None)
            report['joined'].append(f'{ours[i1][0].sid}: {here} = {there}')
            continue
        if j2 - j1 == 1 and 2 <= i2 - i1 <= 3 and ''.join(a[i1:i2]) == b[j1]:
            # Two or three words here for one of Robinson's, where the 1894
            # divides a word he keeps whole (me pws, ek perissou): each part
            # carries his whole word's numbers and tag.
            for i in range(i1, i2):
                tags[i] = robinson[j1]
            report['split'].append(f'{ours[i1][0].sid}: {here} = {there}')
            continue
        sid = ours[i1][0].sid if i1 < len(ours) else verses[-1].sid
        report['untagged'].append(f'{sid}: ours "{here}" | Robinson "{there}"')
    for i, (v, n) in enumerate(ours):
        it = v.items[n]
        if i in tags:
            _, numbers, morph, _ = tags[i]
            v.items[n] = ('w', it[1], ' '.join(numbers), morph)
            if it[2] and it[2] != numbers[0]:
                report['strong'][(it[2], numbers[0])] += 1
        else:
            v.items[n] = ('t', it[1])


# --------------------------------------------------------------- lemmas --

TAGNT_FILES = ('TAGNT Mat-Jhn.txt', 'TAGNT Act-Rev.txt')
TAGNT_BOOKS = {'Mat': 'MAT', 'Mrk': 'MRK', 'Luk': 'LUK', 'Jhn': 'JHN', 'Act': 'ACT', 'Rom': 'ROM',
               '1Co': '1CO', '2Co': '2CO', 'Gal': 'GAL', 'Eph': 'EPH', 'Php': 'PHP', 'Col': 'COL',
               '1Th': '1TH', '2Th': '2TH', '1Ti': '1TI', '2Ti': '2TI', 'Tit': 'TIT', 'Phm': 'PHM',
               'Heb': 'HEB', 'Jas': 'JAS', '1Pe': '1PE', '2Pe': '2PE', '1Jn': '1JN', '2Jn': '2JN',
               '3Jn': '3JN', 'Jud': 'JUD', 'Rev': 'REV'}

def plain(word):
    """A word with no accents or breathings, for matching spellings."""
    w = ''.join(c for c in unicodedata.normalize('NFD', word.lower())
                if not unicodedata.combining(c)).replace('ς', 'σ')
    if w in ('ουτωσ', 'ουτω'):
        return 'ουτω'
    return re.sub(r'(?<=[ει])ν$', '', w)


def breathed(word):
    """A word keeping its breathing, letters and which accent it carries
    (grave written as acute), so that look-alikes such as aute and haute,
    ou and hou, ho and ho with an accent, stay apart."""
    w = unicodedata.normalize('NFD', word.lower()).replace(chr(0x300), chr(0x301))
    w = ''.join(c for c in w if c not in (chr(0x345), chr(0x308)))
    w = re.sub(r'(?<=[ει])ν$', '', w.replace('ς', 'σ'))
    return 'ουτω' if w in ('ουτωσ', 'ουτω') else w


def editions(text):
    """'NA28+TR»1+Byz' -> {'NA28', 'TR', 'Byz'} (» « mark a moved word)."""
    return {re.sub(r'[»«].*', '', e).strip() for e in text.split('+')}


def letters(text):
    return ''.join(WORD.findall(text))


def read_tagnt():
    """{sid: [row]} from STEPBible's TAGNT. Each row: form (plain), full
    (accented), nums, lemma (list: a word TAGNT counts as two has two),
    tr (in Scrivener's 1894), src ('main', 'spelling' = the TR's spelling of
    the word, 'meaning' = a different word in the TR, lemma to be found)."""
    folder = HERE / 'tagnt'
    sums = dict(reversed(line.split('  ', 1)) for line in
                (folder / 'SHA256SUMS').read_text().splitlines() if line)
    rows = collections.defaultdict(list)
    for name in TAGNT_FILES:
        data = (folder / name).read_bytes()
        if sums.get(name) != sha256(data):
            fail(f'tagnt/{name} does not match SHA256SUMS (see tagnt/SOURCE.md)')
        for line in data.decode('utf-8-sig').splitlines():
            r = line.split('\t')
            m = re.match(r'([1-3]?[A-Z][a-z]+)\.(\d+)\.(\d+)#\d+=', r[0])
            if not m:
                continue
            if len(r) < 8:
                fail(f'TAGNT row {r[0]} has too few columns')
            sid = f'{TAGNT_BOOKS[m.group(1)]} {m.group(2)}:{m.group(3)}'
            greek = letters(re.sub(r'\(.*', '', r[1]))
            nums = [f'G{int(n):04d}' for n in re.findall(r'G(\d+)', r[3])]
            # 'ἰός (2)' is a homograph number; 'μαρὰνα θά' is two words
            lemma = [w for p in r[4].split(' + ')
                     for w in re.sub(r'\(\d+\)', '', p.split('=')[0].split(',')[0]).split()]
            lemma = [unicodedata.normalize('NFC', w) for w in lemma]
            if not nums or not all(lemma) or len(re.findall(r'G\d+', r[3])) != len(r[3].split('+')):
                fail(f'TAGNT row {r[0]}: cannot read {r[3]!r} / {r[4]!r}')
            row = {'full': greek, 'form': plain(greek), 'nums': nums, 'lemma': lemma,
                   'tr': 'TR' in editions(r[5]), 'src': 'main', 'ref': r[0].split('=')[0]}
            for seg in r[7].split(';'):
                mm = re.match(r'\s*\+?([\w+»«]+):\s*(.+?)\s*$', seg)
                if mm and 'TR' in editions(mm.group(1)):
                    spelt = letters(mm.group(2))
                    row = dict(row, src='spelling', alt=row['form'], full=spelt, form=plain(spelt))
            rows[sid].append(row)
            for seg in r[6].split(';'):
                mm = re.match(r'\s*(.+?)\s*\(t=[^)]*\).*?-\s*((?:G\d+\w*=\S+\s*\+?\s*)+)\s*in:\s*(\S+)', seg)
                if mm and 'TR' in editions(mm.group(3)):
                    other = letters(mm.group(1))
                    rows[sid].append({'full': other, 'form': plain(other), 'lemma': None, 'tr': True,
                                      'nums': [f'G{int(n):04d}' for n in re.findall(r'G(\d+)', mm.group(2))],
                                      'src': 'meaning', 'ref': r[0].split('=')[0]})
    # Lemmas for one number, and for one spelling, across the whole text.
    counts, by_form = collections.defaultdict(collections.Counter), collections.defaultdict(set)
    for rs in rows.values():
        for x in rs:
            if x['src'] == 'main':
                by_form[x['form']].add(' '.join(x['lemma']))
                if len(x['nums']) == 1:
                    counts[x['nums'][0]][x['lemma'][0]] += 1
    # each number's usual lemma: the one TAGNT gives it at least 80% of the time
    by_num = {n: {l for l, k in c.items()} for n, c in counts.items()}
    usual = {n: c.most_common(1)[0][0] for n, c in counts.items()
             if c.most_common(1)[0][1] >= 0.8 * sum(c.values())}
    for rs in rows.values():
        for x in rs:
            if x['src'] != 'main':
                found = [usual.get(n) for n in x['nums']]
                if None not in found:
                    x['lemma'] = found
                elif x['src'] == 'meaning':
                    x['lemma'] = None
    return rows, by_num, usual, by_form


def load_lemmas():
    """lemmas.yaml: {verse: {word number: (word, lemma)}} for words TAGNT
    can't give a lemma for (words only the TR has), and under 'numbers' a
    lemma for every word with one Strong's number (Robinson's), where
    TAGNT's lemma is another word or the critical text's spelling."""
    out = collections.defaultdict(dict)
    path = HERE / 'lemmas.yaml'
    data = (yaml.safe_load(path.read_text('utf-8')) or {}) if path.exists() else {}
    for e in data.get('lemmas', []):
        out[e['verse']][int(e['word'])] = (e['text'], e['lemma'].split())
    by_number = {e['strong']: (e['lemma'], set(e.get('keep', []))) for e in data.get('numbers', [])}
    return out, by_number


def lemmatize_verse(v, tagnt, by_num, usual, by_form, fixed, numbered, report):
    """Gives each word of the verse its dictionary form from TAGNT."""
    at = [n for n, it in enumerate(v.items) if it[0] == 'w']
    ws = [(v.items[n][1], v.items[n][2].split()) for n in at]
    rs = [x for x in tagnt.get(v.sid, []) if x['lemma']]
    tr = [x for x in rs if x['tr']]
    a, b = [plain(w) for w, _ in ws], [x['form'] for x in tr]
    got, used = {}, set()
    def agrees(row, w, nums):
        # TAGNT's own word: look-alikes kept apart (the breathing and letters
        # agree, or the Strong's number is Robinson's). The TR's spelling or
        # word given in a variant column: only where TAGNT's number is
        # Robinson's, so the lemma fits the word's grammar tag.
        if row['nums'] == nums:
            return True
        return row['src'] == 'main' and breathed(row['full']) == breathed(w)

    # 1. Same spelling, in order.
    for blk in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            row, (w, nums) = tr[blk.b + k], ws[blk.a + k]
            if agrees(row, w, nums):
                got[blk.a + k] = (row['lemma'], 'spelling')
                used.add(blk.b + k)
    # 2. One word here for two or three of TAGNT's, or the reverse (TAGNT
    #    keeps eph' ho as one row with both lemmas: each word takes its own).
    for i in range(len(ws)):
        if i in got:
            continue
        for n in (2, 3):
            j = next((j for j in range(len(tr) - n + 1) if not used & set(range(j, j + n))
                      and ''.join(b[j:j + n]) == a[i]), None)
            if j is not None:
                got[i] = ([l for t in range(n) for l in tr[j + t]['lemma']], 'joined here')
                used |= set(range(j, j + n))
                break
        if i in got:
            continue
        for n in (2, 3):
            if i + n > len(ws) or any(i + t in got for t in range(n)):
                continue
            j = next((j for j in range(len(tr)) if j not in used and ''.join(a[i:i + n]) == b[j]), None)
            if j is None:
                continue
            row = tr[j]
            lem = row['lemma']
            firsts = [ws[i + t][1][0] for t in range(n)]
            if len(lem) == n == len(row['nums']) and sorted(firsts) == sorted(row['nums']):
                # each word takes the part with its own number (TAGNT may
                # list the parts in number order: ep' auton = G0846 + G1909)
                parts = [[lem[row['nums'].index(f)]] for f in firsts]
            elif all(ws[i + t][1] == ws[i][1] for t in range(n)) and (
                    row['src'] == 'main' or row['nums'] == ws[i][1]):
                # one word of Robinson's divided by the print (me pws)
                parts = [[l] for l in lem] if len(lem) == n else [lem] * n
            else:
                break
            for t in range(n):
                got[i + t] = (parts[t], 'divided here')
            used.add(j)
            break
    # 3. What is left, first by spelling, then by number. A lemma found by
    #    spelling alone must be one TAGNT gives Robinson's number somewhere
    #    (gennesei: birth, or will beget?).
    def fits(lemma, nums):
        return not by_num.get(nums[0]) or lemma[0] in by_num[nums[0]]

    for i, (w, nums) in enumerate(ws):
        if i in got:
            continue
        spelt = [x for x in rs if (x['form'] == a[i] or x.get('alt') == a[i])]
        same = [x for x in spelt if x['nums'] == nums] or [
            x for x in spelt if x['src'] == 'main' and breathed(x['full']) == breathed(w)
            and fits(x['lemma'], nums)]
        if same:
            got[i] = (same[0]['lemma'], 'other edition in verse')
            continue
        if len(by_form.get(a[i], ())) == 1 and fits(next(iter(by_form[a[i]])).split(), nums):
            got[i] = (next(iter(by_form[a[i]])).split(), 'spelling elsewhere')
            continue
        j = next((j for j, x in enumerate(tr) if j not in used and x['nums'] == nums), None)
        if j is not None:
            got[i] = (tr[j]['lemma'], 'number in verse')
            used.add(j)
            continue
        same = [x for x in rs if x['nums'] == nums]
        if same:
            got[i] = (same[0]['lemma'], 'number in verse')
            continue
        if len(nums) == 1 and nums[0] in usual:
            got[i] = ([usual[nums[0]]], 'number elsewhere')
    for i, n in enumerate(at):
        it = v.items[n]
        if it[2] in numbered and not (i in got and ' '.join(got[i][0]) in numbered[it[2]][1]):
            got[i] = (numbered[it[2]][0].split(), 'lemmas.yaml number')
        if i in fixed.get(v.sid, {}):
            text, lem = fixed[v.sid].pop(i)
            if text != it[1]:
                fail(f'lemmas.yaml: {v.sid} word {i} is {it[1]!r}, not {text!r}')
            got[i] = (lem, 'lemmas.yaml')
        if i not in got:
            report['nolemma'].append(f'{v.sid} {i} {it[1]} {it[2]}')
            continue
        lem, how = got[i]
        report['lemma'][how] += 1
        report.setdefault('detail', []).append((v.sid, i, it[1], it[2], ' '.join(lem), how))
        v.items[n] = it + (' '.join(lem),)


# --------------------------------------------------------------- output --

def esc(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def inline(items):
    out = []
    for it in items:
        if it[0] == 'w' and len(it) == 5:
            out.append(f'<char style="w" lemma="{esc(it[4])}" strong="{it[2]}" x-morph="{it[3]}">{esc(it[1])}</char>')
        elif it[0] == 'w' and len(it) == 4:
            out.append(f'<char style="w" strong="{it[2]}" x-morph="{it[3]}">{esc(it[1])}</char>')
        else:
            out.append(esc(it[1]))
    return ''.join(out).strip()


def kjv_layout(code):
    """[(chapter sid, [(style, [verse sids])])] from the KJV's USX."""
    xml = (KJV / f'{code.lower()}.usx').read_text('utf-8')
    layout, chapter = [], None
    for m in re.finditer(r'<chapter [^>]*sid="([^"]+)"[^>]*/>|<para style="([a-z0-9]+)"\s*/>|'
                         r'<para style="([a-z0-9]+)"[^>]*>(.*?)</para>', xml, re.S):
        if m.group(1):
            chapter = (m.group(1), [])
            layout.append(chapter)
        elif m.group(3) in ('p', 'q1'):
            chapter[1].append((m.group(3), re.findall(r'<verse [^>]*sid="([^"]+)"', m.group(4))))
    return layout


def kjv_front(code):
    xml = (KJV / f'{code.lower()}.usx').read_text('utf-8')
    return {s: t for s, t in re.findall(r'<para style="(toc2|toc3)">([^<]*)</para>', xml)}


def write_book(code, verses, front):
    by_sid = {v.sid: v for v in verses}
    kjv = kjv_front(code)
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             f'<usx version="3.1"><book style="id" code="{code}">Scrivener 1894 Textus Receptus</book>']
    for style in ('h', 'toc1'):
        if len(front[style]) != 1:
            fail(f'{code}: {style} given {len(front[style])} times')
        lines.append(f'  <para style="{style}">{esc(front[style][0])}</para>')
    # Book names stay Greek; the short names used for references are the
    # KJV's, since references are typed in English everywhere.
    for style in ('toc2', 'toc3'):
        lines.append(f'  <para style="{style}">{esc(kjv[style])}</para>')
    # The whole title as one line, its lines in reading order: a module
    # holds one main title, and the print's alternating sizes aren't kept.
    lines.append(f'  <para style="mt1">{esc(" ".join(front["title"]))}</para>')
    seen = set()
    for chapter, paras in kjv_layout(code):
        number = chapter.split()[1]
        lines.append(f'  <chapter style="c" number="{number}" sid="{chapter}" />')
        for style, sids in paras:
            body = []
            for sid in sids:
                v = by_sid.get(sid)
                if v is None:
                    fail(f'{sid} is in the KJV but not in grctr')
                seen.add(sid)
                n = sid.split(':')[1]
                body.append(f'<verse style="v" number="{n}" sid="{sid}" />{inline(v.items)}<verse eid="{sid}" />')
            lines.append(f'  <para style="{style}">' + ' '.join(body) + '</para>')
        lines.append(f'  <chapter eid="{chapter}" />')
    missing = set(by_sid) - seen
    if missing:
        fail(f'{code}: verses not in the KJV layout: {sorted(missing)}')
    lines[-1] += '</usx>'
    (HERE / f'{code.lower()}.usx').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    corrections = load_corrections()
    capitals = load_capitals()
    title_corrections = load_title_corrections()
    capitalized = 0
    log, used = [], 0
    report = {'joined': [], 'split': [], 'untagged': [], 'strong': collections.Counter(),
              'lemma': collections.Counter(), 'nolemma': []}
    tagnt, by_num, usual, by_form = read_tagnt()
    fixed, numbered = load_lemmas()
    used_numbers = set()
    words = tagged = 0
    sums = []
    for code, rname in BOOKS:
        verses, front = read_grctr(code)
        for v in verses:
            apply_scrivener(v, log)
        used += apply_corrections(verses, corrections, log)
        apply_title_corrections(code, front, title_corrections, log)
        capitalized += apply_capitals(verses, capitals)
        robinson = read_robinson(rname)
        chapters = collections.defaultdict(list)
        for v in verses:
            chapters[int(v.sid.split()[1].split(':')[0])].append(v)
        if set(chapters) != set(robinson):
            fail(f'{code}: chapters differ from Robinson\'s')
        for ch, vs in chapters.items():
            tag_chapter(vs, robinson[ch], report)
        for v in verses:
            lemmatize_verse(v, tagnt, by_num, usual, by_form, fixed, numbered, report)
            used_numbers |= {it[2] for it in v.items if it[0] == 'w'} & set(numbered)
        for v in verses:
            for it in v.items:
                if it[0] == 'w' or (it[0] == 't' and WORD.fullmatch(it[1])):
                    words += 1
                    tagged += it[0] == 'w'
        write_book(code, verses, front)
        name = f'{code.lower()}.usx'
        sums.append(f'{sha256((HERE / name).read_bytes())}  {name}')
    if capitalized != sum(len(v) for v in capitals.values()):
        fail('capitals.tsv names verses that are not there')
    if used != len(corrections):
        fail(f'{len(corrections) - used} corrections name verses not found')
    unknown = {c['book'] for c in title_corrections} - {code for code, _ in BOOKS}
    if unknown:
        fail(f'title corrections name unknown books: {sorted(unknown)}')
    if set(numbered) - used_numbers:
        fail(f'lemmas.yaml numbers not in the text: {sorted(set(numbered) - used_numbers)}')
    left = [f'{sid} {n}' for sid, d in fixed.items() for n in d]
    if left:
        fail(f'lemmas.yaml names words that are not there: {left}')
    sums.sort(key=lambda line: line[66:])
    (HERE / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
    out = [f'Words {words}, tagged {tagged} ({100 * tagged / words:.2f}%).',
           f'\nScrivener readings put in from grctr\'s notes and corrections ({len(log)}):']
    out += log
    out.append(f'\nOne word here, several in Robinson ({len(report["joined"])}):')
    out += report['joined']
    out.append(f'\nOne word in Robinson, several here ({len(report["split"])}):')
    out += report['split']
    out.append(f'\nLeft untagged ({len(report["untagged"])}):')
    out += report['untagged']
    out.append(f'\nDictionary forms from STEPBible TAGNT, by how each word was matched: '
               + ', '.join(f'{k} {n}' for k, n in report['lemma'].most_common()))
    out.append(f'\nNo dictionary form ({len(report["nolemma"])}; give them in lemmas.yaml):')
    out += report['nolemma']
    out.append('\nStrong\'s numbers where grctr and Robinson differ (grctr -> Robinson, count):')
    out += [f'{a} -> {b}  {n}' for (a, b), n in report['strong'].most_common()]
    if 'detail' in report:
        import json, os
        if os.environ.get('LEMMA_DETAIL'):
            Path(os.environ['LEMMA_DETAIL']).write_text(json.dumps(report['detail'], ensure_ascii=False))
    (HERE / 'report.txt').write_text('\n'.join(out) + '\n', encoding='utf-8')
    out.insert(1, f'Case changed in {capitalized} words (capitals.tsv).')
    print(out[0], f'{capitalized} capitals changed;', f'{len(log)} readings, {len(report["untagged"])} untagged runs, {len(report["nolemma"])} words without a lemma; see {HERE}/report.txt')


if __name__ == '__main__':
    main()
