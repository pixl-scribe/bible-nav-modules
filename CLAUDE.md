# CLAUDE.md

Guidance for Claude Code (and anyone else) working on the module
generator. It's public and shared with every contributor; keep it short.
Bible Nav's goals, roadmap and contributing guidelines are in the app's
repository: [GOALS.md](https://github.com/pixl-scribe/bible-nav/blob/master/GOALS.md),
[CONTRIBUTING.md](https://github.com/pixl-scribe/bible-nav/blob/master/CONTRIBUTING.md).

Read when relevant: `docs/integrity-spec.md` (hashing, signing and
checking modules), `docs/lexicon-format.md` (lexicon modules),
`docs/catalog.md` (downloads), and each module's
`assets/<module-id>/PROVENANCE.md`.

## What this is

A Node/TypeScript CLI that turns locked source texts (USX for Bibles, TEI
for lexicons) into read-only SQLite modules for Bible Nav, with a signed
manifest beside each. Python tools in `tools/` convert sources and check
the results independently.

## Commands

Use Node 26 (the installed `better-sqlite3` is built for it).

```
npm i
npm start -- generate --id eng_kjv   # build, verify against the source, write exports/ with a development signature
npm start -- verify --id eng_kjv     # check an export against its source, manifest and signatures
npm test
npm run lint
python3 -I tools/text-roots.py exports/<id>-<version>.db   # independent check of a module's roots
```

Python tools run in `tools/venv` (`tools/requirements.txt`), always with
`-I`.

## Working rules

- **Text accuracy comes first.** `generate` must keep failing, and keep the
  old export, on unknown source content or any mismatch with the source.
  Never weaken a check to make a build pass; support new content
  deliberately, in the parser, the verifier and the format together.
- **Checkers stay independent.** The verifier, `text-roots.py` and each
  `check-*.py` tool must share no code with what they check, so one bug
  can't hide in both.
- **Corrections need evidence** (ideally a page of the printed edition),
  go in the module's corrections file, apply only if the source still
  matches exactly, and are listed in its `PROVENANCE.md`.
- **Sources must be free to share** (public domain, or a licence that
  allows it, credited), and are kept unchanged with their SHA-256 sums.
  Data whose licence asks not to be reposted (STEPBible's TAGNT) is never
  committed.
- **Never retype pointed Hebrew or accented Greek** in code, tests or data:
  take it from the source, or build it from Unicode code points or names.
  Never Unicode-normalize Hebrew.
- **The module format is a contract with the app:** change it on both
  sides together. Major version means the text root changed.
- **Signing:** only the development key (public on purpose) is used here.
  The maintainer's private keys never enter this repository, CI, or the
  exports; signing with them is the maintainer's step.
- Commit or push only when the maintainer asks.
