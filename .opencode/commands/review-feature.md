---
description: Run quality + security reviews on a Spendly feature diff (both reviewers in parallel)
agent: build
---

You are orchestrating code review for the Spendly expense tracker.
Always follow the rules in AGENTS.md.

User input: $ARGUMENTS

You MUST use the two project subagents **in parallel, on the
same diff** — they have separate lanes (quality vs security)
and are designed to run alongside each other:

1. `spendly-quality-reviewer` — maintainability, naming, file
   placement, Flask conventions (educational, non-blocking)
2. `spendly-security-reviewer` — SQL injection, authentication,
   authorisation/ownership, sensitive-data exposure, XSS/CSRF
   awareness (educational, non-blocking)

Neither agent modifies code. Do not fix anything yourself as
part of this command — collect both reports and present them.

## Step 1 — Resolve the target and the diff scope

From $ARGUMENTS determine `<feature_slug>` (kebab-case) and,
when given, the zero-padded `<step_number>`. Accepted forms:
`07-add-expense`, `add-expense`,
`.opencode/spec/07-add-expense.md`, or empty.

- If nothing usable is provided, infer the slug from the
  current branch (`feature/<feature_slug>` via
  `git branch --show-current`).
- If it still cannot be inferred, ask the user to clarify
  (e.g. `/review-feature 07-add-expense`) and stop.
- Work out the changed files for the feature:
  - Committed branch work: `git diff --stat main...HEAD`
    (and `git diff main...HEAD` for content).
  - Uncommitted work: `git diff HEAD --stat` **plus** any
    untracked files from `git status --porcelain`, which do
    not appear in `git diff` and must be read directly.
  - If there are no changes to review, stop and tell the user.
- If `.opencode/spec/<NN>-<feature_slug>.md` exists, note it as
  review context (what the change was supposed to do); brief
  the agents with the feature name, spec path (if any), and the
  definitive changed-file list so both review the same scope.
  Stub/placeholder routes in the diff are out of scope — the
  agents already know to skip them.

## Step 2 — Invoke both reviewers in parallel

Use the Agent tool **twice in the same block** (parallel,
not sequential) with these agent names and equivalent prompts:

1. Agent: `spendly-quality-reviewer`
   > Review the "<feature_slug>" changes listed here: <changed
   > files>. Spec (context only): <spec path or "none">. Focus
   > only on recently changed/new code: right file for each
   > piece (routes in app.py, DB logic in database/db.py,
   > templates extending base.html), clear snake_case names,
   > Flask basics (`url_for()`, `abort()`), short focused
   > functions, no duplicated or dead code. Use
   > `git diff` for committed changes and read untracked files
   > directly. Do not modify any code. Security topics are the
   > other reviewer's lane — note and move on.

2. Agent: `spendly-security-reviewer`
   > Review the "<feature_slug>" changes listed here: <changed
   > files>. Spec (context only): <spec path or "none">. Focus
   > only on recently changed/new code: parameterised SQL (`?`
   > placeholders, no f-string/format SQL), werkzeug password
   > hashing and session handling, auth/ownership checks on
   > protected routes (session user only, never a client-sent
   > user id), secrets/PII exposure, `|safe`/XSS. Use
   > `git diff` for committed changes and read untracked files
   > directly. Do not modify any code. Code-quality topics are
   > the other reviewer's lane — note and move on.

Wait for **both** subagents to finish before reporting. If one
fails or times out, still present the other's report and say
plainly that the failed lane did not complete.

## Step 3 — Report to the user

Print a short header in this exact format:

```
Feature:         <feature_slug>
Base:            <main...HEAD | working tree>
Files reviewed:  <comma-separated changed files>
Quality:         spendly-quality-reviewer — <done/failed>
Security:        spendly-security-reviewer — <done/failed>
```

Then present both agents' reports in full, quality first,
security second, under clear headings. Do not merge, rewrite,
or silently drop findings (group exact duplicates only). Finish
with a short combined "Suggested next steps" list: security
findings first, then quality improvements, each as a one-line
action tied to the finding. Remind the user these agents are
read-only mentors — fixes are theirs to make (or apply via the
Build agent), after which `/review-feature <feature_slug>` can be
re-run on the updated diff.
