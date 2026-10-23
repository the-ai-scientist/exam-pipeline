import json
from pathlib import Path

import pytest

import problemdb as db
import validate


def edit(path: Path, change) -> None:
    data = db.load_json(path)
    change(data)
    db.write_json(path, data)


def problem(exam_dir: Path, label: str = "1") -> Path:
    return exam_dir / "problems" / f"{label}.json"


def errors(exam_dir: Path) -> str:
    return "\n".join(validate.check_exam(exam_dir).errors)


def warnings(exam_dir: Path) -> str:
    return "\n".join(validate.check_exam(exam_dir).warnings)


# --- the valid exam ---------------------------------------------------------------------------------------


def test_valid_exam_passes(exam_dir):
    report = validate.check_exam(exam_dir)
    assert report.errors == []
    assert report.summary.startswith(
        "2 problems, 9 points = 7 scoreable + 2 excluded, 0 draft"
    )


def test_folder_without_exam_json_is_not_extracted(exam_dir):
    (exam_dir / "exam.json").unlink()
    assert validate.check_exam(exam_dir) is None


# --- one test per rule ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "change, expected",
    [
        (lambda e: e.update(exam_id="demo_2021_hs"), "should be 'demo_2020_hs'"),
        (
            lambda e: e["sources"]["handout"].update(sha256="0" * 64),
            "does not match its sha256",
        ),
        (
            lambda e: e["sources"]["solution"].update(file="missing.pdf"),
            "does not exist",
        ),
        (lambda e: e.update(declared_total=10), "not the declared total 10"),
        (lambda e: e.update(extra="x"), "Additional properties"),
        (lambda e: e.update(term="winter"), "is not one of"),
    ],
)
def test_exam_rules(exam_dir, change, expected):
    edit(exam_dir / "exam.json", change)
    assert expected in errors(exam_dir)


@pytest.mark.parametrize(
    "change, expected",
    [
        (lambda p: p.update(label="9"), "does not match the file name"),
        (lambda p: p.update(points=6), "parts add up to 5"),
        (lambda p: p["parts"][0]["rubric"][0].update(points=2), "rubric adds up to 4"),
        (lambda p: p["parts"][1].update(label="a"), "duplicate part labels"),
        (lambda p: p["parts"][1].update(solution=""), "choice part needs the key"),
        (
            lambda p: p["parts"][0]["rubric"][1].update(allowed=[2, 0]),
            "sorted without repeats",
        ),
        (
            lambda p: p["parts"][0]["rubric"][1].update(allowed=[0, 1]),
            "must include 0 and 2",
        ),
        (
            lambda p: p["parts"][0]["rubric"][1].update(allowed=[0, 2, 3]),
            "goes above 2",
        ),
        (
            lambda p: p["parts"][0].update(figures=["sol1"]),
            "may only reference question figures",
        ),
        (lambda p: p["parts"][0].update(figures=["nope"]), "unknown figure"),
        (
            lambda p: p["parts"][0].update(solution_figures=["fig1"]),
            "solution_figures may only reference solution figures",
        ),
        (
            lambda p: p["parts"][0].update(solution_figures=["nope"]),
            "unknown figure 'nope' in solution_figures",
        ),
        (
            lambda p: p["parts"][0]["rubric"][1].update(id="Formula"),
            "criterion IDs must be unique",
        ),
        (lambda p: p["parts"][0]["rubric"][1].pop("id"), "'id' is a required property"),
        (lambda p: p["parts"][0]["rubric"][1].update(id="a.b"), "does not match"),
        (
            lambda p: p["parts"][0].pop("solution_figures"),
            "'solution_figures' is a required property",
        ),
        (
            lambda p: p["figures"][0].update(file="figures/missing.png"),
            "does not exist",
        ),
        (lambda p: p["figures"].append(dict(p["figures"][0])), "duplicate figure IDs"),
        (
            lambda p: p["parts"][0].update(answer_type=["derivation", "derivation"]),
            "non-unique",
        ),
        (lambda p: p["parts"][0].update(answer_type=[]), "should be non-empty"),
        (
            lambda p: p["parts"][0]["rubric"][0].update(criterion="two\nlines"),
            "does not match",
        ),
        (lambda p: p.update(status="done"), "is not one of"),
        (
            lambda p: p["parts"][0].update(
                prompt="$\\frac{a}{b}$".replace("\\f", "\f")
            ),
            "form feed",
        ),
        (
            lambda p: p["parts"][0].update(solution="$\\beta$".replace("\\b", "\b")),
            "backspace",
        ),
    ],
)
def test_problem_rules(exam_dir, change, expected):
    edit(problem(exam_dir), change)
    assert expected in errors(exam_dir)


def test_duplicate_keys_are_rejected(exam_dir):
    path = problem(exam_dir)
    path.write_text(
        path.read_text().replace(
            '"status": "reviewed"', '"status": "reviewed", "status": "draft"'
        )
    )
    assert "duplicate keys ['status']" in errors(exam_dir)


def test_non_ascii_path_is_rejected(exam_dir):
    (exam_dir / "figures" / "1_fig1.png").rename(exam_dir / "figures" / "1_fïg1.png")
    assert "not plain ASCII" in errors(exam_dir)


def test_single_unlabelled_part(exam_dir):
    edit(
        problem(exam_dir, "2"),
        lambda p: (
            p.update(points=3),
            p["parts"].pop(),
            p["parts"][0].update(label=""),
        ),
    )
    edit(exam_dir / "exam.json", lambda e: e.update(declared_total=8))
    assert errors(exam_dir) == ""
    two = db.load_json(problem(exam_dir, "2"))
    assert db.item_id(two, two["parts"][0]) == "2"
    edit(problem(exam_dir), lambda p: p["parts"][0].update(label=""))
    assert "only a problem with a single part" in errors(exam_dir)


def test_choice_without_key_is_fine_when_excluded(exam_dir):
    edit(
        problem(exam_dir),
        lambda p: (
            p["parts"][1].update(solution=""),
            p["parts"][1]["rubric"][0].update(excluded="no key"),
        ),
    )
    assert errors(exam_dir) == ""


def test_quarter_points_in_allowed_are_warned(exam_dir):
    edit(
        problem(exam_dir),
        lambda p: p["parts"][0]["rubric"][1].update(allowed=[0, 0.25, 0.5, 1, 2]),
    )
    assert "0.25 are finer than the default grid" in warnings(exam_dir)


def test_year_and_term_must_match_the_folder(exam_dir):
    edit(exam_dir / "exam.json", lambda e: e.update(term="fs"))
    assert "the folder is 2020_hs" in errors(exam_dir)


def test_item_ids_are_unique_across_problems(exam_dir):
    clash = {
        "label": "2.a",
        "points": 1,
        "status": "reviewed",
        "context": "",
        "figures": [],
        "parts": [
            {
                "label": "",
                "prompt": "Q?",
                "points": 1,
                "answer_type": ["explanation"],
                "figures": [],
                "solution_figures": [],
                "solution": "A.",
                "rubric": [{"id": "a", "points": 1, "criterion": "A"}],
                "rubric_source": "official",
            }
        ],
    }
    db.write_json(exam_dir / "problems" / "2.a.json", clash)
    assert "item ID 2.a also occurs" in errors(exam_dir)


def test_part_labels_are_compared_ignoring_case(exam_dir):
    edit(problem(exam_dir), lambda p: p["parts"][1].update(label="A"))
    assert "duplicate part labels" in errors(exam_dir)


def test_question_figure_used_by_no_part_is_warned(exam_dir):
    edit(problem(exam_dir), lambda p: p["parts"][0].update(figures=[]))
    assert "question figure 'fig1' is used by no part" in warnings(exam_dir)


def test_criteria_off_the_half_point_grid_need_no_allowed_list(exam_dir):
    edit(
        problem(exam_dir),
        lambda p: (
            p["parts"][0]["rubric"][0].update(points=0.25),
            p["parts"][0]["rubric"].append(
                {"id": "units", "points": 0.75, "criterion": "units"}
            ),
        ),
    )
    assert errors(exam_dir) == "" and warnings(exam_dir) == ""


@pytest.mark.parametrize(
    "points, grid",
    [
        (0.25, [0, 0.25]),
        (0.75, [0, 0.5, 0.75]),
        (1, [0, 0.5, 1]),
        (3.5, [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5]),
    ],
)
def test_default_score_grid(points, grid):
    assert db.score_grid({"points": points}) == grid


def test_allowed_list_overrides_the_default_grid():
    assert db.score_grid({"points": 1, "allowed": [0, 0.25, 1]}) == [0, 0.25, 1]


def test_figure_with_two_roles_is_rejected(exam_dir):
    edit(
        problem(exam_dir, "2"),
        lambda p: (
            p["figures"].append(
                {"id": "f", "file": "figures/1_sol1.png", "role": "question"}
            ),
            p["parts"][0]["figures"].append("f"),
        ),
    )
    assert "used both as a question and as a solution figure" in errors(exam_dir)


def test_figure_file_under_two_ids_is_rejected(exam_dir):
    edit(
        problem(exam_dir),
        lambda p: p["figures"].append(
            {"id": "fig2", "file": "figures/1_fig1.png", "role": "question"}
        ),
    )
    assert "declared under more than one figure ID" in errors(exam_dir)


@pytest.mark.parametrize(
    "change, expected",
    [
        (
            lambda p: p.update(context=p["context"] + " " + p["parts"][1]["prompt"]),
            "the context repeats the prompt",
        ),
        (
            lambda p: p["parts"][0].update(solution="p = 19.6 кPa"),
            "another writing system (CYRILLIC)",
        ),
        (lambda p: p["parts"][0].update(prompt="   "), "blank prompt"),
        (
            lambda p: p["parts"][0]["rubric"][0].update(criterion="  "),
            "blank criterion text",
        ),
    ],
)
def test_rules_of_the_pipeline_check(exam_dir, change, expected):
    edit(problem(exam_dir), change)
    assert expected in errors(exam_dir)


def test_text_printed_on_the_handout_is_not_a_leak(exam_dir, monkeypatch):
    edit(
        problem(exam_dir),
        lambda p: p["parts"][0].update(
            prompt=p["parts"][0]["prompt"] + " Hint: " + p["parts"][0]["solution"]
        ),
    )
    assert "sequence(s) of the solution" in warnings(exam_dir)
    printed = validate.ngrams(db.load_json(problem(exam_dir))["parts"][0]["solution"])
    monkeypatch.setattr(validate, "handout_ngrams", lambda exam_dir, exam: printed)
    assert "sequence(s) of the solution" not in warnings(exam_dir)


def test_instructions_reach_the_solver(exam_dir):
    edit(
        exam_dir / "exam.json",
        lambda e: e.update(instructions="Resultate mit Einheiten versehen."),
    )
    view = db.solver_view(db.load_exam(exam_dir), db.load_json(problem(exam_dir)))
    assert view["instructions"] == "Resultate mit Einheiten versehen."


def test_choice_without_key_is_one_error(exam_dir):
    edit(problem(exam_dir), lambda p: p["parts"][1].update(solution=""))
    assert errors(exam_dir).count("problems/1.json part b") == 1


def test_solution_figure_used_by_no_part_is_warned(exam_dir):
    edit(problem(exam_dir), lambda p: p["parts"][0].update(solution_figures=[]))
    assert "solution figure 'sol1' is used by no part, so no grader" in warnings(
        exam_dir
    )


def test_grader_view_lists_solution_figures_per_part(exam_dir):
    view = db.grader_view(db.load_exam(exam_dir), db.load_json(problem(exam_dir)))
    assert view["solution_figures"] == {"a": ["figures/1_sol1.png"], "b": []}


def test_solver_view_never_shows_solution_figures(exam_dir):
    view = db.solver_view(db.load_exam(exam_dir), db.load_json(problem(exam_dir)))
    assert "1_sol1" not in json.dumps(view)


def test_empty_solution_needs_every_criterion_excluded(exam_dir):
    edit(problem(exam_dir, "2"), lambda p: p["parts"][1]["rubric"][0].pop("excluded"))
    assert "empty solution" in errors(exam_dir)


@pytest.mark.parametrize(
    "change, expected",
    [
        (lambda p: p["parts"][0].update(prompt="$x\nabla$"), "line break inside $...$"),
        (
            lambda p: p["parts"][0].update(
                prompt=p["parts"][0]["prompt"] + " Hint: " + p["parts"][0]["solution"]
            ),
            "sequence(s) of the solution",
        ),
    ],
)
def test_warnings(exam_dir, change, expected):
    edit(problem(exam_dir), change)
    assert expected in warnings(exam_dir)


def test_unreferenced_figure_is_warned(exam_dir):
    (exam_dir / "figures" / "extra.png").write_bytes(b"")
    assert "extra.png is not referenced" in warnings(exam_dir)


# --- views ------------------------------------------------------------------------------------------------


def test_solver_view_shows_only_printed_text(exam_dir):
    exam = db.load_exam(exam_dir)
    one = db.solver_view(exam, db.load_json(problem(exam_dir)))
    text = json.dumps(one)
    assert one["parts"][0]["figures"] == ["figures/1_fig1.png"]
    for hidden in (
        "solution",
        "rubric",
        "1_sol1",
        "19.6",
        "sha256",
        "rubric_source",
        "status",
    ):
        assert hidden not in text
    two = db.solver_view(exam, db.load_json(problem(exam_dir, "2")))
    assert [part["label"] for part in two["parts"]] == [
        "a"
    ]  # b has nothing left to grade
    assert (
        two["parts"][0]["points"] == 2
    )  # graded out of 2: the sketch criterion is excluded


def test_grader_view_hides_provenance_only(exam_dir):
    view = db.grader_view(db.load_exam(exam_dir), db.load_json(problem(exam_dir)))
    assert "sources" not in view and view["problem"]["parts"][0]["solution"]


# --- index ------------------------------------------------------------------------------------------------


def test_index_lists_problems(exam_dir):
    rows = validate.index_rows(exam_dir.parent.parent)
    assert [(row["problem"], row["scoreable_points"]) for row in rows] == [
        ("1", 5),
        ("2", 2),
    ]
    assert rows[1]["answer_types"] == ["drawing", "explanation"]
