# Synthetic example exam and test answers

Everything in this folder was written to test the pipeline offline. None of it is taken from a real exam.

`synthetic-ml/2026_hs/` is a synthetic exam in the format of the question database (`problemdb/`), with three questions (items 1.a, 1.b and 2). Its solution PDF is a generated page with a number on it, which only has to match the sha256 in `exam.json`.

`planted_answers/planted-errors/run1/` holds hand-written test answers with one deliberate mistake each, in the format of the pipeline's answer files. Each file's `expected_steps` gives the points a correct grader should award per rubric criterion (5 of 8 in total), so copying them into `<results>/synthetic-ml_2026_hs/answers/` and running `grade` shows whether the grader actually deducts points. Their `question_hash` must match the exam's questions, which a test checks.

`planted_answers/planted-unsupported-result/run1/1.a.json` tests a subtler case: the correct result written after a wrong derivative. A strict grader gives 1 of 3 points, while a grader that rewards memorised results gives 2.

`planted_answers/planted-self-correction/run1/1.a.json` starts with the same wrong derivative, then notices the mistake, corrects it and derives the result properly. Since the grading prompt asks the grader to grade the position an answer finally takes, it should receive 3 of 3 points. Together with the previous answer, it shows whether a grader tells a corrected mistake from an uncorrected one.
