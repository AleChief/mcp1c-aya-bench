# mcp1c-aya-bench — rules for contributors and their coding agents

## What the repository holds

A reproducible bench that compares MCP servers and other agent tools on 1C:Enterprise development tasks. An agent
solves a task; a script scores the result against ground truth computed from the user's own configuration dump and
infobase. See README.md for the method, CONTRIBUTING.md for the workflow.

## Invariants (never weakened by a change)

- **Tasks are data.** A new task is a `task.yaml`; code only when no generator or check fits.
- **No model judge, no self-report.** A task passes only by a deterministic check against ground truth.
- **Ground truth comes from the dump and the infobase**, never from a model or a previous run. Do not tune a check to a
  particular run's output.
- **Nothing machine-specific in the repository**: paths, host names, user names and e-mail go to `machine.yaml`
  (gitignored). Session transcripts and frozen truth stay out of git: they contain vendor 1C code.
- **Pinned versions**: every server release has a URL and SHA-256.

## Code

- Python 3.11+, standard library plus PyYAML; the COM worker (`bench/infobase_worker.py`) also needs pywin32 and runs in
  its own process.
- Text files use LF (`.gitattributes`); `.bsl` keeps CRLF.
- Comments in English and only where the code does not speak for itself.

## Checks

- `python -m unittest discover -s tests`: transcript parsing, answer checks, manifests and leak rules; needs neither 1C,
  nor a model, nor `machine.yaml`. CI runs it on every PR. A new check type or a new manifest key gets a test here.
- `python tools/leak_check.py --diff origin/develop` before every pull request (CI runs the generic rules on every PR).
- A change to a generator or a check: freeze the affected tasks on a dump (`python -m bench freeze`) and look at the
  instances; a change to the runner: one session with `python -m bench run <suite> --limit 1`.

## Pull requests

One task per branch from `develop`, pull request into `develop` (`main` holds the last release), the PR template filled
in, a line in `docs/DECISIONS.md`, no unrelated reformatting.
