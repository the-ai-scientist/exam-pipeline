"""The RAG corpus of the ten courses of v3: Leo's downloads from baugis added to rag-corpus/manifest.csv.

    uv run --extra rag python runs/2026-11-27_rag_corpus.py ~/Downloads ../rag-corpus [--dry-run]

Leo downloaded everything baugis offers for each course of v3 into one folder per course (FOLDERS). This script takes
the PDFs from them, loose or inside zips (also zips inside zips), and adds every PDF that the corpus does not hold yet,
by its SHA-256, to rag-corpus/<course>/extracted/<zip or file name>/ and to the manifest. Other files (Anki decks,
calculator programs, Word and Excel files, images) are counted but not used, and no file is run or opened by another
program. A PDF found in the folders of two courses, such as a summary of Baustatik I and II, gets both courses.

Each new PDF is marked as not used (`use` no, with the reason in `note`) when
- it has almost no text (fewer than MIN_WORDS words per page): a scan, which would need OCR;
- it looks like a past exam: its name says so (EXAM_NAME), or its first two pages have at least two words of an exam's
  cover page (COVER), such as "Legi" or "Prüfungsdauer". Leo's rule: no past exams in the corpus;
- it contains its course's exam in the benchmark: for each part, the share of the five-word sequences of its question,
  and of its solution, that also occur on one page of the document is at least LEAK for the question of any part, or
  for the solutions of ANSWER_KEY parts or more, as an answer key would. A document that shares the solution of one
  or two parts stays in, with those parts in `note`: in Verkehrsplanung, lecture slides and summaries share the
  solution of a part that asks for a definition from the lecture, and a student with those summaries has the same
  definition (Leo's decision, 27 Nov 2026). The Baustatik corpus had at most 1% and 8%.
Rows already in the manifest are kept as they are. Prints counts and file names only, never the text of a document or
of an exam.
"""

import argparse
import csv
import hashlib
import io
import re
import sys
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import exams

FOLDERS = {  # Leo's download folder: the course, as the first word of its exam's ID
    "Baustatik 1": "baustatik-i",
    "Baustatik 2": "baustatik-ii",
    "Geodätische Messtechnik GZ": "geodaetische-messtechnik",
    "Geologie und Petrographie (Basisprüfung)": "geologie-und-petrographie",
    "Grundbau": "grundbau",
    "Hydraulik I": "hydraulik",
    "Hydrology": "hydrology",
    "Stahlbeton I+II": "stahlbeton-i-ii",
    "Verkehrsplanung (Verkehr I)": "verkehrsplanung-verkehr-i",
    "Wasserbau": "wasserbau",
}
SOURCE = "baugis download"
MIN_WORDS = 20  # words per page below which a PDF counts as scanned
LEAK = 0.30  # share of a part's question or solution found on one page, from which a part counts as matched
ANSWER_KEY = 3  # parts whose solutions a document matches, from which it counts as an answer key
# names of past exams, not of summaries for an exam such as "Prüfungszusammenfassung" or "Basisprüfung Zusammenfassung"
EXAM_NAME = re.compile(r"pr(ü|ue)fungsfragen|\bexams?\b|klausur|probepr(ü|ue)fung|pr(ü|ue)fung[ _-]*(hs|fs|\d)",
                       re.IGNORECASE)
COVER = ("legi", "matrikel", "prüfungsdauer", "unterschrift", "erlaubte hilfsmittel", "vorname", "studiengang")
WORD = re.compile(r"[a-zäöüß]+|\d+(?:[.,]\d+)?")
FIELDS = ["path", "course", "source", "pages", "words_per_page", "use", "note", "sha256"]


def shingles(text: str, n: int = 5) -> set[str]:
    words = WORD.findall(text.lower())
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


def nfc(name: str) -> str:
    """A name in composed form: macOS often stores "ü" as "u" and a combining mark, which "ü" in a pattern misses."""
    return unicodedata.normalize("NFC", name)


def member_name(info: zipfile.ZipInfo) -> str:
    """A zip member's name, repaired when a Mac stored UTF-8 without saying so (it then reads as cp437)."""
    if info.flag_bits & 0x800:
        return nfc(info.filename)
    try:
        return nfc(info.filename.encode("cp437").decode("utf-8"))
    except (UnicodeEncodeError, UnicodeDecodeError):
        return nfc(info.filename)


def pdfs_in_zip(data: bytes, inside: str, skipped: Counter) -> list[tuple[str, bytes]]:
    """(path inside the zip, bytes) of every PDF in a zip, nested zips included."""
    found = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            name = member_name(info)
            if info.is_dir() or "__MACOSX" in name or Path(name).name.startswith("._"):
                continue
            suffix = Path(name).suffix.lower()
            if suffix == ".pdf":
                found.append((f"{inside}/{name}", archive.read(info)))
            elif suffix == ".zip":
                found += pdfs_in_zip(archive.read(info), f"{inside}/{Path(name).with_suffix('')}", skipped)
            else:
                skipped[suffix or "(none)"] += 1
    return found


def collect(downloads: Path) -> tuple[dict[str, dict], Counter]:
    """Every PDF of the download folders by SHA-256: its bytes, where it was found and its courses."""
    found: dict[str, dict] = {}
    skipped = Counter()
    for folder, course in FOLDERS.items():
        for path in sorted((downloads / folder).rglob("*")):
            if not path.is_file() or path.name == ".DS_Store":
                continue
            suffix = path.suffix.lower()
            if suffix == ".pdf":
                pdfs = [(nfc(f"{path.stem}/{path.name}"), path.read_bytes())]
            elif suffix == ".zip":
                try:
                    stem = nfc(path.name.removesuffix(".zip").strip().removesuffix(".zip"))  # also "x.zip .zip"
                    pdfs = pdfs_in_zip(path.read_bytes(), stem, skipped)
                except zipfile.BadZipFile:
                    skipped["broken zip"] += 1
                    continue
            else:
                skipped[suffix or "(none)"] += 1
                continue
            for inside, data in pdfs:
                digest = hashlib.sha256(data).hexdigest()
                entry = found.setdefault(digest, {"data": data, "inside": inside, "folder": folder, "courses": []})
                if course not in entry["courses"]:
                    entry["courses"].append(course)
    return found, skipped


def exam_parts() -> dict[str, list[tuple[str, set[str], set[str]]]]:
    """Per course, each part of its benchmark exam: (item ID, sequences of the question, sequences of the solution)."""
    items = exams.load_items([ROOT / "problemdb" / "data"], allow_draft=True)
    parts = defaultdict(list)
    for item in items:
        question = " ".join(filter(None, [item["question"].get("context"), item["question"]["prompt"]]))
        parts[item["exam_id"].split("_")[0]].append((item["item_id"], shingles(question),
                                                    shingles(item["grading"]["solution"] or "")))
    return parts


def check(data: bytes, courses: list[str], parts: dict) -> dict | None:
    """Pages, words per page, whether it looks like an exam, and its highest overlap with its courses' exams; None for
    a file that PyMuPDF cannot read (empty or damaged)."""
    import pymupdf

    try:
        texts = [page.get_text() for page in pymupdf.open(stream=data, filetype="pdf")]
    except (pymupdf.EmptyFileError, pymupdf.FileDataError, RuntimeError):
        return None
    words = sum(len(t.split()) for t in texts)
    cover = sorted({term for term in COVER if term in " ".join(texts[:2]).lower()})
    pages = [shingles(t) for t in texts]
    best = {"question": (0.0, ""), "solution": (0.0, "")}
    matched = {"question": set(), "solution": set()}  # parts of which a page shares at least LEAK
    for course in courses:
        for item, question, solution in parts.get(course, []):
            for page in pages:
                for kind, ref in (("question", question), ("solution", solution)):
                    share = len(ref & page) / len(ref) if ref else 0.0
                    if share > best[kind][0]:
                        best[kind] = (share, f"{course} {item}")
                    if share >= LEAK:
                        matched[kind].add(item)
    return {"pages": len(texts), "words_per_page": round(words / max(1, len(texts))), "cover": cover, **best,
            "matched": {kind: sorted(items) for kind, items in matched.items()}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("downloads", type=Path, help="the folder that holds Leo's course folders")
    parser.add_argument("corpus", type=Path, help="the rag-corpus folder with manifest.csv")
    parser.add_argument("--dry-run", action="store_true", help="check and print, but write nothing")
    args = parser.parse_args()
    manifest = args.corpus / "manifest.csv"
    with manifest.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    known = {row["sha256"] for row in rows}  # the manifest keeps the first 12 characters

    found, skipped = collect(args.downloads.expanduser())
    parts = exam_parts()
    new, already, reasons = [], 0, defaultdict(list)
    for digest, entry in found.items():
        if digest[:12] in known:
            already += 1
            continue
        course = "+".join(entry["courses"])
        info = check(entry["data"], entry["courses"], parts)
        path = f"{entry['courses'][0]}/extracted/{entry['inside']}"
        note = ""
        if info is None:
            info = {"pages": 0, "words_per_page": 0, "cover": [], "question": (0.0, ""), "solution": (0.0, ""),
                    "matched": {"question": [], "solution": []}}
            note = "unreadable: empty or damaged PDF"
        elif info["words_per_page"] < MIN_WORDS:
            note = "scanned: little or no text (needs OCR or page images)"
        elif EXAM_NAME.search(entry["inside"]) or len(info["cover"]) >= 2:
            note = "possibly a past exam: " + ("its name" if EXAM_NAME.search(entry["inside"])
                                               else "cover page with " + ", ".join(info["cover"]))
        elif info["matched"]["question"] or len(info["matched"]["solution"]) >= ANSWER_KEY:
            note = (f"text of the benchmark exam: questions of {','.join(info['matched']['question']) or 'no part'}, "
                    f"solutions of {','.join(info['matched']['solution']) or 'no part'}")
        if not note and info["matched"]["solution"]:  # kept, but the parts are named
            note = (f"kept: shares {100 * info['solution'][0]:.0f}% of the solution of "
                    f"{', '.join(info['matched']['solution'])} (a definition from the lecture), no question")
        new.append({"path": path, "course": course, "source": SOURCE, "pages": info["pages"],
                    "words_per_page": info["words_per_page"], "use": "yes" if not note or note.startswith("kept")
                    else "no", "note": note,
                    "sha256": digest[:12], "_data": entry["data"], "_overlap": (info["question"], info["solution"])})
        if note and not note.startswith("kept"):
            reasons[course].append((path, note))

    print(f"PDFs in the download folders: {len(found)} distinct, {already} of them already in the corpus, "
          f"{len(new)} new")
    print("other files, not used: " + ", ".join(f"{n} {kind}" for kind, n in skipped.most_common()))
    print(f"\n{'course':<28}{'new PDFs':>9}{'used':>6}{'pages used':>11}{'scans':>7}{'exams?':>8}{'exam text':>10}"
          f"{'max question':>13}{'max solution':>13}")
    for course in sorted({r["course"] for r in new}):
        rs = [r for r in new if r["course"] == course]
        used = [r for r in rs if r["use"] == "yes"]
        print(f"{course:<28}{len(rs):>9}{len(used):>6}{sum(r['pages'] for r in used):>11}"
              f"{sum(r['note'].startswith('scanned') for r in rs):>7}{sum(r['note'].startswith('possibly') for r in rs):>8}"
              f"{sum(r['note'].startswith('text of') for r in rs):>10}"
              f"{100 * max([r['_overlap'][0][0] for r in used] or [0]):>12.0f}%"
              f"{100 * max([r['_overlap'][1][0] for r in used] or [0]):>12.0f}%")
    print("  max question / solution: the highest overlap of a used document with its course's exam in the benchmark")
    print("\nLeft out:")
    for course in sorted(reasons):
        for path, note in sorted(reasons[course]):
            print(f"  {path}  [{note}]")
    print("\nUsed documents that share the solution of a part:")
    for r in new:
        if r["note"].startswith("kept"):
            print(f"  {r['path']}  [{r['note']}]")
    print("\nUsed documents with the highest overlap (10% or more):")
    for r in sorted(new, key=lambda r: -max(r["_overlap"][0][0], r["_overlap"][1][0])):
        q, s = r["_overlap"]
        if r["use"] == "yes" and max(q[0], s[0]) >= 0.10:
            print(f"  question {100 * q[0]:3.0f}% ({q[1]}), solution {100 * s[0]:3.0f}% ({s[1]})  {r['path']}")

    if args.dry_run:
        print("\n(dry run: nothing written)")
        return
    for r in new:
        target = args.corpus / r["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(r["_data"])
    with manifest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows + new)
    print(f"\n-> {len(new)} rows added to {manifest}, their PDFs under {args.corpus}/<course>/extracted/")


if __name__ == "__main__":
    main()
