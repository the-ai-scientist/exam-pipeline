Everything in this folder is invented to test the pipeline offline. It is not taken from any real exam.

`extracted.txt` imitates what `pipeline.py extract` produces from a PDF, with formulas garbled by the text extraction. `items.txt` is the reviewed item file for the same exam, and the fake decomposer returns it as its draft.

`planted_answers/planted-errors/run1/` holds hand-written answers with one deliberate mistake each, in the format of the pipeline's answer files. Each file's `expected_steps` gives the points a correct grader should award per rubric step (5 of 8 in total), so copying them into a workspace's `answers/` and running `grade` shows whether the grader actually deducts points.

`planted_answers/planted-unsupported-result/run1/1a.json` tests a subtler case: the correct result written after a wrong derivative. A strict grader gives 1 of 3 points; a grader that rewards memorised results gives 2.
