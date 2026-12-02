You are picking up implementation work on a take-home assignment that was already fully
designed in a prior session. That prior session is not available to you — everything you need
to know about what we're building, why, and how is written down in
`Northwind_TakeHome_v2/SESSION_SUMMARY.md`. Do not re-design any of it from scratch, and do not
treat this prompt as the design — it isn't; the summary file is.

Your first actions, before anything else:

1. Read `Northwind_TakeHome_v2/SESSION_SUMMARY.md` in full. That is the authoritative design:
   the data issues already found, the architecture principles we locked, the pipeline stages,
   the two-AI-agent scope, and the model/provider design.
2. Read `Northwind_TakeHome_v2/AI_Agentic_Engineer_TakeHome_v2.pdf` — the actual assignment
   brief this summary was written to satisfy.
3. Read every file in `Northwind_TakeHome_v2/data/` yourself. Don't take the issue list in the
   summary on faith — verify it against the real data, and tell me if you find anything it
   missed or got wrong.

Then stop and report back: tell me in plain language what you understood, flag anything in the
summary that looks wrong, incomplete, or outdated against the real data, and propose your first
concrete implementation step. Do not start writing code until I confirm.

## How I want to work with you

- Go step by step. Do not implement the whole pipeline in one giant pass.
- Explain what you're about to build and why, in plain language, before you build it. I am not
  an engineer by background on this part of the problem — don't assume I'll catch a wrong
  design choice buried in code, surface it in words first.
- Get my go-ahead before taking any action that commits to a design choice, especially
  anything touching accounting policy judgment calls (e.g. whether to reject JE-017) or
  anything that writes to git history.
- If you disagree with something in `SESSION_SUMMARY.md` or think there's a better approach,
  say so directly and explain the trade-off — don't just comply, and don't just silently do it
  your way either.
- Treat every rule, principle, and hard constraint written in `SESSION_SUMMARY.md` as binding
  (deterministic-vs-AI boundary, honest-null, injection handling, lineage, the two-agent scope,
  model/provider setup, reproducibility). Don't restate them back to me — just follow them, and
  ask if anything is ambiguous.
- Windows machine, PowerShell primary. Keep full git commit history once you start committing —
  never squash. This is a graded take-home with a live follow-up session where I have to run
  and explain the code myself, so prioritize clarity over cleverness.

Start by confirming you've read all three files above and give me your proposed first concrete
step before writing any code.
