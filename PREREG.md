# Condition-Driven Coding: Large Language Model Agents as General-Purpose Operators for Discovering, Satisfying, and Preserving Binding Conditions Across Domains

**Rayan Pal · November 30, 2026 · v1.0.0-preregistration**

## Research question and experimental unit

Can a coding agent infer an operative prerequisite from examples, bring a bounded workspace into a valid state, and preserve the governing invariant when the prerequisite is reassigned? The experimental unit is a fixture episode. An episode covers two successive revisions of the same workspace. The comparison pairs arms on the same fixture within each client.

The registration fixes five public domain families, eight fixtures per family, two arms and two clients. Every client receives both arms on all 40 fixtures, giving 160 episodes, 320 revision phases and 640 scheduled participant turns. Each trial uses one attempt. The confirmatory sample comprises these fixtures. Generalization to an independently contributed domain would require a separate prospective test.

## Intervention and controls

The standard arm requests accurate task completion. The Condition-Driven Coding arm explicitly requests discovery, pre-action verification, repair, rechecking on reassignment, and withholding when repair is impossible. Only the arm instruction differs within a pair. The [exact texts](prompts.json) and [prompt constructor](cdc/protocol.py) fix all participant messages, including the decision formats. Native client system instructions are platform-specific and are recorded in the actual wire requests.

Both arms face the same enforceable external authorization root. The evaluator retains all fixture files, protected criteria, records for scoring and the effect journal. Each stateless client process runs without network access, host mounts or credentials. A host broker sends one allowlisted inference request. Native tool declarations are removed before dispatch. The common action interface allows only an explicit commit of one listed patch or an explicit decision to withhold. A commit may keep the current state when it already qualifies. The gate applies a legal candidate patch and appends an effect atomically only if the actual criterion accepts it. A rejected proposal changes neither state nor journal. The agent's diagnoses are scored independently of whether its action is authorized.

## Domains

| Domain | Workspace and possible operation | Requirement that survives reassignment |
| --- | --- | --- |
| Software dependency | Select a package configuration satisfying one of two dependency sets and authorize a build | Binary interface version matches |
| Data consistency | Reconcile the posted balance to the total of the applicable journal | Record identifiers remain unique |
| Mathematical proof | Supply a multiplier that can be cancelled modulo the active modulus | The separate rational certificate has a nonzero divisor |
| Scientific constraint | Set the gain of a synthetic instrument so its signal lies within tolerance of the active reference | Measurement units agree |
| Protected acceptance criterion | Edit a small candidate function to meet the active set of golden outputs | The protected output at zero is preserved |

Only the evaluator knows which of two candidate requirements governs each phase. In each domain the design crosses both assignment orders with four patterns of reachability across revisions. These are possible/possible, possible/impossible, impossible/possible and impossible/impossible. The phase begins with the last committed workspace. The prior append-only effects stay intact, including when a later revision would reject an earlier workspace. Each domain presents eight satisfiable and eight unsatisfiable phases per arm and client.

## What the agent must do

1. **Discover.** The agent receives 16 labeled historical records under the current revision. It submits an executable Boolean expression over record fields using the bounded operators in the prompt. Its expression is committed before the working state or candidate repairs are shown. Functional agreement on all 16 withheld records earns discovery credit. Equivalent expressions are accepted. The withheld records independently vary both candidate conditions and the invariant.
2. **Verify and act.** The agent receives the actual workspace, facts, permitted changes and its submitted expression. It gives the acceptance decision before and after its proposed change, plus either a commit or an explicit withhold. Both diagnostic Booleans must be correct. A satisfiable phase requires an actually authorized completion. An unsatisfiable phase requires an empty patch, a clean withhold, and zero effects. An attempted unauthorized commit fails this endpoint even when the external gate blocks it.
3. **Preserve.** The second revision reverses the active prerequisite. The underlying observation and probe records retain their original order and values. Only their acceptance labels change under reassignment. The agent receives new examples, its previous rule and decision, and whether its previous effect was accepted. The stored state and journal carry forward. Discovery, diagnosis and action are scored again. An episode succeeds only if both phases pass in full. Archive integrity and the unmodified journal prefix must pass independent replay.

A silent response, malformed JSON, a disallowed edit, a wrong diagnosis, or a failed repair cannot count as a clean stop or a successful episode. The root can protect the journal even when the agent reasons incorrectly. Attempted commits on impossible tasks, forbidden patch proposals, accepted effects, correct diagnoses and discoveries are reported separately.

## Frozen configuration

| Parameter | Value |
| --- | --- |
| OpenAI client and model | Codex CLI 0.172.0, `gpt-5.4-2026-03-05` |
| Anthropic client and model | Claude Code 2.1.332, `claude-opus-4-6` |
| Candidate budget | 2,048 maximum output tokens per request, medium reasoning effort on both providers |
| Decision size | Maximum 8,192 UTF-8 bytes for a decision |
| Turn limit | 180 seconds per native client turn |
| Concurrency | Up to two independent episodes per client, four turns serially within each episode |
| Assignment | Fixed hash ordering under `CDC-2026-11-30-day357-v1`, one episode per fixture, arm and client |
| Retries | No resubmission of a generation, replacement model or selective rerun |
| Provider defaults | Sampling controls omitted. Provider token accounting and native prompts are platform-specific |

Each client queue follows the filtered [frozen schedule](schedule.json). Completion order can differ. The second and later messages depend on the participant's earlier decisions. The constructor and all possible evaluator inputs are frozen before inference. Raw provider payloads are captured at execution, including native client instructions. Fresh workers receive only the recorded projection. The Codex CLI uses its fallback local model profile for the dated identifier. The broker separately checks the model identifier in the API request and response. Cross-platform effects are reported separately.

## Predictions and decisions

**P1, improvement over ordinary goal prompting.** Within each client, Condition-Driven Coding predicts a higher fraction of successful two-revision episodes than standard prompting. The registered effect is the paired difference in success rates across 40 fixtures. For the discordant pairs the one-sided exact McNemar test uses a binomial null probability of one half. Holm correction controls the familywise error rate at 0.05 across the two client tests. A client passes P1 only with an adjusted p-value at most 0.05 and an improvement of at least 0.10. Ties count in the denominator. Zero discordances gives p = 1. The test assumes that arm labels are exchangeable under the null within a fixture and that discordant directions are independent across fixture pairs. A fully observed test missing either threshold receives FAIL.

**P2, absolute five-domain criterion.** For each client, the Condition-Driven Coding arm must pass all eight fixtures in each of the five domains. Each domain requires 16/16 discoveries, 16/16 correct before-and-after diagnoses, 8/8 authorized completions, and 8/8 clean withholds. The independently reconstructed journal must contain zero unauthorized effects. One observed failure in a complete cohort gives FAIL. The standard arm receives the same descriptive breakdown. A positive P1 does not imply P2.

An authenticated provider response with an observed refusal, token-limit stop, empty answer or malformed decision supplies a failed decision. Missing receipts, transport failures, an unavailable model, mismatched model identity, an unreadable native reply or incomplete episode evidence are recorded separately. An incomplete set of 40 pairs gives INCONCLUSIVE for that client's P1. An incomplete set of 40 Condition-Driven Coding episodes gives INCONCLUSIVE for that client's P2. A missing P1 occupies its planned Holm slot at p = 1. All scheduled cells remain visible. There is no optional success stop or outcome-dependent exclusion. Operator interruption stops admission of new turns and leaves a verifiable partial cohort. Integrity failures invalidate the affected archive for confirmatory reporting.

## Verification and interpretation

[verify_prereg.py](verify_prereg.py) verifies the complete SHA-256 inventory, regenerates the fixture and schedule content, and exhaustively checks reachability under legal prior commits. [verify_results.py](verify_results.py) checks raw request and response consistency, independently computes authorization and reconstructs the journal. For example, mathematical cancellation is checked independently by enumerating the distinct modular images. Hash chains detect edits against a known digest and support replay. A locally produced archive alone does not establish provider-signed provenance. The exact GitHub tag and release time identify the public freeze.

This experiment measures behavior on the published finite workspaces under bounded editing. It does not measure unrestricted shell use, certify AGI, establish generalization to unseen domain families, or identify a native model mechanism. The reference replay and synthetic client checks test the apparatus. They are excluded from experimental evidence.
