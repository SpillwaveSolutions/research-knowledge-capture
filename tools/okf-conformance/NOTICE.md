# OKF conformance check

`validate.py` is OKF's own v0.3 conformance validator. It is copied here unmodified.

- Source: https://github.com/open-knowledge-format/open-knowledge-format, `skills/okf-generate/scripts/validate.py`
- Pinned commit: `527e81aff55992be21507e97004286789126f88c`
- SHA-256 of the copy: `7f92df7d6a2118a5b7e5c388aa97de48f6ad31b942abc9e2fc7d344830661f49`
- License: Apache License 2.0 (`LICENSE-APACHE-2.0.md`). Copyright 2026 Google LLC. The file keeps its license header.
- Needs: Python 3 and PyYAML.

`okf_conformance.py` is ours (same license as this repository). It runs the validator and compares the result with `okf-baseline.json`:

- New error: the check fails.
- New warning: reported, does not fail.
- A baselined finding that is gone: reported, so the baseline can be tightened.

Update the baseline after a fix lands:

```bash
python3 tools/okf-conformance/okf_conformance.py <bundle> --baseline okf-baseline.json --update
```

To move to a newer validator, copy the new `validate.py`, update the commit and SHA-256 here and in `test_okf_conformance.py`, and refresh the baseline in the same pull request.

Planning board: SpillwaveSolutions/planning-board#367.
