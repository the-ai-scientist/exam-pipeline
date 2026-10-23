# Experiments and results

This document records the tests that shaped the pipeline between 11 and 22 October 2026, in the order in which they were run. The scores of the models under test on the AML exam are not included, because they are results and stay private.

## Invented exam (11 October)

The first runs used the invented exam in `examples/synthetic_exam/`: three questions worth 8 points, its reviewed `items.txt`, and hand-written answers with planted mistakes whose correct scores are known. The answers in `planted-errors` contain one deliberate mistake each and should receive 5 of 8 points. The answer in `planted-unsupported-result` reaches the correct result after a wrong derivative and should receive 1 of 3 points.

With `qwen3:8b` running locally in Ollama, the decomposer copied the numbers of the prompt's example rubric instead of the exam's points, added a rubric step that rewarded LaTeX formatting, and at temperature 0 spent all its tokens reasoning without answering. Since then, the example in the prompt contains no numbers, formatting steps are forbidden, and no temperature is sent by default.

On the Swiss AI server, GLM-5.3 produced a draft practically identical to the reviewed version. As grader, it found all the planted mistakes and scored every step as expected. It did, however, give 2.5 of 3 points, including full marks for the result, to an answer by Apertus 70B that had reached the correct result through a wrong derivative. After a rule was added to the grading prompt ("a step earns points only if the answer's own work supports it"), that answer received 1.5 of 3 points, while Gemma 4 31B kept its 8 of 8 and the planted mistakes their 5 of 8.

## First requests on the AML exam (11 and 12 October)

When it received the whole 33-page exam in a single request, GLM-5.3 used its entire limit of 32,000 tokens without writing any item: first on reasoning, and with reasoning switched off, on notes. Since then, `decompose` sends one exercise per request.

On the first exercise, Gemma 4 31B and GLM-5.3 produced the same items with the same points from the extracted text. GLM's rubric lines listed every step of the official derivation and it marked the items whose breakdown was unclear for review, but it needed about 23,000 tokens and ten minutes, against about 1,300 tokens and a few seconds for Gemma, whose rubric lines stayed short summaries even when the prompt asked for detail. I chose Gemma at temperature 0 as decomposer, and added a sentence to the grading prompt telling the grader to use the official solution when a step is described only briefly. With that sentence, the planted answers received the same points as before.

## Reading images (12 and 13 October)

The `vision` command sends a generated picture of a number. On 12 October, Gemma 4 31B, Kimi K2.7 Code and the four Apertus v1.5 models read it correctly, while GLM-5.2, GLM-5.3, Nemotron 3 Super and the Apertus 2509 models did not accept images. Gemma nevertheless failed in image mode: on the AML pages it answered as if it had received no image, and on an invented page it dropped a rubric step and inserted an Arabic letter into a word. These two glitches are why `check` requires the exam's total and reports characters from foreign writing systems.

On 13 October, `vision --detailed` found the cause. Gemma read a single image correctly in every variant, including one the size of a page with small digits, but of three images in one request it only saw the first, so it had received at most one page of each exercise. Kimi K2.7 Code read all five variants.

## Gemma's draft of the whole exam (12 and 13 October)

With one request per exercise, Gemma at temperature 0 drafted nine of the ten exercises. On the remaining one, it repeated a single line until it reached 16,000 tokens; with default sampling and a limit of 8,000 tokens, the same exercise took about 1,600 tokens. The complete draft came to 99 of the 100 points on the cover page. Comparing the points of each exercise with the cover showed that Gemma had turned an exercise of three parts into two items.

## Kimi as decomposer (13 October)

In a copy of the workspace, Kimi K2.7 Code drafted that exercise and a second one twice, once from the page images and once from the extracted text, and `drafts` compared these four drafts with Gemma's. Both of Kimi's drafts had the three parts with their correct points, so the model rather than the input made the difference. On the second exercise, a single question whose official solution gives its points in four equal steps, Gemma and both Kimi drafts produced the same item. In my review against the exam, Kimi's draft from the page images was the more faithful of the two, and its official solution and context were considerably longer than in the draft from the text. Kimi wrote about 5,000 to 7,000 tokens per exercise from images (most of it reasoning), about 3,000 from text, and Gemma about 1,300.

Drafted by Kimi from page images, the whole exam took about 62,000 written tokens, its 31 items add up to the total on the cover page, and its rubric lines are about one and a half times as long as Gemma's. For the exercise graded on a scale, Kimi wrote a single step worth the exercise's points, where Gemma had written steps whose points added up to more than the maximum. Kimi marked 27 of the 31 items for review, so the flag no longer singled out the doubtful items, and the differences from Gemma's draft showed where to look first. After the review, `check` accepted all 31 items.

## What the Swiss AI server accepts (13 October)

The `probe` command tested whether the toolkit's scorer could run on the Swiss AI server. Gemma 4 31B, GLM-5.3 and Apertus 70B answered text requests through the Responses interface, which the toolkit uses, but the server rejected every PDF, through both the Responses and the chat interface, with a message that the content types `input_file` and `file` are not supported and that it accepts images and audio instead. The message comes from the server software before a model sees the request, so the other models on the server are probably affected too, although only these three were tested. To use the toolkit there, its scorer would have to send rendered page images instead of PDFs.

The same run showed that the server enforces a JSON schema: asked for a plain number, all three models replied with the JSON object that the schema required. Reasoning was switched off in that request, so it was not yet known whether the schema also holds when a model reasons first, as the grader does.

## Grading with a JSON schema, and a second grader (13 October)

With the schema sent in every grading request, GLM-5.3 and Nemotron 3 Super graded the four planted answers of the invented exam. All eight grades were accepted at the first attempt, and both graders reasoned before replying (between about 900 and 11,000 characters per answer), so the server applies the schema to the reply without suppressing the reasoning. Both gave the answers with planted mistakes the expected 5 of 8 points, step by step. On the answer that reaches the correct result after a wrong derivative, Nemotron gave the expected 1 of 3 points. GLM gave 1.5: it awarded half a point for differentiating and setting the result to zero despite the wrong derivative, which the rubric line ("Sets its derivative with respect to mu to zero") does not rule out, and like Nemotron it gave nothing for the unsupported result. The difference comes from a rubric line that does not say whether the derivative has to be correct, rather than from either grader. Nemotron also used fewer tokens, between about 340 and 1,150 per answer against 390 to 3,200 for GLM.

## Solving the AML exam (13 October)

Gemma 4 31B, Apertus v1.5 70B and Apertus 70B (2509) answered the 31 questions in about 4, 8 and 14 minutes, with the default limit of 8,000 tokens per answer. Apertus 70B (2509) reached that limit on three questions, with answers of 31,000 to 41,000 characters. They were not loops: almost every line was distinct and the text compressed like ordinary prose. Reading them showed that the model, which has no separate reasoning channel, thinks aloud in its answer and changes its approach several times. Since every model has the same budget, and reasoning models spend theirs on reasoning in the same way, the three answers are graded as they are.

## Answers that revise themselves (13 October)

Such answers raised a question that the grading prompt did not answer: whether work that an answer abandons or corrects should earn or lose points. Following the rule in the toolkit's prompt, the grading prompt (version 2026-10-13.1) now asks the grader to grade the position the answer finally takes, to ignore abandoned work, and to flag several incompatible final results. A new planted answer, `planted-self-correction`, makes the same mistake as `planted-unsupported-result` but corrects it. Both GLM-5.3 and Nemotron 3 Super gave it 3 of 3 points, at the first attempt, while the uncorrected answer kept its 1 point from Nemotron and 1.5 from GLM, and the planted mistakes their 5 of 8.

## Grading the AML exam (13 October)

Both graders started on the 93 answers at the same time. Nemotron 3 Super graded 70 of them in 8 minutes, with about 2,000 characters of reasoning and 630 written tokens per answer. GLM-5.3 graded 2 in 6 minutes, with about 20,600 characters of reasoning and 6,500 tokens per answer, so it would have needed around five hours for all of them, and longer for the long answers of Apertus 70B (2509). On the invented exam the two graders had been equally accurate, so I stopped GLM and made Nemotron the grader. Since Nemotron reasons about ten times less, whether it grades real answers as carefully as GLM still has to be checked, on a sample graded by GLM and by hand.

## Checking for memorization (13 October)

The AML exam is publicly available, so a model may have seen it and its solutions during training. To look for this without reading the answers, a short script removed all formulas from the official solutions and from the answers, and measured for each answer the share of the solution's six-word sequences that reappear in it. For the 18 sub-questions whose solutions contain enough prose, the median share was 0.03 for Gemma 4 31B and 0 for both Apertus models. The highest shares, between 0.3 and 0.6, occurred for all three models on solutions with only a few sentences of prose, where one common phrase is enough. None of the models reproduces the wording of the official solutions, although a model could still know their content.

## A second grader on one model's answers (13 October)

GLM-5.3 graded all 31 of Gemma 4 31B's answers a second time, with `--solvers`. The two graders agreed within half a point on 30 of them. On the remaining one, a single question whose official solution gives its points in four steps, GLM was stricter. A first, informal look at answers and grades by hand also found the grading accurate. Agreement is easier on answers that are fully correct or fully wrong than on partly correct ones, so the comparison is worth repeating on the answers of the other two models.

## Finding the exercises automatically (21 October)

Until then, the page range of each exercise was read off the PDF by hand and given to `decompose` with `--part`. The new `outline` step gives the extracted text of the whole exam to a model and asks for the exercises, their pages and points, and the exam's total.

On the AML exam, Kimi K2.7 Code found the ten exercises with exactly the page ranges I had chosen by hand, with points that add up to the 100 on the cover page. It needed one attempt, about 1,350 written tokens and 3,800 characters of reasoning, and the server accepted the JSON schema of the reply, which allows `null` for points that an exam does not state. In a copy of the workspace, `decompose` then took the exercises from the outline, reused the pilot's drafts and arrived at the same 31 items and 100 points.

The Lineare Algebra exam of spring 2023 is a multiple-choice exam whose questions are numbered 1.1, 1.2 and so on within five exercises. When I gave its page ranges by hand, I split it into 20 parts and requested each as an exercise of its own. Kimi listed the five exercises instead, with points that add up to the total of 80, again at the first attempt and with about 1,400 written tokens. Its division follows the exam's own structure, so that the questions of an exercise are drafted together with their shared introduction, in five requests instead of twenty, while each question still becomes its own item. My page ranges had also included a page 8, but the PDF has only seven pages, so that run had stopped before writing a draft.

## Replies cut short, and a multiple-choice exam (21 October)

Decomposed from its outline, the Lineare Algebra exam first came to 21 items and 72 of its 80 points. The reply for exercise 1, whose ten questions span three pages, ended in the middle of an item, and the first reply for exercise 5 contained no item at all. Neither had reached the token limit, and both lacked the token count that the server sends at the end of a reply, so the server or the connection had closed them before the model was done. The second request for exercise 5 was complete. The pipeline had treated such a fragment as a finished reply and kept the half draft of exercise 1, and the comparison with the exercise's points from the outline showed the gap right away. A reply that ends without a finish reason, or with one other than `stop` or `length`, now counts as a failed request: it is never saved, and it is requested again, by `solve` on its next run. The answers of the AML pilot had been requested with the old code, and two of Apertus v1.5 70B's 31 answers turned out to have ended without a finish reason as well. They had been graded as if they were complete. Since the pilot's scores are no longer used, they were not requested again.

Requested again, exercise 1 was drafted completely, with about 3,600 written tokens and a quarter of the reasoning of the attempt that had been cut short. The draft has 25 items whose points add up to the 80 on the cover page, all with a single rubric step, and the items carry the exam's own labels, 1.1 to 5.4. A keyword search found answer options in nine of the ten questions of exercise 1 and in none of the other exercises, and figures in three questions.

## Comparing decomposers on outline and decompose (21 and 22 October)

To choose the models for these two steps on more than the AML pilot, `decomposer-bench` compared them overnight in the decomposer's role. The comparison measures how well a model prepares an exam for the benchmark, not how well it answers one. It ran on the six exams decomposed so far: AML 2024, Lineare Algebra FS 2023, Chemie HS 2021, Statistik HS 2021 and Privates Baurecht FS 2021 and HS 2019, together 108 exercises. Each exam's own outline, drafted by Kimi and checked by hand, served as the reference, and the reviewed AML items as the reference for that exam's items. Only models run by CSCS took part, since both steps send the official solutions; DeepSeek, GPT-OSS, Qwen and Mistral are on the server only through other providers. Of the CSCS models, Kimi K2.7 Code and the Apertus v1.5 models with 70 and 8 billion parameters read several images per request (`vision --detailed`), so they decomposed from the page images. Gemma 4 31B, which only sees the first image of a request, decomposed from the extracted text. GLM-5.3, which had needed ten minutes for one AML exercise in the pilot, and Nemotron 3 Super, the grader, only wrote outlines. Each model ran once.

![Usable exercises per exam and model](figures/decomposer/decompose.svg)

Kimi drafted all 108 exercises, and 95 of them were usable, a mean of 92 per cent of each exam's exercises, which is the share the chart and the ranking use so that each exam counts once: drafted completely, with items that add up to the exercise's points in the outline and without format problems. Gemma drafted 103, of which 84 were usable (82 per cent per exam), with 72,000 written tokens against 501,000 for Kimi and in a third of the time. Most of the difference comes from the Statistik exam, where all 20 of Kimi's exercises were usable and 11 of Gemma's; this exam has figures in three questions and four short statements to each question, which Kimi read from the page images and Gemma from the extracted text. On the two Baurecht exams, both models failed on several exercises, and Gemma left five exercises without a draft after all its attempts. The Apertus models produced items for every exercise, but almost none were usable (6 of 108 for the 70B model and none for the 8B model), so with the current instructions they are not suited to this step.

![Usable exercises against tokens per exercise](figures/decomposer/decompose_cost.svg)

On the AML exam, the drafts of Kimi and Gemma both had the item points of the reviewed items in all ten exercises. Kimi's rubric steps had the reviewed points in all items and Gemma's in 94 per cent of them, while the wording was further apart, with a mean similarity of 0.60 for Kimi and 0.48 for Gemma, and the item IDs were the same for 74 and 48 per cent of the items. The reviewed items were made by correcting an earlier draft of Kimi's, so the rubric steps, the wording and the IDs favour Kimi.

![Usable outline lines per exam and model](figures/decomposer/outline.svg)

For the outline, GLM-5.3 found the exercises with covering pages and the right points for 92 per cent of the reference's exercises on average, Gemma for 80, Nemotron for 78 and Kimi for 70 per cent, while both Apertus models stayed below 10 per cent. Kimi lost most on the Lineare Algebra exam, where it gave none of the five exercises its right points, although its outline of the same exam had been correct in a trial run a few hours earlier. Gemma lost most on Chemie, where only 3 of its labels matched the exam's 15 exercises. On the Baurecht exams, all four models found every exercise with its points and differed from the reference only in the page ranges, which are less clear-cut on these pages, where several short questions share a page. Gemma needed the fewest tokens, 3,600 for all six outlines, and GLM-5.3 about 32,000.

These results come from a single run per model, and the reference outlines were drafted by Kimi before they were checked, so small differences should not be over-read. They support keeping Kimi with page images as the decomposer. Gemma's drafts from the text cost little and could serve as a second draft that shows where a review should look first, and GLM-5.3 is the strongest candidate for the outline, alone or compared with a second model's outline.
