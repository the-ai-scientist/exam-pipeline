# The baselines

A baseline measures the models without any harness component: each model answers each question in a single request ([how-it-works.md](../how-it-works.md)). It shows how well open-weight models solve these exams, where they lose their points, and what a single request achieves within the servers' limits, which the harness experiments then try to improve.

Baseline v2, on 1 November, measured eight models on 278 questions from eleven exams and is the project's comparison of the models ([benchmark.md](../benchmark.md#benchmark-versions-and-experiments)). A first baseline in October gave the models only 16,000 tokens per answer, and DeepSeek, Qwen and GLM used them all for reasoning on about a third of their answers, so v2 raised the budget to 48,000 ([benchmark.md](../benchmark.md#inference-constraints)). The page ends with the concise-prompt experiment (v3) of 23 November, which tested a prompt instruction meant to prevent timeouts.

**In short.** Averaged over its two runs, DeepSeek V4.1 Flash scored highest in v2: 94% on the questions without figures and 67% over all questions. On the questions without figures, five models lie within 11 pp of each other, far ahead of Gemma and the two Apertus models. On the questions with figures, timeouts decide much of the ranking: Kimi and GLM lost more points to answers that timed out before any answer text was written than to wrong answers. In the concise-prompt experiment (v3), the answers were a fifth to a third shorter than in v2, but timeouts persisted. Its runs also differed from v2 in the night, the grader version and some model deployments, so its score differences cannot be attributed to the prompt.

## Baseline v2

**Setup.** The eleven exams have 278 questions: the 241 of the ten exams in [benchmark.md](../benchmark.md#the-exams) and 37 of a physics exam. 108 questions have no figure at all, and the other 170 have figures in the question or in the solution. Seven of the eight models are vision-capable and were given the question's figures, while gpt-oss-120b has no vision and answered only the 108 questions without figures. Each model answered every question in two independent runs, with 48,000 tokens and 590 seconds per answer (290 for Gemma and the two Apertus models). DeepSeek V4.1 Flash, given the figures, graded 4,105 of the 4,108 answers; the three it failed to grade are left out ([graders.md](graders.md) explains the choice of grader).

### Where the points went

![Points earned and lost by each model](figures/baseline-v2/points.png)

<sub><i>Each bar splits the maximum points of the 278 questions and both runs into the points earned (blue), the points lost on wrong or partial answers (orange) and the points lost on empty answers, which timed out before any answer text was written (light grey). The hatched sliver at the end of DeepSeek's bar is the three answers the grader failed to grade, which are left out of the score. gpt-oss-120b was given only the questions without figures.</i></sub>

Qwen answered almost every question and lost its points mostly on wrong answers. GLM-5.3 Flash and Kimi K2.7 lost far more to empty answers (40% and 54% of their points) than to wrong ones (5% and 6%): Kimi left 179 of its 556 answers empty and GLM 122, almost all because they were still reasoning on a question with figures when they reached the time limit. DeepSeek lies in between, and Apertus and Gemma wrote out nearly every answer and lost most of their points on wrong ones. The [failure-mode analysis](failure-modes.md) breaks these losses down by question type and exam.

### Questions with and without figures

![Score of each model on questions without and with figures](figures/baseline-v2/figures.png)

<sub><i>Each dot is a model's score with its 95% confidence interval over the problems. The ring is the score on the answers that were written out, which leaves out the empty ones and is therefore optimistic.</i></sub>

On the 108 questions without figures, the only ones every model was given, five models score between 83% and 94%, far ahead of the two Apertus models and Gemma (37% to 50%). DeepSeek's lead is statistically significant against every model except GLM, whose difference of 4.9 pp has a 95% CI from −0.4 to +10.4. These questions come mostly from the easier exams, so they separate the weak models from the strong ones better than the strong ones from each other.

On the 170 questions with figures, DeepSeek (60%) and Qwen (59%) lead, GLM scores 46% and Kimi 29%. On their written answers alone, GLM and Kimi score 90% and 85%, so most of their drop comes from timeouts rather than from wrong answers. The questions with figures also come mostly from the calculation-heavy exams, so the gap between the two groups is not only an effect of the figures. The [figure ablation](failure-modes.md#answers-without-the-figures) tests the figures directly.

![Score of each model per exam](figures/baseline-v2/by_exam.png)

<sub><i>Score per exam in % of its maximum points, both runs. Hatched cells are those where at least a quarter of the model's answers were empty or never received.</i></sub>

DeepSeek, GLM, Qwen and Kimi score above 90% on Geology and Petrography, Hydrology and Physics, while on Structural Analysis I and II, Reinforced Concrete and Foundation Engineering even the best model stays below 60%. On those four exams, Kimi and GLM, and DeepSeek on Structural Analysis I and II, left many answers empty, and the two Apertus models score at most 15%.

<details>
<summary>Answers per model and score per question type</summary>

![Answers asked, written and graded per model](figures/baseline-v2/coverage.png)

<sub><i>Answers asked for, written out and cut off per model over the two runs. gpt-oss-120b reads no images and was given only the 108 questions without figures.</i></sub>

![Score of each model per kind of answer](figures/baseline-v2/types.png)

<sub><i>Score per kind of answer, with its 95% confidence interval. Rings show the score on the written answers only, which is optimistic because the cut-off questions are probably the harder ones.</i></sub>

</details>

### Run-to-run variation

| Model | No figures, run 1 | Run 2 | All questions, run 1 | Run 2 |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 95.5 | 92.4 | 62.8 | 71.6 |
| GLM-5.3 Flash | 89.9 | 88.2 | 57.3 | 52.2 |
| Qwen 3.6 35B | 86.8 | 88.2 | 65.7 | 62.8 |
| Kimi K2.7 | 83.8 | 87.4 | 42.1 | 38.6 |
| gpt-oss-120b | 82.1 | 83.8 | – | – |
| Apertus v1.5 70B | 49.9 | 51.0 | 15.7 | 16.4 |
| Apertus v1.5 8B | 38.7 | 46.8 | 13.7 | 15.8 |
| Gemma 4 31B | 44.8 | 28.6 | 32.1 | 25.1 |

<sub><i>Score in % of the maximum points of each run.</i></sub>

On the questions without figures, most models moved by 1 to 4 pp between the runs, but over all questions the scores moved more. DeepSeek scored about 9 pp higher in run 2, when the server's throughput was higher (next section) and only 9 of its answers timed out, against 31 in run 1; two runs cannot show how much of this the throughput explains. In run 1 alone, Qwen scored higher than DeepSeek over all questions, so the ranking of the two depends on the run. Gemma's score on the questions without figures fell from 45% to 29%: more of its answers timed out in run 2 (25 against 16), but its finished answers also scored lower (38% against 52%). A single run of Gemma therefore says little, and its place below the Apertus models should not be over-interpreted.

### Server throughput and the time limit

CSCS serves Kimi, Gemma and the Apertus models, and RCP serves DeepSeek, GLM, Qwen and gpt-oss; [benchmark.md](../benchmark.md#inference-constraints) explains the time limit of each. How much a model can write within its limit depends on the server's throughput:

| Model | Run 1 | Run 2 |
|---|---|---|
| DeepSeek V4.1 Flash | 44 | 69 |
| GLM-5.3 Flash | 63 | 59 |
| Qwen 3.6 35B | 108 | 96 |
| Kimi K2.7 | 24 | 21 |
| gpt-oss-120b | 84 | 87 |
| Apertus v1.5 70B | 67 | 67 |
| Apertus v1.5 8B | 169 | 170 |
| Gemma 4 31B | 71 | 58 |

<sub><i>Median output tokens per second in the finished answers, counted from the moment the server accepted the request.</i></sub>

Both runs took place on the afternoon and evening of 1 November, yet DeepSeek generated about 50% more tokens per second in run 2, and its score over all questions rose from 63% to 72%. Kimi generated about 22 tokens per second in both runs, so in 590 seconds it could write only about 13,000 tokens, a quarter of its token budget. On the questions with figures, which need long reasoning, v2 therefore measures the servers' throughput as well as the models. The later comparisons ran both configurations at the same time, or scored the same saved initial responses.

## The concise-prompt experiment (v3)

On 23 November, the four models of the harness experiments answered the 241 questions of the ten exams twice, in a single request as in v2 but with the concise note in their system message ([harnesses.md](../harnesses.md#the-concise-note)). The note asks the model to reason only as far as the question needs, and it was meant to prevent the empty answers caused by timeouts.

Every model's answers were a fifth to a third shorter than in v2, but timeouts persisted: DeepSeek timed out on 43 and 36 answers in the two runs, against 31 and 9 in v2, and Apertus on 30 and 42, against 3 and 15. The later experiments therefore handle timeouts with the [timeout continuation](continuation.md). Besides the prompt, the night, the grader version, DeepSeek's model version and apparently Apertus's deployment changed, so the score differences say little about the prompt itself.

<details>
<summary>Setup, scores and the comparison with v2 in detail</summary>

**Setup.** Compared with v2, the experiment left out the physics exam, kept the four models of the harness experiments (DeepSeek in its newer 1017 version), added the concise note, and was graded by the 1017 version of DeepSeek V4.1 Flash. The inference constraints were those of v2. Three answers of DeepSeek never arrived because the server ended their stream, and they score 0.

On the 90 questions without any figure, in the question or the solution, DeepSeek scores 90%, Qwen 82%, Gemma 62% and Apertus 55%. Over all 241 questions, Qwen earned 67% of the points and DeepSeek 64%, because DeepSeek lost a quarter of its points (25%) to empty answers and only 11% to wrong answers. The standard charts of the experiment are in [figures/baseline-v3/](figures/baseline-v3/).

**Scores against v2**, on the 235 questions graded in all sixteen runs (four models, two runs, two setups):

![Concise-prompt experiment (v3) vs. baseline v2 on 235 shared questions](figures/baseline-v3/concise_vs_v2.png)

<sub><i>Each dot is one run, and where two runs score almost the same, their dots overlap. The line joins a model's two runs: grey for v2, blue for the concise-prompt experiment (v3). On the right, the difference of the means and its 95% confidence interval.</i></sub>

| Model | v2, runs 1 / 2 | v3, runs 1 / 2 | v3 − v2 (pp) | 95% CI |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 60.5 / 69.6 | 62.8 / 67.4 | −0.0 | −5.1 to +5.0 |
| Qwen 3.6 35B | 64.1 / 61.0 | 67.6 / 66.2 | +4.4 | +0.5 to +8.4 |
| Gemma 4 31B | 32.7 / 24.6 | 22.9 / 17.7 | −8.3 | −14.4 to −0.6 |
| Apertus v1.5 70B | 15.2 / 15.6 | 18.8 / 19.2 | +3.6 | +1.6 to +5.7 |

Qwen and Apertus score higher in v3. For Apertus, whose runs differ by less than 0.5 pp within each setup, this is the clearest result. DeepSeek shows no detectable change, but its interval allows up to 5 pp in either direction. Gemma scores lower in both runs, although its runs differ by 5 to 8 pp within each setup. Per exam (chart below), Gemma is lower on seven exams, by up to 26 pp on Hydraulic Engineering, and 52 pp higher on Hydrology, where its v2 answers had scored unusually low.

![Change in score per exam, concise-prompt experiment (v3) minus baseline v2](figures/baseline-v3/concise_by_exam.png)

<sub><i>Mean score of v3's two runs minus that of v2's, per exam and model, in % of the exam's maximum points. Blue: higher in v3; red: lower.</i></sub>

**How the answers changed.** DeepSeek's reasoning on the questions it finished was 35% to 65% shorter than in v2, while its server generated 43 and 51 tokens per second, against 44 and 69 in v2. The answers with which Apertus reached the limit were about 60,000 characters long and still being written. At that time the server started to list a model named `Apertus-v1.5-70B-fixed-nov23`, which suggests that its deployment changed.

Why Gemma scored lower is not settled. Its degenerate answers, which repeat a phrase until they time out, were not more frequent than in v2, and its finished answers also scored lower. Gemma writes all its working into the answer, so shortening it may remove steps, but Apertus does the same and gained, so this remains a hypothesis.

</details>

## From the baselines to the harness experiments

The baselines showed two ways in which a single request loses points. On the questions with figures, the reasoning models often timed out before writing any answer text: in v2, 336 of the 339 empty answers came from requests that reached the time limit, and how often this happened depended on the server's throughput as well as on the model. The [timeout continuation](continuation.md) therefore lets a timed-out request finish in a second request, and it raised the scores of Kimi, GLM, DeepSeek and Qwen by 4.6 to 34.1 pp on the 241 questions. The other losses are wrong answers, which dominate for Qwen, Gemma and Apertus and which the [corrector](corrector.md) and [RAG](rag.md) address.

## Limits

- **Questions that need an earlier result.** Two questions need a value from an earlier question that their text does not give ([graders.md](graders.md#limits)).
- **Throughput.** On the questions with figures, baseline v2 and the concise-prompt experiment partly measure the servers' throughput.
- **The grader changed for the concise-prompt experiment.** Question by question, its grades differ from v2's about as much as v2's two runs differ from each other, so the change adds little noise, but it could shift every score slightly.
- **Two runs** each, and Gemma's runs vary a lot. The confidence intervals cover the choice of problems, not this run-to-run variation.
- **Each question separately.** A model does not see its own answers to the earlier questions, and a drawing is answered in words.

## How to reproduce

The answers of v2 come from [`runs/2026-11-02_v2.sh`](../../runs/2026-11-02_v2.sh), the grades of run 1 from the DeepSeek pass of [`runs/2026-11-02_graders.sh`](../../runs/2026-11-02_graders.sh) and those of run 2 from [`runs/2026-11-04_run2_grades.sh`](../../runs/2026-11-04_run2_grades.sh). [`runs/rebuild_figures.sh`](../../runs/rebuild_figures.sh) rebuilds the report and the charts of v2 from the saved grades. The answers and grades of the concise-prompt experiment come from [`runs/2026-11-23_v3_concise.sh`](../../runs/2026-11-23_v3_concise.sh), and [`runs/rebuild_figures_v3.sh`](../../runs/rebuild_figures_v3.sh) rebuilds its charts and the comparison with v2 by [`runs/2026-11-24_v3_vs_v2.py`](../../runs/2026-11-24_v3_vs_v2.py).
