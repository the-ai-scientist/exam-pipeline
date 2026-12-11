# The benchmark

This page describes what the benchmark measures and the choices behind it: the exams, the benchmark versions and experiments, the models, the inference constraints, the grader, the statistics and the rules on data. [how-it-works.md](how-it-works.md) shows the files of each step on an example, and the [results pages](results/) report the experiments.

## The exams

The benchmark uses past written exams of D-BAUG, ETH Zurich's Department of Civil, Environmental and Geomatic Engineering. Each exam was converted, together with its official solution, into the JSON format of the question database ([`problemdb/`](../problemdb/README.md)). An exam consists of problems, and a problem of one or more questions (called parts in the database). Every question has a rubric of criteria with the points each criterion can earn. Since the concise-prompt experiment (v3) of 23 November, the benchmark has ten exams:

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

<sub><i>The German course names are in brackets. The database names the exam folders after them, with hs and fs for the autumn and spring semesters, such as baustatik-i_2022_hs. A question that asks for several things counts as a calculation if one of them is a calculation, and otherwise as a drawing if one of them is a drawing. Choices are multiple-choice and true/false questions.</i></sub>

The structural and geotechnical exams (Structural Analysis, Foundation Engineering, Hydraulics, Reinforced Concrete) consist almost entirely of calculations on a figure, with few problems of many questions each. Geology, Hydrology and Transport Planning have many short explanation and choice questions.

The models answer each question separately, with the exam's instructions and the problem's introduction but without their own answers to the earlier questions of the problem. A drawing is described in words, and the grader compares the description with the solution's figure.

**The problems are not yet reviewed.** The conversions have not been checked against the original exams yet, so every score is preliminary. Two questions need a value from an earlier question that their text does not give, and three questions were failed in baseline v2 by every strong model that answered them ([results/failure-modes.md](results/failure-modes.md)), which may point to an error in the conversion.

## Benchmark versions and experiments

The benchmark changed twice during the project, and each experiment was compared with a reference of its own. The concise-prompt experiment (v3) is compared with baseline v2 on the 235 questions graded in every compared run, but several settings changed between the two, so the difference cannot be attributed to the concise note alone ([results/baseline.md](results/baseline.md#the-concise-prompt-experiment-v3)).

| Setup | Date (2026) | Questions | Models | What the models ran | Compared with |
|---|---|---|---|---|---|
| Baseline v1 | 23–24 Oct | 278 of 11 exams (the ten and a physics exam) | 8 | a single request, 16,000 tokens; graded by Nemotron 3 Super | – |
| Baseline v2 | 1 Nov | the same 278 | 8 | a single request, 48,000 tokens and 590 seconds (290 for Gemma and both Apertus models); graded by DeepSeek V4.1 Flash, like every later setup | – |
| Continuation | 14 Nov | the 278, and separately the 241 of the ten exams | 6 | a single request, continued once if it timed out | the same initial responses without the continuation, that is, a single request |
| Concise-prompt experiment (v3) | 23 Nov | 241 of the ten exams | 4 | a single request with the concise note ([harnesses.md](harnesses.md#the-concise-note)) | baseline v2, run on another night |
| Corrector, first run | 24 Nov | 241, of which the 235 graded in every run were compared | 4 | the corrector with the concise note, without the continuation | the concise-prompt experiment, run the night before |
| Corrector, RAG and combined | 27 Nov – 9 Dec | 241 | 4 | the continuation in every configuration, with the corrector, RAG or both | the continuation alone (`bare+continue`), run at the same time or scored on the same initial responses |

<sub><i>From v3 on, the time limit is 590 seconds, or 290 for Gemma and Apertus v1.5 70B. The physics exam (16 problems, 37 questions) was left out from v3 on because it is not specific to civil engineering. [results/baseline.md](results/baseline.md) reports baseline v2 and the concise-prompt experiment, and each experiment has a results page of its own.</i></sub>

## The models

All models are open-weight models served by the Swiss AI inference service, either at CSCS or at EPFL's RCP. Baseline v2 tested eight of them, and the harness experiments used four, all vision-capable:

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

Each agent of an answer may use 48,000 tokens, reasoning included, and 590 seconds across its requests, or 290 seconds for Gemma and Apertus. With a single request, as in the baselines, this is the budget of that request. In the harnesses every agent has a budget of this size, so the corrector strategy's proposer and corrector have one each, and a continuation has one of its own on top of the agent's ([harnesses.md](harnesses.md)). The time limits come from the servers: CSCS ends every request after ten minutes, five for Gemma and Apertus 70B, and returns nothing of it, so the pipeline stops the request just before and keeps what was written. On RCP, 590 seconds is our own limit, set to match. Baseline v2 also gave Apertus v1.5 8B 290 seconds, since its server's limit was not known. In baseline v1, with 16,000 tokens per answer, DeepSeek, Qwen and GLM used all their tokens for reasoning on about a third of their answers without writing an answer, so baseline v2 raised the budget to 48,000. The value comes from a pilot on 1 November, in which DeepSeek, Qwen and GLM-5.3 Flash answered again 15 questions each that they had left empty in v1. At 48,000 tokens, DeepSeek and Qwen answered all 15, the longest answers using about 33,000 tokens, and GLM-5.3 Flash answered 9; at 32,000 tokens they answered 14, 15 and 10.

The time limit is fixed, but whether a model reaches it depends both on how long the model reasons and on the server's throughput, which changes with its load. In baseline v2, DeepSeek generated about 50% more tokens per second in its second run than in its first, and far fewer of its answers reached the time limit (9 against 31; [results/baseline.md](results/baseline.md#server-throughput-and-the-time-limit)). The later comparisons therefore ran both configurations at the same time, or scored the same initial responses. The timeout continuation reduces the impact of this server-side constraint by letting a timed-out request finish in a second request ([results/continuation.md](results/continuation.md)).

The service's rate limit, and how long a run takes under it, are in the [command reference](reference/commands.md#requests-and-limits).

## The grader

DeepSeek V4.1 Flash grades every answer, given the figures of the question and of the solution. We chose it after six candidate models graded the same answers of baseline v2 and were compared with reference grades on 75 of them ([results/graders.md](results/graders.md)). Of these, 50 were sampled at random within six strata and weighted so that they represent the 1,872 written answers graded by every complete grader in the relevant panel: the text-only graders for the questions whose solution is not a figure, and the graders given the figures for the others. The other 25 are the answers on which the graders disagreed most, and they describe only themselves. On the 50 sampled answers, DeepSeek awarded on average about 3% of a question's points less than the reference (95% CI −5.4 to −0.7). This indicates a slight negative bias on the written answers of baseline v2. The later experiments grade other answers, so it does not establish that their scores are conservative to the same degree. On the 25 disputed answers, every grader deviated much more from the reference.

DeepSeek also grades its own model's answers. On baseline v2, given the figures, it awarded them about as much as the other graders did: 0.8% of a question's points less, within the spread of the other graders. This was measured on baseline v2 only.

## Scores and statistics

A score is the points earned as a percentage of the maximum points, over all questions and runs. The maximum counts every question the model was given, in every run, except the answers that the grader failed to grade. Three cases are treated differently:

- An **empty** answer, cut off at the token or time limit before the model wrote any answer text, scores 0.
- An answer **never received**, because the server ended the request and returned nothing, also scores 0, since the model delivered no answer.
- An answer that arrived but that the grader **failed to grade**, because none of its attempts gave a valid grade, is the grader's failure rather than the model's. It is left out of the points and of the maximum, and the results pages give the number of such answers.

`report` gives a run's percentage only when every selected question has a valid grade, so that an incomplete grading does not look like a low score, and the analysis scripts compute the scores from its files by the rules above. When several configurations are compared on the same initial responses, as in the [continuation](results/continuation.md) and [combined](results/combined.md) experiments, a question of a run whose answer was not graded in one configuration is left out of all of them. [how-it-works.md](how-it-works.md#6-report-from-grades-to-scores) shows the computation on the synthetic example exam.

Uncertainty comes from a bootstrap over the problems. The problems are resampled with replacement 2,000 times, and on each sample the score is recomputed from the answers observed for those problems, in every run; the 2.5th and 97.5th percentiles give a 95% confidence interval. Whole problems are resampled rather than questions, because the questions of a problem share its introduction and often build on each other, so they are not independent. A difference between two configurations is given in percentage points (pp) and computed on the same resampled problems for both (a paired bootstrap), which keeps the answers of the two configurations paired by question. We call a difference statistically significant when its 95% interval excludes zero, without correcting for multiple comparisons.

The interval therefore estimates how much a result depends on which problems are in the benchmark, given the answers that were observed. It does not estimate the variation between independent runs or between graders, which is why the results pages also report each run separately. What an observed difference contains depends on the design of the comparison. When both configurations score the same initial model responses, as in the [continuation](results/continuation.md) experiment and for the corrector's effect in the [combined](results/combined.md) experiment, the variability of the first request is controlled for by design: the configurations differ only in what came after it. When each configuration generates its own responses, as in the [corrector](results/corrector.md) and [RAG](results/rag.md) experiments, the variability between responses adds noise to the observed difference. The bootstrap does not estimate that variability, so the separate runs are the better guide to it.

## Data protection

The project's rules keep solutions and rubrics away from closed-model APIs, and keep exams, solutions and answers out of public repositories, chats and cloud tools. The exams are stored in a private Hugging Face dataset and pulled into `problemdb/data/`, which Git ignores, as it ignores `results/`, where the pipeline writes answers, grades and reports. `grade`, the only step that sends solutions, refuses any model not hosted by CSCS (`CSCS-Inference/`) or RCP (`RCP-AIaaS/`), except a model on the same computer. The commands print counts, IDs and points but never exam text, and the docs show scores and charts only. Every example of exam content in the docs comes from the synthetic example exam in [`examples/`](../examples/README.md).

## Limits

- **Unreviewed problems.** The converted problems have not been checked against the original exams, as described above.
- **Few problems.** Most structural exams have only three to five problems, so the results of a single exam rest on few independent problems and have wide confidence intervals.
- **One grader.** DeepSeek grades every answer, its own included, and the reference grades it was compared with were checked by one person.
- **Server load.** The servers' throughput changes from night to night and moves the scores of the models that reach the time limit. After the corrector's first run on 24 November, every configuration was therefore compared with a reference run at the same time, or on the same saved initial responses.
- **Each question separately.** A model does not see its answers to the earlier questions of a problem, and it cannot draw.
- **No held-out exams.** The harness components were developed on the same ten exams they were then evaluated on, the RAG settings in a pilot on the two Structural Analysis exams, so their gains could be smaller on new exams.
