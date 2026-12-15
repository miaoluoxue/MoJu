# MoJu 莫聚

[简体中文](README.md) · English · [Noncommercial license](LICENSE)

MoJu turns a Codex task into a set of checks you can review. Have Claude define the criteria and inspect the changes, or call your local Codex CLI directly from a terminal or Python. Each run records the brief, execution log and report in a separate directory.

For example, instead of asking for “better CSV support,” require that fields containing Chinese text, commas and line breaks survive a round trip. Ask Codex for test results, then verify with a different sample.

## Quick start

Use Python 3.9+, Git and a configured [Codex CLI](https://github.com/openai/codex). Replace `python` with `py -3` on Windows or `python3` on macOS/Linux if needed.

```sh
git clone https://github.com/miaoluoxue/MoJu.git
cd MoJu
python moju.py doctor
```

`doctor` checks the CLI path, version and flags without calling a model. Set `CODEX_BIN` to the full executable path if detection fails. On Windows, MoJu also looks for the CLI bundled with the Microsoft Store app.

MoJu inherits the active Codex configuration, including settings applied by CC Switch. It does not switch providers. To check the actual service, run `python moju.py probe` or `python moju.py probe --plain` if text mode is recommended. Each probe makes a potentially billable read-only request from an empty directory.

## Supervise with Claude

Run `python build_skill.py` from the repository root. Import `dist/moju.skill` into a compatible client. The [skill instructions](skills/moju/SKILL.md) are in Chinese. Try this prompt:

> Use MoJu to reproduce the CSV export bug. Have Codex change only the exporter and its tests. Verify independently with a different sample and list anything you could not check.

Direct delegation requires the client to have access to the project and local CLI. Otherwise, run the command below locally and return a redacted report. MoJu runs one turn at a time, not a background service.

## Run one turn from the terminal

Assume `../my-app` is a clean Git checkout you trust. Create `../csv-job` **outside** that project with two UTF-8 files. Neither directory may contain the other.

**`job.json`** defines the acceptance checks and turn limit:

```json
{
  "goal": "Fix CSV export",
  "scope": "Only edit the exporter and tests. Preserve the public API.",
  "items": {
    "A1": "Chinese text, commas and line breaks survive a CSV round trip",
    "A2": "No new failures in the existing test suite"
  },
  "limit": 3
}
```

**`brief.txt`** describes the work for this turn:

```text
Reproduce with a minimal sample, fix the bug and run regression tests. Report commands, results and unverified checks.
```

Confirm that the active provider may process the project. Choose either the CLI or Python example. `run` can modify the project and incur charges. Append `--plain` for text mode.

```sh
python moju.py run ../my-app ../csv-job A1 A2 --timeout 600
```

## Call from Python

In a virtual environment, run `python -m pip install .` from the repository root to install the `moju` command and module. The following call is equivalent to the CLI example, so running both starts two turns. See also [example.py](example.py).

```python
import moju

result = moju.run('../my-app', '../csv-job', ['A1', 'A2'], timeout=600)
print(result.code, result.message)
print(result.directory, result.report)
```

## Review the result

In `../csv-job/turn-001/`, compare `report.json` or `report.txt` with `events.jsonl` or `stdout.txt`. Inspect the project diff and rerun key tests. Logs may contain private code; redact them before sharing.

| `run` code | Meaning and next step |
| --- | --- |
| `0` | The structured report claims success. Verify independently. |
| `6` | A text report is ready for manual review. |
| `5` | Incomplete evidence or unmet criteria. Inspect the logs. |
| `4` | Timeout. Check for running processes and partial changes. |
| `1` / `2` | Check the environment, inputs, execution errors or turn limit. |

Standard mode requires `--json` and `--output-schema`. Try `--plain` with older versions. MoJu stops if it cannot identify a sandbox flag. Even failed turns can modify files; inspect changes before retrying. A turn limit is not a spending cap.

## License and credits

MoJu is source available for free noncommercial use under the [license](LICENSE). Commercial use, including internal production use, commercial software development and paid contracting, requires prior written permission. Contact the author via [Issues](https://github.com/miaoluoxue/MoJu/issues) without posting sensitive information.

The workflow was inspired by [Whetstone](https://github.com/shoal-rat/whetstone). Third-party material retains its own terms; see [third-party notices](THIRD_PARTY_NOTICES).
