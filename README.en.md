# MoJu 2.0.0

[Download](https://github.com/miaoluoxue/MoJu/releases/tag/v2.0.0) · [简体中文](README.md) · [Supervisor instructions (Chinese)](skills/moju/SKILL.md) · [License](LICENSE)

Use Claude to review work performed by your local Codex CLI, or supervise it yourself from the terminal. MoJu compares reported results with command logs and file changes, records independent checks, and tracks what still needs evidence.

For example, a simulated agent claims that `npm test` passed despite a nonzero exit and a deleted test. MoJu pauses the loop. A later turn with no new deletions cannot silently clear the finding. [See the test](tests/test_flow.py).

## Install one entry point

- **Claude:** Import [moju.skill](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/moju.skill), or extract [moju-plugin.zip](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/moju-plugin.zip) for a local plugin marketplace. Direct delegation requires access to your project and CLI.
- **Windows:** Save [install.ps1](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/install.ps1) and the [wheel](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/moju_codex-2.0.0-py3-none-any.whl) together in an empty directory. Inspect the script and run `./install.ps1` in PowerShell. Activate the virtual environment or use `.\.venv\Scripts\moju.exe`.
- **Python / CLI:** In a virtual environment run `python -m pip install ./moju_codex-2.0.0-py3-none-any.whl`. From source use `python -m pip install .` and optionally `python build_skill.py` to build both skill packages.

Use Python 3.9+ and preferably a clean Git checkout. Configure [Codex CLI](https://github.com/openai/codex) before delegation. `moju doctor` checks local flags without calling a model. Set `CODEX_BIN` to override Store or PATH detection. MoJu inherits active provider settings, including CC Switch. `moju probe` and `moju probe --plain` make potentially billable requests.

## Plan without calling a model

Start in the target project root. Use a new external job directory; neither directory may contain the other. This example assumes a Python unittest suite in `tests`.

```sh
moju plan "Fix CSV export" --root . --job ../csv-review --item "A1:Round-trip Chinese text, commas and line breaks" --cmd "tests=python -m unittest discover -s tests"
moju state --job ../csv-review
```

Expect `PLAN`. Review `requirement.md`, `project.md`, `roadmap.md` and `job.json`. Add baseline results, negative cases and path restrictions. The planner groups up to three checks per milestone. Adjust these before approval freezes the contract. Scope rules detect changes; they do not prevent writes.

## Run a supervised milestone

**1. Delegate.** Confirm the provider may process the project and write changes. This can incur charges.

```sh
moju state --job ../csv-review --action approve
moju resume --root . --job ../csv-review
moju audit --job ../csv-review --turn 1
```

Use `moju run . ../csv-review A1` instead of `resume` if you want to name the current milestone's complete set of IDs. Inspect `turn-001/audit.txt`, `audit.json` and the actual diff. Findings are heuristic: Git-ignored files are excluded and large or binary files are fingerprinted only. Keep logs private.

**2. Verify.** This executes project code on the host. Review all edits and commands first and use only an authorized, trusted, isolated environment.

```sh
moju verify --job ../csv-review --approve
```

**3. Decide from evidence.** Inspect `verify-001/verify.json` and the individual logs. Only use the following branch after reproducing A1 successfully. Replace the sample evidence with your actual findings. Repeat checks use new directories.

```sh
moju decide --job ../csv-review --item "A1=PASS:verify-001/verify.json#tests exit 0 and independent sample matched"
moju state --job ../csv-review --action done
moju final --job ../csv-review
```

Read `phase` and `next_action` with `moju state --job ../csv-review`. Use `moju state --job ../csv-review --action ACTION` for these transitions:

| Situation | Action |
| --- | --- |
| Passed, more milestones | `advance`, then dispatch the next milestone. `done` requires a full regression record. |
| Failed | Record `A1=FAIL:actual vs expected and evidence`, then `rework`. Update `brief.txt` before dispatch. |
| Missing checks | Record `A1=UNVERIFIED:reason`, then `verify_more`. Use `decide --resolve` only after reviewing each high-risk flag. |
| Paused or interrupted | Inspect `state.json`, `ledger.txt` and the last turn. Use action `resume` for PAUSED. Continue existing AUDIT or DECIDE work; only DISPATCH starts a model turn. |

`final` can write an interim report; only DONE means complete. `moju dashboard ../csv-review -o review.html` creates an offline snapshot at a new path.

## Optional automation and budgets

After approving a plan, `moju loop --job ../csv-review --approve` replaces manual dispatch if every criterion maps to a trusted independent command. It runs models and host tests. High-risk findings, dependency edits or inconclusive checks can pause it. Do not run a concurrent supervisor. `plan --auto` only skips plan confirmation.

Defaults: 16 turns, 1,800 seconds per model turn, six turns per milestone and up to two strategy switches after repeated failures. The 200,000 reported-token threshold is checked between turns, not a spending cap. `stop --job` requests a pause between turns. Inspect processes and changes before handling a stale lock.

## Python and migration

```python
from moju import MoJu
agent = MoJu('.', '../csv-review')
print(agent.status()['workflow']['phase'])
```

[example.py](example.py) reads status without starting a task. `agent.resume()` dispatches one turn from DISPATCH. Use the CLI for v2 planning and decisions. **`init`, `start` and `create_project()` still create 1.x jobs**. Continue old jobs unchanged; use a separate directory for v2.

- `status` and `review` summarize history and reports. Run code 0 means self-reported success only. Codes 1/2 indicate errors or limits, 4 timeout, 5 insufficient evidence and 6 text review. Independent checks may return 7.
- `batch` uses detached worktrees from committed HEAD; no automatic merge. `bridge` is a one-shot, locally approved handoff, not v2 synchronization.
- `agents` installs or removes project instructions with permission. `look` compares screenshots with optional Pillow support. Use `--help` on each command for options.

[44 local tests](https://github.com/miaoluoxue/MoJu/releases/download/v2.0.0/tests.txt) include simulated CLI runs, not full native Windows, provider or plugin coverage. [Report issues with redacted examples](https://github.com/miaoluoxue/MoJu/issues).

Source available for noncommercial use under the [license](LICENSE). Commercial use requires prior written permission. Inspired by [Whetstone](https://github.com/shoal-rat/whetstone); see [third-party notices](THIRD_PARTY_NOTICES).
