#!/usr/bin/env python3
"""
Checks the capital letters of grc_scrivener (Scrivener 1894) against an OCR
of the 1894 printing, so that anyone with the scans can repeat the evidence
behind assets/grc_scrivener/capitals.tsv.

capitals.tsv is the reviewed record of where the 1894's capitals differ
from grctr's (see assets/grc_scrivener/scans/SOURCES.md for how it was made
and audited). This tool doesn't rebuild it: it reads the OCR afresh, lines
it up word by word with the built text (assets/grc_scrivener/*.usx), and
reports every word whose first letter the OCR prints in the other case.

The OCR's case is a hint, not evidence: Tesseract misjudges words hyphenated
at a line end and short words, and letters whose small form stands as tall
as the capital (kappa, omicron, phi, chi, psi) aren't compared at all. So
the tool never fails on a disagreement. It lists them, split by whether
capitals.tsv changed the word, for a person to look up in the scan (the
printed page is given; in the Internet Archive's viewer,
https://archive.org/details/newtestamentinor00scri/page/<page> opens it).

It does fail if capitals.tsv doesn't fit the text: each row must name a
word that is there, with the case it says.

The OCR (git-ignored, kept beside the repository) is one hOCR file per page
image of the Archive's newtestamentinor00scri_jp2.zip, named by image
number from 0000, made like this (Tesseract 5.5.4, Ancient Greek model):

    magick <image>.jp2 -colorspace Gray png/<NNNN>.png
    tesseract png/<NNNN>.png assets/grc_scrivener/scans/ocr-1894/<NNNN> -l grc hocr

Run from the repository root:

    tools/venv/bin/python -I tools/check-capitals-ocr.py [--out report.tsv]

Shares no code with tools/build-scrivener.py or tools/check-scrivener.py.
"""
import argparse
import collections
import difflib
import html
import re
import sys
import unicodedata
from pathlib import Path

BASE = Path('assets/grc_scrivener')
OCR = BASE / 'scans' / 'ocr-1894'
BOOKS = ('MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI '
         'TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV').split()
# The printed page is the image number minus this (image 0120 is p. 104).
PAGE_OFFSET = 16
# Letters whose small form is as tall as the capital: the OCR can't tell.
TALL = {unicodedata.lookup(f'GREEK CAPITAL LETTER {n}')
        for n in ('KAPPA', 'OMICRON', 'PHI', 'CHI', 'PSI')}
WORD = re.compile(r'[^\W\d_]+')


def fail(msg):
    print(f'check-capitals-ocr: {msg}', file=sys.stderr)
    sys.exit(1)


def letter(c):
    """A letter without its marks, as a capital."""
    return unicodedata.normalize('NFD', c)[0].upper()


def bare(w):
    """A word for lining up: no marks, small, sigma one form, no movable nu."""
    w = ''.join(c for c in unicodedata.normalize('NFD', w.lower())
                if not unicodedata.combining(c))
    w = w.replace(unicodedata.lookup('GREEK SMALL LETTER FINAL SIGMA'),
                  unicodedata.lookup('GREEK SMALL LETTER SIGMA'))
    nu = unicodedata.lookup('GREEK SMALL LETTER NU')
    return w[:-1] if len(w) > 2 and w.endswith(nu) else w


def greek(w):
    return all(0x370 <= ord(c) <= 0x3FF or 0x1F00 <= ord(c) <= 0x1FFF for c in w)


def read_text():
    """The built text's words: (verse, number in verse, word)."""
    words = []
    for code in BOOKS:
        usx = (BASE / f'{code.lower()}.usx').read_text('utf-8')
        for v in re.finditer(r'<verse [^>]*sid="([^"]+)"[^>]*/>(.*?)<verse eid="\1"\s*/>', usx, re.S):
            text = html.unescape(re.sub(r'<[^>]+>', '', v.group(2)))
            for n, m in enumerate(WORD.finditer(text)):
                words.append((v.group(1), n, m.group()))
    return words


def read_ocr():
    """The OCR's Greek words in page order: (word, image number, hyphenated)."""
    files = sorted(OCR.glob('*.hocr'))
    if not files:
        print(f'check-capitals-ocr: no OCR in {OCR}; see this script\'s notes for how to make it.')
        sys.exit(2)
    raw = []
    for f in files:
        page = int(f.stem)
        for m in re.finditer(r"<span class='ocrx_word'[^>]*>(.*?)</span>", f.read_text('utf-8')):
            for w in re.findall(r'[^\W\d_]+-?', html.unescape(re.sub(r'<[^>]+>', '', m.group(1)))):
                raw.append((w, page))
    out, k = [], 0
    while k < len(raw):
        w, page = raw[k]
        if w.endswith('-') and k + 1 < len(raw):
            out.append((w[:-1] + raw[k + 1][0], page, True))
            k += 2
        else:
            out.append((w.rstrip('-'), page, False))
            k += 1
    return [o for o in out if o[0] and greek(o[0])]


def align(text, ocr):
    """Pairs text word index -> OCR word index, window by window from Mt 1:1.
    Only words that read the same (marks, case and movable nu aside) pair up."""
    a, b = [bare(w[2]) for w in text], [bare(o[0]) for o in ocr]
    start = next((j for j in range(len(b) - 8)
                  if sum(x == y for x, y in zip(a[:8], b[j:j + 8])) >= 7), None)
    if start is None:
        fail('Matthew 1:1 not found in the OCR')
    pairs, j0, step = {}, start, 1500
    for i0 in range(0, len(a), step):
        sm = difflib.SequenceMatcher(a=a[i0:i0 + step], b=b[j0:j0 + int(step * 1.5)], autojunk=False)
        last = 0
        for blk in sm.get_matching_blocks():
            for k in range(blk.size):
                pairs[i0 + blk.a + k] = j0 + blk.b + k
            if blk.size:
                last = blk.b + blk.size
        j0 += last
    return pairs


def read_capitals(text):
    """capitals.tsv rows, checked against the text: {(verse, n): case}."""
    at = {(v, n): w for v, n, w in text}
    rows = {}
    for line in (BASE / 'capitals.tsv').read_text('utf-8').splitlines():
        if not line or line.startswith('#') or line.startswith('verse\t'):
            continue
        verse, n, word, case, _ = line.split('\t')
        key = (verse, int(n))
        if key not in at:
            fail(f'capitals.tsv names {verse} word {n}, which is not there')
        w = at[key]
        if bare(w) != bare(word):
            fail(f'capitals.tsv: {verse} word {n} is {w}, not {word}')
        if w[0].isupper() != (case == 'capital'):
            fail(f'capitals.tsv: {verse} word {n} ({w}) should be {case}')
        rows[key] = case
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', help='write every disagreement to this TSV file')
    args = ap.parse_args()

    text = read_text()
    rows = read_capitals(text)
    ocr = read_ocr()
    pairs = align(text, ocr)

    counts = collections.Counter()
    found = []
    for i, (verse, n, w) in enumerate(text):
        if i not in pairs:
            counts['not lined up'] += 1
            continue
        o, image, hyphen = ocr[pairs[i]]
        if letter(w[0]) in TALL:
            counts['tall small letter, not compared'] += 1
            continue
        counts['compared'] += 1
        if o[0].isupper() == w[0].isupper():
            counts['same case'] += 1
            continue
        changed = (verse, n) in rows
        weak = 'hyphenated' if hyphen else ('short' if len(w) <= 3 else '')
        counts['other case, ' + ('changed by capitals.tsv' if changed else 'as grctr')] += 1
        found.append((verse, n, w, o, image - PAGE_OFFSET,
                      'capitals.tsv' if changed else 'grctr', weak))

    print(f'Text words: {len(text)}; lined up with the OCR: {len(pairs)} '
          f'({100 * len(pairs) / len(text):.2f}%); capitals.tsv rows: {len(rows)} (all fit the text).')
    for k in ('compared', 'same case', 'other case, changed by capitals.tsv', 'other case, as grctr',
              'tall small letter, not compared', 'not lined up'):
        print(f'  {k}: {counts[k]}')
    weak = sum(1 for f in found if f[6])
    print(f'Of the {len(found)} disagreements, {weak} are hyphenated or short words, '
          'where the OCR\'s case is least reliable.')
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write('verse\tword\ttext\tOCR\tpage\tcase from\tOCR weak\n')
            for row in found:
                f.write('\t'.join(map(str, row)) + '\n')
        print(f'Listed in {args.out}.')
    print('check-capitals-ocr: capitals.tsv fits the text; disagreements are for reading in the scan.')


if __name__ == '__main__':
    main()
