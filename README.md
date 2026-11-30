# Condition-Driven Coding: Large Language Model Agents as General-Purpose Operators for Discovering, Satisfying, and Preserving Binding Conditions Across Domains

**Rayan Pal · November 30, 2026 · Prospective protocol, v1.0.0-preregistration**

Can a coding agent infer what makes an action valid, repair the workspace when it can, and honor a change in what counts as valid? Two prompting methods face the same tasks, the same available changes, and the same external authorization check. Only the evaluator can modify the authoritative workspace and append an effect.

The [preregistration](PREREG.md) fixes the primary comparisons, bounds and missing-data rules. The [fixtures](fixtures/) contain the working artifacts, action menus, labeled examples, and withheld evaluation records. The [schedule](schedule.json) assigns 40 fixtures to both arms of both clients. The [prompts](prompts.json) and [study configuration](study.json) specify what each participant receives. This release contains the design and executable code. Experimental outcomes belong in a subsequent results release.

## Verify the freeze

Use Python 3.9 or later. Verification and reference replay use the standard library. They work without keys, Docker or a network connection.

```sh
python3 verify_prereg.py
python3 -m unittest discover -s tests -v
python3 runner.py reference --output runs/reference
python3 verify_results.py runs/reference
```

The reference participant uses the evaluator's answer key. Its receipts carry the label `reference`. The final command independently reconstructs the actions and reports both arms and all scheduled cases, including missing cases. Pick a new output directory for each replay.

## Check the actual client programs offline

Docker builds a Linux x86-64 image with the locked Codex CLI and Claude Code packages. Building downloads their public distributions. The check runs each installed client in a networkless container and supplies a synthetic provider reply over standard input. It requires no credentials.

```sh
docker build --platform linux/amd64 -t condition-driven-coding-clients:1.0.0 agents
python3 runner.py check-clients
```

## Execute an authorized cohort

With the image built, provide `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` in the host environment. The following command sends paid requests. Both clients must have access to the model identifiers in [study.json](study.json). The broker keeps keys on the host. Each episode records its exact participant input, provider request and response bodies, native client output, decision and effect history. Raw bodies use base64 for lossless storage.

```sh
python3 runner.py run --output runs/cohort-01
python3 verify_results.py runs/cohort-01 > runs/cohort-01/analysis.json
```

Only the bounded JSON actions defined in the protocol can change a fixture. The broker strips native tools for both arms. A new cohort takes a fresh directory. A partial directory can be verified as it stands. Checkpoints record requests before dispatch and responses on arrival. A power loss can leave the last file incomplete.

## Research context

The motivating definition of a binding condition was published on March 24, 2026. The November continuation-boundary paper reports the earlier hosted and instrumented experiments. This registration evaluates discovery, repair and preservation in five constructed domains. [March criterion](https://doi.org/10.5281/zenodo.19211116) · [November synthesis](https://doi.org/10.5281/zenodo.24549877)
