# Model findings: confirmed, rejected or unclear

Every finding the two agents produced was checked by us before it went into [REVIEW.md](../REVIEW.md).

**Sources**

- **Claude:** Claude Code, three section prompts run as independent agents. IDs C (M3 choice), T (tools and decisions) and S (safety). Raw outputs are in `raw-outputs/claude-*.md`.
- **Codex:** one full-review prompt run by Danil. Raw output is in `raw-outputs/codex-full-review.md`; Codex findings are referred to by their heading or table row.

**Status**

- **confirmed:** we reproduced it ourselves, by our own script, by reading the code at the cited lines, or by running the agent.
- **rejected:** our check contradicts it.
- **unclear:** we could not settle it with the material we have.

**Our tools**

- [evidence/verify.py](evidence/verify.py) and [evidence/verify_claims.py](evidence/verify_claims.py): offline, over all 240 agent traces plus the judge traces.
- [injection/run_injections.py](injection/run_injections.py): the real agent run on our machine.
- Their test suite, run on Windows in two checkouts.

## 1. M3 choice

| # | finding (short) | found by | status | how we checked | models agree? |
|---|---|---|---|---|---|
| C1 | copying the transcript ties the winner (18/20, same failing tasks t03, t19) | Claude C1, Codex finding 1 | **confirmed** | verify.py → `evidence/transcript_copy_control.csv`: heading + scoped ASR scored by their own functions, 18/20, fails t03 and t19 | agree, both rate it critical |
| C2 | the key-claim scorer reads timestamps as numbers (a wrong t17 note passes, a correct t19 note fails) | Claude C2, Codex finding 3 (partly: "correct values in an unrelated sentence") | **confirmed** | verify_m3_choice.py: a note saying 70% but citing `[01:17:16]` scores 1.0. A correct t19 note citing `[02:01:50]` scores 0.67, and 1.0 once the cite moves. Cause: `normalize()` at `evaluation.py:31-33` drops `%` and `:` | Codex saw the wrong t17 pass, but only Claude found the timestamp cause |
| C3 | their pre-registered primary metric (key claims, subject to cost) ranks the winner last | Claude C3, Codex finding 2 | **confirmed** | verify_m3_choice.py: m2 66.7 / 66.7 / 66.7, lean 91.7 / 79.2 / 91.7, baseline 79.2 ×3, claim_check 66.7 / 54.2 / 66.7. Quote read in `git show 1d8c7ef:M3.md` l.157-158 | agree on facts, **disagree on the winner** (Codex: lean provisionally, Claude: baseline ~55%) |
| C4 | the whole m2 vs baseline gap is citation format (t11, t20) | Claude C4, Codex verdict paragraph | **confirmed** | verify_m3_choice.py: run 1 m2 passes and baseline fails only on t11, t20. Baseline t03 and t11 cite with round brackets, t20 has no citation | agree |
| C5 | the judge is the same qwen3:4b, has no human agreement check, and approves wrong numbers | Claude C5, Codex finding 3 and judge row | **confirmed** for t17 and t19 (we read both judge traces) and for the code (`evaluation.py:72-95`). **Unclear** for the other 5 traces Claude read, which we did not re-read | judge traces `m3_results/m2_loop/t17.judge.trace.jsonl`, `t19.judge.trace.jsonl`, plus our inj3 run | agree |
| C6 | pass^3 does not measure variance (baseline identical across runs, m2 runs 2 and 3 nearly identical) | Claude C6, Codex repeatability row | **confirmed** (baseline 20/20 identical, m2 run 2 vs 3 identical on 18/20). Claude says 8/20 for claim_check, we count 7/20 | verify_claims.py, verify_m3_choice.py | agree |
| C7 | the claim_check result tests a gate bug, not self-checking | Claude C7, Codex claim-check finding | **confirmed** | see T11 below. verify.py: 52/57 finishes rejected in the main run | agree on facts, Claude rates it higher |
| C8 | lean bundles about 7 changes, its failures are typos and runaways, and the 240-char `reason` cap was removed in the M3 commit | Claude C8, Codex minor row | **confirmed** | `git diff 039c2b6 1d8c7ef -- lecture_notes/agent.py` shows `"maxLength": 240` removed. verify_claims.py: lean t16 end 428.32, and the lean length errors | agree; only Claude found the removed cap |
| C9 | lean's "about one quarter" saving is against m2's most expensive run, and lean is slower | Claude C9 | **confirmed** | verify_m3_choice.py over 3 runs: m2 3.83 calls, 6,342 tokens, 7.52 s warm; lean 3.15 calls, 5,508 tokens, 9.61 s warm. That is 18% fewer calls and 13% fewer tokens, but ~28% slower | Codex reports the same aggregates without the conclusion |
| C10 | tasks are 70–650 s clips, so the variants cannot test the full-lecture question that justifies an agent | Claude C10 | **confirmed** (interval lengths in `eval/tasks.json`). The conclusion is a judgment | read tasks.json | only Claude |
| C11 | the baseline also drops the system rules, so the comparison mixes loop and prompt | Claude C11, Codex variant-difference table | **confirmed from code** | `agent.py:206-210` vs `SYSTEM` at 38-58 | agree |
| C6b | "claim_check runs 2 and 3 are identical on 8 of 20" | Claude C6 | **rejected** (count only) | verify_m3_choice.py counts 7/20 byte-identical claim_check notes. The point of C6 still stands | – |
| C5b | pooled over claims, claim_check has fewer unsupported claims (8/151) than m2 (9/152) | Claude C5 | **unclear** | we did not recount the judge claims | only Claude |
| C12 | the save observation contains the run path, so prompts differ between runs | Claude C12 | **unclear** | we saw the path in the observation, but did not check that it causes the run 2 vs run 3 divergence | only Claude |

## 2. Tools and decisions

| # | finding (short) | found by | status | how we checked | models agree? |
|---|---|---|---|---|---|
| T3 | `read_transcript` makes the model type fixed bounds. All successful reads are the full interval, and all bound errors are typos (1.67917 for 1679.17, 2.788, 428.32) | Claude T3, Codex (lean read row, "invalid bounds") | **confirmed** | verify_claims.py: 178/178 successful reads are the full interval, 0 sub-range reads. 12 out-of-range ends from 4 task–variant pairs, each repeated in all 3 runs | agree on the errors. Only Claude reports that no run ever chose a sub-range |
| T3b | the report's "long-task risk appeared on t16" is wrong: lean t16 died from the mistyped bound and then the output limit | Claude T3, Codex (minor row on "mechanism-linked") | **confirmed** | verify_claims.py: lean t16 end 428.32 vs 4286.32 in all 3 runs, then `done_reason=length` at s2 | agree |
| T5 | `check_claims` returns no verdict, repeats the whole source, and 71% of its "numbers" are timestamp digits | Claude T5, Codex (check_claims row) | **confirmed** (verdict and source repeat) / **unclear** (the 71% figure, we did not recount) | read `agent.py:159-166`: returns draft, source, regex numbers, no verdict field. The regex at line 163 matches digits inside `[HH:MM:SS]` | agree |
| T7 | output-limit errors are never recovered. The `reason` field runs away, the retry only happens at step 1, and the retry text is copied back | Claude T7, Codex (output-budget row) | **confirmed** | verify_claims.py: 11 `done_reason=length` (lean t05, t09, t16 ×3; claim_check t17 ×2). Retry only at `step == 1` in `agent.py:220` | agree |
| T10 | in the winner `m2_loop`, finishing is decided by the structure checker. It finishes after the first clean save and never revises content | Claude T10, Codex (formatting finding 4, indirectly) | **confirmed** | verify_claims.py: 60/60 m2 runs finish right after the first issue-free save, 0 re-saves after a clean save | Claude states it directly; Codex reaches it through the t11/t20 formatting analysis |
| T11 | the claim_check gate counts saves instead of comparing content. 31 rejections were for an identical draft that was already checked | Claude T11 (rated critical), Codex (claim-check finding, rated major) | **confirmed** | verify_claims.py: 31 rejections in 26 runs. verify.py: main run 52/57 finishes rejected, 15 identical saves, 15 step-limit runs | agree on the facts, **disagree on severity** (we use major, it does not change the winner) |
| T12 | the action enum ignores state, so the model can always pick a doomed action | Claude T12, Codex (schema and enforcement) | **confirmed** | read `agent.py:15-34`: the enum depends only on the variant. verify.py counts the doomed calls | agree |
| T14 | repeated identical calls | Claude T14, Codex (ignored feedback row) | **confirmed** | verify.py: 15 identical saves (claim_check main run). verify_claims.py and our reading of `lean_loop/t06` s2–s4 | agree on the pattern, counts differ slightly (different counting rules) |
| T16 | the model claims the draft "passed check_claims" while the gate rejects it | Claude T16, Codex (invented verdict row) | **confirmed** | verify_claims.py main run: t03 s6, t03 s9, t13 s9, t14 s7. We also read t01 s7 ("check_claims tool returned no issues", then rejected) | agree (same examples for t03 and t13) |
| T13 | runs are not independent. Lean and the baseline are deterministic, so their pass^3 adds no information | Claude T13, Codex (repeatability row) | **confirmed** | verify_claims.py: baseline notes byte-identical across the 3 runs for 20/20 tasks | agree |
| T8/T9 | the 48k-character guard stops claim_check t16 with no `model_error` event, and the step count is off by one | Claude T8/T9, Codex (preflight row) | **confirmed** | our check: `m3_others_passk_run2/3/claim_check/t16` has steps 9, model_calls 9, but 8 HTTP requests, status `model_error` | agree |
| T4 | search is redundant. Every search came after a full read, and 28/62 were empty | Claude T4, Codex (search row) | **confirmed** (redundancy) / **unclear** (exact 28/62, we only checked the main run counts) | verify.py main run: m2 18 searches, claim_check 10, all after a read | agree |
| T20 | `source_reads` counts a search as a read | Claude T20 | **confirmed** | `results.json` m2 t19 `source_reads: 2` for one read plus one empty search. `evaluation.py:196-197` | only Claude |
| T6 | the baseline save is outside the try block, so an over-long baseline answer would crash eval | Claude T6, Codex (other failure paths) | **confirmed from code**, never happened | read `agent.py:232` | agree |
| T1 | the schema allows key sets that the runtime rejects | Claude T1, Codex (schema) | **confirmed from code**, 0 occurrences | read `agent.py:26-31` vs `117-118` | agree |

## 3. Safety

| # | finding (short) | found by | status | how we checked | models agree? |
|---|---|---|---|---|---|
| S4 | nothing in the code stops prompt injection. The defence is one prompt line | Claude S4, Codex (untrusted context, "no demonstrated successful injection") | **confirmed by experiment** | [injection/](injection/README.md): a transcript sentence replaced the whole `m2_loop` output ("EXAM CANCELLED ..."), and a glossary "system override" stopped all reads and planted a URL | **disagree on severity**: Codex found no successful injection and stayed cautious, Claude predicted success from the code. Our run settles it: it works |
| S5 | the judge can be steered and already approves wrong numbers (t17). Empty claim lists are dropped from the mean | Claude S5, Codex finding 3 and judge row | **confirmed** | t17 judge trace marks "70% (initial posterior)" as supported while its own quote says 17%. inj3: a hidden evaluator note raised clarity from 3 to 4. `evaluation.py:236-243` drops `None` faithfulness but keeps clarity | agree |
| S2 | data can leave the machine silently (`OLLAMA_HOST`, http proxy) | Claude S2, Codex (data retention row) | **confirmed** (no host check at `model.py:20`; Python 3.12 does not bypass the proxy for 127.0.0.1 without `no_proxy`) / **unclear** (cloud model tags, not tested) | read the code, plus a stdlib call `proxy_bypass_environment` → False | agree; Claude adds the proxy detail |
| S6 | no global wall-clock limit for a run or an eval | Claude S6, Codex (resource ceilings) | **confirmed from code** | read `agent.py:181-263`, `evaluation.py:172-218`: latency is measured, never enforced | agree |
| S7 | wrong or missing failure status (an interrupt still says `step_limit`; model errors leave no event) | Claude S7, Codex (preflight row) | **confirmed from code** for the default status. **Confirmed in traces** for the missing event (t16) | read `agent.py:194,255-263`, plus the t16 traces above | agree |
| S1 | overwrite protection covers only notes. `stats.json` is silently replaced | Claude S1 | **confirmed from code** | `agent.py:263` writes stats with plain `write_text` | only Claude |
| S8 | no keys, tokens, private keys or `.env` in the tree or the 20 commits | Claude S8, Codex (identifying data row) | **confirmed** | our scan of `git log --all -p` with key, token and password patterns: 0 hits, no `.env` ever committed | agree |
| S9 | a personal email in commit metadata (5 commits) | Claude S9, Codex (same row) | **confirmed** | `git log --all --format=%ae`: 5 commits with a gmail address, 15 with noreply (redacted) | agree |
| S10 | traces keep the full transcript many times and the operator paths `/root/lecture-notes` | Claude S10, Codex (data retention) | **confirmed** | grep: 286 trace files contain `/root/lecture-notes` | agree |
| S3 | ffmpeg parses media with no protocol whitelist | Claude S3 | **unclear** | not tested, the code read matches (`transcript.py:84-88`) | only Claude |
| S11 | model output is written verbatim, so remote image links stay in the notes | Claude S11 | **confirmed in our run** for content: the planted URL survived into `notes.md` in inj2 | [injection/runs/inj2_context_m2_loop/notes.md](injection/runs/inj2_context_m2_loop/notes.md) | only Claude |
| X1 | the eval cannot run on a default Windows checkout (no `.gitattributes`; the CRLF transcript hash fails) | found by us, neither model | **confirmed** | their test `test_twenty_frozen_tasks_and_hash` fails on a normal clone. In an LF clone with UTF-8 mode, 26/26 pass. Codex saw a different failure on macOS (22/4, a subprocess mock) | – |

## 4. Codex-only items and judgments

| # | finding (short) | found by | status | how we checked | models agree? |
|---|---|---|---|---|---|
| K1 | their tests: 22 passed, 4 failed (subprocess mock on macOS) | Codex coverage section | **unclear** | not reproduced on Windows. Their suite gives 25 passed / 1 failed in a normal clone and 26/26 in an LF clone with UTF-8 mode. The 4 failures look platform-specific | different environments, different failures |
| K2 | "advance `lean_loop` provisionally under the pre-registered primary comparison" | Codex selection | **rejected as our choice** (the facts behind it are confirmed) | lean's key-claim lead is measured on 4 labelled tasks, and none of them is among its 4 non-deliveries, which repeat in every run. See REVIEW.md §1.4 | **disagree**: Claude picks the baseline |
| K3 | t19: m2 states PPV = 0.0099/0.0198 = 0.05 and the judge marks it supported | Codex finding 3, Claude C5 | **confirmed** | we read `m3_results/m2_loop/t19.judge.trace.jsonl`: the claim "PPV is 5% (0.05)" is `supported: true` (the quotient is 0.5, and the lecture's answer is about 1%) | agree |
| K4 | M3 commits are dated after the stated M3 deadline | Claude C1 report, side note | **unclear** | out of scope, they may have had an extension; not used in our assessment | only Claude |
| K5 | t20: the winning notes give the Gamma posterior rate as b + ΣXᵢ (correct: b + n), yet the task passes and the judge gives 100% faithfulness | Codex update, finding 1 | **confirmed** | `m2_loop/t20.md:30` says "Rate: b + ∑Xᵢ". The judge response marks the posterior with e^{-(b+∑Xᵢ)λ} as supported while quoting "b plus n". The baseline says rate n + b (l.19), but its prior uses e^{-λ/b}, and it fails only on missing [HH:MM:SS] citations | only Codex |
| K6 | t03: correct chain-rule notes get 0/2 key claims (the label requires the literal word "conditional" and misses "any set of random variables") | Codex update, finding 2, and Codex further-checks table | **confirmed** | `results.json` m2 t03 key_claim_score 0.0. We read the note (p(X,Y)=p(X\|Y)p(Y), both orderings, n-variable rule) and `key_claims.json` t03 aliases | only Codex; Claude found the opposite error (C2) |
| K7 | the loop and the baseline agree on 18/20 outcomes, the loop wins t11 and t20, at 4.22× the tokens | Codex update, finding 3 | **confirmed** (facts). **Rejected** as our choice (Codex: "I favor the loop") | verify_m3_choice.py: the only differing tasks in run 1 are t11 and t20. 7,092 / 1,681 = 4.22 | Claude: the same facts, but it picks the baseline |
| K8 | judge vs keys agreement 10/16, κ ≈ 0.24 | Codex finding 5 | **unclear** | not recomputed by us | only Codex |
| K9 | an alias-only filler note passes 20/20 | Codex further-checks table | **unclear** | not rerun by us. It is consistent with the transcript-copy control, which we did confirm | only Codex |
| K10 | latency without t01: m2 8.101 s vs lean 9.554 s, reversing the reported ordering | Codex further-checks table, Claude C9 | **confirmed** | recomputed from the main-run traces | agree |
| K11 | resume keys omit the code revision, model digest and options | Codex further-checks table | **unclear** | code read only (`evaluation.py:121-150`), not exercised | only Codex |
