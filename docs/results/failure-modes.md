# Failure modes of baseline v2

The scores of [baseline v2](baseline.md#baseline-v2) say how many points each model earned, but not why it lost the others. This page looks at how the models fail, by timing out before writing an answer or by writing a wrong one, and on which question types and exams; a small ablation tests whether the models use the figures. The timeouts found here led to the first harness component, the [timeout continuation](continuation.md).

**In short.** Kimi K2.7 and GLM-5.3 Flash lose more points to timeouts than to wrong answers, and leave between a fifth and a third of their answers empty. Qwen 3.6 35B and the weaker models almost always wrote an answer and lost their points on wrong ones. The questions that fail are mostly calculations, drawings and questions with figures, which are concentrated in the structural and geotechnical exams, while explanations and questions without figures are almost always answered, and mostly correctly. In reruns on another day without the figures, DeepSeek's and Qwen's written answers to the questions with figures scored 15 to 20 pp lower, which indicates that the models use them.

## Data and definitions

The data are both runs of v2: eight models answered the 278 questions of eleven exams twice, except gpt-oss-120b, which has no vision and answered only the 108 questions without figures. DeepSeek V4.1 Flash, given the figures, graded all but 3 of the 4,108 answers. We call a model strong when it scores at least 75% on the questions without figures, the only questions every model was given. The strong models are DeepSeek V4.1 Flash, GLM-5.3 Flash, Qwen 3.6 35B, Kimi K2.7 and gpt-oss-120b, and the others are Apertus v1.5 70B, Apertus v1.5 8B and Gemma 4 31B. An empty answer contains no answer text, almost always because the request reached the time limit while the model was still reasoning. A written answer fails a question when it earns less than half of its points. The charts on this page count the three answers the grader failed to grade as lost points, whereas the scores on the baselines page leave them out.

<details>
<summary>How the answers ended</summary>

The points of each question were earned, lost on a wrong or partial answer, lost on an empty answer, or, rarely (under 1% of the points), lost on an answer that never arrived or was not graded. Of the 339 empty answers, 336 timed out before the model had written any answer text, 2 reached the token limit and 1 came back empty. Truncated answers, which reached a limit while the model was already writing, are rare (about 1% of the strong models' answers) and count as wrong or partial.

</details>

## How each model fails

The [points chart on the baselines page](baseline.md#where-the-points-went) shows the two failure modes. Kimi and GLM rarely give a wrong answer, but a third of Kimi's answers and a fifth of GLM's are empty, which costs them 54% and 40% of their points. Qwen almost never times out, but a quarter of its answers get less than half of the points, and DeepSeek lies in between. The three weaker models almost always wrote an answer, and most of their answers are wrong.

Kimi's and GLM's few wrong answers do not mean that they are more accurate than the others. They mostly finish the questions they can solve quickly, so their written answers are a selected subset of easier questions. The number of empty answers also depends on the server: Kimi runs at CSCS, which ends every request after ten minutes, and DeepSeek's answers timed out 31 times in the first run but only 9 times in the second, when the server's throughput was higher ([run-to-run variation](baseline.md#run-to-run-variation)).

## Which questions fail

![How the answers earn and lose their points, by kind of question](figures/failure-modes/ways_types.png)

<sub><i>The points of v2 by kind of answer and by figures, for the strong models (left) and the others (right), with the number of answers after each bar. gpt-oss-120b counts only where it was given questions, so the strong models on the questions with figures are the other four.</i></sub>

The strong models lose few points on explanations and on questions without figures. On calculations, drawings and questions with figures they lose more to empty answers than to wrong ones, while the other models almost always wrote an answer and lose these points to wrong answers.

![How the strong models earn and lose their points, by exam](figures/failure-modes/ways_exams.png)

<sub><i>The same split for the strong models, exam by exam, sorted by the share of points earned.</i></sub>

In Physics, Geology and Petrography and Hydrology the strong models earn almost all the points, while in Reinforced Concrete, Structural Analysis I and II, Foundation Engineering and Hydraulic Engineering they earn less than half and lose most of the rest to empty answers.

Calculations, drawings and figures are concentrated in the structural and geotechnical exams, so the two charts overlap. Comparing questions within the same exam, a figure in the question went with more empty answers, by an estimated 4 pp (95% CI +1 to +8), while its association with the score of the written answers is uncertain, an estimated 6 pp lower (95% CI −13 to +1).

<details>
<summary>The regression, and the questions every strong model failed</summary>

To compare questions within the same exam, we fitted linear regressions with one term per model and one per exam, and features such as a figure in the question, a calculation, the question's points and whether it is the first of its problem. The outcomes are the share of the points of a written answer and whether an answer is empty, with 95% confidence intervals from a bootstrap over the problems. The estimates are associations within an exam, not causal effects. Besides questions with a figure, later questions of a problem and questions with more points are also more often empty. A possible explanation, which the regression does not test, is that long questions based on a figure need longer reasoning, so the reasoning models reach the time limit, which depends on the server's throughput ([baselines page](baseline.md#server-throughput-and-the-time-limit)).

A question counts as failed by every strong model when at least three of them wrote an answer and each averaged less than half of the points over the two runs. Only three questions meet this: 3.b of Reinforced Concrete (practice exam 5), 1.2 of Hydraulic Engineering (autumn 2024) and 5.d of Transport Planning (spring 2020). We checked the three against the official solutions. 3.b of Reinforced Concrete relies on a design set up in the previous question, which it does not state. The models therefore solve a different problem. This is a conversion error, like those in [graders.md](graders.md#limits). 1.2 of Hydraulic Engineering asks for the course's names of four gate types. Its rubric accepts no other names, so correct synonyms score 0. 5.d of Transport Planning asks for definitions from the lecture. The models give them when they receive the course material ([rag.md](rag.md#three-questions-whose-answer-is-in-the-material)). The first two were not corrected ([Limits](#limits)).

</details>

<details>
<summary>Partial credit, and failures within a problem</summary>

When a strong model loses points on a written answer, it usually still gets part of it right: only 21% of these answers earn no points, against 67% for the other models. After failing a question, a strong model fails the next question of the same problem 28% of the time, against 14% after a passed question. Since each question is sent separately, this more likely shows that some problems are hard as a whole than that a mistake carries over from one answer to the next.

</details>

## Answers without the figures

Without the figures, DeepSeek's and Qwen's written answers to the questions with figures scored 15 to 20 pp lower. In this ablation on 5 November, four days after v2, the two models answered the 164 questions with a figure in the question again, twice, without the figures and without anything in their place. These are the 170 questions with figures of the baselines page minus the 6 whose only figure is in the solution. Apart from the day, everything stayed as in v2, including the grader, which was still given the figures.

| Model | Run | All answers, with figures | All answers, without figures | Written answers only, with figures | Written answers only, without figures |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 1 | 54.1% | 41.7% | 71.1% | 53.4% |
| DeepSeek V4.1 Flash | 2 | 66.0% | 42.5% | 70.0% | 55.0% |
| Qwen 3.6 35B | 1 | 60.5% | 40.2% | 60.5% | 40.2% |
| Qwen 3.6 35B | 2 | 56.5% | 39.0% | 57.0% | 39.0% |

<sub><i>Score on the 164 questions with figures in the question. "With figures" is v2 and "without figures" the ablation, run on another day; "written answers only" leaves out the empty ones.</i></sub>

Qwen almost always wrote an answer, so its drop of 18 to 20 pp is the cleanest measure. DeepSeek's number of empty answers varied between the runs, so for it the written answers are the better comparison, although with and without the figures they do not cover exactly the same questions.

<details>
<summary>Question by question</summary>

With the mean of the four answers (two models, two runs, an empty answer counting 0), 60 of the 164 questions score at least 20 pp lower without their figures, 27 of them at least 50 pp lower. Another 95 score about the same, either because their text already contains enough information or because the models fail them with and without the figures. For comparison, the differences between the two runs of v2, which both had the figures, put about 20 questions at a drop of 20 pp or more.

</details>

## Limits

- **Run-to-run variation.** On the 1,011 pairs of a strong model and a question with a written, graded answer in both runs, 72% of the failed answers are on questions the model also failed in the other run, so whether one particular question counts as failed can change from one run to the next.
- **The grader.** On 50 randomly sampled answers, DeepSeek with figures awarded about 3% of a question's points less than the reference grades, and on the disputed answers several gaps came from how it handled partial credit and equivalent methods ([graders.md](graders.md#check-against-reference-grades)). Some of the wrong answers above may therefore be partly due to the grader.
- **Two flawed questions.** 3.b of Reinforced Concrete and 1.2 of Hydraulic Engineering were not corrected ([above](#which-questions-fail)). Every model loses up to 7 of the 832.5 points on them. Comparisons between configurations are hardly affected, since all lose the same points.
- **Two models in the ablation.** The figure ablation used two of the strong models on another day, and the others may depend on the figures more or less.

## How to reproduce

`failures.py` computes the failure-mode tables and draws the two charts from the saved grades: `uv run python failures.py results/v2/_reports/11-exams --grader "DeepSeek V4.1 Flash with figures"` writes them into the report, in `failures/<grader folder>/`, and [`runs/rebuild_figures.sh`](../../runs/rebuild_figures.sh) copies the charts into `docs/results/figures/failure-modes/`. Its tables include the full regressions (`factors.csv`), partial credit (`rubric.csv`) and failures within a problem (`chain.csv`). The figure ablation comes from separate scripts: [`runs/2026-11-05_ablation.sh`](../../runs/2026-11-05_ablation.sh) runs it, with its results in `results/ablation/`, and [`runs/2026-11-06_ablation_parts.py`](../../runs/2026-11-06_ablation_parts.py) compares it with v2 question by question.
