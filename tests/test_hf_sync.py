"""The decisions of hf_sync.py, tested offline; the transfer itself is huggingface_hub's job."""

import hf_sync


def test_pull_takes_remote_changes_and_keeps_local_edits():
    base = {"a.json": "1", "b.json": "1", "c.json": "1", "d.json": "1"}
    local = {
        "a.json": "1",
        "b.json": "2",
        "c.json": "1",
        "d.json": "1",
        "new_here.json": "1",
    }
    remote = {"a.json": "2", "b.json": "1", "d.json": "1", "new_there.json": "1"}
    copy, delete, conflicts = hf_sync.plan_pull(base, local, remote)
    assert copy == ["a.json", "new_there.json"]  # changed only on the dataset
    assert delete == ["c.json"]  # deleted only on the dataset
    assert conflicts == []  # b.json changed only here, new_here.json is only here


def test_pull_reports_files_changed_on_both_sides():
    base = {"a.json": "1", "b.json": "1"}
    local = {"a.json": "2", "c.json": "x"}  # a edited, b deleted, c added here
    remote = {"a.json": "3", "b.json": "2", "c.json": "y"}
    assert hf_sync.plan_pull(base, local, remote)[2] == ["a.json", "b.json", "c.json"]


def test_identical_changes_are_not_conflicts():
    assert hf_sync.plan_pull({"a.json": "1"}, {"a.json": "2"}, {"a.json": "2"}) == (
        [],
        [],
        [],
    )


def test_first_pull_into_empty_folder_copies_everything():
    assert hf_sync.plan_pull({}, {}, {"x/a.json": "1", "x/b.pdf": "2"}) == (
        ["x/a.json", "x/b.pdf"],
        [],
        [],
    )


def test_push_refusals():
    assert hf_sync.push_refusal(None, "head", remote_has_data=False) is None
    assert "run pull first" in hf_sync.push_refusal(None, "head", remote_has_data=True)
    assert hf_sync.push_refusal("head", "head", remote_has_data=True) is None
    assert "moved on" in hf_sync.push_refusal("old", "head", remote_has_data=True)


def test_only_dataset_files_are_synced(tmp_path):
    for name in (
        "x/exam.json",
        "x/a.pdf",
        "x/figures/f.png",
        "x/figures/g.jpg",
        "FIXES.md",
        "index.jsonl",
        "x/.DS_Store",
        "x/notes.txt",
        ".hidden/y.json",
    ):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(name)
    assert sorted(hf_sync.data_files(tmp_path)) == [
        "FIXES.md",
        "x/a.pdf",
        "x/exam.json",
        "x/figures/f.png",
        "x/figures/g.jpg",
    ]
