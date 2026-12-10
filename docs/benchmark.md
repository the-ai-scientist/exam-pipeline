# The benchmark

This page describes what the benchmark measures and the choices behind it: the exams, the models, the limits of an answer, the grader and the rules on data. The results are in [results/](results/), and [how-it-works.md](how-it-works.md) shows the files of each step on an example.

## The exams

The benchmark uses past written exams of D-BAUG, ETH Zurich's department of civil, environmental and geomatic engineering. Each exam was converted, with its official solution, into the JSON format of the question database ([`problemdb/`](../problemdb/README.md)), which gives every part a rubric of criteria. Since baseline v3, the benchmark has ten exams:

| Exam | Language | Problems | Parts | Points | Calculations | Explanations | Choices | Drawings | Figure in the question |
|---|---|---|---|---|---|---|---|---|---|
| Baustatik I, HS 2022 | de | 3 | 12 | 60 | 11 | 1 | 0 | 0 | 12 |
| Baustatik II, FS 2026 | de | 3 | 23 | 130 | 19 | 0 | 0 | 4 | 23 |
| Geodätische Messtechnik, HS 2015 | de | 5 | 11 | 46 | 9 | 2 | 0 | 0 | 7 |
| Geologie und Petrographie, FS 2016 | de | 22 | 34 | 43.5 | 0 | 27 | 3 | 4 | 12 |
| Grundbau, HS 2022 | de | 4 | 24 | 94 | 19 | 0 | 5 | 0 | 24 |
| Hydraulik I, FS 2022 | de | 5 | 27 | 150 | 21 | 2 | 0 | 4 | 27 |
| Hydrology, HS 2019 | en | 18 | 38 | 62 | 6 | 17 | 13 | 2 | 0 |
| Stahlbeton I und II, example exam 5 | de | 4 | 16 | 103 | 16 | 0 | 0 | 0 | 16 |
| Verkehrsplanung (Verkehr I), FS 2020 | de | 5 | 31 | 60 | 11 | 18 | 0 | 2 | 6 |
| Wasserbau, HS 2024 | de | 17 | 25 | 84 | 11 | 10 | 1 | 3 | 19 |
| **All ten exams** | | **86** | **241** | **832.5** | **123** | **77** | **22** | **19** | **146** |

<sub><i>HS and FS are the autumn and spring semesters. A part that asks for several things counts as a calculation if one of them is a calculation, and otherwise as a drawing if one of them is a drawing. Choices are true/false and multiple-choice parts.</i></sub>

The structural and geotechnical exams (Baustatik, Grundbau, Hydraulik, Stahlbeton) are almost only calculations on a figure, with few problems of many parts each. Geologie, Hydrology and Verkehrsplanung have many short explanations and choices. Baselines v1 and v2 also included a physics exam (16 problems, 37 parts), which we left out from v3 on because it is not specific to civil engineering.

The models answer each part on its own, with the exam's instructions and the problem's introduction but without their own answers to the earlier parts. A drawing is described in words, and the grader compares the description with the solution's figure.

**The problems are unreviewed drafts.** Nobody has checked the conversions against the original exams yet, so every score is preliminary. Two parts need a value from an earlier part that their text does not give, and 11 parts score at most 15% for every strong model (the five models that score at least 75% on the parts without figures in v2, [results/failure-modes.md](results/failure-modes.md)), which may point to an error in the conversion.

## The models

All models run on the Swiss AI server, either at CSCS or at EPFL's RCP, which run open-weight models. Baseline v2 tested eight of them. For the harness work we kept four models that read images:

| Model | Server | In baseline v2 | In the harness work |
|---|---|---|---|
| DeepSeek V4.1 Flash | RCP | yes | yes, as DeepSeek V4.1 Flash 1017 |
| Qwen 3.6 35B | RCP | yes | yes |
| Gemma 4 31B | CSCS | yes | yes |
| Apertus v1.5 70B | CSCS | yes | yes |
| GLM-5.3 Flash | RCP | yes | |
| gpt-oss-120b (reads no images, so only the parts without figures) | RCP | yes | |
| Kimi K2.7 | CSCS | yes | |
| Apertus v1.5 8B | CSCS | yes | |

<sub><i>From 11 November the server listed DeepSeek V4.1 Flash under the name DeepSeek-V4.1-Flash-1017, which may be a newer version. Kimi K2.7 is the model `Kimi-K2.7-Code`.</i></sub>

DeepSeek and Qwen reason before they answer, and their reasoning is returned apart from the answer. Gemma and Apertus write their working directly into the answer. This difference decides what a cut-off answer still contains, and so which harness helps which model ([results/continuation.md](results/continuation.md)).

## Limits of an answer

Each answer may use 48,000 tokens, reasoning included, and 590 seconds, or 290 seconds for Gemma and Apertus. These limits come from the servers. CSCS ends every request after ten minutes, five for Gemma and Apertus 70B, and keeps nothing of it, so the pipeline cuts an answer off just before and keeps what was written. On RCP the 590 seconds are our own limit, kept the same for comparison. A first night run in October gave 16,000 tokens per answer, and DeepSeek, Qwen and GLM used all of them reasoning on about a third of their answers without writing anything, so baseline v2 raised the budget to 48,000 ([archive/history.md](archive/history.md)).

With a time limit, a score also depends on how fast the server answers, which changes with its load. In baseline v2, DeepSeek wrote about 50% faster in its second run than in its first, and far fewer of its answers reached the time limit (9 against 31). The later comparisons therefore ran both harnesses at the same time or had the corrector work on the same saved first answers, and the continuation lets an answer cut off at the time limit finish in a second request ([results/continuation.md](results/continuation.md)).

The server accepts 15 requests per minute per key, over all models together. One run of two harnesses on the four models, 1,928 answers, took about five and a half hours of answers and three of grading.

## The grader

DeepSeek V4.1 Flash grades every answer, shown the figures of the question and of the solution. We chose it after six models graded the same answers and were checked against reference grades on 75 answers ([results/graders.md](results/graders.md)). On answers drawn at random, it gives about 3% of a part's points fewer than the reference, so the scores are slightly conservative. When the server renamed it DeepSeek-V4.1-Flash-1017, a regrade of 60 answers of v2 found no difference in one direction ([results/graders.md](results/graders.md#the-graders-new-name)). DeepSeek also grades its own answers, but it does not favour them measurably.

## Scores and intervals

A score is the points earned as a share of the maximum, in %, over all parts and runs. An empty answer counts 0, and an answer that the grader failed to grade is left out. A difference between two harnesses is given in percentage points ("points" in the results pages), with a 95% interval from a paired bootstrap over the 86 problems ([how-it-works.md](how-it-works.md#6-report-from-grades-to-scores)). An interval that excludes zero means that the difference is unlikely to come from the choice of problems alone. It does not cover the variation between runs, so the results pages also give each run's difference.

## Data protection

The project's rules keep solutions and rubrics away from closed-model APIs, and keep exams, solutions and answers out of public repositories, chats and cloud tools. The exams live in a private Hugging Face dataset and are pulled into `problemdb/data/`, which Git ignores, as it ignores `results/`, where the pipeline writes answers, grades and reports. `grade`, the only step that sends solutions, refuses any model not run by CSCS (`CSCS-Inference/`) or RCP (`RCP-AIaaS/`), except a model on the same computer. The commands print counts, IDs and points but never exam text, and the docs show scores and charts only. Every example of exam content in the docs comes from the invented exam in [`examples/`](../examples/README.md).

## Limits

- **Drafts.** The problems are not reviewed, as above.
- **Few problems.** Most structural exams have three to five problems, so the results of one exam rest on few independent problems and have wide intervals.
- **One grader.** DeepSeek grades every answer, its own included, and the reference grades it was checked against were checked by one person.
- **The servers.** Their speed changes from night to night and moves the scores of the models that reach the time limit, which is why from 24 November on a harness is compared with a baseline run at the same time, or on the same saved first answers.
- **Each part on its own.** A model does not see its answers to the earlier parts of a problem, and it cannot draw.
- **No held-out exams.** The harnesses were tried out on the same ten exams they were then measured on, the RAG settings in a pilot on the two Baustatik exams, so their gains could be smaller on new exams.
