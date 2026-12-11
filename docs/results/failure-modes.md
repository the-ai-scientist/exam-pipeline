# Failure modes of baseline v2

The scores of [baseline v2](baseline.md#baseline-v2) say how many points each model earned, but not why it lost the others. This page asks two questions about the lost points: which question types and exams the models fail on, and how they fail, either by timing out before writing an answer or by writing a wrong one. A small ablation also had two models answer the questions with figures without seeing the figures, to test whether they actually use them. The timeouts found here led to the first harness component, the [timeout continuation](continuation.md).

**In short.** Two of the five strong models, Kimi K2.7 and GLM-5.3 Flash, lose more points to timeouts than to wrong answers, and leave between a fifth and a third of their answers empty. Qwen 3.6 35B and the weaker models answer almost every question and lose their points on wrong answers. The questions that fail are mostly calculations, drawings and questions with figures, which are concentrated in the structural and geotechnical exams, while explanations and questions without figures are almost always answered, and mostly correctly. In reruns on another day without the figures, DeepSeek's and Qwen's written answers to the questions with figures scored 15 to 20 pp lower, which indicates that the models use them.

## Data and definitions

The data are both runs of v2: eight models answered the 278 questions of eleven exams twice, except gpt-oss-120b, which has no vision and answered only the 108 questions without figures. DeepSeek V4.1 Flash, given the figures, graded all but 3 of the 4,108 answers. We call a model strong when it scores at least 75% on the questions without figures, the only questions every model was given. The strong models are DeepSeek V4.1 Flash, GLM-5.3 Flash, Qwen 3.6 35B, Kimi K2.7 and gpt-oss-120b, and the others are Apertus v1.5 70B, Apertus v1.5 8B and Gemma 4 31B. A written answer fails a question when it earns less than half of its points.

The points of each question were either earned, lost on a wrong or partial answer, lost on an empty answer, or lost on an answer that never arrived or was not graded, which is rare (under 1% of the points). An empty answer contains no answer text, and almost all empty answers come from timeouts: 336 of the 339 timed out (at 590 seconds, or earlier on the CSCS server) before the model had written any answer text, 2 reached the token limit and 1 came back empty. Truncated answers, which reached the time or token limit while the model was already writing, are rare (about 1% of the strong models' answers) and count with the wrong or partial answers. The charts on this page split the maximum points of every answer a model was given, so the three answers the grader failed to grade count as lost points, whereas the scores on the baselines page leave them out.

## How each model fails

The [points chart on the baselines page](baseline.md#where-the-points-went) splits each model's maximum points into the points earned, lost on wrong or partial answers and lost on empty answers. It shows two different failure modes. Kimi and GLM rarely give a wrong answer, but they often time out: a third of Kimi's answers and a fifth of GLM's are empty, which costs them 54% and 40% of their points. Qwen almost never times out, but a quarter of its answers get less than half of the points, and DeepSeek lies in between. The three weaker models answer every question, and most of their answers are wrong.

Kimi's and GLM's few wrong answers do not mean that they are more accurate than the others. They mostly finish the questions they can solve quickly, so their written answers are biased towards the easier questions. The number of empty answers also depends on the server: Kimi runs at CSCS, which ends every request after ten minutes, and DeepSeek's answers timed out 31 times in the first run but only 9 times in the second, when the server's throughput was higher ([run-to-run variation](baseline.md#run-to-run-variation)).

## Which questions fail

![How the answers earn and lose their points, by question type](figures/failure-modes/ways_types.png)

<sub><i>The points of v2 split as on the baselines page, by question type and by figures, for the strong models (left) and the others (right). The number after each bar is the number of answers.</i></sub>

The strong models earn most of the points of explanations and of questions without figures (86% and 88%), and they almost never leave these empty. On calculations, drawings and questions with figures, they lose more points to empty answers than to wrong ones. The questions whose solution is a figure, mostly drawings, are the hardest, with only a third of their points earned. The other models answer everything, but they lose most of the points of calculations, drawings and questions with figures to wrong answers. Since gpt-oss-120b was given only the questions without figures, the strong models on the questions with figures are the other four.

![How the strong models earn and lose their points, by exam](figures/failure-modes/ways_exams.png)

<sub><i>The same split for the strong models, exam by exam.</i></sub>

In Physics, Geology and Hydrology the strong models earn more than 90% of the points and leave almost nothing empty. In Reinforced Concrete, Structural Analysis I and II and Foundation Engineering they earn only 25% to 43% of the points, and empty answers account for most of what they lose. On 6 of the 11 exams, the strong models lose more points to empty answers than to wrong ones.

**Separating question type from exam.** The two views overlap, since calculations, drawings and figures are concentrated in the structural and geotechnical exams. To separate the features of a question from the exam it belongs to, we fitted linear regressions with one term per model and one per exam (exam fixed effects), so that each feature is compared between questions of the same exam. The estimates are associations within an exam, not causal effects. The features are a figure in the question, a figure as the solution, a calculation, a multiple-choice question, a question that is not the first of its problem, the question's points (log scale), and a rubric that the conversion partly set rather than took from the official grading scheme. The outcomes are the share of the points of a written answer and, as a linear probability model, whether an answer is empty. The 95% confidence intervals come from a bootstrap over the problems.

Within an exam, the strong models' written answers to questions with a figure in the question score an estimated 6 pp lower, but the interval includes zero (95% CI −13 to +1), so a moderate difference remains possible. A figure in the question goes with a higher probability of an empty answer, by an estimated 4 pp (95% CI +1 to +8), and later questions of a problem and questions with more points are also more often empty. One hypothesis, which the regression does not test, is that long questions based on a figure need longer reasoning, so the reasoning models reach the time limit, which depends on the server's throughput ([baselines page](baseline.md#server-throughput-and-the-time-limit)).

A strong model fails a question when its written, graded answers to it average less than half of the points over the two runs, and a question counts as failed by every strong model when at least three strong models wrote an answer and all of them failed it. Only three questions meet this: 3.b of Reinforced Concrete (practice exam 5), 1.2 of Hydraulic Engineering (autumn 2024) and 5.d of Transport Planning (spring 2020). This could point to an error in the conversion, and these questions should be checked against the original exams.

## Answers without the figures

In v2, the vision-capable models were given the figures, so the scores alone cannot tell whether the models actually used them. In an ablation on 5 November, four days after v2, DeepSeek V4.1 Flash and Qwen 3.6 35B answered the 164 questions with figures in the question again, twice, without the figures and without anything in their place. Apart from the day, everything stayed as in v2, including the grader, which was still given the figures.

| Model | Run | Score with the figures | Without | Written answers with the figures | Without |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 1 | 54.1% | 41.7% | 71.1% | 53.4% |
| DeepSeek V4.1 Flash | 2 | 66.0% | 42.5% | 70.0% | 55.0% |
| Qwen 3.6 35B | 1 | 60.5% | 40.2% | 60.5% | 40.2% |
| Qwen 3.6 35B | 2 | 56.5% | 39.0% | 57.0% | 39.0% |

<sub><i>Score on the 164 questions with figures in the question. "With the figures" is v2; "without" is the ablation, run on another day. "Written answers" leaves out the empty ones.</i></sub>

Without the figures, the written answers of both models score 15 to 20 pp lower. The written answers leave out the empty ones, so with and without the figures they need not cover the same questions. This matters little for Qwen, which almost always wrote an answer, so its drop of 18 to 20 pp is the cleanest measure. DeepSeek's number of empty answers varied between the runs, so its score over all answers mixes the figures with the timeouts, and its written answers are the better comparison, though on partly different questions.

Question by question, with the mean of the four answers (two models, two runs, an empty answer counting 0), 60 of the 164 questions score at least 20 pp lower without their figures, 27 of them at least 50 pp lower. Another 95 score about the same, either because their text already contains enough information or because the models fail them with and without the figures. As a rough, descriptive benchmark, the gaps between the two runs of v2, which both had the figures, would put about 20 questions in the range of a drop of 20 pp or more.

## Limits and possible improvements

- **Run-to-run variation.** On the 1,011 pairs of a strong model and a question with a written, graded answer in both runs, 72% of the failed answers are on questions the model also failed in the other run. Whether one particular question counts as failed can therefore change from one run to the next.
- **The grader.** On 50 randomly sampled answers, DeepSeek with figures awarded on average about 3% of a question's points less than the reference grades, and on the answers the graders disagreed on most, it often did not credit an error carried forward or a correct method that differs from the official one ([graders.md](graders.md#check-against-reference-grades)). Some of the wrong answers above may therefore be partly due to the grader.
- **The time limit.** The empty answers measure the models together with the time limit and the server's throughput. On CSCS the limit cannot be raised, so we worked around it in the harness with a second request that continues a timed-out answer ([continuation.md](continuation.md)).
- **Two models in the ablation.** The figure ablation used two of the strong models, and the others may depend on the figures more or less.

## How to reproduce

`uv run python failures.py results/v2/_reports/11-exams --grader "DeepSeek V4.1 Flash with figures"` computes every table on this page from the saved grades and draws the two charts into the report, in `failures/<grader folder>/`. The figure ablation is [`runs/2026-11-05_ablation.sh`](../../runs/2026-11-05_ablation.sh), with its results in `results/ablation/`, and [`runs/2026-11-06_ablation_parts.py`](../../runs/2026-11-06_ablation_parts.py) compares it with v2 question by question. [`runs/rebuild_figures.sh`](../../runs/rebuild_figures.sh) rebuilds the charts and copies them into `docs/results/figures/failure-modes/`.

`failures.py` also writes a few tables that add detail to the results above:

- **Where on the rubric** (`rubric.csv`). When a strong model loses points on a written answer, it usually still gets part of it right: only 21% of these answers earn no points, against 67% for the other models.
- **Within a problem** (`chain.csv`). After failing a question, a strong model fails the next question of the same problem 28% of the time, against 14% after a passed question. Since each question is sent separately, this more likely shows that some problems are hard as a whole than that a mistake carries over from one answer to the next.
- **Features of a question** (`factors.csv`). The full regressions behind the section on separating question type from exam, across and within the exams, for the strong models and the others.
