# The benchmark

This page describes what the benchmark measures and the choices behind it: the exams, the benchmark versions and experiments, the models, the inference constraints, the grader, the statistics, the rules on data and the limits. [how-it-works.md](how-it-works.md) shows the files of each step on an example, and the [results pages](#benchmark-versions-and-experiments) report the experiments.

## The exams

The benchmark uses past written exams of D-BAUG, ETH Zurich's Department of Civil, Environmental and Geomatic Engineering. Each exam was converted, together with its official solution, into the JSON format of the question database ([`problemdb/`](../problemdb/README.md)). An exam consists of problems, and a problem of one or more questions (called parts in the database). Every question has a rubric of criteria with the points each criterion can earn. The benchmark has the ten exams below; baselines v1 and v2 also included a physics exam ([benchmark versions](#benchmark-versions-and-experiments)).

| Exam | Language | Problems | Questions | Points | Calculations | Explanations | Choices | Drawings | Figure in the question |
|---|---|---|---|---|---|---|---|---|---|
| Structural Analysis I (*Baustatik I*), autumn 2022 | de | 3 | 12 | 60 | 11 | 1 | 0 | 0 | 12 |
| Structural Analysis II (*Baustatik II*), spring 2026 | de | 3 | 23 | 130 | 19 | 0 | 0 | 4 | 23 |
| Geodetic Metrology (*Geodätische Messtechnik*), autumn 2015 | de | 5 | 11 | 46 | 9 | 2 | 0 | 0 | 7 |
| Geology and Petrography (*Geologie und Petrographie*), spring 2016 | de | 22 | 34 | 43.5 | 0 | 27 | 3 | 4 | 12 |
| Foundation Engineering (*Grundbau*), autumn 2022 | de | 4 | 24 | 94 | 19 | 0 | 5 | 0 | 24 |
| Hydraulics I (*Hydraulik I*), spring 2022 | de | 5 | 27 | 150 | 21 | 2 | 0 | 4 | 27 |
| Hydrology, autumn 2019 | en | 18 | 38 | 62 | 6 | 17 | 13 | 2 | 0 |
| Reinforced Concrete I and II (*Stahlbeton I und II*), practice exam 5 | de | 4 | 16 | 103 | 16 | 0 | 0 | 0 | 16 |
| Transport Planning (*Verkehrsplanung, Verkehr I*), spring 2020 | de | 5 | 31 | 60 | 11 | 18 | 0 | 2 | 6 |
| Hydraulic Engineering (*Wasserbau*), autumn 2024 | de | 17 | 25 | 84 | 11 | 10 | 1 | 3 | 19 |
| **All ten exams** | | **86** | **241** | **832.5** | **123** | **77** | **22** | **19** | **146** |

<sub><i>The German course names are in brackets. A question that asks for several things counts as a calculation if one of them is a calculation, and otherwise as a drawing if one of them is a drawing. Choices are multiple-choice and true/false questions.</i></sub>

Structural Analysis, Foundation Engineering, Hydraulics and Reinforced Concrete consist almost entirely of calculations on a figure, with few problems of many questions each. Geology, Hydrology and Transport Planning have many short explanation and choice questions.

The models answer each question separately, with the exam's instructions and the problem's introduction but without their own answers to the earlier questions of the problem. A drawing is described in words, and the grader compares the description with the solution's figure.

## Benchmark versions and experiments

Baseline v2 increased the inference budget and changed the grader compared to v1. The concise-prompt experiment (v3) dropped the physics exam, which is not specific to civil engineering, leaving 241 questions across 10 exams. The table lists the main experiments, then the smaller pilots and checks. The last column shows the reference used for each comparison.

| Experiment | Date (2026) | Questions | Models | Runs | Setup | Compared with |
|---|---|---|---|---|---|---|
| Baseline v1 | 23–24 Oct | 278 across 11 exams | 8 | 2 | a single request, 16,000 tokens, graded by Nemotron 3 Super. Replaced by v2, scores not published | – |
| [Baseline v2](results/baseline.md#baseline-v2) | 1 Nov | 278 across 11 exams | 8 | 2 | a single request, 48,000 tokens | – |
| [Continuation](results/continuation.md) | 14 Nov | 278 overall, 241 without physics | 6 | 1 or 2, depending on the model | a single request, continued once if it timed out | the same initial responses without the continuation |
| [Concise-prompt experiment (v3)](results/baseline.md#the-concise-prompt-experiment-v3) | 23 Nov | 241 across 10 exams | 4 | 2 | a single request with the [concise note](harnesses.md#the-concise-note) | baseline v2 on 235 shared graded questions, with several other settings also changed |
| [Corrector, first run](results/corrector.md#the-first-run-in-november) | 24 Nov | 241 across 10 exams | 4 | 2 | the corrector with the concise note, without the continuation | the concise-prompt experiment of the night before, on 235 shared graded questions |
| [RAG](results/rag.md) | 27–29 Nov | 241 across 10 exams | 4 | 5 | the continuation, with five passages of course material in each request | the continuation alone, run at the same time; initial responses generated separately |
| [Corrector](results/corrector.md) | 8–9 Dec | 241 across 10 exams | 4 | 3 | the continuation and the corrector | the continuation alone, run at the same time; initial responses generated separately |
| [Combined](results/combined.md) | 27 Nov – 9 Dec | 241 across 10 exams | 4 | 3 (runs 1–3 of RAG) | the continuation with RAG, the corrector or both | the continuation alone; the corrector reused the saved initial responses within each RAG condition, while those with and without RAG were generated separately |
| *Pilots and checks* | | | | | | |
| Token budget pilot | 1 Nov | 15 questions per model that v1 left empty | 4 | 1 | the same questions at 32,000 and 48,000 tokens, to choose v2's limit ([inference constraints](#inference-constraints)) | v1 |
| [Grader comparison](results/graders.md) | 2–4 Nov | 278, answers of v2's run 1 | 6 graders | 1 | nine grading passes, 75 answers checked against reference grades | the reference grades |
| [Figure ablation](results/failure-modes.md#answers-without-the-figures) | 5 Nov | the 164 questions with a figure | 2 | 2 | a single request without the figures | baseline v2 with the figures |
| [Continuation pilot](results/continuation.md#the-first-measurement) | 11–12 Nov | 15 questions Kimi left empty, then v2's 429 answers that timed out | 3, then 6 | 1 | the first version of the continuation | baseline v2 |
| [RAG pilot](results/rag.md#the-pilot) | 26 Nov | 35 of Structural Analysis I and II | 4 | 3 | the continuation, with passages from student summaries | the continuation alone, run at the same time |

<sub><i>From v2 on, a request may use 48,000 tokens and 590 seconds, or 290 for Gemma and the Apertus models ([inference constraints](#inference-constraints)), and every experiment is graded by DeepSeek V4.1 Flash ([the grader](#the-grader)). A first test of the judge and the sandbox on three questions is not listed. Neither showed a clear gain ([harnesses.md](harnesses.md#implemented-but-not-pursued-the-judge-and-the-sandbox)).</i></sub>

## The models

All models are open-weight models served by the Swiss AI inference service, either at CSCS or at EPFL's RCP. Baseline v2 tested eight of them and the continuation experiment six; the later harness experiments used four, all vision-capable:

| Model | Server identifier | In baseline v2 | In the harness experiments |
|---|---|---|---|
| DeepSeek V4.1 Flash | `RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash`, from 11 November `…-Flash-1017` | yes | yes |
| Qwen 3.6 35B | `RCP-AIaaS/Qwen/Qwen3.6-35B-A3B` | yes | yes |
| Gemma 4 31B | `CSCS-Inference/google/gemma-4-31B-it` | yes | yes |
| Apertus v1.5 70B | `CSCS-Inference/swiss-ai/Apertus-v1.5-70B` | yes | yes |
| GLM-5.3 Flash | `RCP-AIaaS/zai-org/GLM-5.3-Flash` | yes | only in the continuation experiment |
| Kimi K2.7 | `CSCS-Inference/moonshotai/Kimi-K2.7-Code` | yes | only in the continuation experiment |
| gpt-oss-120b (no vision, so only the questions without figures) | `RCP-AIaaS/openai/gpt-oss-120b` | yes | |
| Apertus v1.5 8B | `CSCS-Inference/swiss-ai/Apertus-v1.5-8B` | yes | |

<sub><i>From 11 November the service listed DeepSeek V4.1 Flash as DeepSeek-V4.1-Flash-1017, which may be a newer version. A regrade of 60 answers found no systematic difference between the two names as graders ([results/graders.md](results/graders.md#the-graders-new-name)). The docs call both DeepSeek V4.1 Flash; every experiment from 11 November on used the 1017 version.</i></sub>

DeepSeek and Qwen reason before they answer, and the server returns their reasoning separately from the answer. Gemma and Apertus write their reasoning directly into the answer. This difference determines what a timed-out answer still contains, and so which harness component helps which model ([results/continuation.md](results/continuation.md)).

## Inference constraints

Each agent of an answer may use 48,000 tokens, reasoning included, and 590 seconds across its requests, or 290 seconds for Gemma and the Apertus models. In baseline v1 the limit was 16,000 tokens, and DeepSeek, Qwen and GLM spent all of them on reasoning in about a third of their answers; in a pilot at 48,000 tokens, DeepSeek and Qwen answered all 15 questions each that they had left empty in v1, using at most about 33,000 tokens. The time limits sit just under the point where the CSCS server ends a request (after ten minutes, five for Gemma and Apertus) and returns nothing, so the pipeline stops the request first and keeps what was written; on RCP, which has no such limit, 590 seconds is our own limit, set to match. In the harnesses, the proposer and the corrector each have a budget of this size, and a continuation has a separate allowance of the same size ([harnesses.md](harnesses.md)).

The time limit is fixed, but whether a model reaches it also depends on the server's throughput, which changes with its load ([an example in baseline v2](results/baseline.md#server-throughput-and-the-time-limit)). The later comparisons therefore ran the compared configurations at the same time or scored the same initial responses, and the timeout continuation lets a timed-out request finish in a second request ([results/continuation.md](results/continuation.md)). The service's rate limit, and how long a run takes under it, are in the [command reference](reference/commands.md#requests-and-limits).

## The grader

DeepSeek V4.1 Flash grades every answer, given the figures of the question and of the solution. We chose it after six candidate models graded the same answers of baseline v2 and were compared with reference grades on 75 of them ([results/graders.md](results/graders.md)). Of these, 50 were sampled at random within six strata and weighted so that they represent the 1,872 written answers graded by every complete grader in the relevant panel: the text-only graders for the questions whose solution is not a figure, and the graders given the figures for the others. The other 25 are the answers on which the graders disagreed most, and they describe only themselves. On the 50 sampled answers, DeepSeek awarded on average about 3% of a question's points less than the reference (95% CI −5.4 to −0.7). This indicates a slight negative bias on the written answers of baseline v2. On the 25 disputed answers, every grader deviated much more from the reference.

DeepSeek also grades its own model's answers. On baseline v2, given the figures, it awarded them about as much as the other graders did: 0.8% of a question's points less, within the spread of the other graders.

## Scores and statistics

A score is the points earned as a percentage of the maximum points, over all questions and runs. An empty answer, cut off at the token or time limit before any answer text, and an answer never received, because the server ended the request, both score 0. An answer that arrived but got no valid grade is the grader's failure rather than the model's, so it is left out of the points and of the maximum, and the results pages give the number of such answers. [how-it-works.md](how-it-works.md#6-report-from-grades-to-scores) shows the computation on the synthetic example exam.

A difference between two configurations is given in percentage points (pp). Its 95% confidence interval comes from resampling the exam problems 2,000 times, with the same draws for the configurations compared, and recomputing the scores from the observed answers each time. Whole problems are resampled because the questions of a problem share its introduction and often build on each other. The interval therefore shows how much a result depends on which problems are in the benchmark, given the answers and grades observed, but not how much it would vary between runs or graders, which is why the results pages also report each run separately. We call a difference statistically significant when its interval excludes zero, without correcting for multiple comparisons.

## Data protection

The project's rules keep solutions and rubrics away from closed-model APIs, and keep exams, solutions and answers out of public repositories, chats and cloud tools. The exams are stored in a private Hugging Face dataset and pulled into `problemdb/data/`, which Git ignores, as it ignores `results/`, where the pipeline writes answers, grades and reports. `grade`, the only step that sends solutions, refuses any model not hosted by CSCS (`CSCS-Inference/`) or RCP (`RCP-AIaaS/`), except a model on the same computer. The commands print counts, IDs and points, never exam text. The `view` pages and the RAG course material stay on our computers. The docs show scores and charts only. Every example of exam content in the docs comes from the synthetic example exam in [`examples/`](../examples/README.md).

## Limits

- **Few problems.** Most structural exams have only three to five problems, so the results of a single exam rest on few independent problems and have wide confidence intervals.
- **One grader.** DeepSeek grades every answer, its own included, and the reference grades it was compared with were checked by one person. It was only checked on baseline answers. With RAG, an answer may score higher by copying the course material's wording ([rag.md](results/rag.md#better-answers-or-better-wording)).
- **Four models in the harness experiments.** The harnesses were tested on four models only, all able to read figures.
- **Gemma's garbled answers.** Gemma's server often returns garbled text, sometimes for a whole exam. Its scores vary a lot between runs, so its harness results are the least reliable ([rag.md](results/rag.md#gemmas-garbled-answers)).
- **Drawings in words.** Models describe drawings in words. These questions test describing a drawing, not drawing it.
- **Server load.** The servers' throughput changes from night to night and moves the scores of the models that reach the time limit. After the corrector's first run on 24 November, every configuration was therefore compared with a reference run at the same time, or on the same saved initial responses.
- **Each question separately.** A model does not see its answers to the earlier questions of a problem. So three questions lack a value or an assumption they need ([graders.md](results/graders.md#limits), [failure-modes.md](results/failure-modes.md#which-questions-fail)). They were not corrected.
- **Rubrics without synonyms.** Some criteria accept only the official solution's terms. An answer using another correct term can lose points, as on 1.2 of Hydraulic Engineering ([failure-modes.md](results/failure-modes.md#which-questions-fail)).
- **No held-out exams.** The harness components were developed on the same ten exams they were then evaluated on, the RAG settings in a pilot on the two Structural Analysis exams, so their gains could be smaller on new exams.
