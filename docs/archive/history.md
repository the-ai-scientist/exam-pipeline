# How the project developed

> Written on 4 November 2026 and kept as it was, apart from the paths of its links and the [timeline](#timeline) at the end, added on 10 December. The text covers the project up to baseline v2 and the choice of the grader; the timeline lists every experiment until the end of the project.

This page tells, in order, what we tried and why we changed course. The full lab log (11 October to 2 November) and the report of the first baseline are kept in [`archive/`](./), unchanged apart from a note at the top.

## A pilot on one exam (11–13 October)

Our supervisor gave us a scoring toolkit that grades whole student submissions sent as PDF files. We tested it on the Swiss AI server, where the open models run, and the server rejected every PDF. The models' answers are text, one per question, so we built our own pipeline and tried it on one public exam, Advanced Machine Learning 2024. A model split the exam into gradable items, the models under test answered each item, and a second model graded each answer against the official solution and its rubric. The grader replies in a JSON schema, which the server enforces.

To know whether a grader can be trusted, we wrote an invented exam with planted answers whose correct scores are known ([`examples/`](../../examples/README.md)). These answers led to two rules that are still in the grading prompt: a step earns points only if the answer's own work supports it, and an answer that corrects itself is graded on the position it finally takes. GLM-5.3 and Nemotron 3 Super were equally accurate on the planted answers, but Nemotron graded 70 real answers in eight minutes while GLM graded two in six, so we made Nemotron the grader.

## Splitting exams automatically, then a question database (21–23 October)

To prepare more exams, a model first listed the exercises of an exam and then drafted their items. On six exams, Kimi K2.7 reading the page images drafted the most usable exercises (92%, against 82% for Gemma 4). In the meantime, Théo had built a question database ([`problemdb/`](../../problemdb/README.md)): a JSON format for exams with their instructions, the answer type of each part, rubric criteria with the scores each may receive, and the figures as separate files. It holds much more than our drafts, so we made it the only source of exams and removed the splitting steps.

The same day we found that the server allows 15 requests per minute for our key, over all models together. The pipeline now spaces its requests evenly and waits when one is refused.

## Baseline v1 (23–24 October)

In the first night run, seven models answered the 278 parts of eleven D-BAUG exams twice, with 16,000 tokens per answer, and gpt-oss-120b, which reads no images, answered the 108 parts without figures. Nemotron graded the 235 parts whose solution has no figure. On the parts without figures, the four strongest models could not be told apart. Elsewhere, two limits mattered as much as the models: DeepSeek V4.1 Flash, Qwen 3.6 35B and GLM-5.3 Flash used all their tokens reasoning without writing an answer on about a third of their answers, almost all on parts with figures, and CSCS ended many of Kimi's requests after ten minutes without any text. The report is [archived](baseline-v1.md).

## A larger budget, and baseline v2 (1 November)

In a budget pilot, DeepSeek, Qwen and GLM-5.3 Flash each answered again 15 parts they had left empty in v1. At 48,000 tokens, DeepSeek and Qwen answered all of them and GLM-5.3 Flash 9. It also showed that only CSCS ends requests after ten minutes, and that such a request loses its text, so we added our own time limit, which cuts an answer off and keeps what it has written. Baseline v2 gave every model 48,000 tokens or 590 seconds (290 for Gemma and the two Apertus models, since CSCS ended the requests of Gemma and Apertus 70B at five minutes) and produced all 4,108 answers. The token limit almost never binds any more; instead, GLM-5.3 Flash and Kimi K2.7 reach the time limit on many parts with figures. The results are in [baseline-v2.md](baseline-v2.md).

## Choosing the grader (1–4 November)

Nemotron had never been checked, and a grader that is not shown the figures cannot grade the 43 parts whose solution is a figure. Six graders graded run 1 of v2 in nine passes, three of them shown the figures. We compared their agreement, then checked them against reference grades on 50 answers drawn at random and on the 25 answers they disagreed on most. We chose DeepSeek V4.1 Flash shown the figures: it grades every part, is the closest to the reference on random answers, fails rarely and is fast. It then graded run 2. The comparison is in [graders.md](../results/graders.md).

## Still open

- Whether the benchmark should give each model a token budget or a time limit: a time limit also measures how loaded the server was.
- The problems of the database are still drafts, and two of its parts need a value from an earlier part that their text does not give.
- The harness: giving the models tools, one at a time, and measuring what each one changes.

## Timeline

This table was in the README until 10 December. It lists every experiment of the project in order, with what came out of it and the page that reports it.

| Dates (2026) | Experiment | What came out | Page |
|---|---|---|---|
| 11–23 Oct | a pilot on one exam, then the question database | our own pipeline, and the database as the only source of exams | [above](#a-pilot-on-one-exam-1113-october) |
| 23–24 Oct | baseline v1, eight models with 16,000 tokens | the reasoning models used all their tokens without answering on a third of their answers | [baseline-v1.md](baseline-v1.md) |
| 1 Nov | baseline v2, eight models on eleven exams (the ten and a physics exam) with 48,000 tokens | DeepSeek highest, 94% on the parts without figures; on the parts with figures the time limit decides much of the ranking | [results/baseline.md](../results/baseline.md) |
| 1–4 Nov | choice of the grader | DeepSeek shown the figures, about 3% of a part stricter than the reference | [results/graders.md](../results/graders.md) |
| 5–6 Nov | failure modes of v2 | the strong models lose more points to empty answers than to wrong ones on calculations and parts with figures; without the figures, the written answers of DeepSeek and Qwen score 15 to 20 points lower | [results/failure-modes.md](../results/failure-modes.md) |
| 14 Nov | the continuation | +31.6 points for Kimi, +21.1 for GLM, +13.9 for DeepSeek, +4.4 for Qwen; Gemma and Apertus unchanged | [results/continuation.md](../results/continuation.md) |
| 23 Nov | baseline v3 with the concise note, physics left out | shorter answers but no fewer time-outs | [results/baseline.md](../results/baseline.md#baseline-v3-the-concise-note) |
| 24 Nov | the corrector, first run | most of DeepSeek's +9.7 came from a faster server, so harnesses are compared in the same night from then on | [results/corrector.md](../results/corrector.md#the-first-run-in-november) |
| 27–29 Nov | course excerpts, five runs | +1.4 to +3.2 points, clear on the text-only parts; on the parts with a figure no gain, and a loss for Gemma | [results/rag.md](../results/rag.md) |
| 8–9 Dec | the corrector with the continuation, both arms in the same nights | +3.0 points for DeepSeek and +1.2 for Apertus; Qwen and Gemma within noise | [results/corrector.md](../results/corrector.md) |
| 8–10 Dec | the corrector and the excerpts together | both together raise every model by 3.3 to 5.1 points | [results/combined.md](../results/combined.md) |
