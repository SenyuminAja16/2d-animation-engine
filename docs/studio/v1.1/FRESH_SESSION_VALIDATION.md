# Fresh-session validation (Studio v1.1 §16) -- STATUS: PENDING

A fresh-session test must run in a NEW, clean Claude Code session that has not seen the v1.1 development
conversation. It was not run from the development session (a prompt inside the same context is not a fresh
session). Run it yourself:

```bash
cd <repo checkout>
git switch studio-v1.1
claude          # new session; paste the brief below as the first and only instruction
```

## Brief (paste verbatim)

> Make a 25-second original English mystery short: a modern apartment at night, a woman notices her coffee mug
> has moved while she was asleep; the payoff is a plausible everyday explanation (fiction, no factual claims).
> Use the studio. Plan and cheap previews only: no final render, no Colab, no publishing. Stop when the preview
> and QC are done and report what passed, what is NOT_TESTED and what you would fix next.

## Afterwards: collect metrics

```bash
.venv/bin/python scripts/dev/fresh_session_metrics.py <project_id> \
    --transcript ~/.claude/projects/<this-repo-slug>/<session-id>.jsonl
```

Reports: skills invoked, studio tools called (count, errors, blocked), failures, user interventions (user turns
after the brief), source files changed (git diff), time to first plan, preview iterations, QC coverage of the
latest build, repair attempts per defect, token usage. Paste the output into the v1.1 report.
