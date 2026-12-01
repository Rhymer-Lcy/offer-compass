# Privacy model

offer-compass is designed so that a public repository and a private evaluation can live in the
same working copy without the second leaking into the first.

## Boundary

| Public (tracked) | Private (never tracked) |
|---|---|
| code, tests, CI | real offers, company assessments |
| rule packs with official sources | your profile: weights, risk attitude, valuations, tax deductions |
| templates with placeholders | reports (Markdown and JSON) |
| synthetic examples marked `synthetic: true` | research notes, documents, denylist |
| documentation | `.env` and any secret |

The private workspace defaults to `private/` (or `$OFFER_COMPASS_HOME`). `offer-compass init`
writes a `.gitignore` containing `*` inside it, so it stays ignored even if the tool is used
inside another repository. The repository `.gitignore` also ignores `private/`, `reports/`,
`*.local.*` and `.env*`.

## Enforcement

`scripts/privacy_check.py` checks what git would publish, not only what is on disk. It fails
when:

1. a path in the index, or in any tree of any reachable commit (`--history`), lies in a private
   location (`private/`, `reports/`, `*.local.*`, `.env`), even if it was deleted later;
2. an offer- or profile-shaped YAML lacks `synthetic: true` (packaged templates excepted), in
   the staged blob, the working copy or, with `--history`, any historical blob;
3. a term from your denylist (`private/denylist.txt`, one per line: employer names, your name,
   project names) appears in a staged blob, the working copy of a tracked file, any blob
   reachable from any ref, any commit author, committer, e-mail or message, any annotated
   tag's tagger or message, or any ref name. Matching ignores case and collapses whitespace, so
   a name wrapped across lines is still found. The script prints where a term matched, never
   the term.

4. a term appears in a file or directory name (also when its words are joined by `-`, `_`, `.`
   or `/`), in the index or in history; such a path is printed only as a short hash, so the
   diagnostic does not repeat the term;
5. a YAML or JSON file holds an offer (`compensation`) or a profile (`criteria` with
   `valuation` or `risk_attitude`) anywhere in it - flow style, nested or in a list - without
   `synthetic: true` on that object or the file's root;
6. a file is an archive or compressed document (zip and the office formats built on it, gzip,
   7z, rar, xz, bzip2, PDF): its content cannot be scanned as text, so it is refused.

Scanning the staged blob matters: a term that was staged and then removed from the file on disk
without restaging would otherwise pass the pre-commit hook and still be committed.

Enable the hooks once per clone:

```bash
git config core.hooksPath .githooks   # pre-commit: tree check; pre-push: tree + history
```

CI runs the structural checks (1 and 2) on every push; the denylist exists only on your machine.
The test suite plants each kind of leak in a scratch repository and requires the check to catch it.

## Other channels

- **Network**: the tool makes no network requests and has no telemetry.
- **Reports**: written only to the workspace; they contain short input hashes, not paths.
- **CI**: runs tests on synthetic data only and uploads no artifacts.
- **Ignoring is not erasing**: a file committed once stays in history even after it is ignored.
  If that happens, rewrite history before the first push; after a push, assume the data is public.
