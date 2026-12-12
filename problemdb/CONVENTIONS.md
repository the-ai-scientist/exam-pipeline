# Conventions for converting an exam

The schemas (`scripts/*.schema.json`) say which fields exist; this file says how to fill them, so that every exam
is converted the same way. `scripts/validate.py` checks what can be checked mechanically.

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
  restarts inside printed sections, the section comes first, separated by a dot: in Foundation Engineering, exercise
  (*Aufgabe*) 1, section (*Teil*) 2, a) is part `2.a` (item `1.2.a`); exercise 4, section B, b) is part `B.b` (item
  `4.B.b`).
- A problem without sub-parts has one part with the empty label `""`; its item ID is the problem label.
- **Choice questions.** Lettered sub-questions are separate parts, even inside one choice question; the numbered
  statements of one true/false block are criteria of one part. A deduction the scheme applies across several
  parts is applied within each part only, and `notes` say so.
- Points are typed in as printed. A part's points are its printed points; a problem's points are its printed
  total, or the sum of its parts when no total is printed. When the exam prints no points at all, the converter
  sets them in proportion to the work in the solution; then every part is `derived`, `declared_total` is `null`,
  and `notes` say that all points are converter-set.

## Text

- **Verbatim, formatting aside.** Prompts and context follow the handout word for word. Allowed changes:
  - line breaks of the PDF layout are joined;
  - formulas and symbols are written in LaTeX between `$…$` (`$h_T$`, `$Q_{347}$`), units may use `²`, `³`;
  - tables become Markdown tables, with their caption on the line above;
  - empty answer boxes of choice questions become numbers in printed order: `(1)`, `(2)`, …; keys refer to them;
  - answers printed in the handout itself (the result a part asks for) are removed;
  - converter remarks such as "question not known" are removed from prompts;
  - the printed part label (`a)`, `1.1)`, `Q1:`) and printed part points (`(2 Punkte)`, `(1.5 P)`) are dropped
    from prompts, since `label` and `points` carry them; a printed sub-heading of the part is kept as text
    without its label. Prompts start with the question text.
- **Printed fallback values stay.** Values a handout gives for students who could not solve an earlier part
  (Hydraulics I's `[100 kPa]`, Foundation Engineering's *"Falls Sie a) nicht gelöst haben, nehmen Sie … an"*, "if you
  did not solve a), assume …") are part of the
  question. The exam `notes` say that results carried forward from a fallback value, or from the answer's own
  earlier result, earn the points; criteria give the fallback-based values next to the official ones where
  they can be computed.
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
- **Converter notes (Hinweis).** A short converter note in brackets may be added at the end of `instructions`:
  `[Hinweis zur Aufgabenstellung: …]` in German exams, `[Note on the questions: …]` in English ones. It is the
  only converter text the solver sees, one note per topic, and every note is listed in `notes`. Printed text
  (e.g. a list of constants) is never extended; additions go in a note. A note is added when the official answer
  rests on something the handout never states and the solver cannot know:
  - a convention of the handout (what bracketed values mean, which time a table row stands for);
  - a course-specific rule or factor the official solution applies (e.g. "the redistributed earth force is
    increased by 1.3", "extrapolation is reliable up to about 2n years");
  - constants or values the solution uses without the handout giving them.

  A note never states the answer to a graded step; when it would, the criterion is either left as a test of
  standard knowledge (and `notes` say so) or excluded with `material not available:`.
- **Missing reference material.** An allowed aid that is not in the PDFs (formula sheet, script, book, code) is
  named in a Hinweis saying it is not provided. Values, formulas and design rules the solution takes from it are
  listed in that Hinweis when they are standard or printed in the solution, unless stating them gives the answer
  away. Criteria that need a chart reading or other material that cannot be supplied are excluded with
  `material not available:`. A Hinweis never claims a source it does not have. Standard formulas written out in
  an answer count as taken from the aid.
- **Drawing into figures.** When a part asks to draw or mark something in a handout figure, `instructions` carry:
  `[Hinweis zur Aufgabenstellung: Wo Sie direkt in eine Abbildung zeichnen oder eintragen sollen, beschreiben Sie
  Ihre Einträge so, dass ihre Lage in der Abbildung eindeutig ist, oder fügen Sie eine Skizze bei.]` (English
  exams: `[Note on the questions: Where you are asked to draw or mark something in a figure, describe your
  entries so that their position in the figure is unambiguous, or attach a sketch.]`). `notes` say that
  unambiguous verbal positions count as drawn.

## Solutions and rubrics

- **`solution` is the official solution, transcribed.** Converter remarks do not belong there.
  - Text read from images (formulas, ticked boxes, hand-drawn tables) is transcribed like printed text.
  - Bold that carries meaning (e.g. "0.5 points per bold bullet") is kept as `**…**`.
  - A final line starting with `Scheme: ` holds, verbatim, any marking text the solution prints beyond the part's
    total points (splits, deductions, conditions). A bare points total is not copied, and without such text
    there is no `Scheme:` line. When the solution gives only marking text, `solution` is that line alone; the
    converter does not compose answer sentences from it (what the answer must contain goes in the criteria).
  - A choice key is written as the option numbers, e.g. `(2) and (4) are correct; (1) and (3) are wrong.`;
    true/false blocks as `(1) true; (2) false; …`. German exams use the German form:
    `(3) ist richtig; (1), (2) und (4) sind falsch.`, `(1) wahr; (2) unwahr; …`. Printed letters may replace
    numbers, but the sentence form stays.
  - When the solution is a figure, the solution says `[figure <id>]` and the part lists the figure in
    `solution_figures`.
- **One criterion per scored step of the official scheme.** `points` are the step's points; `criterion` is one
  line naming what the answer must contain, with the official result values.
- **No known errors.** Where the official solution or key is wrong (a typo, a wrong key, an arithmetic slip, a
  wrong statement in the scheme), `solution` and the criteria are corrected. Every deviation from the official
  solution, including obvious typos and typos in solution figures, is listed in the exam `notes` as
  `<item>: official <text/value>, corrected <text/value> because …`. A criterion may mention the official slip,
  but never instead of the note. A value known to be wrong is never accepted as an alternative. Before an official
  value is called wrong, every path the official solution may have taken is recomputed (rounded and unrounded
  intermediate values, other readings of the data); a value one of them reproduces is accepted, not corrected.
  The exam may be adapted for this, as long as the change is recorded in `notes`.
- **Wrong data.** When the official solution uses data other than the handout's, or is wrong, and the correct
  result can be computed from the handout, the solution and criteria are recomputed and the change is listed in
  `notes`. Exclude only when no correct reference can be established.
- **Supplied standard answers.** When the solution omits an answer that is standard and unambiguous (textbook
  formula, definition, example, or a choice key that follows from such knowledge), the converter may supply it
  in the criteria, set `rubric_source: derived`, and list it in `notes` as converter-supplied; otherwise the
  criterion is excluded with `no reference answer:`. An answer that depends on a figure or object only the
  official grader saw is always excluded.
- **Other valid answers.** Criteria accept every correct answer, not only the official path: other correct
  methods and equivalent formulations, other stated sign conventions, results from unrounded instead of
  rounded intermediate values, other reasonable readings of the question or the data when the answer states
  them, the same quantity in other units or scales, and values consistent with a standard coefficient the
  solver had to choose (e.g. a drag coefficient read from a chart). The criterion names each accepted variant
  with its value; `notes` record variants that are not obvious.
- **Carry-forward.** Every exam whose parts use earlier results states in `notes`: "Results carried forward from
  the answer's own earlier result[, or from a printed fallback value,] earn the points." Criteria do not repeat
  this sentence; they give fallback-based values in parentheses: `(… with the fallback X)`.
- **Criterion IDs** are short, stable names, unique within the part: `aT_3h`, `femp`, `key`. Once a problem has
  been reviewed, an ID is never reused for a different step.
- **Score grid.** By default a criterion can score any multiple of 0.5 up to its points, plus its points
  (a 0.25 criterion is 0 or 0.25). `allowed` lists the scores explicitly when the scheme says otherwise, e.g.
  all-or-nothing (`[0, 2]`) or quarter points.
- **Deductions** stated by the scheme ("−0.5 per wrong answer", "−0.25 without the equation") are folded into
  the criterion they concern; the criterion text states the rule and that the score does not go below 0. A
  deduction whose size is not stated is not applied, and the exam `notes` say so.
- **`rubric_source`** describes only splits within a part: `official` when the scheme states every point split
  used, and `derived` when any split, criterion content or the part's points was decided or rescaled by the
  converter (e.g. points given only for a whole question). A part graded by one criterion worth its printed
  points is `official`.
- **Drawings are graded**, against the solution figure listed in `solution_figures` and any values the solution
  states; graders are assumed to see images.
- **`excluded`** marks a criterion that cannot be graded. It begins with one of `no reference answer:`,
  `no key:`, `question not recorded:`, `material not available:`, `figure shows the answer:`,
  `figure illegible:`, followed by specifics; it states facts, not the converter's judgement. The `criterion`
  still states what the answer would have to contain. Excluded criteria keep their points, so that the printed
  totals still add up. Exclusion does not change the rubric's structure: each step the scheme names stays its
  own criterion and is excluded individually. A part whose question was not recorded is excluded, even when the
  solution shows what was probably asked. A criterion whose answer depends on an excluded part the solver
  never sees (and that has no printed fallback) is excluded too.

## Exam-level rules

- **`declared_total`** is the overall total printed on the exam (cover or header). It is `null` when only
  per-problem totals are printed or no points are printed; `notes` may still state the sum.
- **`notes`** hold, in this order: the original rules the exam changed (choice rules, totals); the
  carry-forward rule; every converter Hinweis added to `instructions`; every adaptation of printed text
  (restored, moved or reworded material); every correction (see "No known errors"); every converter-supplied
  answer and converter-set point split; every excluded criterion with its item ID, points and reason, and the
  total of excluded points; and finally: "Accept answers in German or English[, and the decimal point or comma].
  Deductions and caps apply exactly as the criteria state them, and no criterion scores below 0."

- **Choose k of n.** When students chose some of the problems, all problems are kept and required: the
  sentence about choosing is replaced in `instructions` by one saying that all must be answered,
  `declared_total` is the sum of all problems, and `notes` record the original rule and total.
- **No original handout.** An exam that exists only as a solved reconstruction (questions rebuilt from the
  answers) is not converted.

## Free choices

Printed option letters instead of numbers and the order of `answer_type` entries are left to the converter;
graders and solvers do not depend on them.

## Review

Problems are written with `status: "draft"`. Before the human review, every exam goes through:

1. **Checks:** `format_json.py --check`, and `validate.py` with 0 errors (every warning looked at).
2. **Independent review** against both PDFs, by someone (or an agent) who did not convert the exam.
3. **Blind re-solve:** the exam is solved from the solver view alone (`problemdb.solver_view`), before the
   solutions are read; then every difference is resolved, and every correction in `notes` is confirmed.

A person then compares each file with both PDFs and sets `"reviewed"`. The exam pipeline uses only reviewed
problems, unless its `--allow-draft` is given for testing. Drafts may be pushed to the dataset; the status travels with
them.
