# Synthetic example exam and test answers

This folder contains an invented three-question exam (`synthetic-ml/2026_hs/`) in the format of the question database, and hand-written answers (`planted_answers/`) for testing the grader.

| Folder | What it tests | Expected score |
|---|---|---|
| `planted-errors` | Points are deducted for a deliberate mistake in each of the three answers. | 5/8 in total |
| `planted-unsupported-result` | A correct result reached through faulty reasoning gets only the credit the work supports. | 1/3 |
| `planted-self-correction` | A derivation whose mistake is corrected gets full credit. | 3/3 |

To test a grader, copy a folder from `planted_answers/` into `<results>/synthetic-ml_2026_hs/answers/` and grade it with a real grader model, since the mock grader of `--fake` gives fixed scores:

```bash
mkdir -p /tmp/example/synthetic-ml_2026_hs/answers
cp -r examples/planted_answers/planted-errors /tmp/example/synthetic-ml_2026_hs/answers/
uv run python pipeline.py --results /tmp/example grade \
  examples/synthetic-ml/2026_hs --model <grader> --solvers planted-errors
```

The [synthetic quick start](../README.md#synthetic-example-exam) in the main README walks through the full pipeline.
