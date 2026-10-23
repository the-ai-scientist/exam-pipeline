"""A small invented exam (not real data) built fresh for each test, so tests can break it one rule at a time."""

import hashlib
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import problemdb as db  # noqa: E402

PROBLEM_1 = {
    "label": "1",
    "points": 5,
    "status": "reviewed",
    "context": "A tank holds water of depth $h = 2$ m, as shown in the figure.",
    "figures": [
        {"id": "fig1", "file": "figures/1_fig1.png", "role": "question"},
        {"id": "sol1", "file": "figures/1_sol1.png", "role": "solution"},
    ],
    "parts": [
        {
            "label": "a",
            "prompt": "Compute the pressure $p$ at the bottom of the tank.",
            "points": 3,
            "answer_type": ["derivation"],
            "figures": ["fig1"],
            "solution_figures": ["sol1"],
            "solution": "$p = \\rho g h = 1000 \\cdot 9.81 \\cdot 2 = 19.6$ kPa",
            "rubric": [
                {"id": "formula", "points": 1, "criterion": "uses p = rho g h"},
                {
                    "id": "result",
                    "points": 2,
                    "criterion": "p = 19.6 kPa",
                    "allowed": [0, 2],
                },
            ],
            "rubric_source": "official",
        },
        {
            "label": "b",
            "prompt": "Which law applies? (A) Pascal (B) Ohm (C) Hooke",
            "points": 2,
            "answer_type": ["choice"],
            "figures": [],
            "solution_figures": [],
            "solution": "A",
            "rubric": [
                {"id": "key", "points": 2, "criterion": "chooses A", "allowed": [0, 2]}
            ],
            "rubric_source": "official",
        },
    ],
}
PROBLEM_2 = {
    "label": "2",
    "points": 4,
    "status": "reviewed",
    "context": "",
    "figures": [],
    "parts": [
        {
            "label": "a",
            "prompt": "Sketch the pressure distribution over depth and explain its shape.",
            "points": 3,
            "answer_type": ["drawing", "explanation"],
            "figures": [],
            "solution_figures": [],
            "solution": "Linear from 0 at the surface to 19.6 kPa at the bottom, because pressure grows with depth.",
            "rubric": [
                {
                    "id": "sketch",
                    "points": 1,
                    "criterion": "the sketch",
                    "excluded": "answer is a drawing",
                },
                {
                    "id": "why",
                    "points": 2,
                    "criterion": "explains the linear growth with depth",
                },
            ],
            "rubric_source": "derived",
        },
        {
            "label": "b",
            "prompt": "Discuss the field measurement.",
            "points": 1,
            "answer_type": ["explanation"],
            "figures": [],
            "solution_figures": [],
            "solution": "",
            "rubric": [
                {
                    "id": "na",
                    "points": 1,
                    "criterion": "no reference answer",
                    "excluded": "no reference answer",
                }
            ],
            "rubric_source": "official",
        },
    ],
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def exam_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "data" / "demo" / "2020_hs"
    (folder / "figures").mkdir(parents=True)
    for name in ("demo_2020_hs.pdf", "demo_2020_hs_solution.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4 invented " + name.encode())
    for name in ("1_fig1.png", "1_sol1.png"):
        Image.new("RGB", (8, 8), "white").save(folder / "figures" / name)
    db.write_json(
        folder / "exam.json",
        {
            "exam_id": "demo_2020_hs",
            "course": "Demo Hydraulics",
            "year": 2020,
            "term": "hs",
            "language": "en",
            "declared_total": 9,
            "sources": {
                "handout": {
                    "file": "demo_2020_hs.pdf",
                    "sha256": sha(folder / "demo_2020_hs.pdf"),
                },
                "solution": {
                    "file": "demo_2020_hs_solution.pdf",
                    "sha256": sha(folder / "demo_2020_hs_solution.pdf"),
                },
            },
            "instructions": "",
            "notes": "",
        },
    )
    db.write_json(folder / "problems" / "1.json", PROBLEM_1)
    db.write_json(folder / "problems" / "2.json", PROBLEM_2)
    return folder
