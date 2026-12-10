# The baselines

A baseline is the benchmark without any harness: each model answers each part in one request ([how-it-works.md](../how-it-works.md)). This page reports two of them. Baseline v2, on 1 November, measured eight models on the eleven exams of the question database, and it is our comparison of the models. Baseline v3, on 23 November, measured the four models we kept for the harness work on ten exams with the concise note, an attempt to prevent the empty answers within a single request. A first baseline in October gave the models only 16,000 tokens per answer and is kept in the [archive](../archive/baseline-v1.md).

**In short.** In v2, DeepSeek V4.1 Flash earned the most points: 94% on the parts without figures and 67% over all parts. On the parts without figures five models lie within 11 points of each other, far ahead of Gemma and the two Apertus models. On the parts with figures the time limit decides much of the ranking, since Kimi and GLM lost more points to answers cut off before anything was written than to wrong answers. In v3 the concise note made the answers a fifth to a third shorter but did not make these cut-offs rarer. It raised Qwen's score by 4.4 points and Apertus's by 3.6, left DeepSeek's unchanged and lowered Gemma's by 8.3.

## Baseline v2

The eleven exams (dataset commit `f02fc50`) have 278 parts: the ten exams of [benchmark.md](../benchmark.md#the-exams) and a physics exam with 37 parts. 108 parts have no figure at all, and the other 170 have figures in the question or in the solution. Seven of the eight models read images and were shown the question's figures, while gpt-oss-120b reads no images and answered only the 108 parts without figures. Each model answered every part twice, with 48,000 tokens and 590 seconds per answer (290 for Gemma and the two Apertus models). DeepSeek V4.1 Flash, shown the figures of the question and of the solution, graded 4,105 of the 4,108 answers, and the three it failed on are left out ([graders.md](graders.md) explains the choice of grader).

### Where the points went

![Points earned and lost by each model](figures/baseline-v2/points.png)

<sub><i>Each bar splits the maximum points of the 278 parts and both runs into the points earned (blue), the points lost on wrong or partial answers (orange) and the points lost on answers cut off before anything was written (light grey). The hatched sliver at the end of DeepSeek's bar is the three answers the grader failed on, which are left out of the score, and every answer was received. gpt-oss-120b was given only the parts without figures.</i></sub>

DeepSeek earned 67% of the points and Qwen 64%. Qwen answered almost every part and lost 35% on wrong answers, while DeepSeek lost 21% on wrong answers and 12% on empty ones. GLM-5.3 Flash and Kimi K2.7 lost far more to empty answers (40% and 54%) than to wrong ones (5% and 6%). Kimi left 179 of its 556 answers empty and GLM 122, almost all because they were still reasoning on a part with figures when the time limit stopped them. Apertus and Gemma wrote out nearly every answer and lost most of their points on wrong ones.

### Parts with and without figures

![Score of each model on parts without and with figures](figures/baseline-v2/figures.png)

<sub><i>Each dot is a model's score with its 95% interval over the problems. The ring is the score on the answers that were written out, which leaves out the empty ones and is therefore optimistic.</i></sub>

On the 108 parts without figures, the only parts every model was given, DeepSeek scores 94%, GLM 89%, Qwen 88%, Kimi 86% and gpt-oss-120b 83%, far ahead of Apertus v1.5 70B (50%), Apertus v1.5 8B (43%) and Gemma 4 31B (37%). In the paired bootstrap DeepSeek is ahead of every model except GLM, whose difference of 4.9 points has an interval from −0.4 to +10.4. These parts come mostly from the easier exams, so they separate the weak models from the strong ones better than the strong ones from each other.

On the 170 parts with figures, DeepSeek (60%) and Qwen (59%) lead, GLM scores 46% and Kimi 29%. On their written answers alone, GLM and Kimi score 90% and 85%, so most of their drop comes from the time limit rather than from wrong answers. The parts with figures also come mostly from the calculation-heavy exams, so the gap is not only an effect of the figures.

![Score of each model per exam](figures/baseline-v2/by_exam.png)

<sub><i>Score per exam in % of its maximum points, both runs. Hatched cells are those where at least a quarter of the model's answers were empty.</i></sub>

DeepSeek, GLM, Qwen and Kimi score above 90% on Geologie und Petrographie, Hydrology and physics, while on Baustatik I and II, Stahlbeton and Grundbau even the best model stays below 60%. On those four exams Kimi and GLM, and DeepSeek on Baustatik I and II, left many answers empty, and the two Apertus models score at most 15%. Two more charts give the answers per model ([coverage](figures/baseline-v2/coverage.png)) and the score per kind of answer ([types](figures/baseline-v2/types.png)).

### Run to run

| Model | No figures, run 1 | Run 2 | All parts, run 1 | Run 2 |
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

On the parts without figures most models moved by 1 to 4 points between the runs, but over all parts the scores moved more. DeepSeek scored 9 points more in run 2, where 9 of its answers reached the time limit against 31 in run 1, because its server answered faster (next section). Gemma's score on the parts without figures fell from 45% to 29%. More of its answers to these parts were cut off at the time limit in run 2 (25 against 16), but its finished answers also scored lower (38% against 52%), which the speed does not explain. A single run of Gemma therefore says little, and its place below the Apertus models should not be over-read.

### The time limit depends on the server

CSCS, which runs Kimi, Gemma and the Apertus models, ends every request after ten minutes (five for Gemma and Apertus 70B) and keeps none of its text, so the pipeline cuts the answer off just before and keeps what was written. RCP, which runs DeepSeek, GLM, Qwen and gpt-oss, has no limit of its own, and the 590 seconds there are ours. How much a model can write in that time depends on how busy its server is:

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

<sub><i>Median tokens written per second in the finished answers, counted from the moment the server accepted the request.</i></sub>

Both runs took place on the afternoon and evening of 1 November, yet DeepSeek wrote about 50% faster in run 2, and its score over all parts rose from 63% to 72%. Kimi wrote about 22 tokens per second in both runs, so in 590 seconds it could write only about 13,000 tokens, a quarter of its token budget. On the parts with figures, which need long reasoning, v2 therefore measures the speed of the servers as well as the models. This led to the continuation ([continuation.md](continuation.md)) and to running the two arms of every later comparison at the same time.

## Baseline v3: the concise note

Baseline v3 changed four things. It left out the physics exam, since it is not specific to civil engineering, which leaves the 241 parts of [benchmark.md](../benchmark.md#the-exams). It kept the four models of the harness work, all shown the question's figures, with DeepSeek in its newer 1017 version. It added the concise note to the system message ([harnesses.md](../harnesses.md#the-concise-note)), which asks the model to reason only as far as the question needs. And it was graded by DeepSeek V4.1 Flash 1017, with v2's grader prompt. The limits were those of v2, and each model answered every part twice on 23 November. Three answers of DeepSeek never arrived, because the server ended their stream in the middle of the reasoning three times each, and they count 0.

On the 90 parts without any figure, in the question or the solution, DeepSeek scores 90%, Qwen 82%, Gemma 62% and Apertus 55%. Over all 241 parts Qwen earned 67% of the points and DeepSeek 64%, because DeepSeek lost a quarter of its points (25%) to answers cut off before anything was written and only 11% to wrong answers. The usual charts of v3 are in [figures/baseline-v3/](figures/baseline-v3/).

### Against v2

![Score with the concise note (v3) and without it (v2)](figures/baseline-v3/concise_vs_v2.png)

<sub><i>Each dot is one run, and where two runs score almost the same their dots overlap. The line joins a model's two runs: grey for v2, blue for v3 with the concise note. On the right, the difference of the means and its 95% interval. The 235 parts graded in all sixteen runs.</i></sub>

| Model | v2, runs 1 / 2 | v3, runs 1 / 2 | v3 − v2 | 95% interval |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 60.5 / 69.6 | 62.8 / 67.4 | −0.0 | −5.1 to +5.0 |
| Qwen 3.6 35B | 64.1 / 61.0 | 67.6 / 66.2 | +4.4 | +0.5 to +8.4 |
| Gemma 4 31B | 32.7 / 24.6 | 22.9 / 17.7 | −8.3 | −14.4 to −0.6 |
| Apertus v1.5 70B | 15.2 / 15.6 | 18.8 / 19.2 | +3.6 | +1.6 to +5.7 |

Qwen and Apertus score more with the concise note, and for Apertus this is the clearest result, since its runs differ by less than half a point within each baseline and by 3.6 points between them. DeepSeek is unchanged: both runs of v3 lie between the two runs of v2, which differ by 9 points. Gemma scores less, and both runs of v3 are below both runs of v2, though its runs differ by 5 to 8 points within each baseline. Per exam ([chart](figures/baseline-v3/concise_by_exam.png)), Gemma is lower on seven exams, by up to 26 points on Wasserbau, and 52 points higher on Hydrology, where its v2 answers had scored unusually low.

### What the concise note changed in the answers

| Model | Answer characters, v2 | v3 | Completion tokens, v2 | v3 | Cut off at the time limit, v2 | v3 |
|---|---|---|---|---|---|---|
| DeepSeek | 1,023 / 982 | 777 / 815 | 4,269 / 6,508 | 2,746 / 2,308 | 31 / 9 | 43 / 36 |
| Qwen | 2,428 / 2,430 | 1,875 / 1,943 | 8,612 / 8,190 | 7,277 / 8,402 | 0 / 2 | 1 / 7 |
| Gemma | 2,917 / 3,428 | 2,274 / 2,362 | 1,020 / 1,219 | 830 / 850 | 9 / 31 | 23 / 23 |
| Apertus | 2,130 / 2,131 | 1,756 / 1,499 | 704 / 546 | 464 / 404 | 3 / 15 | 30 / 42 |

<sub><i>Per run, on the 241 parts: the median length of the finished answers, their median completion tokens (reasoning included), and the number of answers cut off at the time limit.</i></sub>

Every model wrote answers a fifth to a third shorter, and DeepSeek reasoned 35% to 65% less on the parts it finished. On the hardest parts, though, DeepSeek still reasoned until the limit, and more often than in v2, because its server was slower than in v2's run 2 (43 and 51 tokens per second against 44 and 69). Apertus reached the limit far more often, 30 and 42 times against 3 and 15, with answers of about 60,000 characters that it was still writing. The server started to list a model named `Apertus-v1.5-70B-fixed-nov23` at that time, which suggests that its deployment changed. The concise note therefore helped the models that lost points on long answers more than it cut the time-outs it was written for, and the later experiments use the continuation instead.

Why Gemma did worse is not settled. Its answers that repeat a phrase until they are cut off were not more frequent than in v2, and its finished answers also scored lower. Gemma has no separate reasoning, so all its working is in the answer and shortening it may remove steps, but Apertus has no separate reasoning either and gained, so this remains a hypothesis.

## Limits

- **Drafts.** The problems are not reviewed yet, and two parts need a value from an earlier part that their text does not give ([graders.md](graders.md#limits)).
- **The time limit depends on the server.** On the parts with figures both baselines partly measure how busy the servers were.
- **The grader changed between v2 and v3.** Part by part, v3's grades differ from v2's about as much as v2's two runs differ from each other, so the change adds little noise, but it could shift every score a little. DeepSeek also changed version between the two baselines.
- **Two runs** for each baseline, and Gemma's runs vary a lot.
- **Each part on its own.** A model does not see its own answers to the earlier parts, and a drawing is answered in words.

## How to reproduce

The answers of v2 come from [`runs/2026-11-02_v2.sh`](../../runs/2026-11-02_v2.sh), the grades of run 1 from the DeepSeek pass of [`runs/2026-11-02_graders.sh`](../../runs/2026-11-02_graders.sh) and those of run 2 from [`runs/2026-11-04_run2_grades.sh`](../../runs/2026-11-04_run2_grades.sh). [`runs/rebuild_figures.sh`](../../runs/rebuild_figures.sh) rebuilds the report and the charts of v2 from the saved grades. The answers and grades of v3 come from [`runs/2026-11-23_v3_concise.sh`](../../runs/2026-11-23_v3_concise.sh), and [`runs/rebuild_figures_v3.sh`](../../runs/rebuild_figures_v3.sh) rebuilds its charts and the comparison with v2 by [`runs/2026-11-24_v3_vs_v2.py`](../../runs/2026-11-24_v3_vs_v2.py). The full reports of [v2](../archive/baseline-v2.md) and [v3](../archive/baseline-v3.md) are in the archive.
