# How the pipeline works

This page follows one exam question through the pipeline, from the question database to a score, and shows the files written at each step. The real exams are confidential, so the example is the synthetic example exam in [`examples/`](../examples/README.md), which uses the same format. Its files below were written by the pipeline on 10 December 2026: Qwen 3.6 35B, one of the four models of the harness experiments, answered the question, and DeepSeek V4.1 Flash, the grader, scored the answer. Long fields are shortened with `…`.

## Terms

| Term | Meaning |
|---|---|
| Exam, problem, question | An exam consists of problems, and a problem of one or more questions, such as 1.a and 1.b. A question is what a student answers and a grader scores. The question database calls a question a *part*, and the code calls it an *item*. |
| Model under test | The language model that answers the questions. |
| Grader | A separate language model that scores an answer against the official solution, one rubric criterion at a time. |
| Run | One independent inference run: one answer of every model to every question. Runs are repeated because the same model gives different answers each time. |
| Harness, component, configuration | The harness turns a question into one or more requests to the model under test and returns the final answer. It is built from components, such as the timeout continuation, the corrector and retrieval-augmented generation (RAG). A configuration is one combination of components, such as `bare+continue` (a single request with the continuation). [harnesses.md](harnesses.md) describes them. |
| Strategy, agent | The strategy decides which requests answer a question. `bare` sends one; the corrector strategy has two agents, the proposer and the corrector, which send their own requests to the model under test. Each agent has its own token and time budget. |
| Truncated, timed out, empty, never received | An answer is truncated when its request reached the token limit or the time limit (it timed out). It keeps what the model had written. It is empty when the model had not written any answer text yet, and never received when the server ended the request and returned nothing. |
| Score, difference | A score is the points earned as a percentage of the maximum points. A difference between two configurations is given in percentage points (pp). |

## The steps

```mermaid
flowchart LR
    db["Question database<br/>exams as JSON"] -->|question| solve["<b>solve</b><br/>the model under test<br/>answers each question"]
    solve --> ans[("answers/")]
    ans --> grade["<b>grade</b><br/>the grader scores<br/>each answer"]
    db -->|"question +<br/>solution, rubric"| grade
    grade --> gr[("grades/")]
    gr --> report["<b>report</b><br/>points per model<br/>and run, as CSV"]
    report --> charts["charts and<br/>comparisons"]
    classDef llm fill:#ffe3c2,stroke:#d9822b,color:#000
    class solve,grade llm
```

<sub><i>Orange marks the steps that call a language model.</i></sub>

`solve` and `grade` save one file per answer or grade, so interrupted runs can resume. `report` writes CSV tables, which [`analysis.py`](../analysis.py) and the experiment scripts use to produce charts ([step 7](#7-charts-and-comparisons)). The [command reference](reference/commands.md) lists every option.

## 1. How an exam is stored

The question database ([`problemdb/`](../problemdb/README.md)) stores each exam as a folder with an `exam.json`, one JSON file per problem and the figures as separate images. Problem 1 of the synthetic exam looks like this, shown here with its first question only:

```json
{
  "label": "1",
  "points": 5,
  "status": "reviewed",
  "context": "**Problem 1 (5 points)**\n\nLet $x_1, \\dots, x_n$ be independent samples from $\\mathcal{N}(\\mu, \\sigma^2)$, where $\\sigma^2$ is known.",
  "figures": [],
  "parts": [
    {
      "label": "a",
      "prompt": "Derive the maximum likelihood estimator $\\hat{\\mu}$ of $\\mu$.",
      "points": 3,
      "answer_type": ["derivation"],
      "figures": [],
      "solution_figures": [],
      "solution": "The log-likelihood is $\\ell(\\mu) = -\\frac{1}{2\\sigma^2} \\sum_{i=1}^n (x_i - \\mu)^2 + \\text{const}$. Setting $\\ell'(\\mu) = … = 0$ gives $\\hat{\\mu} = \\frac{1}{n} \\sum_{i=1}^n x_i$.",
      "rubric": [
        {"id": "loglik", "points": 1, "criterion": "Writes down the log-likelihood"},
        {"id": "derivative", "points": 1, "criterion": "Sets its derivative with respect to mu to zero"},
        {"id": "mean", "points": 1, "criterion": "Obtains the sample mean"}
      ],
      "rubric_source": "official"
    }
  ]
}
```

The `context` is the problem's introduction, shared by its questions, and `prompt` is the question itself. `answer_type` gives the question type: an explanation, a choice (multiple choice or true/false), a derivation (a calculation) or a drawing. The `rubric` splits the question's points into criteria, here three of one point each. The real exams were converted into this format from the PDFs of past ETH exams and their official solutions.

## 2. What the solver and grader see

[`exams.py`](../exams.py) reads each exam, checks it with the database's validator and turns every question into an item with two halves:

| Half | Contains | Sent to |
|---|---|---|
| `question` | the course, the exam's instructions, the problem's context, the question's prompt, points and figures | the model under test and the grader |
| `grading` | the official solution, the grading notes, the rubric criteria with the scores each one allows, the solution's figures | the grader only |

A model under test never receives the second half, whatever the harness. Only problems marked `reviewed` in the database become items, unless `--allow-draft` is given.

## 3. solve: the model answers

With the simplest harness, a question is one request. For question 1.a it was:

```text
system:  You are taking a written exam in the university course Synthetic Machine Learning. Answer the question
         as a strong student would during the exam, without asking for clarification. Show the main steps of
         your reasoning and state the final result clearly. Write mathematics in LaTeX.

user:    **Problem 1 (5 points)**

         Let $x_1, \dots, x_n$ be independent samples from $\mathcal{N}(\mu, \sigma^2)$, where $\sigma^2$ is known.

         Question 1.a (3 points):
         Derive the maximum likelihood estimator $\hat{\mu}$ of $\mu$.
```

When a question has figures, they are sent as images before the text, with a line that says what they are. Qwen reasoned for 2,154 tokens, then wrote an answer of 1,578 characters that ends in $\hat{\mu} = \frac{1}{n}\sum x_i$. The answer file keeps the answer with everything needed to check or repeat it:

```json
{
  "exam_id": "synthetic-ml_2026_hs",
  "item_id": "1.a",
  "model": "RCP-AIaaS/Qwen/Qwen3.6-35B-A3B",
  "run": 1,
  "max_tokens": 48000,
  "time_limit": 590.0,
  "prompt_version": "2026-10-23.1",
  "question_hash": "3eb6aa1a1b66…",
  "seconds": 29.8,
  "finish_reason": "stop",
  "usage": {"completion_tokens": 2836, "prompt_tokens": 139, "completion_tokens_details": {"reasoning_tokens": 2154}},
  "answer": "**Solution 1.a**\n\nGiven $n$ independent samples … $\\hat{\\mu}_{\\text{MLE}} = \\frac{1}{n} \\sum_{i=1}^n x_i$",
  "harness": "bare+continue",
  "harness_version": "bare 1, continue 1 (prompt 2026-11-11.1)",
  "submitted_by": "answer",
  "agents": {"answer": {"requests": 1, "tokens": 2836, "seconds": 29.8}},
  "trace": [
    {
      "agent": "answer",
      "messages": ["… the system and user messages above …"],
      "reply": "**Solution 1.a** …",
      "reasoning": "Here's a thinking process: 1. **Understand the User Input:** … [6,060 characters]",
      "finish_reason": "stop",
      "seconds": 29.8,
      "started": "2026-12-10T10:10:35+00:00",
      "ended": "2026-12-10T10:11:05+00:00"
    }
  ]
}
```

<sub><i>`results/synthetic-ml_2026_hs/answers/RCP-AIaaS_Qwen_Qwen3.6-35B-A3B~bare+continue-images/run1/1.a.json`, shortened. The folder name holds the model, the harness and whether the model was shown the figures.</i></sub>

`finish_reason` says how the answer ended: `stop` when the model finished, `length` at the token limit and `time` at the time limit. The `trace` keeps every request with the messages as sent and the model's reasoning, which the grader never sees. In the experiments, each agent of an answer may use 48,000 tokens, reasoning included, and 590 seconds across its requests (290 for Gemma and Apertus, whose server ends requests after five minutes), and a continuation has a budget of the same size ([benchmark.md](benchmark.md#inference-constraints)). A truncated answer is graded on what it contains, and an empty answer scores 0.

## 4. How the harness changes the solver’s requests

The answer above used the configuration `bare+continue`: one request, continued once if it times out. The continuation sends the question again with the model's own reasoning so far, followed by:

> Do not reason any further. Using the work above, write your complete final answer to the question now: show the main steps and state the final result clearly.

Qwen finished in 30 seconds, so no continuation was needed. With the configuration `correct+continue`, the same question takes two requests. A proposer answers as above, and a corrector, the same model, then receives the question again, the proposal's text without its reasoning, and this instruction:

> Another student wrote the candidate answer below to this question. Do not assume it is right: check it as an examiner would. Check that it answers exactly the part asked, that it reads every given value correctly from the question and its figures, and every step, number and unit, recomputing the key results yourself. […] Then write the complete answer you would hand in yourself: keep what is right, correct what is wrong and complete what is missing. […]

The corrector's answer is the final answer that is graded, and the answer file records both agents: `"agents": {"proposer": {"requests": 1, "seconds": 28.2}, "corrector": {"requests": 1, "seconds": 39.1}}` and `"submitted_by": "corrector"`. With RAG, five passages of the course material are added before the question text in every request. [`retrieval.py`](../retrieval.py) finds them once, before the experiment, and `solve --rag` reads them from a file. The concise note (`--concise`) adds a paragraph to the system message that asks the model to reason only as far as needed. [harnesses.md](harnesses.md) describes each component.

## 5. grade: the grader scores each criterion

The grader receives the question, the official solution, the rubric as a points breakdown and the answer, and with `--images` also the figures of the question and of the solution. Its system message asks it to grade each criterion on its own, to give credit for a correct method that differs from the official one, and to give no points for a result that the answer's own work does not support. To show a grade below the maximum, here is the message for one of the test answers in [`examples/`](../examples/README.md), written by hand with an algebra error in its last step:

```text
Context:
**Problem 1 (5 points)**

Let $x_1, \dots, x_n$ be independent samples from $\mathcal{N}(\mu, \sigma^2)$, where $\sigma^2$ is known.

Question 1.a (3 points):
Derive the maximum likelihood estimator $\hat{\mu}$ of $\mu$.

Official solution:
The log-likelihood is $\ell(\mu) = -\frac{1}{2\sigma^2} \sum_{i=1}^n (x_i - \mu)^2 + \text{const}$. […]

Points breakdown:
Step 1 (1 points; allowed scores 0, 0.5, 1): Writes down the log-likelihood
Step 2 (1 points; allowed scores 0, 0.5, 1): Sets its derivative with respect to mu to zero
Step 3 (1 points; allowed scores 0, 0.5, 1): Obtains the sample mean

Answer to grade:
<answer>
The log-likelihood is $\ell(\mu) = -\frac{n}{2}\ln(2\pi\sigma^2) - \frac{1}{2\sigma^2}\sum_{i=1}^n (x_i - \mu)^2$.
Its derivative is $\ell'(\mu) = \frac{1}{\sigma^2}\sum_{i=1}^n (x_i - \mu)$, and setting it to zero gives
$\sum_{i=1}^n x_i = (n-1)\mu$, so $\hat{\mu} = \frac{1}{n-1}\sum_{i=1}^n x_i$.
</answer>
```

The grader replies in a JSON schema that the server enforces, and the pipeline checks that there is one score per criterion, that each score is one the criterion allows and that the total is their sum. A reply that fails is sent back with the problems, up to three attempts in all. DeepSeek's reply, saved in the grade file:

```json
{
  "steps": [
    {"index": 1, "awarded": 1, "reason": "The answer writes the correct normal log-likelihood including the constant term."},
    {"index": 2, "awarded": 1, "reason": "It computes the correct derivative and states that setting it to zero is used."},
    {"index": 3, "awarded": 0, "reason": "An algebra error gives the wrong estimator 1/(n-1) sum x_i instead of the sample mean."}
  ],
  "total": 2,
  "flag_for_review": false,
  "comment": "The log-likelihood and derivative setup are correct, but the final solving step incorrectly yields a denominator n-1."
}
```

The folder `planted-errors` of the synthetic exam holds three such test answers, each with one deliberate mistake and the points a correct grader should give. DeepSeek gave 2 of 3, 1 of 2 and 2 of 3, exactly the expected 5 of 8 points, and full marks to Qwen's three correct answers. Only models hosted by CSCS or EPFL's RCP, or run locally on the same computer, may grade, since only these may receive the solutions ([benchmark.md](benchmark.md#data-protection)).

## 6. report: from grades to scores

`report` collects the grades of one configuration and writes CSV files. `items.csv` has one row per grade:

| solver_model | run | exam_id | item_id | answer_type | question_figures | points | max_points | finish_reason | answer_chars |
|---|---|---|---|---|---|---|---|---|---|
| Qwen3.6-35B-A3B | 1 | synthetic-ml_2026_hs | 1.a | derivation | 0 | 3 | 3 | stop | 1578 |
| Qwen3.6-35B-A3B | 1 | synthetic-ml_2026_hs | 1.b | explanation | 0 | 2 | 2 | stop | 1118 |
| Qwen3.6-35B-A3B | 1 | synthetic-ml_2026_hs | 2 | explanation | 0 | 3 | 3 | stop | 2914 |

<sub><i>Some of the 22 columns of `items.csv`. `summary.csv` adds up the points per grader, model and run: here 8 of 8 points, 100%.</i></sub>

A model's score is the points it earned as a percentage of the maximum, over all questions and runs. An empty answer, or one never received from the server, scores 0, and an answer that the grader failed to grade is left out and reported separately. `summary.csv` gives a run's percentage only when every selected question has a valid grade, so that an incomplete grading does not look like a low score. The confidence intervals come from a bootstrap over the problems, which [benchmark.md](benchmark.md#scores-and-statistics) describes together with the rule for calling a difference statistically significant.

## 7. Charts and comparisons

[`analysis.py`](../analysis.py) draws the charts of one report, such as each model's score with its confidence interval and where its points were lost. [`graders.py`](../graders.py) compares several graders on the same answers, and [`failures.py`](../failures.py) splits the lost points by question type and exam. Each experiment's comparison is a script in [`runs/`](../runs/README.md), which reads the reports and grade files of the configurations it compares and draws the figures of the [results pages](benchmark.md#benchmark-versions-and-experiments). To read the answers themselves, `view` writes a local web page with one model's answers next to the questions, solutions and rubrics. The [code map](reference/commands.md#code-map) shows where each step writes its files.
