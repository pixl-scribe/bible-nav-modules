#!/usr/bin/env python3
"""
Converts the Intermediate Liddell and Scott ("Middle Liddell", Perseus text
1999.04.0058, in Benjamin Linskey's corrected copy) into the TEI source
file of the eng_middle_liddell lexicon (docs/lexicon-format.md, "Source
files").

    tools/venv/bin/python -I tools/import-middle-liddell.py

Reads assets/eng_middle_liddell/source/Perseus_text_1999.04.0058.xml,
exactly as received, after checking it against
assets/eng_middle_liddell/SHA256SUMS, applies
assets/eng_middle_liddell/corrections.yaml, and writes
assets/eng_middle_liddell/eng_middle_liddell.tei.xml.

Each entry keeps its Perseus id (n105) as its key, and becomes:
  - the headword (`orth`), with a homograph number (the digit Perseus adds
    to its key, as in qu/w1) where it has one;
  - the headword line: the `alt` notes (the headword with its endings and
    article, "τροφαλίς, ίδος, ἡ,") and the `infl` notes (principal parts,
    "f. ήσω"), as one note of type forms, always first, as printed;
  - each `etym` (shown as From), and each numbered `sense`, in order.

Inside them: `tr` (a translation, printed in italics) becomes gloss; `usg`
(an author or usage label) becomes usg, with Perseus's "id=Plat." shown
as "Id." meaning Plat. (capital I, as printed); `foreign` keeps its language (Greek converted from
Beta Code, Latin and English as they are); a cross-reference (`ref`)
becomes a link to the entry it names, or, when several entries share that
headword, a link to all of them by headword; a form that is no headword
stays plain Greek. `trans` and `xr` are wrappers and add nothing.

Greek is converted by tools/betacode.py, leaving out a breve or macron
that no vowel can carry where it stands (each counted).

Left out, and counted: Perseus's machine-made stem analysis (the
entry-level `gramGrp`: a part of speech and codes such as "diakwlu_s
is_ews fem"), which is not Liddell and Scott's text; the alphabet
headings between letters.

Repaired, and marked in the TEI file as corrections: the 65 words
Perseus's conversion tool split in two, leaving "failing on lembuf []" at
the end of one note and the rest of the word ("/r, h=ros, o(,") at the
start of the next. Joining them gives the printed text, as checked against
the 1889 printing. Any other problem stops the conversion unless
corrections.yaml settles it.

tools/check-middle-liddell.py checks the result independently.
"""
import hashlib
import html
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from betacode import BetaCodeError, beta_to_unicode  # noqa: E402

MODULE = 'eng_middle_liddell'
ASSETS = Path('assets') / MODULE
SOURCE = ASSETS / 'source' / 'Perseus_text_1999.04.0058.xml'
OUTPUT = ASSETS / f'{MODULE}.tei.xml'
CORRECTIONS = ASSETS / 'corrections.yaml'
GREEK_TEI = Path('assets') / 'eng_strongs_grc' / 'eng_strongs_grc.tei.xml'

SOURCE_COMMIT = '5db8d88a20066e182ca3fc6ee758c9f61ac60603'
# The host is built from character codes (g-i-t-h-u-b-.-c-o-m): typed host
# names have been silently replaced by look-alike proxy hosts before.
GITHUB = ''.join(map(chr, [103, 105, 116, 104, 117, 98, 46, 99, 111, 109]))
SOURCE_URL = f'https://{GITHUB}/blinskey/middle-liddell/blob/{SOURCE_COMMIT}/Perseus_text_1999.04.0058.xml'
SOURCE_DATE = '2026-10-12'

TEI_NS = 'http://www.tei-c.org/ns/1.0'
BN_NS = 'https://biblenav.org/ns/lexicon/1'
LEMBUF = 'failing on lembuf []'
LENGTH_MARKS = {unicodedata.lookup('COMBINING MACRON'), unicodedata.lookup('COMBINING BREVE')}
DIAERESIS = unicodedata.lookup('COMBINING DIAERESIS')


# English that Perseus left in the bare text of its Greek headword-line
# notes ("filanqrwpe/w, fut. <foreign>-h/sw</foreign>", "o(/moios, or"):
# every such word found in the source, each checked in context. Anything
# else there is Beta Code.
ENGLISH_IN_GREEK_NOTES = (
    'fut.', 'or', 'adv.', 'and', 'poet.', 'ionic', 'gen.', 'doric', 'epic',
    'attic', 'for', 'pl.', 'by', 'nature', 'heterog.', 'fem.', 'mostly', 'in',
    'also', 'voc.', 'contr.', 'Eur.', 'rarely', 'later',
)
ENGLISH_WORD = re.compile(
    r'(?:(?<=[\s\[(])|^)(' + '|'.join(re.escape(w) for w in ENGLISH_IN_GREEK_NOTES)
    + r')(?=[\s,;:\])]|$)'
)
# Perseus's linking tool left notes such as "#skipped kente/w" for each
# cross-reference it skipped; not Liddell and Scott's text.
TOOL_NOTE = re.compile(r'#(?:skipped|skirred) ')


class Stop(Exception):
    """The source holds something this converter doesn't know."""


def check_source():
    sums = {}
    for line in (ASSETS / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        digest, name = line.split(maxsplit=1)
        sums[name] = digest
    actual = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    if actual != sums.get(SOURCE.name):
        raise Stop(f'{SOURCE} has SHA-256 {actual}, but SHA256SUMS says {sums.get(SOURCE.name)}')
    return actual


def esc(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def attr(text):
    return esc(text).replace('"', '&quot;')


def bare(word, keep_diaeresis=True):
    """A headword as it is looked up: NFC, without breve or macron, and
    without a homograph number; optionally without diaeresis."""
    d = unicodedata.normalize('NFD', word)
    d = ''.join(
        c for c in d
        if c not in LENGTH_MARKS and not c.isdigit() and (keep_diaeresis or c != DIAERESIS)
    )
    return unicodedata.normalize('NFC', d).strip()


class Converter:
    def __init__(self, corrections, draft=False):
        # A draft writes unsettled Greek as its raw Beta Code (listed in
        # self.pending) so later steps can be built and tested; it is never
        # the real source file.
        self.draft = draft
        self.pending = []
        self.dropped_length = []
        self.counts = {'machine stem analysis (gramGrp) left out': 0, 'split words joined': 0}
        self.flags = []  # things worth a human look, reported at the end
        self.corrections = corrections
        self.used = set()
        self.applied = []
        self.settled = set()

    # -- Greek ----------------------------------------------------------------

    def greek(self, raw, entry_id, where):
        """Beta Code to Unicode, through corrections.yaml where the source is
        wrong. Returns TEI text (escaped), possibly with a <choice>."""
        fix = self.corrections.get((entry_id, raw))
        if fix:
            self.used.add((entry_id, raw))
            ident = f'corr{len(self.applied) + 1}'
            self.applied.append((ident, entry_id, raw, fix))
            if 'text' in fix:
                corr = fix['text']  # not Greek letters, such as metrical signs
            else:
                corr = beta_to_unicode(fix['corr'], drop_stray_length=True, dropped=self.dropped_length)
            return (f'<choice xml:id="{ident}"><sic><seg type="betacode">{esc(raw)}</seg></sic>'
                    f'<corr>{esc(corr)}</corr></choice>')
        try:
            return esc(beta_to_unicode(raw, drop_stray_length=True, dropped=self.dropped_length))
        except BetaCodeError as error:
            if self.draft:
                self.pending.append(f'entry {entry_id}, {where}: {error}')
                return esc(raw)
            raise Stop(f'entry {entry_id}, {where}: {error}') from None

    # -- inline content ---------------------------------------------------

    def inline(self, el, entry_id, greek=False, note=False):
        """An element's content as TEI. `greek` means bare text inside it is
        Beta Code (a Greek note, or a Greek foreign word); `note` that it is a
        headword-line note, whose bare text may also hold English words."""
        convert = self.greek_note if note else self.greek
        out = []
        if el.text:
            out.append(convert(el.text, entry_id, el.tag) if greek else esc(el.text))
        for child in el:
            out.append(self.child(child, entry_id))
            if child.tail:
                out.append(convert(child.tail, entry_id, el.tag) if greek else esc(child.tail))
        return ''.join(out)

    def greek_note(self, raw, entry_id, where):
        """Bare text of a Greek headword-line note: Beta Code, apart from the
        English words in ENGLISH_IN_GREEK_NOTES, kept as they are."""
        if (entry_id, raw) in self.corrections or not ENGLISH_WORD.search(raw):
            return self.greek(raw, entry_id, where)
        out, at = [], 0
        for m in ENGLISH_WORD.finditer(raw):
            if raw[at:m.start()]:
                out.append(self.greek(raw[at:m.start()], entry_id, where))
            out.append(esc(m.group(1)))
            self.counts['English words in Greek headword-line notes'] = \
                self.counts.get('English words in Greek headword-line notes', 0) + 1
            at = m.end()
        if raw[at:]:
            out.append(self.greek(raw[at:], entry_id, where))
        return ''.join(out)

    def child(self, c, entry_id):
        tag = c.tag
        if tag in ('trans', 'xr'):
            return self.inline(c, entry_id)
        if tag == 'tr':
            return f'<gloss>{self.inline(c, entry_id)}</gloss>'
        if tag in ('usg', 'bibl'):
            text = ''.join(c.itertext())
            if len(c):
                raise Stop(f'entry {entry_id}: <{tag}> with markup')
            # Perseus writes LS's "Id." (the same author; printed with a
            # capital I) as "id=Plat.";
            # also "id=" alone, "id=id=Aesch.", "id=???", and "id=Soph.;"
            # with a semicolon that belongs after the label.
            m = re.fullmatch(r'id=(?:id=)?(.*?)(;?)', text.strip())
            if m:
                title, semi = m.group(1), m.group(2)
                usg = f'<usg bn:title="{attr(title)}">Id.</usg>' if title and title != '???' else '<usg>Id.</usg>'
                return usg + esc(semi)
            return f'<usg>{esc(text)}</usg>'
        if tag == 'foreign':
            lang = c.get('lang')
            if lang == 'greek':
                return f'<foreign xml:lang="grc">{self.inline(c, entry_id, greek=True)}</foreign>'
            if lang in ('la', 'en'):
                if len(c):
                    raise Stop(f'entry {entry_id}: <foreign lang="{lang}"> with markup')
                return f'<foreign xml:lang="{lang}">{esc(c.text or "")}</foreign>'
            raise Stop(f'entry {entry_id}: <foreign lang="{lang}">')
        if tag == 'ref':
            return self.ref(c, entry_id)
        if tag == 'gramGrp':
            # Inside a sense, LS's own heading, such as "WITH GEN.".
            colloc = c.find('colloc')
            if colloc is None or len(c) != 1:
                raise Stop(f'entry {entry_id}: <gramGrp> in a sense without <colloc>')
            return esc(''.join(colloc.itertext()))
        raise Stop(f'entry {entry_id}: unexpected <{tag}>')

    def ref(self, c, entry_id):
        # Greek, though a few lack the language attribute.
        if len(c) or c.get('lang') not in ('greek', None):
            raise Stop(f'entry {entry_id}: unexpected <ref>')
        raw = c.text or ''
        # Punctuation Perseus left inside the reference ("a)gaph/.") goes after it.
        m = re.fullmatch(r'(.*?)([.,;:]*)', raw.strip(), flags=re.S)
        word, punct = m.group(1), m.group(2)
        lead = raw[:len(raw) - len(raw.lstrip())]
        trail = raw[len(raw.rstrip()):]
        shown = self.greek(word, entry_id, 'ref')
        if '<choice' in shown:
            fix = self.corrections[(entry_id, word)]
            target_word = (fix['text'].lstrip('*') if 'text' in fix
                           else beta_to_unicode(fix['corr'], drop_stray_length=True))
        else:
            try:
                target_word = beta_to_unicode(word, drop_stray_length=True)
            except BetaCodeError:
                target_word = None  # only in a draft: greek() reported it
        targets = self.by_head.get(bare(target_word), []) if target_word else []
        if not targets and target_word and re.search(r'\w-\w', target_word):
            # LS's compound hyphen (phil-anthropos), not in the headword.
            targets = self.by_head.get(bare(target_word.replace('-', '')), [])
        if targets == [entry_id]:
            targets = []  # a form of this entry's own headword: no link to itself
        if len(targets) == 1:
            out = f'<ref type="entry" target="#{targets[0]}" xml:lang="grc">{shown}</ref>'
            self.counts['cross-references to one entry'] = self.counts.get('cross-references to one entry', 0) + 1
        elif targets:
            out = f'<ref type="lemma" xml:lang="grc" bn:lemma="{attr(bare(target_word))}">{shown}</ref>'
            self.counts['cross-references to several entries'] = self.counts.get('cross-references to several entries', 0) + 1
        else:
            out = f'<foreign xml:lang="grc">{shown}</foreign>'
            self.counts['cross-references to no headword (plain Greek)'] = self.counts.get('cross-references to no headword (plain Greek)', 0) + 1
        return esc(lead) + out + esc(punct) + esc(trail)

    # -- entry parts ------------------------------------------------------

    def forms(self, notes, entry_id):
        """The headword line: alt and infl notes in order, joining any word
        Perseus's tool split in two."""
        parts = []
        i = 0
        while i < len(notes):
            n = notes[i]
            text = ''.join(n.itertext())
            if LEMBUF in text:
                nxt = notes[i + 1] if i + 1 < len(notes) else None
                if (nxt is None or nxt.get('type') != 'alt' or len(nxt)
                        or not re.match(r'[/=\\]', nxt.text or '') or not text.rstrip().endswith(LEMBUF)):
                    if not self.draft:
                        raise Stop(f'entry {entry_id}: "{LEMBUF}" not followed by the rest of its word')
                    self.pending.append(f'entry {entry_id}: "{LEMBUF}" not followed by the rest of its word')
                    parts.append(esc(text))
                    i += 1
                    continue
                parts.append(self.joined(n, nxt, entry_id))
                self.counts['split words joined'] += 1
                i += 2
                continue
            greek = n.get('type') == 'alt' or n.tag == 'orth'
            parts.append(self.inline(n, entry_id, greek=greek, note=n.get('type') == 'alt'))
            i += 1
        return ' '.join(p.strip() for p in parts)

    def joined(self, first, second, entry_id):
        """The split word, marked as a correction: the source's two pieces in
        <sic>, the joined text in <corr>. The broken end may be the note's
        own last text, or the text of a Greek element nested at its end
        ("doric <foreign>mnasthfailing on lembuf []</foreign>")."""
        ident = f'corr{len(self.applied) + 1}'
        self.applied.append((ident, entry_id, 'split word', {'evidence': 'join rule'}))
        raw = ''.join(first.itertext()) + ' | ' + (second.text or '')
        rest = second.text or ''
        out = []
        found = False
        pieces = [first.text or ''] + [x for c in first for x in (c, c.tail or '')]
        # The broken end is the last piece with any text.
        last = max(
            i for i, p in enumerate(pieces)
            if (p.strip() if isinstance(p, str) else ''.join(p.itertext()).strip())
        )
        for i, piece in enumerate(pieces):
            if isinstance(piece, str):
                if i == last:
                    if not piece.rstrip().endswith(LEMBUF):
                        raise Stop(f'entry {entry_id}: "{LEMBUF}" not where expected')
                    piece = piece.rstrip()[:-len(LEMBUF)] + rest
                    found = True
                out.append(self.greek_note(piece, entry_id, 'note') if piece else '')
            elif i == last:
                if piece.tag != 'foreign' or piece.get('lang') != 'greek' or len(piece) \
                        or not (piece.text or '').rstrip().endswith(LEMBUF):
                    raise Stop(f'entry {entry_id}: "{LEMBUF}" not where expected')
                word = (piece.text or '').rstrip()[:-len(LEMBUF)] + rest
                out.append(f'<foreign xml:lang="grc">{self.greek(word, entry_id, "note")}</foreign>')
                found = True
            else:
                out.append(self.child(piece, entry_id))
        if not found:
            raise Stop(f'entry {entry_id}: "{LEMBUF}" not found')
        return (f'<choice xml:id="{ident}"><sic><seg type="betacode">{esc(raw)}</seg></sic>'
                f'<corr>{"".join(out)}</corr></choice>')

    def entry(self, e, strong):
        entry_id = e.get('id')
        key = e.get('key')
        homograph = re.search(r'(\d+)$', key)
        lemma_forms = [f for f in e.findall('form') if f.get('type') is None]
        if len(lemma_forms) != 1 or lemma_forms[0].find('orth') is None or len(lemma_forms[0].find('orth')):
            raise Stop(f'entry {entry_id}: one plain <form><orth> expected')
        orth = lemma_forms[0].find('orth')
        head_raw, starred = headword_beta(orth.text)
        headword = self.greek(head_raw, entry_id, 'orth')
        if starred:
            # As printed: the asterisk before the word.
            headword = '*' + headword
            self.counts['headwords marked * (a form not found in use)'] = \
                self.counts.get('headwords marked * (a form not found in use)', 0) + 1
        notes, rest = [], []
        for c in e:
            if c is lemma_forms[0]:
                continue
            if c.tag == 'form' and c.get('type') == 'infl':
                # Another form of the word, part of the headword line.
                o = c.find('orth')
                if o is None or len(c) != 1 or len(o):
                    raise Stop(f'entry {entry_id}: unexpected <form type="infl">')
                notes.append(o)
            elif c.tag == 'note' and c.get('type') == 'alt' and not len(c) and TOOL_NOTE.match(c.text or ''):
                self.counts['linking-tool notes ("#skipped") left out'] = \
                    self.counts.get('linking-tool notes ("#skipped") left out', 0) + 1
            elif c.tag == 'note' and c.get('type') in ('alt', 'infl'):
                notes.append(c)
            elif c.tag == 'gramGrp':
                self.counts['machine stem analysis (gramGrp) left out'] += 1
                if c.find('.//bibl') is not None and entry_id not in self.settled:
                    self.flags.append(f'{entry_id}: an author name inside the machine analysis left out: '
                                      + ', '.join(''.join(b.itertext()) for b in c.iter('bibl')))
            elif c.tag in ('etym', 'sense'):
                rest.append(c)
            else:
                raise Stop(f'entry {entry_id}: unexpected <{c.tag}>')
        attrs = f' xml:id="{entry_id}" xml:lang="en"'
        if homograph:
            attrs += f' n="{homograph.group(1)}"'
        numbers = strong.get(self.head_bare[entry_id], [])
        if numbers:
            attrs += f' bn:strong="{" ".join(numbers)}"'
        lines = [f'      <entry{attrs}>',
                 f'        <form type="lemma"><orth xml:lang="grc">{headword}</orth></form>']
        for form in getattr(self, 'inflected', {}).get(entry_id, []):
            lines.append(f'        <form type="inflected"><orth xml:lang="grc">{self.greek(form, entry_id, "form")}</orth></form>')
        for row in getattr(self, 'tr_lookups', {}).get(entry_id, []):
            # A TR word that finds this entry (tr-lookups.yaml).
            # The headword as read: a corrected one by its correction.
            shown = html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<sic>.*?</sic>', '', headword)))
            if row['headwords'][row['entries'].index(entry_id)] != shown:
                raise Stop(f'tr-lookups.yaml: {row["lemma"]} lists {entry_id} as '
                           f'{row["headwords"][row["entries"].index(entry_id)]!r}, but its headword is {shown!r}')
            self.tr_used.add((row['lemma'], row['strong'], entry_id))
            lines.append(f'        <form type="lookup" bn:strong="{row["strong"]}"><orth xml:lang="grc">{esc(row["lemma"])}</orth></form>')
        if notes:
            lines.append(f'        <note type="forms">{" ".join(self.forms(notes, entry_id).split())}</note>')
        for c in rest:
            body = ' '.join(self.inline(c, entry_id).split())
            if not re.sub(r'<[^>]*>', '', body).strip():
                # Empty senses in the source (one holds only an empty <tr>,
                # numbered "Perseus"); a numbered one may have lost its
                # text, so it is listed for a look at the print.
                self.counts['empty senses left out'] = self.counts.get('empty senses left out', 0) + 1
                if c.get('n') not in (None, '0', 'Perseus') and entry_id not in self.settled:
                    self.flags.append(f'{entry_id}: empty sense numbered {c.get("n")} left out')
                continue
            if c.tag == 'etym':
                lines.append(f'        <etym>{body}</etym>')
            else:
                n, level = c.get('n'), c.get('level')
                sense_attrs = ''
                if n and n != '0':
                    sense_attrs += f' n="{attr(n)}"'
                if level and level != '0':
                    sense_attrs += f' bn:level="{attr(level)}"'
                lines.append(f'        <sense{sense_attrs}>{body}</sense>')
        lines.append('      </entry>')
        return '\n'.join(lines)


def headword_beta(text):
    """A headword's Beta Code without the homograph number, and whether it
    is starred: Perseus writes the asterisk Liddell and Scott print before
    a form not found in use (*ERA, a root) after the word ("*)/era*",
    "e)/rgw*"). The headword is shown with it, and looked up without."""
    word = re.sub(r'\d+$', '', (text or '').strip())
    bare_word = re.sub(r'(?<=[a-z/\\=()|+])\*$', '', word)
    return bare_word, bare_word != word


def strong_numbers(ls_heads):
    """Strong's Greek numbers by LS headword: Strong's headword equal to an
    LS headword (both looked up as `bare`), or else equal once diaeresis is
    ignored (Strong's πρωΐ, LS πρωί)."""
    text = GREEK_TEI.read_text(encoding='utf-8')
    found = {}
    plain = {bare(h, keep_diaeresis=False): h for h in ls_heads}
    for n, word in re.findall(r'<entry xml:id="(G\d+)"[^>]*>\s*<form type="lemma">\s*<orth xml:lang="grc">([^<]*)</orth>', text):
        b = bare(word)
        if b not in ls_heads:
            b = plain.get(bare(word, keep_diaeresis=False))
        if b:
            found.setdefault(b, []).append(n)
    return found


def header(source_sha, conv, entries_count):
    changes = '\n'.join(
        f'      <change target="#{ident}">{entry}: '
        + ('a word split by the conversion tool, joined (rule; checked on five cases against the 1889 printing).'
           if fix.get('evidence') == 'join rule'
           else f'removed: an entry Perseus made for another form of {fix["form_of"]}\'s headword, which the print doesn\'t have; its headword is kept there as an inflected form, for lookups. The source had: "{esc(flat(fix["source"]))}". Evidence: {esc(flat(fix["evidence"]))}'
           if 'form_of' in fix
           else f'added from the printed page, where the source had lost the entry; in the source\'s markup: "{esc(flat(fix["add"]))}". Evidence: {esc(flat(fix["evidence"]))}'
           if 'add' in fix
           else f'removed, a duplicate of {fix["duplicate_of"]} (the same text after the headword), printed once. The source had: "{esc(flat(fix["source"]))}". Evidence: {esc(flat(fix["evidence"]))}'
           if 'duplicate_of' in fix
           else f'rewritten from the printed page, where the source had lost text. The source had: "{esc(flat(fix["source"]))}"; the rewrite, in the source\'s markup: "{esc(flat(fix["replace"]))}". Evidence: {esc(flat(fix["evidence"]))}'
           if 'replace' in fix
           else f'"{esc(raw)}" corrected to "{esc(fix.get("corr", fix.get("text")))}". Evidence: {esc(flat(fix["evidence"]))}')
        + '</change>'
        for ident, entry, raw, fix in conv.applied
    )
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="{TEI_NS}" xmlns:bn="{BN_NS}" xml:lang="en">
  <teiHeader>
    <fileDesc>
      <titleStmt>
        <title>An Intermediate Greek-English Lexicon</title>
        <title type="sub">Founded upon the seventh edition of Liddell and Scott's Greek-English Lexicon</title>
        <author>Henry George Liddell</author>
        <author>Robert Scott</author>
        <respStmt>
          <resp>Converted to TEI for Bible Nav (module {MODULE})</resp>
          <name>Bible Nav</name>
        </respStmt>
      </titleStmt>
      <publicationStmt>
        <publisher>Bible Nav</publisher>
        <availability>
          <licence target="http://creativecommons.org/licenses/by-sa/3.0/us/">Text provided by Perseus Digital Library, with funding from The Annenberg CPB/Project. Original version available for viewing and download at http://www.perseus.tufts.edu/hopper/. Corrected copy by Benjamin Linskey. Licensed under the Creative Commons Attribution-ShareAlike 3.0 United States License, with the additional restriction that modifications are offered to Perseus. Converted to TEI by Bible Nav, with corrections listed below.</licence>
        </availability>
      </publicationStmt>
      <sourceDesc>
        <bibl xml:id="source">Perseus Digital Library, An Intermediate Greek-English Lexicon (text 1999.04.0058), in Benjamin Linskey's corrected copy: {SOURCE_URL} (commit {SOURCE_COMMIT}, {SOURCE_DATE}), file SHA-256 {source_sha}.</bibl>
        <bibl>Henry George Liddell and Robert Scott, An Intermediate Greek-English Lexicon (Oxford: Clarendon Press, 1889; New York: Harper and Brothers, 1889).</bibl>
      </sourceDesc>
    </fileDesc>
    <encodingDesc>
      <p>Each of the {entries_count} entries keeps its Perseus id as its xml:id (an entry the print has and Perseus lost is added with the id of the entry it follows plus ".1"); n is the homograph number where Perseus gives one, and bn:strong the Strong's Greek numbers whose headword is the same word. The note of type forms is the headword line (endings, article, principal parts); etym is the etymology (Perseus writes Liddell and Scott's "Hence" at the end of an entry as "from ..." on the next), and each sense a numbered sense, with its level in bn:level. gloss is a translation, usg an author or usage label (bn:title gives the author an "Id." refers to), and foreign a Greek, Latin or English word. A form of type inflected is another form of the headword that the entry names (such as an aorist), kept for lookups where Perseus had made it an entry of its own. A form of type lookup is a word of the Textus Receptus (its dictionary form, with its Strong's number in bn:strong) that finds this entry although LS heads it otherwise: another spelling, a word defined inside this entry, or a name whose meaning this entry gives; each was reviewed, and the list with the reasons is assets/eng_middle_liddell/tr-lookups.yaml in Bible Nav's module generator. A ref of type entry links to one entry; a ref of type lemma links to every entry with the headword in bn:lemma. Greek is converted from Perseus's Beta Code to Unicode (NFC).</p>
      <p>A headword beginning with * is one Liddell and Scott print with an asterisk, a form not found in use, such as their roots ({conv.counts.get("headwords marked * (a form not found in use)", 0)} entries; Perseus writes the asterisk after the word). It is looked up without the asterisk.</p>
      <p>Liddell and Scott print two abbreviations for a repeated citation: "Id." (idem, the same author) and "Ib." (ibidem, the same passage). Perseus writes both as "id=" with the author, so the source can't tell them apart, and every one is given here as "Id.". By a count of the scan's text, about one in five should read "Ib.".</p>
      <p>English words Perseus left in the bare text of its Greek headword-line notes (such as "fut." and "or") are kept as English.</p>
      <p>Left out: Perseus's machine-made stem analysis ({conv.counts["machine stem analysis (gramGrp) left out"]} groups), the notes its linking tool left ("#skipped" and a word, {conv.counts.get('linking-tool notes ("#skipped") left out', 0)}), the alphabet headings, and {len(conv.dropped_length)} breves or macrons that no vowel can carry where they stand.</p>
    </encodingDesc>
    <revisionDesc>
{changes or "      <change>No corrections.</change>"}
    </revisionDesc>
  </teiHeader>
  <text>
    <body>
'''


def flat(text):
    return ' '.join(text.split())


def entry_sources():
    """Each entry's content exactly as the source file has it (between its
    tags, white space runs made single), for checking a replacement."""
    text = SOURCE.read_text(encoding='utf-8')
    return {
        m.group(1): flat(m.group(2))
        for m in re.finditer(r'<entry [^>]*\bid="([^"]+)"[^>]*>(.*?)</entry>', text, flags=re.S)
    }


def load_corrections():
    """Two kinds: a piece of Greek corrected (entry, source, corr,
    evidence), and a whole entry rewritten from the print, in Perseus's
    own markup, where Perseus lost text (entry, source, replace,
    evidence; source is the entry's whole content in the source file, so
    the replacement applies only to the entry it was written for)."""
    items = yaml.safe_load(CORRECTIONS.read_text(encoding='utf-8')) or []
    out, replacements, removals, additions, folds = {}, {}, {}, {}, {}
    sources = None
    for index, c in enumerate(items, start=1):
        if set(c) in ({'entry', 'source', 'corr', 'evidence'}, {'entry', 'source', 'text', 'evidence'}):
            # corr is Beta Code; text is the printed text itself, for what
            # Beta Code can't write (metrical signs).
            out[(c['entry'], c['source'])] = c
        elif set(c) == {'entry', 'source', 'replace', 'evidence'}:
            sources = sources or entry_sources()
            if sources.get(c['entry']) != flat(c['source']):
                raise Stop(f'correction {index}: entry {c["entry"]} no longer matches its source; check it again')
            if c['entry'] in replacements:
                raise Stop(f'correction {index}: entry {c["entry"]} replaced twice')
            replacements[c['entry']] = c
        elif set(c) == {'entry', 'source', 'duplicate_of', 'evidence'}:
            # An entry Perseus has twice: removed, if its content is still
            # the source's and, after its headword, the same as the other's.
            sources = sources or entry_sources()
            if sources.get(c['entry']) != flat(c['source']):
                raise Stop(f'correction {index}: entry {c["entry"]} no longer matches its source; check it again')
            # Perseus's own ids of senses differ between the copies.
            after = lambda text: re.sub(r' id="[^"]*"', '', re.sub(r'^<form .*?</form>', '', text)).strip()  # noqa: E731
            if after(sources[c['entry']]) != after(sources.get(c['duplicate_of'], '')):
                raise Stop(f'correction {index}: {c["entry"]} is not a duplicate of {c["duplicate_of"]}')
            removals[c['entry']] = c
        elif set(c) == {'entry', 'source', 'form_of', 'evidence'}:
            # An entry Perseus made that the print doesn't have, for another
            # form of a printed headword: removed, its headword kept as an
            # inflected form of the printed entry, for lookups.
            sources = sources or entry_sources()
            if sources.get(c['entry']) != flat(c['source']):
                raise Stop(f'correction {index}: entry {c["entry"]} no longer matches its source; check it again')
            folds[c['entry']] = c
        elif set(c) == {'entry', 'after', 'add', 'evidence'}:
            # An entry the print has and Perseus lost: its whole content,
            # headword first, in Perseus's markup, placed after an entry,
            # with a key made from that entry's id ("n8417.1").
            if not re.fullmatch(re.escape(c['after']) + r'\.\d+', c['entry']):
                raise Stop(f'correction {index}: an added entry\'s key is the entry it follows plus ".1", ".2" ...')
            if c['entry'] in additions:
                raise Stop(f'correction {index}: entry {c["entry"]} added twice')
            additions[c['entry']] = c
        else:
            raise Stop(f'correction {index} must have entry and evidence, and source with corr, text, replace or duplicate_of, or after with add')
    return out, replacements, removals, additions, folds


def added(c):
    """An added entry, as a source element."""
    try:
        e = ET.fromstring(f'<entry id="{c["entry"]}">{c["add"]}</entry>')
    except ET.ParseError as error:
        raise Stop(f'the added entry {c["entry"]} is not well-formed: {error}') from None
    orth = e.find('form/orth')
    if orth is None:
        raise Stop(f'the added entry {c["entry"]} has no <form><orth>')
    e.set('key', (orth.text or '').strip())
    return e


def replaced(e, fix):
    """The entry as rewritten: its own headword, then the replacement."""
    new = ET.Element('entry', dict(e.attrib))
    for f in e.findall('form'):
        if f.get('type') is None:
            new.append(f)
    try:
        body = ET.fromstring(f'<body>{fix["replace"]}</body>')
    except ET.ParseError as error:
        raise Stop(f'the replacement of {e.get("id")} is not well-formed: {error}') from None
    if body.text and body.text.strip():
        raise Stop(f'the replacement of {e.get("id")} has text outside its elements')
    for c in body:
        if c.tail and c.tail.strip():
            raise Stop(f'the replacement of {e.get("id")} has text outside its elements')
        c.tail = None
        new.append(c)
    return new


# How a TR word relates to an entry it finds (tr-lookups.yaml's header).
RELATIONS = {'spelling', 'form', 'within', 'sister', 'parts', 'see', 'name'}


def load_tr_lookups():
    """tr-lookups.yaml: TR words (lemma and Strong's number) that find
    entries their own spelling doesn't reach, by entry."""
    rows = yaml.safe_load((ASSETS / 'tr-lookups.yaml').read_text(encoding='utf-8')) or []
    by_entry, seen = {}, set()
    for row in rows:
        if set(row) != {'lemma', 'strong', 'entries', 'headwords', 'relations', 'decided', 'why'}:
            raise Stop(f'tr-lookups.yaml: unexpected fields in {row}')
        if not re.fullmatch(r'G[1-9]\d*', row['strong']):
            raise Stop(f'tr-lookups.yaml: {row["lemma"]}: Strong\'s number {row["strong"]!r}')
        if unicodedata.normalize('NFC', row['lemma']) != row['lemma'] or not row['lemma'].strip():
            raise Stop(f'tr-lookups.yaml: lemma {row["lemma"]!r} is not NFC')
        if (not row['entries'] or len(row['entries']) != len(row['headwords'])
                or len(row['entries']) != len(row['relations']) or len(set(row['entries'])) != len(row['entries'])):
            raise Stop(f'tr-lookups.yaml: {row["lemma"]}: entries and headwords don\'t pair up')
        if set(row['relations']) - RELATIONS:
            raise Stop(f'tr-lookups.yaml: {row["lemma"]}: unknown relation {sorted(set(row["relations"]) - RELATIONS)}')
        if (row['lemma'], row['strong']) in seen:
            raise Stop(f'tr-lookups.yaml: {row["lemma"]} {row["strong"]} listed twice')
        seen.add((row['lemma'], row['strong']))
        for entry in row['entries']:
            by_entry.setdefault(entry, []).append(row)
    return rows, by_entry


def main():
    draft = '--draft' in sys.argv[1:]
    source_sha = check_source()
    root = ET.parse(SOURCE).getroot()
    entries = list(root.iter('entry'))
    corrections, replacements, removals, additions, folds = load_corrections()
    ids = {e.get('id') for e in entries}
    by_id = {e.get('id'): e for e in entries}
    # Inflected forms by the entry they belong to, in Beta Code.
    inflected = {}
    for key, c in folds.items():
        if c['form_of'] not in ids and c['form_of'] not in additions:
            raise Stop(f'entry {c["form_of"]}, which {key} should be folded into, doesn\'t exist')
        inflected.setdefault(c['form_of'], []).append(headword_beta(by_id[key].find('form/orth').text)[0])
    removals = {**removals, **folds}
    for c in additions.values():
        if c['entry'] in ids:
            raise Stop(f'entry {c["entry"]} already exists; it can\'t be added')
        if c['after'] not in ids:
            raise Stop(f'entry {c["after"]}, which {c["entry"]} should follow, doesn\'t exist')
    placed = []
    for e in entries:
        placed.append(e)
        placed.extend(added(c) for c in sorted(additions.values(), key=lambda c: c['entry'])
                      if c['after'] == e.get('id'))
    entries = placed
    entries = [e for e in entries if e.get('id') not in removals]
    entries = [replaced(e, replacements[e.get('id')]) if e.get('id') in replacements else e for e in entries]
    conv = Converter(corrections, draft=draft)
    conv.inflected = inflected
    tr_rows, conv.tr_lookups = load_tr_lookups()
    conv.tr_used = set()
    # Entries a correction has dealt with: nothing left to flag in them.
    conv.settled = set(replacements) | {c['after'] for c in additions.values()}
    for entry_id, fix in replacements.items():
        conv.applied.append((entry_id, entry_id, 'replace', fix))
    for entry_id, fix in removals.items():
        if 'form_of' in fix:
            conv.applied.append((fix['form_of'], entry_id, 'fold', fix))
        else:
            conv.applied.append((fix['duplicate_of'], entry_id, 'remove', fix))
    for entry_id, fix in additions.items():
        conv.applied.append((entry_id, entry_id, 'add', fix))
    # Every headword, for cross-references and Strong's numbers.
    conv.by_head = {}
    conv.head_bare = {}
    heads = set()
    for e in entries:
        raw = headword_beta(e.find('form/orth').text)[0]
        fix = corrections.get((e.get('id'), raw))
        try:
            # A corrected headword is matched as corrected.
            h = bare(beta_to_unicode(fix['corr'] if fix and 'corr' in fix else raw, drop_stray_length=True))
        except BetaCodeError:
            if fix:
                h = bare(beta_to_unicode(fix['corr'], drop_stray_length=True))
            else:
                # Reported with the entry's other problems below.
                h = raw
        conv.by_head.setdefault(h, []).append(e.get('id'))
        for form in inflected.get(e.get('id'), []):
            conv.by_head.setdefault(bare(beta_to_unicode(form, drop_stray_length=True)), []).append(e.get('id'))
        conv.head_bare[e.get('id')] = h
        heads.add(h)
    strong = strong_numbers(heads)
    problems = []
    body = []
    for e in entries:
        try:
            body.append(conv.entry(e, strong))
        except Stop as stop:
            problems.append(str(stop))
    for row in tr_rows:
        for entry in row['entries']:
            if (row['lemma'], row['strong'], entry) not in conv.tr_used:
                problems.append(f'tr-lookups.yaml: {row["lemma"]} lists {entry}, which isn\'t an entry')
    unused = set(corrections) - conv.used
    for key in sorted(unused):
        problems.append(f'correction for {key[0]} not used: {key[1]!r} (fixed upstream, or mistyped)')
    if problems:
        for p in problems[:60]:
            print(p)
        raise Stop(f'{len(problems)} problems; nothing written')
    text = header(source_sha, conv, len(entries)) + '\n'.join(body) + '\n    </body>\n  </text>\n</TEI>\n'
    if draft:
        text = text.replace('<TEI ', '<!-- DRAFT: unsettled Greek left as Beta Code; not the source file. -->\n<TEI ', 1)
    ET.fromstring(text.encode('utf-8'))  # well-formed, or stop before writing
    tmp = OUTPUT.with_suffix('.xml.tmp')
    tmp.write_text(text, encoding='utf-8')
    tmp.replace(OUTPUT)
    linked = sum(1 for nums in strong.values() for _ in nums)
    print(f'{len(entries)} entries written to {OUTPUT}')
    for name, count in conv.counts.items():
        print(f'  {name}: {count}')
    print(f'  stray breves and macrons left out: {len(conv.dropped_length)}')
    print(f'  Strong\'s numbers linked: {linked} (to {len(strong)} headwords)')
    print(f'  corrections applied: {len(conv.applied)}')
    print(f'  TR lookups: {len(conv.tr_used)} (from {len(tr_rows)} TR words)')
    if draft:
        print(f'  DRAFT: {len(conv.pending)} unsettled, left as Beta Code')
    for flag in conv.flags:
        print('  to check:', flag)


if __name__ == '__main__':
    try:
        main()
    except Stop as stop:
        sys.exit(f'Stopped: {stop}')
