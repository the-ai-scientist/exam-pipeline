# Reviewing a draft

The decomposer's draft, `items.draft.txt`, is never used as it is. A person compares it with the exam, corrects it and saves the result as `items.txt`. That file defines the benchmark for this exam: the models under test see part of it, and the grader sees all of it, so a mistake left in it affects every answer and every grade. This document describes the format of the file and what to check.

## Format

The file starts with the exam's name and its total from the cover page, followed by one block per item. This item comes from the invented exam in `examples/synthetic_exam/items.txt`:

```text
exam: SYNTHETIC_ML
total_points: 8

=== item 1a ===
max_points: 3
type: derivation
needs_review: no
--- context ---
Let $x_1, \dots, x_n$ be independent samples from $\mathcal{N}(\mu, \sigma^2)$, where $\sigma^2$ is known.
--- question ---
Derive the maximum likelihood estimator $\hat{\mu}$ of $\mu$.
--- solution ---
The log-likelihood is $\ell(\mu) = -\frac{1}{2\sigma^2} \sum_{i=1}^n (x_i - \mu)^2 + \text{const}$.
Setting $\ell'(\mu) = \frac{1}{\sigma^2} \sum_{i=1}^n (x_i - \mu) = 0$ gives $\hat{\mu} = \frac{1}{n} \sum_{i=1}^n x_i$.
--- rubric ---
1 | Writes down the log-likelihood
1 | Sets its derivative with respect to mu to zero
1 | Obtains the sample mean
```

| Field | Content | Who sees it |
|---|---|---|
| ID (`=== item 1a ===`) | the exam's own label of the part, without spaces | everyone |
| `max_points` | the points of the part | models under test and grader |
| `type` | `derivation` for calculations, `explanation` for answers in words | nobody; kept in `items.json` for later analysis |
| `needs_review` | `yes` while the item is not checked, `no` afterwards | nobody; `check` refuses `yes` |
| context | the introduction of the problem the part depends on, repeated for every part of the same problem; left out if there is none | models under test and grader |
| question | the text of the part as the students saw it | models under test and grader |
| solution | the official solution of the part | grader only |
| rubric | one line per step of the official points breakdown, `points \| what earns them` | grader only |

The context and the question are all that a model under test receives, so they must be complete and must not contain anything from the solution. The solution and the rubric are what the grader judges by, so they must follow the official solution.

## What to check in each item

With the exam open next to the file, each item is checked against the exam:

| Field | Check |
|---|---|
| ID | Is it the exam's own label of the part? |
| `max_points` | Are they the points printed in the exam? |
| context | Does it contain the introduction of the problem, and any further introduction that applies only to this part? Does it contain nothing from the solution? Is a figure, if any, described in words with only what the students could see (`[Figure: …]`)? |
| question | Is it the exam's text, including any answer options, without any hint from the solution? |
| formulas | Do indices, exponents and signs match the exam? |
| solution | Is the official solution complete? |
| rubric | Do the steps follow the official breakdown, and do their points add up to `max_points`? Does each line name the concrete intermediate or final results that earn the points, rather than "correct derivation"? Is nothing added that the exam does not state? If the exam gives no breakdown for the part, a single line with the full points says what a complete answer contains. A grading scale (for example "10 points if …, 8 if …") is written as one step that lists its levels. |
| `type` | Calculation or answer in words? |
| `needs_review` | Set to `no` once the item is checked. |

The review corrects the draft, not the exam. Questions keep the exam's wording, and points come only from the official solution. An official solution that looks wrong is noted separately instead of being corrected.

## Where to look first

The decomposer's own review flag is of little help: Gemma set it on 4 of 30 items of the AML exam and Kimi on 27 of 31. Two drafts of the same exam by different models are more useful. `python pipeline.py drafts <workspace>` prints their structure side by side, and the places where they differ are where at least one of them is wrong: a different number of items or points, a different split of the rubric, or a context much shorter than in the other draft. The lengths also show typical errors of a single draft. A rubric line as long as the solution was usually copied from it, a question that is very short for many points may have lost or merged parts, and very short rubric lines are too vague for the grader.

## Editing the file

The structure lines (`=== item … ===`, `--- context ---`, `--- question ---`, `--- solution ---`, `--- rubric ---`) are kept exactly as they are, and every rubric line has the form `number | text`. Inside the sections every line is content, so notes cannot be written into the file; lines before the first item other than `exam:` and `total_points:` are ignored. A part without its own introduction can have its whole `--- context ---` section removed.

The file should be edited in a plain text editor that does not replace quotes and dashes, for example TextEdit with Edit → Substitutions → Smart Quotes and Smart Dashes switched off, since typographic characters break the LaTeX. When Claude Code runs in VS Code, the file must not be opened there, because the extension passes open files and selected lines to Claude, which must not see exam content.

Keeping a separate note of each correction, by kind (missing context, wrong points, vague rubric line, formula error, doubtful official solution), makes it possible to say afterwards how much the decomposer got wrong.

## Checking

```bash
python pipeline.py check <workspace>
```

`check` lists every remaining problem with the item it concerns, and writes nothing until there is none left. When it passes, it writes `items.json` and `questions.json`, and the questions can be given to the models under test.
