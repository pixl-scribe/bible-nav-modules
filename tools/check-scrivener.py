#!/usr/bin/env python3
"""
Independent check of assets/grc_scrivener/*.usx, written separately from
tools/build-scrivener.py and sharing no code with it. It reads grctr in
eBible's other format, USFX (ebible/grctr_usfx.zip, its PGP-signed hash
list checked), not the USFM the builder used, and Robinson's files with
its own reader. It confirms:

1. Text: every verse's text (tags removed) equals grctr's verse with the
   readings its notes give for Scrivener (SCR) put in, the notes left out,
   and corrections.yaml applied. grctr's 14 subscriptions are left out
   (Scrivener 1894 doesn't print them), so there are no headings; and
   capitals.tsv gives words the case Scrivener printed them with.
2. Numbers and tags: in each chapter, the words' (Strong's numbers, tag)
   pairs appear in Robinson's Scrivener side in the same order, nothing
   added (a word joined from two of Robinson's carries both; in a verse
   where corrections.yaml divides a word, the parts may repeat the tag of
   the one Robinson word they spell).
3. Layout: the KJV's New Testament verses, each once, in order.
4. Locked inputs: robinson/ matches its SHA256SUMS.

    tools/venv/bin/python -I tools/check-scrivener.py
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import yaml

BASE = Path('assets/grc_scrivener')
FINGERPRINT = '54D714D76956DA6673DC1EEA5F62009D93505F26'
ROB = {'MAT': 'MT', 'MRK': 'MR', 'LUK': 'LU', 'JHN': 'JOH', 'ACT': 'AC', 'ROM': 'RO',
       'GAL': 'GA', '1JN': '1JO', '2JN': '2JO', '3JN': '3JO', 'JUD': 'JUDE', 'REV': 'RE'}
NT = ('MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM '
      'HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV').split()
problems = []


def problem(text):
    problems.append(text)
    if len(problems) <= 40:
        print('  ' + text)


def signed_usfx():
    z = zipfile.ZipFile(BASE / 'ebible' / 'grctr_usfx.zip')
    with tempfile.TemporaryDirectory() as home:
        os.chmod(home, 0o700)
        for n in ('signature.txt.asc', 'keys.asc'):
            Path(home, n).write_bytes(z.read(n))
        if shutil.which('gpg') is None:
            sys.exit('check-scrivener: gpg is needed')
        g = ['gpg', '--homedir', home, '--batch', '--quiet']
        subprocess.run(g + ['--import', f'{home}/keys.asc'], check=True, capture_output=True)
        r = subprocess.run(g + ['--status-fd', '1', '--verify', f'{home}/signature.txt.asc'],
                           capture_output=True, text=True)
    if r.returncode or f'VALIDSIG {FINGERPRINT}' not in r.stdout:
        sys.exit('check-scrivener: grctr_usfx.zip is not signed by eBible')
    sums = dict((l[66:].strip(), l[:64]) for l in z.read('signature.txt.asc').decode().splitlines()
                if re.match('[0-9a-f]{64}  ', l))
    data = z.read('grctr_usfx.xml')
    if sums.get('grctr_usfx.xml') != hashlib.sha256(data).hexdigest():
        sys.exit('check-scrivener: grctr_usfx.xml does not match its signed hash')
    return data.decode('utf-8')


def tokens(text):
    return re.findall(r'[^\W\d_]+|[\W\d_]+', text)


def is_word(t):
    return re.fullmatch(r'[^\W\d_]+', t) is not None


def with_scrivener(segment):
    """segment: USFX of one verse (or subscription). Returns its text."""
    out = ''
    pending = []
    pieces = re.split(r'(<f caller="\+">.*?</f>)', segment, flags=re.S)
    for piece in pieces:
        m = re.match(r'<f caller="\+"><fr>.*?</fr><ft>(.*?)</ft></f>', piece, re.S)
        if m:
            note = m.group(1).strip()
            mm = re.fullmatch(r'(.+?) ¦ (.+?) ((?:ST|ELZ|SCR)(?:,? ?(?:ST|ELZ|SCR))*)', note)
            if not mm:
                problem(f'unreadable note {note!r}')
            elif 'SCR' in mm.group(3):
                pending.append((mm.group(1), mm.group(2)))
            continue
        text = re.sub(r'<[^>]+>', '', piece)
        text = text.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
        text = re.sub(r'\s+', ' ', text)
        for old, new in pending:
            dash = chr(0x2014)
            if old == dash:
                text = new + ' ' + text
            elif not text.startswith(old):
                problem(f'note {old!r} does not fit {text[:40]!r}')
            elif new == dash:
                text = text[len(old):].lstrip(' ')
            else:
                text = new + text[len(old):]
        pending = []
        out += text
    return re.sub(r'\s+', ' ', out).strip()


def grctr_verses(usfx):
    verses, subs = {}, {}
    for book in re.finditer(r'<book id="([0-9A-Z]{3})">(.*?)</book>', usfx, re.S):
        code = book.group(1)
        if code not in NT:
            continue
        body = re.sub(r'<p sfm="mt"[^>]*>.*?</p>|<(id|h|toc)\b[^>]*>.*?</\1>', '', book.group(2), flags=re.S)
        chapter, last = 0, None
        for m in re.finditer(r'<c id="(\d+)" />|<v id="(\d+)" bcv="[^"]+" />(.*?)(?=<v id=|<c id=|<d style=|$)'
                             r'|<d style="d">(.*?)</d>', body, re.S):
            if m.group(1):
                chapter = int(m.group(1))
            elif m.group(2):
                last = f'{code} {chapter}:{m.group(2)}'
                verses[last] = with_scrivener(m.group(3))
            else:
                subs[last] = with_scrivener(m.group(4))
    return verses, subs


def ours():
    verses, subs, tags, order = {}, {}, {}, []
    for code in NT:
        xml = (BASE / f'{code.lower()}.usx').read_text('utf-8')
        for m in re.finditer(r'<verse style="v" number="\d+" sid="([^"]+)" />(.*?)<verse eid="\1" />'
                             r'|<para style="s1">(.*?)</para>', xml, re.S):
            if m.group(1):
                sid = m.group(1)
                order.append(sid)
                verses[sid] = re.sub(r'<[^>]+>', '', m.group(2)).replace('&amp;', '&')
                tags[sid] = re.findall(r'strong="([^"]+)" x-morph="([^"]+)"', m.group(2))
                last = sid
            else:
                subs[last] = re.sub(r'<[^>]+>', '', m.group(3))
    return verses, subs, tags, order


def robinson(code):
    text = (BASE / 'robinson' / f'{ROB.get(code, code)}.UTR').read_text('ascii')
    text = re.sub(r'\|[^|]*\|([^|]*)\|', r' \1 ', text)
    chapters, ch, word = {}, None, None
    for t in text.split():
        if re.fullmatch(r'\d+:\d+', t):
            ch = int(t.split(':')[0])
            chapters.setdefault(ch, [])
        elif re.fullmatch(r'\(\d+:\d+\)', t):
            pass
        elif re.fullmatch(r'[a-z]+', t):
            word = {'n': [], 't': [], 'last': None}
            chapters[ch].append(word)
        elif t.isdigit():
            word['n'].append(t)
            word['last'] = 'n'
        else:
            word['t'].append(t.strip('{}'))
    pairs = {}
    for ch, ws in chapters.items():
        pairs[ch] = []
        for w in ws:
            nums, verb = [], any(x.startswith('V-') for x in w['t'])
            # numbers come in groups per parsing: [strong, tvm] for verbs
            group = w['n']
            if verb:
                group = group[0::2]
            for n in group:
                g = 'G' + n.zfill(4)
                if n != '0' and g not in nums:
                    nums.append(g)
            pairs[ch].append((nums, w['t']))
    return pairs


def main():
    usfx = signed_usfx()
    sums = (BASE / 'robinson' / 'SHA256SUMS').read_text().split('\n')
    for line in filter(None, sums):
        h, name = line.split('  ')
        if hashlib.sha256((BASE / 'robinson' / name).read_bytes()).hexdigest() != h:
            problem(f'robinson/{name} does not match SHA256SUMS')
    corrections = (yaml.safe_load((BASE / 'corrections.yaml').read_text('utf-8')) or {}).get('corrections', []) \
        if (BASE / 'corrections.yaml').exists() else []
    expected, expected_subs = grctr_verses(usfx)
    sids = list(expected)
    for c in corrections:
        t = expected.get(c['verse'])
        if c.get('move') == 'to_previous':
            i = sids.index(c['verse']) if t is not None else 0
            before = sids[i - 1] if i else None
            if before is None or before.split()[0] != c['verse'].split()[0] or not t.startswith(c['text']):
                problem(f'move {c["verse"]} {c["text"]!r} does not apply')
            else:
                expected[before] = expected[before].rstrip() + ' ' + c['text']
                expected[c['verse']] = t[len(c['text']):].lstrip()
            continue
        if c.get('move') == 'to_next':
            i = sids.index(c['verse']) if t is not None else len(sids) - 1
            after = sids[i + 1] if i + 1 < len(sids) else None
            if after is None or after.split()[0] != c['verse'].split()[0] or not t.endswith(c['text']):
                problem(f'move {c["verse"]} {c["text"]!r} does not apply')
            else:
                expected[c['verse']] = t[:-len(c['text'])].rstrip()
                expected[after] = c['text'] + ' ' + expected[after].lstrip()
            continue
        if 'move' in c:
            problem(f'unknown move {c["move"]!r} at {c["verse"]}')
            continue
        if t is None or t.count(c['text']) != 1:
            problem(f'correction {c["verse"]} {c["text"]!r} does not apply')
        else:
            expected[c['verse']] = t.replace(c['text'], c['corr'])
    # verses where a correction divides one word into several
    divided = {c['verse'] for c in corrections if 'corr' in c
               and len(re.findall(r'[^\W\d_]+', c['corr'])) > len(re.findall(r'[^\W\d_]+', c['text']))}
    # capitals.tsv: the nth word of the verse takes the case given.
    for line in (BASE / 'capitals.tsv').read_text('utf-8').split('\n'):
        if not line or line[0] == '#' or line.startswith('verse\t'):
            continue
        sid, n, word, case, _ = line.split('\t')
        t = expected.get(sid)
        spans = [m for m in re.finditer(r'[^\W\d_]+', t or '')]
        if t is None or int(n) >= len(spans) or spans[int(n)].group() != word:
            problem(f'capitals.tsv {sid} {n} {word!r} does not apply')
            continue
        m = spans[int(n)]
        first = word[0].title() if case == 'capital' else word[0].lower()
        expected[sid] = t[:m.start()] + first + word[1:] + t[m.end():]
    got, got_subs, tags, order = ours()
    print(f'Text: {len(expected)} verses in grctr, {len(got)} here.')
    for sid, text in expected.items():
        if re.sub(r'\s+', ' ', got.get(sid, '')).strip() != text:
            problem(f'{sid}: text differs:\n    want {text}\n    got  {got.get(sid)}')
    if len(expected_subs) != 14:
        problem(f'grctr has {len(expected_subs)} subscriptions, not the 14 expected')
    if got_subs:
        problem(f'{len(got_subs)} headings or subscriptions here; Scrivener has none')
    kjv = []
    for code in NT:
        kjv += re.findall(r'<verse [^>]*sid="([^"]+)"', (Path('assets/eng_kjv') / f'{code.lower()}.usx').read_text('utf-8'))
    if order != kjv:
        problem('verses are not the KJV\'s New Testament verses in order')
    tagged = 0
    for code in NT:
        rob = robinson(code)
        chapters = {}
        for sid in order:
            if sid.startswith(code + ' '):
                chapters.setdefault(int(sid.split()[1].split(':')[0]), []).extend((sid, s, m) for s, m in tags[sid])
        for ch, ws in chapters.items():
            seq, i, last = rob.get(ch, []), 0, None
            for sid, strong, morph in ws:
                # part of a word the 1894 divides: same tag as the part before
                if sid in divided and last == (sid, strong, morph):
                    tagged += 1
                    continue
                tagged += 1
                nums, parts = strong.split(), morph.split('+')
                # one of ours may be one or more of Robinson's words in a row
                ok = False
                for span in (1, 2, 3):
                    for j in range(i, len(seq) - span + 1):
                        cand = seq[j:j + span]
                        cn = []
                        for c in cand:
                            cn += [n for n in c[0] if n not in cn]
                        if cn == nums and ['|'.join(c[1]) for c in cand] == parts:
                            ok, i = True, j + span
                            break
                    if ok:
                        break
                if not ok:
                    problem(f'{code} {ch}: {strong} {morph} not found in Robinson in order')
                    break
                last = (sid, strong, morph) if span == 1 else None
    print(f'Tags: {tagged} tagged words checked against Robinson.')
    if problems:
        sys.exit(f'check-scrivener: {len(problems)} problems')
    print('check-scrivener: all good.')


if __name__ == '__main__':
    main()
