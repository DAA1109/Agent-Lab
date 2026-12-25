# Help texts of the agent CLIs

Regression fixtures for the way xagent reads `--help` (Stage B3 of xagent 0.12.0, D171). They contain no personal or
machine-specific information.

| File | Command | Stream | Kind |
|---|---|---|---|
| `agy-1.6.2-help-synthetic.txt` | `agy --help`, Antigravity CLI 1.6.2 | stderr | **Synthetic:** the observed interface, with descriptions written for this project |
| `codex-0.178.0-exec-help.txt` | `codex exec --help`, Codex CLI 0.178.0 | stdout | Recorded, unmodified |
| `codex-0.178.0-exec-resume-help.txt` | `codex exec resume --help`, Codex CLI 0.178.0 | stdout | Recorded, unmodified |

Do not edit them: a newer layout is a new file, kept beside these.

## The synthetic help of agy

It was derived on 2026-12-25 from the help that the real CLI printed on 2026-12-23 (1.6.1 and 1.6.2 printed the same).
The stand-in for agy, [fake_agy.py](../../fakes/fake_agy.py), prints the same text (D216).

- **As observed:** the usage line; the options and subcommands, in their order; their values and defaults; the headings,
  blank lines, indentation and columns; and which other options a description mentions. The last point matters because
  an option that is only mentioned must not count as declared.
- **Written for this project:** every description. What agy itself says about an option is shown by `agy --help`.

The recording is in the maintainer's private evidence and does not belong in the repository. For a newer layout, derive a
new file in the same way.

## Origin and licence

- **Codex CLI:** the two `codex-0.178.0-…-help.txt` files are unmodified output of
  [OpenAI Codex](https://github.com/openai/codex), release `rust-v0.178.0`, which is under the Apache License 2.0.
  PaperCopter's MIT License does not cover them. Their licence and notice are beside them:
  [codex-LICENSE.txt](codex-LICENSE.txt) and [codex-NOTICE.txt](codex-NOTICE.txt). The stand-in for Codex,
  [fake_codex.py](../../fakes/fake_codex.py), repeats some of the lines.
- **Antigravity CLI:** the synthetic file and the stand-in contain none of Google's descriptions. The names of the
  options, subcommands and values are those of its interface.
