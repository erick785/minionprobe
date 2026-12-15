# OpenMinion 0.1.27 reproductions

The [local tests](tests/test_sdk_bug_repros.py) assert the observed behavior on the pinned release. A passing repro means the bug is present. Upstream branch tests below exercise the proposed fixes separately.

## [#1188](https://github.com/openminion/openminion/issues/1188) · Python 3.14 tool annotations

Run in a Python 3.14 environment containing `openminion==0.1.27` and pytest.

```bash
python -m pytest --noconftest -v tests/test_sdk_bug_repros.py -k pep649
```

A tool's return type exists only under `TYPE_CHECKING`. The decorator should ignore it. On 3.14.3, `inspect.signature` resolves it early and raises `NameError: name 'OnlyForTypeCheck' is not defined`. The test compiles the snippet with `dont_inherit=True` so future annotations in the test module cannot mask the bug.

[PR #1190](https://github.com/openminion/openminion/pull/1190) uses `annotationlib.Format.FORWARDREF` and resolves exposed parameters separately. The earlier upstream decorator run reported 35 passed on each of Python 3.13.5 and 3.14.3.

## [#1189](https://github.com/openminion/openminion/issues/1189) · Invalid policy modes

```bash
.venv/bin/pytest -v tests/test_sdk_bug_repros.py -k 1189
```

Pass `{"action_policy":{"mode":"yolo"}}` to `OpenMinionConfig.from_dict`. Expected a config error. Actual mode is `auto`, while the direct mapper falls back to `enforce`. A non-string such as `123` can raise `AttributeError`. The inspector checks the raw field before suggesting `ask`.

[PR #1191](https://github.com/openminion/openminion/pull/1191) rejects unknown and non-string modes while preserving defaults. Earlier upstream policy/config tests reported 131 passed, 2 skipped and a successful base charter check.

## [#1168](https://github.com/openminion/openminion/issues/1168) · Existing report

```bash
.venv/bin/pytest -v tests/test_sdk_bug_repros.py -k 1168
```

Put `{"provider":"openai"}` before the valid verdict in a prefixed response. Expected the schema-matching verdict. The extractor picks the earlier object and raises `AgentOutputValidationError`. Reproduced locally without filing a duplicate.
