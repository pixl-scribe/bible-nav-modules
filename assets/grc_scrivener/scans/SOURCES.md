# Printed editions used to check the text

Every page number in `../corrections.yaml` refers to one of these scans.
The PDFs are kept beside the repository, not in it (about 108 MB): they are
downloaded into this folder (ignored by git) and published as assets of the
GitHub Release `sources-grc_scrivener`. Fetch them again from the Internet
Archive with the addresses below and compare the hashes.

| Edition | Internet Archive id | Copy scanned | File | Bytes | SHA-1 (as the Archive lists it) | SHA-256 |
|---|---|---|---|---|---|---|
| F. H. A. Scrivener, *The New Testament in the Original Greek, according to the text followed in the Authorised Version* (Cambridge: University Press, 1894). The edition this module follows. | `newtestamentinor00scri` | University of California Libraries | `newtestamentinor00scri.pdf` | 34648697 | `381e4fd55ca7353cae38b6dde7695f63b22c3a7e` | `13ca8966ca68acc150a0a10f2ac49a1e41a3deedbe9e297d30f57909d1064960` |
| F. H. A. Scrivener (ed.), *The Parallel New Testament, Greek and English* (Cambridge: University Press, 1882), with the Greek "according to the text followed in the Authorised Version" as first published in 1881. Used where the 1894 disagrees with a grctr note about Scrivener. | `parallelnewtesta00scri` | Princeton Theological Seminary Library | `parallelnewtesta00scri.pdf` | 73678897 | `7adbdd83fc330e961612b856a5f85e4e5cac0a02` | `9380fb8dae4cd0b1ab15d0c534364f4fcd2e69aa3298d61884a9471e70778fc0` |

Addresses: `https://archive.org/details/<id>`; the PDF is
`https://archive.org/download/<id>/<id>.pdf`. Both are marked by the
Archive as not in copyright (`possible-copyright-status: NOT_IN_COPYRIGHT`).

Page numbers in the corrections are the printed page numbers, which the
Archive's viewer also shows (its own image numbers differ).

Downloaded 2026-11-28; the SHA-1s matched the Archive's.

Page numbers: in `newtestamentinor00scri_jp2.zip` (and in `ocr-1894/`, named by
image number from 0000), the printed page is the image number minus 16
(image 0120 is p. 104; checked against the running heads). In the
Archive's viewer, `page/104` opens the printed page.

In the PDFs, the PDF page is the printed page plus 16 in the 1894
(`newtestamentinor00scri.pdf`) and plus 32 in the 1882
(`parallelnewtesta00scri.pdf`); checked against the running heads at four
places in each on 2026-12-15, when the SHA-1s again matched the Archive's
and every page of both PDFs rendered without error.
The 1882 has the English on its left-hand pages and the Greek on the
right. The four 1882 citations in `../corrections.yaml` (pp. 68, 74, 616
and 1084) give the left-hand page of the opening, so the Greek is on the
next page (pp. 69, 75, 617 and 1085).

## Capital letters (capitals.tsv)

`../capitals.tsv` records where Scrivener's 1894 capitals differ from
grctr's. It was made from our own OCR of the 1894 page images
(`newtestamentinor00scri_jp2.zip`, SHA-1
`ea84ec051232e6fd1efac0e978c544dafc83d2d0` as the Archive lists it),
each page converted to greyscale and read by Tesseract 5.5.4 with its
Ancient Greek model (`-l grc`, hOCR output, kept beside the repository in
`ocr-1894/`, one file per page image, ignored by git). The OCR was aligned
word by word with our text (98.6% of words); where it was trusted it set the
case, and for Κ/κ, Ο/ο and other letters whose small form stays at
x-height, the first letter's height on the page was measured against the
page's small letters (capital about 1.7 times, small about 1.0; checked on
4,000 words of known case: 99.4% right). The 261 words left were read by eye
in crops of the scan (`capitals-review/`, ignored by git) and confirmed against
the scan by the maintainer (2026-11-29), who overturned two
readings, both now left capital as grctr has them: 2 Th 3:17 Ὁ ἀσπασμὸς
(p. 520) and Rev 6:3 Καὶ ὅτε (p. 613).

Audit (2026-11-29). The OCR's case proved unreliable on words hyphenated
at a line end and on short words (με, τὸ, ἡ): every row that made a word
capital from the scan (482) was read by eye in a crop, and 162 were wrong
and removed (the print has a small letter). Every row that made small a
word grctr capitalizes in mid-sentence (160: names, quotations, πάσχα,
ἐλαιῶν) was read too, and 51 were wrong and removed (names such as Ἰησοῦς
and Πέτρος, and quotations, which Scrivener capitalizes). The remaining
rows that make a sentence's first word small were sampled: 80 at random,
all right. Word numbers count words after corrections.yaml, including its
joined and divided words.

To repeat the evidence: `tools/check-capitals-ocr.py` reads this OCR
afresh, lines it up with the built text, confirms every row of
capitals.tsv fits the text, and lists each word whose first letter the
OCR prints in the other case, with its page. Run on 2026-12-01: 97.4% of
words lined up, 107,124 compared (kappa, omicron, phi, chi and psi left
out), 55 disagreements, 38 of them hyphenated or short words; the other 17
were read in the scan and the print agrees with the text in all of them
(OCR misreadings: Ἔλεον, Ἔκτεινον, Ἔρχου read as small; μογιλάλον,
τελεσφοροῦσι, ταῦτα read as capital ...).
