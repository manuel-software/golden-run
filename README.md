# golden-run

Runs your programs and compares what they do with a recording: output, errors, exit code and written files. Works for any language. One Python file, no dependencies, Python 3.10 or newer, Linux and macOS.

```
$ python3 golden_run.py
ok    ex00/no-args
FAIL  ex00/shout: stdout differs
      --- stdout recorded
      +++ stdout now
      @@ -1,2 +1,2 @@
      -HELLO
      +hello
1 passed, 1 failed
```

## Start

1. Copy `golden_run.py` into your repo.
2. Write `golden.cfg` at the root of the repo:

   ```ini
   [build]
   command = make -s

   [run]
   cases = tests/cases
   command = {root}/{group}/program {args}
   ```

3. Make a folder for each case, `tests/cases/<group>/<case>/`. The group is the folder of the program, such as `ex00`.
4. Record what the programs do now, and read the result before you commit it:

   ```sh
   python3 golden_run.py --update
   ```

## Run

```sh
python3 golden_run.py                 # everything
python3 golden_run.py ex00 ex01/bad   # a group, a case, or both
python3 golden_run.py --update ex00   # record again
python3 golden_run.py --list
```

It exits with 0 when everything matches, 1 when something differs, and 2 when the settings or cases are wrong. A name that matches nothing, or no cases at all, is an error, so a typo can never look like a pass.

## A case

Every file is optional except `stdout`, which `--update` writes.

| File | What it does |
| --- | --- |
| `args` | Arguments, one per line |
| `stdin` | Typed into the program |
| `files/` | Copied into the empty folder the program runs in |
| `filter` | A `sed` script for output that changes on every run |
| `stdout` | The expected output |
| `stderr.expected` | The expected errors. Without it, anything on stderr fails the case. |
| `status` | The expected exit code, when it is not 0 |
| `produces/` | Files the program must write. Put an empty file there and `--update` fills it in. |

### Many small cases

A table keeps one case per line, `name | group | arguments | note`, with the output in one file each:

```ini
[run]
table = tests/cases.txt
recordings = tests/out
command = {python} {args}
cwd = group
```

A case that ends with an error has `[exit 1]` as its last line. A table has no place for stderr, so set `stderr = ignore` if the programs use it.

## Settings

| Setting | What it does |
| --- | --- |
| `[build] command`, `clean` | Shell commands run in the group's folder, before and after its cases |
| `[run] command` | The program. Not a shell command: arguments arrive exactly as written. |
| `[run] cwd` | `temp` (default) is a fresh empty folder, `group` is the group's folder |
| `[run] timeout` | Seconds before the program and everything it started are stopped. Default 10. |
| `[run] stderr` | `compare` (default) or `ignore` |
| `[run] refuse` | A pattern on stderr that always fails and is never recorded, such as `Sanitizer` |
| `[run] variant` | A shell command that prints a name, such as the compiler. `stdout.<name>` is used where it exists. |
| `[vars]` | Your own placeholders: each is a shell command run in the group's folder |
| `[env]` | Environment for the programs |
| `[rules] stdout`, `stderr` | Clean-up before comparing, one rule per line |

Commands can use `{root}`, `{group}` and `{python}`; `[env]` also has `{name}`. Do not put quotes around them in shell commands, that is done for you.

A rule is `s/pattern/replacement/` with a Python pattern and the optional flags `i` and `m`, or one of these names:

| Rule | What it does |
| --- | --- |
| `addresses` | `0x7ffee4b2c9` becomes `0xADDRESS` |
| `progress` | A line redrawn with `\r` keeps its last state |
| `root` | The path of the repo becomes `<repo>/` |
| `sets` | A printed Python set of strings is sorted |

Two complete examples: [C++ exercises under sanitizers](examples/cpp98.cfg) and [Python scripts with figures](examples/python-data.cfg).

`golden.cfg` runs shell commands, like a Makefile. Only run it in a repo you trust.

## Work on it

```sh
make test   # the tool itself
make e2e    # the 14 repos it was made from; needs their Python packages
make lint   # needs uv
```

[Why it works this way](docs/adr/README.md). MIT licence.
