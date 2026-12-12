# Conventions for converting an exam

The schemas ([`exam.schema.json`](scripts/exam.schema.json), [`problem.schema.json`](scripts/problem.schema.json))
say which fields exist; this file says how to fill them, so that every exam is converted the same way.
[`validate.py`](scripts/validate.py) checks what can be checked mechanically.

## Workflow

1. Create the exam folder with the handout and solution PDFs ([Folders and names](#folders-and-names)), and write
   `exam.json` and one file per problem with `status: "draft"` ([Problems and parts](#problems-and-parts)).
2. Transcribe what the solver sees: instructions, context, prompts and figures ([Text](#text)).
3. Transcribe the solutions and build the rubrics ([Solutions and rubrics](#solutions-and-rubrics)), and record
   every change to the printed exam in the exam `notes` ([Exam-level rules](#exam-level-rules)).
4. Run `format_json.py` and `validate.py` until there are no errors.
5. Have the exam reviewed ([Review](#review)). A person then sets `status: "reviewed"`.

## Folders and names

- `data/<subject>/<year>_<term>/` holds one exam: the handout `<subject>_<year>_<term>.pdf`, the solution
  `<subject>_<year>_<term>_solution.pdf`, `exam.json`, `problems/<label>.json` and `figures/`.
- Names are lowercase ASCII: umlauts are spelled out (`ae`, `oe`, `ue`, `ss`), and hyphens join the words of a
  subject. An exam without a year or term gets a descriptive folder, e.g. `stahlbeton-i-ii/beispiel-5`.
- Figure files are named `<problem label>_<figure id>.<ext>`, e.g. `2.4_sol1.jpg`.

## Problems and parts

- **One problem file is one exercise with its own setup**: the smallest printed unit whose parts share an
  introduction, data or figures. In Hydrology that is a numbered question such as 2.4 (the "Tasks" are only
  headings); in Foundation Engineering (*Grundbau*) it is an exercise (*Aufgabe*).
- **The problem label is the exercise's printed number**: `2.4`, `1`, `A1`.
- **A part label is the printed path below the problem.** Usually that is the letter: `a`. When the lettering
  restarts inside printed sections, the section comes first, separated by a dot.

  <details><summary>Example: part labels inside printed sections</summary>

  In Foundation Engineering, exercise (*Aufgabe*) 1, section (*Teil*) 2, a) is part `2.a` (item `1.2.a`);
  exercise 4, section B, b) is part `B.b` (item `4.B.b`).

  </details>

- A problem without sub-parts has one part with the empty label `""`; its item ID is the problem label.
- **Choice questions.** Lettered sub-questions are separate parts, even inside one choice question; the numbered
  statements of one true/false block are criteria of one part. A deduction the scheme applies across several
  parts is applied within each part only, and `notes` say so.
- Points are typed in as printed. A part's points are its printed points; a problem's points are its printed
  total, or the sum of its parts when no total is printed. When the exam prints no points at all, the converter
  sets them in proportion to the work in the solution; then every part is `derived`, `declared_total` is `null`,
  and `notes` say that all points are converter-set.

## Text

### Verbatim transcription

Prompts and context follow the handout word for word. Allowed changes:

- line breaks of the PDF layout are joined;
- formulas and symbols are written in LaTeX between `$…$` (`$h_T$`, `$Q_{347}$`), units may use `²`, `³`;
- tables become Markdown tables, with their caption on the line above;
- empty answer boxes of choice questions become numbers in printed order: `(1)`, `(2)`, …; keys refer to them;
- answers printed in the handout itself (the result a part asks for) are removed;
- converter remarks such as "question not known" are removed from prompts;
- the printed part label (`a)`, `1.1)`, `Q1:`) and printed part points (`(2 Punkte)`, `(1.5 P)`) are dropped from
  prompts, since `label` and `points` carry them; a printed sub-heading of the part is kept as text without its
  label. Prompts start with the question text.

Values printed for students who could not solve an earlier part stay in the prompt
([Earlier results and fallback values](#earlier-results-and-fallback-values)).

### Where text goes

- **Shared material goes in `context`.** Anything that more than one part uses (introduction, data, tables,
  figures referred to by several parts) belongs in the problem's `context`, not in one part's prompt, because a
  part may be asked on its own. Material that only one part uses stays in that part's prompt, where it was
  printed.
- **Headings.** `context` begins with the printed problem heading in bold, as printed (including its points), or
  with nothing when none is printed. Instructions printed for a whole section precede the heading in every
  problem of that section. A heading is never placed in a prompt. Converter-written headings or lead-in lines
  ("Teil I: Teilaufgaben a) und b).") are not added.
- **`instructions`** (exam) holds, verbatim, every cover or general statement that bears on answering or grading
  (aids, totals, answering rules, choice rules). Administrative lines (name, Legi number, pencils, hand-in, good
  wishes) and the title and date line are dropped. It is shown to the solver. **`notes`** (exam) holds grading
  conventions for the grader only.

### Converter notes and missing material

A short converter note in brackets may be added at the end of `instructions`: `[Hinweis zur Aufgabenstellung: …]`
in German exams, `[Note on the questions: …]` in English ones. It is the only converter text the solver sees,
there is one note per topic, and every note is also listed in `notes`. Printed text (e.g. a list of constants) is
never extended; additions go in a note. A note is added when the official answer rests on something the handout
never states and the solver cannot know:

- a convention of the handout (what bracketed values mean, which time a table row stands for);
- a course-specific rule or factor the official solution applies (e.g. "the design load is increased by a factor
  of 1.2", "the formula holds only for slopes below 10%");
- constants or values the solution uses without the handout giving them;
- an allowed aid that is not in the PDFs (formula sheet, script, book, code). The note says that it is not
  provided and lists the values, formulas and design rules the solution takes from it, when they are standard or
  printed in the solution. Standard formulas written out in an answer count as taken from the aid.

A note never states the answer to a graded step and never claims a source it does not have. When the missing
material would give the answer away, the criterion is either left as a test of standard knowledge, and `notes`
say so, or excluded with `material not available:`. Criteria that need a chart reading or other material that
cannot be supplied are excluded the same way.

When a part asks to draw or mark something in a handout figure, `instructions` carry the following note, and
`notes` say that unambiguous verbal positions count as drawn:

> `[Hinweis zur Aufgabenstellung: Wo Sie direkt in eine Abbildung zeichnen oder eintragen sollen, beschreiben Sie
> Ihre Einträge so, dass ihre Lage in der Abbildung eindeutig ist, oder fügen Sie eine Skizze bei.]`
>
> `[Note on the questions: Where you are asked to draw or mark something in a figure, describe your entries so
> that their position in the figure is unambiguous, or attach a sketch.]`

## Solutions and rubrics

### The solution

`solution` starts from the official solution, transcribed, with the corrections described below; every
correction is recorded in `notes`. Converter remarks do not belong there.

- Text read from images (formulas, ticked boxes, hand-drawn tables) is transcribed like printed text.
- Bold that carries meaning (e.g. "1 point per bold term") is kept as `**…**`.
- A final line starting with `Scheme: ` holds, verbatim, any marking text the solution prints beyond the part's
  total points (splits, deductions, conditions). A bare points total is not copied, and without such text there
  is no `Scheme:` line. When the solution gives only marking text, `solution` is that line alone; the converter
  does not compose answer sentences from it (what the answer must contain goes in the criteria).
- A choice key is written as the option numbers in a fixed sentence form. Printed letters may replace the
  numbers, but the sentence form stays:

  | | English exams | German exams |
  |---|---|---|
  | Choice | `(2) and (4) are correct; (1) and (3) are wrong.` | `(3) ist richtig; (1), (2) und (4) sind falsch.` |
  | True/false | `(1) true; (2) false; …` | `(1) wahr; (2) unwahr; …` |

- When the solution is a figure, the solution says `[figure <id>]` and the part lists the figure in
  `solution_figures`.

### Corrections

Where the official solution or key is wrong (a typo, a wrong key, an arithmetic slip, a wrong statement in the
scheme, or data other than the handout's), `solution` and the criteria are corrected, with the correct result
computed from the handout. Before an official value is called wrong, every path the official solution may have
taken is recomputed (rounded and unrounded intermediate values, other readings of the data); a value one of them
reproduces is accepted, not corrected. The exam may be adapted for a correction, as long as the change is
recorded in `notes`. A criterion is excluded only when no correct reference can be established.

Every deviation from the official solution, including obvious typos and typos in solution figures, is listed in
the exam `notes` as `<item>: official <text/value>, corrected <text/value> because …`. A criterion may mention
the official slip, but never instead of the note, and a value known to be wrong is never accepted as an
alternative.

### Criteria

- **One criterion per scored step of the official scheme.** `points` are the step's points; `criterion` is one
  line naming what the answer must contain, with the official result values.
- **Supplied standard answers.** When the solution omits an answer that is standard and unambiguous (textbook
  formula, definition, example, or a choice key that follows from such knowledge), the converter may supply it
  in the criteria, set `rubric_source: derived`, and list it in `notes` as converter-supplied; otherwise the
  criterion is excluded with `no reference answer:`. An answer that depends on a figure or object only the
  official grader saw is always excluded.
- **Other valid answers.** Criteria accept every correct answer, not only the official path: other correct
  methods and equivalent formulations, other stated sign conventions, results from unrounded instead of rounded
  intermediate values, other reasonable readings of the question or the data when the answer states them, the
  same quantity in other units or scales, and values consistent with a standard coefficient the solver had to
  choose (e.g. a drag coefficient read from a chart). The criterion names each accepted variant with its value;
  `notes` record variants that are not obvious.
- **Criterion IDs** are short, stable names, unique within the part: `q_max`, `M_A`, `key`. Once a problem has
  been reviewed, an ID is never reused for a different step.
- **Score grid.** By default a criterion can score any multiple of 0.5 up to its points, plus its points (a 0.25
  criterion is 0 or 0.25). `allowed` lists the scores explicitly when the scheme says otherwise, e.g.
  all-or-nothing (`[0, 2]`) or quarter points.
- **Deductions** stated by the scheme ("−0.5 per wrong answer", "−0.25 without the equation") are folded into the
  criterion they concern; the criterion text states the rule and that the score does not go below 0. A deduction
  whose size is not stated is not applied, and the exam `notes` say so.
- **Drawings are graded**, against the solution figure listed in `solution_figures` and any values the solution
  states; graders are assumed to see images.
- **`rubric_source`** is `official` when the official scheme states every point split used and the official
  solution supplies what each criterion asks for. It is `derived` when the converter decided or rescaled any
  split, any criterion content or the part's points, for example when points are printed only for a whole
  question or when the converter supplied a standard answer. A part graded by one criterion worth its printed
  points is therefore `official`, unless the converter supplied what the criterion asks for.

### Earlier results and fallback values

- Values a handout gives for students who could not solve an earlier part (a bracketed value such as `[50 kN]`
  after the question, or a sentence such as "If you could not solve a), assume …") are part of the question and
  stay in the prompt.
- Every exam whose parts use earlier results states in `notes`: "Results carried forward from the answer's own
  earlier result[, or from a printed fallback value,] earn the points." Criteria do not repeat this sentence;
  where the fallback-based values can be computed, they give them in parentheses next to the official ones:
  `(… with the fallback X)`.
- A criterion whose answer depends on an excluded part the solver never sees, and that has no printed fallback,
  is excluded too.

### Excluded criteria

`excluded` marks a criterion that cannot be graded. It begins with one of these prefixes, followed by specifics:

`no reference answer:`, `no key:`, `question not recorded:`, `material not available:`,
`figure shows the answer:`, `figure illegible:`

It states facts, not the converter's judgement. The `criterion` still states what the answer would have to
contain. Excluded criteria keep their points, so that the printed totals still add up. Exclusion does not change
the rubric's structure: each step the scheme names stays its own criterion and is excluded individually. A part
whose question was not recorded is excluded, even when the solution shows what was probably asked.

## Exam-level rules

- **`declared_total`** normally records the overall total printed on the exam (cover or header). For a
  choose-k-of-n exam it is the adapted total of all problems (see below). It is `null` when only per-problem
  totals are printed or no points are printed; `notes` may still state the sum. `validate.py` reports an error
  when the problems do not add up to it.
- **`notes`** hold, in this order: the original rules the exam changed (choice rules, totals); the carry-forward
  rule; every converter Hinweis added to `instructions`; every adaptation of printed text (restored, moved or
  reworded material); every correction ([Corrections](#corrections)); every converter-supplied answer and
  converter-set point split; every excluded criterion with its item ID, points and reason, and the total of
  excluded points; and finally: "Accept answers in German or English[, and the decimal point or comma].
  Deductions and caps apply exactly as the criteria state them, and no criterion scores below 0."
- **Choose k of n.** When students chose some of the problems, all problems are kept and required: the sentence
  about choosing is replaced in `instructions` by one saying that all must be answered, `declared_total` is the
  sum of all problems, and `notes` record the original rule and total.
- **No original handout.** An exam that exists only as a solved reconstruction (questions rebuilt from the
  answers) is not converted.

## Free choices

Printed option letters instead of numbers and the order of `answer_type` entries are left to the converter;
graders and solvers do not depend on them.

## Review

Problems are written with `status: "draft"`. Every exam goes through three steps before a person reviews it:

1. **Checks:** `format_json.py --check`, and `validate.py` with 0 errors (every warning looked at).
2. **Blind re-solve:** someone who has not seen the solutions solves the exam from the solver view alone
   (`problemdb.solver_view`), then compares the answers with the official solution. Every difference is
   resolved, and every correction in `notes` is confirmed.
3. **Independent review** against both PDFs, by someone who did not convert the exam.

Steps 2 and 3 may be done by a person or by an agent. The same reviewer may do both, in this order; if the
review against the PDFs comes first, the blind re-solve needs a separate reviewer, or a new agent session that
receives only the solver view. In every case, the exam material is handled as the
[data protection rules](../docs/benchmark.md#data-protection) require: an agent runs on a model hosted by CSCS or
RCP, or locally.

A person then compares each file with both PDFs and sets `status: "reviewed"`. The exam pipeline uses only reviewed
problems, unless its `--allow-draft` is given for testing. Drafts may be pushed to the dataset; the status travels
with them.
