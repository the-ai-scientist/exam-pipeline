# RAG: excerpts of course material

**Status:** built ([`harnesses/rag.py`](../../harnesses/rag.py), retrieval in [`retrieval.py`](../../retrieval.py)) · version 1 · `--rag <passages.json>`, with any strategy, the sandbox, the continuation and any modifier · piloted on Baustatik I and II ([rag-pilot](../results/rag-pilot.md)) and run on the ten exams of v3 ([rag-full](../results/rag-full.md))

With RAG, every request of a part also contains a few excerpts of the course's material, found beforehand by searching that material for the part's question. They come after the question's figures and before its text, introduced by

> Excerpts from students' summaries of this course, found by searching them for this question. They may contain errors or not apply to this question; use what helps.

Most of the corpus is students' summaries, and in version 1 the excerpts from the course's own aid sheets and lectures are introduced in the same way. Each excerpt is numbered and names its file and page (`[2] ZF BS1.pdf, page 3:`). Every agent gets them in every request: the proposer and the corrector with `correct`, the answering agents and the judge with `judge`, and also a continuation and each round of the sandbox. The models never search themselves. The search runs once, before any request, so every run gives a part the same excerpts.

## Why

The models only see the question and its figures, while students prepare for these exams with the course's material: lecture notes, their own summaries and the aid sheets of the course. Some parts of Baustatik II refer to a table of such an aid sheet that the question does not include. The excerpts give the models part of that material, without the exam's solution.

## The corpus

The corpus is a folder outside the repository (`rag-corpus/`, next to `exam_pipeline/`), since its documents are not ours to publish. Its `manifest.csv` lists every PDF with its course or courses, where it comes from, its number of pages and whether it is used. For the pilot it holds the course material of Baustatik I and II:

- students' summaries from baugis (baugis.ethz.ch), the collection of exams and study material of D-BAUG, ETH's department of civil, environmental and geomatic engineering; most of them are about five pages long;
- three aid sheets and a lecture of Baustatik II from the ETH course page.

Baustatik I uses 9 documents (54 pages) and Baustatik II 15 (174 pages); some summaries cover both courses. Three duplicates and two scanned summaries without a text layer are not used. The corpus must never contain the solution of an exam it is used on. On 26 November 2026, at most 1% of the five-word sequences of a question of the two exams, and at most 8% of those of a solution, also occurred in the corpus, which is too little for the corpus to contain either solution.

On 27 November the corpus grew to the ten courses of v3: everything baugis offered for each course, added by [`runs/2026-11-27_rag_corpus.py`](../../runs/2026-11-27_rag_corpus.py), which takes the PDFs from the downloads, loose or inside zips. It leaves out scans, past exams (one file of answers to old exam questions) and any document that contains a question of its course's exam in the benchmark or the solutions of three or more of its parts. Eight documents that share the solution of one part, a definition from the lecture that the exam asks for (Verkehrsplanung 5.d and 4.a, Wasserbau 1.13), stay in, and the manifest names those parts. The corpus now has 230 documents in use, from 54 pages for Baustatik I to 1,110 for Verkehrsplanung, split into 7,010 passages. Most of the 61 documents left out are scans, among them the overview sheets of Geodätische Messtechnik and a summary of Geologie.

## Retrieval

[`retrieval.py`](../../retrieval.py) splits the pages and computes the embeddings with LangChain. It calls PyMuPDF and `rank_bm25` directly, because LangChain's community package, which wraps them, is being retired.

- **Passages.** Each used PDF is read page by page with PyMuPDF and split by LangChain's `RecursiveCharacterTextSplitter` into passages of about 1,000 characters, of which 150 overlap with the next passage.
- **Two queries per part.** A part is searched with its question alone and with its question after the problem's introduction. The first version used only the second query. Since the introduction is shared by all parts of a problem and is often longer than the question, 13 of the 35 parts then got the same excerpts as another part of their problem. With both queries, none did.
- **Two searches per query.** BM25 on words and numbers (`rank_bm25`) finds the exact terms and symbols of a question. The cosine similarity of `BAAI/bge-m3` embeddings, a multilingual model that runs locally through `langchain-huggingface`, finds passages that say the same in other words or in German. Only the passages of the part's own course are searched.
- **Fusion.** The top 50 of the four rankings are combined by reciprocal rank fusion, each passage scoring 1/(60 + rank) in each ranking. The best 5 are kept, at most 2 from one downloaded file, so a zip counts as one file however many PDFs it holds. Without a cap, one long summary supplied 62% of the excerpts of the Baustatik exams. With a cap per PDF, a zip of 42 exercise sheets supplied all 80 excerpts of Stahlbeton, because exercise sheets are worded like exam questions; with the cap per download, it supplies 2 of each part's 5. The pilot used 20 candidates and the cap per PDF; with 20, too few downloads reached the cap's list for some Stahlbeton parts to get 5 excerpts.

The embeddings run on the CPU (`--device cpu`), because PyTorch's Apple GPU backend crashed on macOS 14.

## Using it

```sh
uv sync --extra rag          # LangChain, PyMuPDF, rank_bm25 and sentence-transformers, only needed for the retrieval
uv run python retrieval.py <exams> --corpus ../rag-corpus --name rag-summaries --k 5 --per-source 2
                             # writes results/rag/rag-summaries/passages.json, chunks.jsonl and review.md
uv run python pipeline.py solve <exams> --models <models> --images --continuations 1 \
    --rag results/rag/rag-summaries/passages.json
                             # answers into <model>~bare+continue+rag-summaries-images/
uv run python pipeline.py report <exams> --continuations 1 --rag results/rag/rag-summaries/passages.json
```

`retrieval.py` prints counts only. Its `review.md` shows each part's question next to its excerpts for checking the retrieval by eye; it contains exam text, so it stays on this computer. `solve` refuses to start when a selected part has no excerpts in the file. The harness is named after the retrieval (`--name`), so excerpts from another corpus or with other settings never share a folder, and the answer's `harness_version` records the corpus's fingerprint and the number of excerpts, such as `rag-summaries 1 (corpus f0840599d715, 5 excerpts)`. The excerpts sent are in the answer's `trace` with the rest of each request.

## Limits

- The excerpts are only as good as the PDFs' text, and tables and formulas extract poorly or not at all. In the DSM tables of Baustatik II, 5.7% of the characters are symbols that PyMuPDF cannot turn into text. The integration table and Tabelle V of the sheet on the Verformungsmethode are mostly graphics, so little or nothing of them can be retrieved.
- A long summary has more passages and so more chances to match, although length alone does not decide. In the pilot, one summary of 18 pages, which covers both courses, supplied about a third of the excerpts, even though at most 2 of a part's excerpts may come from one file.
- The introduction calls every excerpt a student's summary, including those from the course's exercise sheets, aid sheets and lectures.
- Exercise sheets are worded like exam questions, so the search ranks them high. In the full run, almost all the excerpts that Hydraulik and Stahlbeton got from exercise sheets were the exercises' statements, not their solutions ([rag-full](../results/rag-full.md#which-documents-the-excerpts-came-from)).
- The corpus holds what baugis offered for the ten courses of v3 on 27 November, and the Baustatik II material of the course page. A new course needs its material collected, checked for solutions and listed in the manifest.
