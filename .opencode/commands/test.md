---
description: Write pytest tests for a Spendly feature, then run them (test-writer → test-runner)
agent: build
---

You are orchestrating Spendly testing for the expense tracker.
Always follow the rules in AGENTS.md.

User input: $ARGUMENTS

You MUST use the two project subagents **one by one, strictly in order**:

1. `spendly-test-writer` — writes the test file from the feature spec
2. `spendly-test-runner` — runs and analyses the tests afterwards

Never run them in parallel. Never invoke the runner before the
writer has finished and the test file exists.

## Step 1 — Resolve the target feature

From $ARGUMENTS determine `<feature_slug>` (kebab-case, e.g.
`add-expense`) and, when given, the zero-padded `<step_number>`.
Accepted forms: `07-add-expense`, `add-expense`,
`.opencode/spec/07-add-expense.md`, or a test file path such as
`tests/test_add_expense.py`.

- If nothing usable is provided, infer the slug from the current
  branch name (`feature/<feature_slug>` via `git branch --show-current`).
- If it still cannot be inferred, ask the user to clarify
  (e.g. `/test 07-add-expense`) and stop.
- Derive: spec path `.opencode/spec/<NN>-<feature_slug>.md` and
  test file `tests/test_<feature_slug with "-" replaced by "_">.py`.

## Step 2 — Preconditions

- Confirm the spec file exists in `.opencode/spec/`. If it does
  not, stop and tell the user to create the spec first
  (e.g. with `/create-spec`).
- Confirm the feature is implemented (the relevant routes/code
  from the spec exist). The test-writer writes spec-based tests
  for completed features; do not generate tests for placeholder
  or stub routes unless $ARGUMENTS explicitly targets that step.

## Step 3 — Invoke spendly-test-writer (first, alone)

Use the Agent tool with agent name `spendly-test-writer` and a
prompt equivalent to:

> Write pytest tests for the "<feature_slug>" feature based
> solely on its spec at `.opencode/spec/<NN>-<feature_slug>.md`
> (especially its Definition of Done) — do not reverse-engineer
> expected behaviour from the implementation. Create/update
> `tests/test_<feature_slug_with_underscores>.py` following the
> existing suite's conventions: isolated per-test temp DB
> (monkeypatch `database.db.DB_PATH`, then `init_db()` +
> `seed_db()` — see `tests/test_date_filter_profile.py`), Flask
> test client, log in via `/login` where auth is required,
> parameterised queries only, no new pip packages. Do not modify
> any application code outside `tests/`.

Wait for the subagent to finish. Then verify the expected test
file exists (`tests/test_<...>.py`). If the writer failed or
produced no file, **stop here**: report the failure and do NOT
invoke the runner.

## Step 4 — Invoke spendly-test-runner (second, only after Step 3)

Use the Agent tool with agent name `spendly-test-runner` and a
prompt equivalent to:

> Run `venv/bin/pytest tests/test_<feature_slug_with_underscores>.py -q`
> (use the project venv, per AGENTS.md), then analyse and report
> the results: pass/fail/error/skip counts, each failure's type,
> message and likely root cause, any Spendly rule violations
> (non-parameterised SQL, hardcoded URLs, schema/dependency
> changes), and a clear verdict. Do not modify any code.

Wait for the subagent to finish and collect its report verbatim
in substance.

## Step 5 — Report to the user

Print a short summary in this exact format:

```
Feature:     <feature_slug>
Spec:        .opencode/spec/<step_number>-<feature_slug>.md
Test file:   tests/test_<feature_slug_with_underscores>.py
Writer:      spendly-test-writer — <done/failed>
Runner:      spendly-test-runner — <verdict>
Result:      <X passed, Y failed, Z errors>
```

Then include the runner's failure analysis (if any) and tell
the user the next step: fix the implementation (or the tests,
if they misread the spec) and re-run `/test <feature_slug>`.
Do not fix implementation code yourself as part of this command.
