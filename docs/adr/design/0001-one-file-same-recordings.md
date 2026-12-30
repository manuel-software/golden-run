# design/0001: One file with recordings that stay as they are

## Status

Accepted, 2026-12-30. Linear MAN-218.

## Context

Nine C++ repos carry the same `tests/run.sh` and five Python repos carry the same `tests/run.py`. They do the same job with two formats. The shell version needs GNU `sed`, `timeout` and a recent bash, so it does not run on a plain Mac. A name with a typo ran nothing and passed. The documentation site reads the Python repos' table and recordings.

Tools with the same idea exist (cram, bats, insta, pytest plugins). Each wants its own case format or a test written in its own language, and the recordings here already exist.

## Decision

- One Python file with the standard library only. A graded repo can carry its own copy, and nothing has to be installed.
- Python 3.10 or newer, because the Python repos are pinned to 3.10. That rules out TOML settings, which need 3.11, so settings are INI. Patterns need no double escaping there.
- Both ways of storing cases are supported, so all 14 repos keep their recordings unchanged. CI runs against them.
- What differs between projects lives in `golden.cfg`: build, command, environment and clean-up rules.
- Anything that could hide a missing test is an error: unknown names, no cases, a case without a recording, a misspelled setting.
- A run that matches `refuse`, or that hangs, is never recorded.

## Consequences

- Case `filter` files are `sed` scripts and rules use Python patterns. That is two syntaxes, kept because the filters exist.
- Cases run one after another. Running them at once would break programs that share a folder.
- Figures are not compared. The Python repos save them for their docs, as before.
- Windows is not supported.
- Moving the 14 repos over is separate work, one pull request each.
