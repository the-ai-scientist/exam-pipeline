"""Retrieval for the RAG harness: the passages of course material that each part of an exam is given.

    uv run --extra rag python retrieval.py <exams> --corpus <rag-corpus folder> [--name rag] [--k 5]

The corpus is a folder of PDFs, such as students' summaries of a course and the aid sheets handed out in it, with a
manifest.csv that lists every file with its course(s) and whether it is used (`use` yes or no; duplicates and scans
are no). The PDFs are read page by page with PyMuPDF and split into passages of about CHUNK_SIZE characters by
LangChain's RecursiveCharacterTextSplitter. A part is searched with two queries, its question alone and its question
with the problem's introduction (queries()), and only passages of its own course are searched (the course is the
first word of the exam's ID, such as baustatik-i). Each query is ranked by two searches: BM25 on words and numbers
(rank_bm25), which finds the exact terms and symbols a question uses, and the cosine similarity of embeddings
(EMBEDDING_MODEL, multilingual, run on this computer through langchain-huggingface, in langchain-core's
InMemoryVectorStore), which finds passages that say the same in other words or in the other language. The top
CANDIDATES of the four rankings are combined by reciprocal rank fusion, each passage scoring 1/(RRF_K + rank) in each
ranking, and the best k are kept, at most --per-source of them from one downloaded file, so that one long summary,
or a zip of 42 exercise sheets, cannot fill a part's passages alone. LangChain's community package, which wraps PyMuPDF and
rank_bm25, is being retired, so they are called directly.

The retrieval runs once, before any request: every run of the harness then gives a part the same passages, and the
models never see a search engine. Writes into <results>/rag/<name>/:

    passages.json   per part (exam_id/item_id), its passages: text, source file, page, and rank in each search;
                    with the settings and a fingerprint of the corpus, which the harness records as its version
    chunks.jsonl    the corpus as split, one passage per line
    review.md       each part's question and its passages, for reading on this computer only: it holds exam text

Prints counts only, no exam text. Needs the optional packages: uv sync --extra rag.
"""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import exams
from common import DEFAULT_RESULTS, now, open_results, write_json
from exam_items import ExamItem

EMBEDDING_MODEL = "BAAI/bge-m3"  # multilingual, so German summaries match English questions and the other way round
CHUNK_SIZE, CHUNK_OVERLAP = 1000, 150  # characters of a passage, and shared by neighbouring passages
# passages taken from each search before they are combined: enough that the cap per download still leaves k passages
# (with 20, the BM25 candidates of 11 of the 16 Stahlbeton parts came from fewer than 3 downloads)
CANDIDATES = 50
RRF_K = 60  # the usual constant of reciprocal rank fusion; a larger one evens out the weight of the top ranks
TOKEN = re.compile(r"[a-zäöüß]+|\d+(?:[.,]\d+)?")  # words and numbers, for BM25


def course(exam_id: str) -> str:
    """The course of an exam, as the corpus names it: the first word of its ID, such as baustatik-i."""
    return exam_id.split("_")[0]


def words(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def query(item: ExamItem) -> str:
    """The problem's introduction and the question, without the exam's instructions."""
    question = item["question"]
    return "\n\n".join(filter(None, [question["context"], question["prompt"]]))


def queries(item: ExamItem) -> list[str]:
    """What a part is searched with: its question alone, and with the problem's introduction. In the first version only
    the second was used, and the introduction, shared by all parts of a problem and often much longer than the
    question, gave every part of a problem the same passages."""
    prompt = item["question"]["prompt"].strip()
    return [prompt, query(item)] if prompt and prompt != query(item) else [query(item)]


def load(corpus: Path) -> tuple[list, str]:
    """The used pages of the corpus as LangChain documents, and a fingerprint of the manifest and the files."""
    import pymupdf
    from langchain_core.documents import Document

    manifest = corpus / "manifest.csv"
    rows = [row for row in csv.DictReader(manifest.open(encoding="utf-8")) if row["use"] == "yes"]
    digest = hashlib.sha256(manifest.read_bytes())
    pages = []
    for row in rows:
        path = corpus / row["path"]
        digest.update(path.read_bytes())
        with pymupdf.open(path) as pdf:
            for number, page in enumerate(pdf, 1):
                text = page.get_text().strip()
                if text:
                    pages.append(Document(page_content=text, metadata={
                        "source": row["path"], "download": download(row["path"]), "page": number,
                        "courses": row["course"].split("+")}))
    return pages, digest.hexdigest()[:12]


def split(pages: list) -> list:
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    chunks = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP).split_documents(pages)
    for number, chunk in enumerate(chunks):
        chunk.metadata["chunk"] = number
    return chunks


class Index:
    """BM25 per course and one vector store for all passages, searched together for one part at a time."""

    def __init__(self, chunks: list, device: str = "cpu") -> None:
        from langchain_core.vectorstores import InMemoryVectorStore
        from langchain_huggingface import HuggingFaceEmbeddings
        from rank_bm25 import BM25Okapi

        self.chunks = chunks
        self.by_course: dict[str, list[int]] = {}
        for chunk in chunks:
            for name in chunk.metadata["courses"]:
                self.by_course.setdefault(name, []).append(chunk.metadata["chunk"])
        self.words = {chunk.metadata["chunk"]: set(words(chunk.page_content)) for chunk in chunks}
        self.bm25 = {name: BM25Okapi([words(chunks[i].page_content) for i in ids])
                     for name, ids in self.by_course.items()}
        self.embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL, model_kwargs={"device": device},
                                                encode_kwargs={"normalize_embeddings": True})
        self.store = InMemoryVectorStore.from_documents(chunks, self.embeddings)

    def rankings(self, name: str, text: str) -> tuple[list[int], list[int]]:
        """The passages of the course for this text, by BM25 and by embeddings, each at most CANDIDATES long."""
        ids = self.by_course[name]
        # Every passage that shares a word with the text is a candidate, by score: BM25 weighs a word found in more than
        # half of a course's passages at or below zero, so a score above zero would drop passages that do match.
        terms = set(words(text))
        scores = self.bm25[name].get_scores(words(text))
        matching = [i for i in range(len(ids)) if self.words[ids[i]] & terms]
        bm25 = [ids[i] for i in sorted(matching, key=lambda i: -scores[i])[:CANDIDATES]]
        found = self.store.similarity_search_with_score(text, k=CANDIDATES,
                                                        filter=lambda doc: name in doc.metadata["courses"])
        return bm25, [doc.metadata["chunk"] for doc, _ in found]

    def search(self, name: str, texts: str | list[str], k: int, per_source: int = 0) -> list[dict]:
        """The k passages of the course for these texts, each searched by BM25 and by embeddings and the rankings
        fused, best first, with their best rank in each kind of search (None when it did not find a passage among its
        CANDIDATES), at most per_source of them from one download (0: no cap)."""
        if name not in self.by_course:
            return []
        bm25, dense = [], []
        for text in [texts] if isinstance(texts, str) else texts:
            by_words, by_meaning = self.rankings(name, text)
            bm25.append(by_words)
            dense.append(by_meaning)

        def best(rankings: list[list[int]], chunk: int) -> int | None:
            ranks = [ranking.index(chunk) + 1 for ranking in rankings if chunk in ranking]
            return min(ranks) if ranks else None

        return [{"chunk": chunk, "source": self.chunks[chunk].metadata["source"],
                 "page": self.chunks[chunk].metadata["page"], "text": self.chunks[chunk].page_content,
                 "bm25_rank": best(bm25, chunk), "dense_rank": best(dense, chunk)}
                for chunk in capped(fuse(bm25 + dense, len(self.by_course[name])), self.chunks, k, per_source)]


def fuse(rankings: list[list[int]], k: int) -> list[int]:
    """Reciprocal rank fusion: each passage scores 1/(RRF_K + rank) in every ranking that has it, and the k with the
    highest sums come first. A passage that both searches rank well beats one that only one search ranks first."""
    fused: Counter = Counter()
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, 1):
            fused[chunk] += 1 / (RRF_K + rank)
    return [chunk for chunk, _ in fused.most_common(k)]


def download(path: str) -> str:
    """The downloaded file a corpus PDF came from: the folder it was extracted into (<course>/extracted/<zip or PDF>/),
    or the PDF itself when it lies outside extracted/, such as an aid sheet from a course page."""
    parts = path.split("/")
    return "/".join(parts[:3]) if len(parts) > 3 and parts[1] == "extracted" else path


def capped(ranked: list[int], chunks: list, k: int, per_source: int) -> list[int]:
    """The first k passages of the ranking, skipping a passage once per_source passages of its download are taken (0:
    no cap). Without a cap, one long summary written in full sentences took 62% of the passages in the first run on the
    Baustatik exams, often neighbouring ones, while other summaries were never chosen. With a cap per file, a zip of 42
    exercise sheets, each its own file, gave all 80 passages of the 16 Stahlbeton parts, so the cap counts downloads."""
    taken: Counter = Counter()
    kept = []
    for chunk in ranked:
        source = chunks[chunk].metadata["download"]
        if per_source and taken[source] >= per_source:
            continue
        taken[source] += 1
        kept.append(chunk)
        if len(kept) == k:
            break
    return kept


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    exams.add_selection_arguments(parser)
    parser.add_argument("--corpus", type=Path, required=True, help="folder with manifest.csv and the PDFs it lists")
    parser.add_argument("--name", default="rag", help="name of this corpus and retrieval; the harness is named after "
                                                       "it (default: %(default)s)")
    parser.add_argument("--k", type=int, default=5, help="passages per part (default: %(default)s)")
    parser.add_argument("--per-source", type=int, default=2,
                        help="at most this many of a part's passages from one downloaded file (a zip counts once), "
                             "0 for no cap (default: %(default)s)")
    parser.add_argument("--results", default=str(DEFAULT_RESULTS), help="results folder (default: %(default)s)")
    parser.add_argument("--device", default="cpu",
                        help="where the embedding model runs: cpu, or mps for a Mac's GPU, which crashes with PyTorch "
                             "2.15 on macOS 14 (default: %(default)s)")
    args = parser.parse_args(argv)
    items = exams.selected_items(args)
    out = open_results(args.results) / "rag" / args.name

    pages, fingerprint = load(args.corpus.expanduser())
    chunks = split(pages)
    print(f"corpus {fingerprint}: {len(pages)} pages, {len(chunks)} passages; "
          + ", ".join(f"{name} {n}" for name, n in sorted(Counter(c for chunk in chunks
                                                                 for c in chunk.metadata["courses"]).items())))
    index = Index(chunks, args.device)
    parts, review = {}, ["# Retrieved passages (local only: contains exam text)\n"]
    for item in items:
        found = index.search(course(item["exam_id"]), queries(item), args.k, args.per_source)
        parts[f"{item['exam_id']}/{item['item_id']}"] = found
        review.append(f"## {item['exam_id']} {item['item_id']}\n\n**Question**\n\n{query(item)}\n")
        for n, passage in enumerate(found, 1):
            review.append(f"**{n}. {passage['source']}, page {passage['page']}** (BM25 rank {passage['bm25_rank']}, "
                          f"embedding rank {passage['dense_rank']})\n\n```\n{passage['text']}\n```\n")
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "passages.json", {
        "name": args.name, "created": now(), "corpus": str(args.corpus), "fingerprint": fingerprint,
        "embedding_model": EMBEDDING_MODEL, "chunk_size": CHUNK_SIZE, "chunk_overlap": CHUNK_OVERLAP,
        "candidates": CANDIDATES, "rrf_k": RRF_K, "k": args.k, "per_source": args.per_source, "cap_per": "download",
        "parts": parts})
    with (out / "chunks.jsonl").open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps({**chunk.metadata, "text": chunk.page_content}, ensure_ascii=False) + "\n")
    (out / "review.md").write_text("\n".join(review), encoding="utf-8")

    found = [p for passages in parts.values() for p in passages]
    without = sum(not passages for passages in parts.values())
    print(f"{len(parts)} parts, {len(found)} passages ({without} parts of a course without corpus got none, "
          f"{sum(0 < len(passages) < args.k for passages in parts.values())} got fewer than {args.k})")
    if found:
        both = sum(p["bm25_rank"] is not None and p["dense_rank"] is not None for p in found)
        print(f"found by both searches {both} ({100 * both / len(found):.0f}%), BM25 only "
              f"{sum(p['dense_rank'] is None for p in found)}, embeddings only {sum(p['bm25_rank'] is None for p in found)}")
        sources = Counter(p["source"].split("/")[-1] for p in found)
        print("passages per source: " + ", ".join(f"{name} {n}" for name, n in sources.most_common()))
        # parts that got exactly the passages of another part of the same problem
        sets = Counter((item["exam_id"], item["problem"], tuple(p["chunk"] for p in parts[
            f"{item['exam_id']}/{item['item_id']}"])) for item in items)
        print(f"parts with the same passages as another part of their problem: "
              f"{sum(n for n in sets.values() if n > 1)} of {len(items)}")
    print(f"-> {out}/passages.json, chunks.jsonl, review.md")


if __name__ == "__main__":
    main()
