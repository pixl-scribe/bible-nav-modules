# Scrivener's Textus Receptus (1894): where this text comes from

Built 2026-11-28 to 2026-12-01, with every editorial question decided by
the maintainer. This is the record of exactly which text `grc_scrivener` is,
how it was made, and how to check it.

## The edition

**F. H. A. Scrivener, *The New Testament in the Original Greek, according to
the text followed in the Authorised Version* (Cambridge: University Press,
1894).** This is the Greek text behind the King James New Testament, as
Scrivener reconstructed it, and the edition the Trinitarian Bible Society
still prints. It is public domain.

No accented digital Scrivener 1894 with a known source was found. The
Trinitarian Bible Society's text is online only to read, not as files.
Robinson's Scrivener 1894 is unaccented. Two modern editions (TextusReceptus.org,
2020, and Bibles.org.uk, 2001-2005) seem to share one origin and don't
say how they were made, and the second is "personal use only". Neither is
used. So this text is put together from public-domain sources and then
checked against the 1894 printing itself.

## The sources

| Folder | What it is | Locked by |
|---|---|---|
| `ebible/` | eBible.org's **grctr** (Robert Adam Boyd, public domain), release of 2026-10-30, in USFM and USFX. An accented Textus Receptus that follows the majority of Stephanus 1550, Elzevir 1624 and Scrivener 1881, with a footnote wherever the third edition differs, naming it (ST, ELZ, SCR). | The zips' hashes below. Each zip's `signature.txt.asc` is a SHA-256 list of its files, PGP-signed by eBible's editors (key `54D7 14D7 6956 DA66 73DC 1EEA 5F62 009D 9350 5F26`, as for the KJV; see `assets/eng_kjv/PROVENANCE.md`), checked before use. |
| `grctr/` | The USFM converted to USX by `tools/import-ebible.py` with usfmtc 0.4.10, unchanged. The builder's input. | `grctr/SHA256SUMS` |
| `robinson/` | Maurice A. Robinson's parsed Textus Receptus, `byztxt/greektext-textus-receptus` on GitHub at commit `33af6e93` (2026-11-11), "Public Domain. Copy freely". Unaccented, with Strong's numbers and a grammar tag on every word, and Stephanus 1550 against Scrivener 1894 marked as `\| A \| B \|`. | `robinson/SHA256SUMS` |
| `tagnt/` | STEPBible's **TAGNT** (Translators Amalgamated Greek NT), CC BY 4.0, at commit `5de0a47f` of STEPBible-Data. Used only for dictionary forms (lemmas). STEPBible asks that the files not be reposted, so they aren't in the repository: `tagnt/SOURCE.md` says where to get them. | `tagnt/SHA256SUMS` |
| `scans/` | The 1894 printing (Internet Archive `newtestamentinor00scri`) and Scrivener's 1882 *Parallel New Testament* (`parallelnewtesta00scri`), the evidence for every correction. The PDFs are kept beside the repository and in the GitHub Release `sources-grc_scrivener`. | `scans/SOURCES.md` (sizes, SHA-1, SHA-256) |

```
SHA-256 b4cc28071c64994b481038ff0f5702d3b8ce77883300ad3700f8438d417de00f  ebible/grctr_usfm.zip
SHA-256 7da1e9ff8af61f5780e6d0462d39f1e6b020f2e7baaadefad48bfc9c77759388  ebible/grctr_usfx.zip
```

## How the text is made

`tools/build-scrivener.py` does these steps, verse by verse, and writes the
`*.usx` files (hashes in `SHA256SUMS`) and `report.txt`, which lists every
change.

1. **Scrivener's readings.** Where a grctr footnote names SCR, its reading
   replaces the words it stands for (108 places). All footnotes are then
   left out.
2. **Corrections from the print** (`corrections.yaml`, 584 entries, each
   with its page and who checked it). Each replaces exact text and fails if
   that text isn't there.
   - **14 word corrections**, checked by the maintainer in the 1894 print.
     Examples: Mt 16:28 *hestekoton*, which grctr left as Stephanus's
     *hestotes* without a note, and Mk 4:8 and 4:20 *hen*, "one", six
     times, where grctr has *en*, "in".
   - **3 verse boundaries** placed as the print places them: Mt 17:14/15,
     Mt 20:4/5 and Phm 1:11/12. For the last, the 1894's margin can't
     decide, so Stephanus 1550, Robinson and the KJV settle it.
   - **77 word divisions** as the print has them: joined forms such as
     *diati* (27 times), *hinati*, *arage*, *Bar Iona* and the compound
     numbers; divided forms such as *me pos*, *me ti* and *ek perissou*.
   - **490 punctuation marks** as Scrivener printed them. Candidates were
     found by comparing the text after every word with two OCRs of the 1894
     page images, our own (Tesseract 5.5.4, Ancient Greek) and the Internet
     Archive's. Every candidate was read in a crop of the scan: 879 where
     both OCRs disagreed with grctr, and all 2,941 where one did. Each
     verdict was then checked again against both OCRs, which caught 30
     verdicts attached to the wrong word. The maintainer proofread 20 of
     the changes at random. 19 were right, and the one wrong one, a comma
     at 1 Co 7:37 hidden from both OCRs by a footnote number, was put back.
     All 60 removals from the first batch were then read again; no others
     were wrong. The upper point (*ano teleia*) is missed by both OCR
     engines, so changes involving it were read in the scan.
3. **Capital letters** as Scrivener printed them (`capitals.tsv`, 6,436
   words: 326 made capital, 6,110 made small). grctr capitalizes every
   sentence. Scrivener capitalizes only paragraph and chapter starts,
   quoted speech, names and a few titles. How the list was made, and its
   audit, are in `scans/SOURCES.md`. `tools/check-capitals-ocr.py` repeats
   the evidence from the OCR of the scans (see there).
4. **No subscriptions.** grctr's 14 notes at the end of the epistles ("To
   the Romans, written from Corinth ...") are left out, because the 1894
   prints none (checked by the maintainer at the end of Romans, p. 418).
5. **Strong's numbers and grammar tags** from Robinson's Scrivener side, on
   every word (140,628 of 140,628). Words are matched chapter by chapter
   after removing accents, case, movable nu and the sigma of *houto(s)*.
   Robinson's numbers replace grctr's own, which are often wrong where
   unaccented forms coincide: grctr tags *e*, "or", as the article 326
   times. Where Robinson gives two parsings they are joined with `|`
   (Mt 26:45 `V-PAI-2P|V-PAM-2P`). Where one word here is two of his, the
   numbers are both listed and the tags joined with `+`. Where the 1894
   divides a word he keeps whole, each part carries his whole word's
   number and tag (the maintainer's choice).
6. **Dictionary forms (lemmas)** on every word, from TAGNT. Words are
   matched by spelling, with accents and breathings kept apart, then by
   other rows in the verse, then by spelling or Robinson's number
   elsewhere. `report.txt` gives the count for each kind of match.
   `lemmas.yaml` holds the rest, all reviewed by the maintainer
   (2026-11-30 to 2026-12-01):
   - **Words only the TR has.** 92 entries, most first suggested from
     Strong's Greek headwords, then confirmed or changed. Nine were
     changed, for example Mk 7:24 the noun *methorion* where Strong's gives
     the adjective.
   - **Places where TAGNT's lemma is wrong.** Mt 5:32 and Lk 16:18
     *apolelumenen*, which TAGNT files under *apoleipo*, and Ac 8:2 the
     name *Stephanos*, which TAGNT files under the noun "crown".
   - **25 rules by Strong's number,** so that no lemma follows the
     critical text. The TR's own spellings are kept (*Dabid*, *Moses*),
     Robinson's numbers decide between verbs (*lego*, *ereo*, *horao*),
     and compound words the TR writes as one word (*ouketi*, *mepote*,
     *meti*, *mepos*, *apopnigo* ...) get one lemma, the dictionary
     headword, rather than TAGNT's lemmas for their parts.

   The numeral of Rev 7:4 (144) keeps its letters as its lemma, so a search
   for 100, 40 or 4 doesn't find it.
7. **Layout.** The KJV's paragraphs, whole verses only, as for the Webster
   Bible. grctr's own layout is Boyd's, which splits verses across poetic
   lines, and the 1894's own paragraphs weren't transcribed.
8. **Book titles.** Each book's title is grctr's title lines in reading
   order, as one line: the 1894 sets them in alternating sizes ("PAULOU
   TOU APOSTOLOU / H PROS / KORINQIOUS / EPISTOLH DEUTERA"), and a module
   holds one main title. Five of grctr's titles are corrected from the
   print (`titles` in `corrections.yaml`): 2 Corinthians' toc1 said
   PRWTH, copied from 1 Corinthians, where its own title lines and the
   1894 (p. 451) say DEUTERA; and Romans' last title line repeated the
   running head, PROS RWMAIOUS, where the 1894 (p. 388) and grctr's toc1
   have RWMAIOUS EPISTOLH; and Galatians, Titus and Philemon are printed
   "PAULOU / H PROS / ... EPISTOLH" (pp. 471, 535, 538), where grctr adds
   TOU APOSTOLOU. All 27 titles were compared with the 1894 (2026-12-12
   and 13); all 27 also with the maintainer's Trinitarian
   Bible Society printing, which agrees. Book names used in
   references are the KJV's.

Greek in `corrections.yaml` and `lemmas.yaml` is written as `\u` escapes
built from the sources' own characters, so that nothing is retyped.

## The check

`tools/check-scrivener.py` was written separately from the builder and
shares no code with it. It reads grctr's **USFX**, not the USFM the builder
used, checking eBible's signed hash list, and it reads Robinson's and
TAGNT's files with its own readers. It confirms that:

- Every verse's text equals grctr's with the SCR readings, corrections and
  capitals applied, and nothing else changed.
- Every word's numbers and tag appear in Robinson's Scrivener side, in
  order.
- The verses are the KJV's New Testament verses, each once.
- Every lemma is one TAGNT gives that spelling or that Strong's number
  somewhere, or one that `lemmas.yaml` gives.
- The locked inputs match their hashes.
- Each book's titles are grctr's, in reading order, with the title
  corrections applied (added 2026-12-12).

In tests it caught a changed accent, a changed tag, a planted wrong
lemma and two title words swapped. The generator then refuses any word without a lemma and a grammar
tag (`requireWordData` in `config.yaml`).

The generated module (`grc_scrivener-1.0.0.db`, format 3: 27 books, 7,957
verses, 140,628 words) was checked against the USX by the generator's own
verifier, and `tools/text-roots.py`, written independently of the
generator, gave the same roots (2026-12-01):

```
Text root:    7f3074c86941399b444e07aee0dfe7c02180df4d923b3bb7e522831b3ce3641f
Content root: 8cc84b6af8929ca23cd76a023d10dd239a15baf10a25b04da95fb4fbd19b2f75
```

## Known limits

- **Accents and breathings** are grctr's, which follow Boyd's base text.
  They were checked against the 1894 print only where a correction, a
  capital or a punctuation mark took the eye there, and against Robinson's
  tags where look-alike forms differ by accent (19 conflicts in 13,190
  words, mostly correct accent rules). A full collation of accents against
  the print hasn't been done.
- **Paragraphs** are the KJV's, not Scrivener's.
- **Lemmas** come from TAGNT, a study tool's data that sometimes follows
  the critical text. The rules above remove the cases found, but a lemma
  may still be TAGNT's choice where Accordance's or a lexicon's would
  differ.

## Credit

The text is public domain: Scrivener's 1894 edition, Boyd's grctr, and
Robinson's parsing. The dictionary forms are "Data created by
www.STEPBible.org based on work at Tyndale House Cambridge" (TAGNT,
CC BY 4.0, https://STEPBible.github.io/STEPBible-Data), matched to this
text's words with some given by hand. The module's licence text says the
same.
