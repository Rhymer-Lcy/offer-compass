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

`scripts/privacy_check.py` fails when:

1. a tracked or staged path lies in a private location (`private/`, `reports/`, `*.local.*`, `.env`);
2. a tracked offer- or profile-shaped YAML lacks `synthetic: true` (packaged templates excepted);
3. a term from your denylist (`private/denylist.txt`, one per line: employer names, your name,
   project names) appears in any tracked file, any blob reachable from any ref (`--history`) or
   any commit author, e-mail or message. Matching ignores case and collapses whitespace, so a
   name wrapped across lines is still found. The script prints where a term matched, never the term.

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
