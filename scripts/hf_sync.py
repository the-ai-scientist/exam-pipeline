"""Sync data/ with the private Hugging Face dataset.

    uv run python scripts/hf_sync.py pull                     # take the dataset's latest changes
    uv run python scripts/hf_sync.py push -m "Hydrology reviewed"
    uv run python scripts/hf_sync.py fetch <commit> --out <folder>   # an exact version, e.g. for a benchmark run

pull and push behave like a careful git without branches. .hf_state.json remembers the commit and the file
hashes of your last pull or push. pull takes the dataset's changes, keeps your own edits, and stops at a file
that both sides changed (--force takes the dataset's version). push refuses unless the dataset is private,
validate.py passes and your last pull is the dataset's latest commit, so a teammate's upload is never
overwritten. HF_DATASET (the dataset ID) and HF_TOKEN come from the environment or from the git-ignored .env
(see .env.example); without a token, a login made with `hf auth login` is used.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import problemdb as db
import validate

DATASET_FILES = ("*.json", "*.md", "*.pdf", "*.png", "*.jpg", "*.jpeg")  # *.md: e.g. FIXES.md
SKIP = (
    "index.jsonl",
    "*.DS_Store",
)  # index.jsonl is rebuilt by validate.py, so it is never synced
STATE = db.ROOT / ".hf_state.json"


def is_dataset_file(relative: str) -> bool:
    name = relative.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(name, pattern) for pattern in DATASET_FILES) and not any(
        fnmatch.fnmatch(relative, pattern) or fnmatch.fnmatch(name, pattern)
        for pattern in SKIP
    )


def data_files(folder: Path) -> dict[str, str]:
    """{path relative to folder: sha256} for every file that belongs in the dataset."""
    files = {}
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder).as_posix()
        if (
            path.is_file()
            and is_dataset_file(relative)
            and not relative.startswith(".")
        ):
            files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def plan_pull(
    base: dict[str, str], local: dict[str, str], remote: dict[str, str]
) -> tuple[list, list, list]:
    """Three-way merge by file. Returns (paths to copy from the remote, paths to delete, conflicts)."""
    copy, delete, conflicts = [], [], []
    for path in sorted(set(base) | set(local) | set(remote)):
        b, l, r = base.get(path), local.get(path), remote.get(path)
        if l == r or r == b:
            continue  # nothing to take: same on both sides, or only changed here
        if l != b:
            conflicts.append(path)  # changed here and on the dataset
        elif r is None:
            delete.append(path)
        else:
            copy.append(path)
    return copy, delete, conflicts


def push_refusal(
    base_commit: str | None, head_commit: str, remote_has_data: bool
) -> str | None:
    """Why a push must not happen now, or None."""
    if base_commit is None:
        return (
            "the dataset already holds data you never pulled; run pull first"
            if remote_has_data
            else None
        )
    if base_commit != head_commit:
        return (
            f"the dataset moved on since your last pull or push ({base_commit[:8]} -> {head_commit[:8]}); "
            "run pull first"
        )
    return None


def load_state() -> dict:
    return (
        json.loads(STATE.read_text())
        if STATE.exists()
        else {"commit": None, "files": {}}
    )


def save_state(commit: str, files: dict[str, str]) -> None:
    STATE.write_text(json.dumps({"commit": commit, "files": files}, indent=2) + "\n")


def setting(name: str) -> str | None:
    """A setting from the environment, or else from the git-ignored .env next to pyproject.toml."""
    if os.environ.get(name):
        return os.environ[name]
    env = db.ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == name and value.strip():
                return value.strip().strip("'\"")
    return None


def dataset_id(override: str | None) -> str:
    repo = override or setting("HF_DATASET")
    if not repo:
        sys.exit(
            "Set HF_DATASET in .env (copy .env.example), e.g. HF_DATASET=my-org/exam-problems."
        )
    return repo


def token() -> str | None:
    return setting(
        "HF_TOKEN"
    )  # None: huggingface_hub then uses a login made with `hf auth login`, if any


def connect(repo: str):
    from huggingface_hub import HfApi

    api = HfApi(token=token())
    info = api.repo_info(repo, repo_type="dataset")
    return api, info


def download(api, repo: str, revision: str, out: Path) -> None:
    from huggingface_hub import snapshot_download

    snapshot_download(
        repo,
        repo_type="dataset",
        revision=revision,
        local_dir=out,
        token=api.token,
        allow_patterns=list(DATASET_FILES),
    )
    shutil.rmtree(
        out / ".cache", ignore_errors=True
    )  # huggingface_hub's own bookkeeping


def cmd_pull(args, repo: str) -> int:
    api, info = connect(repo)
    if not info.private:
        print(
            f"warning: {repo} is PUBLIC; make it private on huggingface.co before anything else"
        )
    state = load_state()
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp)
        download(api, repo, info.sha, snapshot)
        remote = data_files(snapshot)
        copy, delete, conflicts = plan_pull(state["files"], data_files(db.DATA), remote)
        if conflicts and not args.force:
            print("Changed both here and on the dataset:")
            for path in conflicts:
                print(f"  {path}")
            print(
                "Nothing was changed. Copy your versions aside, then run pull --force to take the dataset's."
            )
            return 1
        for path in copy + (conflicts if args.force else []):
            target = db.DATA / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(snapshot / path, target)
        for path in delete:
            (db.DATA / path).unlink()
        save_state(info.sha, remote)
    print(
        f"pulled {info.sha[:8]}: {len(copy)} updated, {len(delete)} deleted"
        + (
            f", {len(conflicts)} conflict(s) replaced by the dataset's version"
            if args.force
            else ""
        )
    )
    return 0


def cmd_push(args, repo: str) -> int:
    api, info = connect(repo)
    if not info.private:
        sys.exit(f"Refusing: {repo} is not private.")
    state = load_state()
    remote_has_data = any(
        is_dataset_file(path) for path in api.list_repo_files(repo, repo_type="dataset")
    )
    refusal = push_refusal(state["commit"], info.sha, remote_has_data)
    if refusal:
        sys.exit(f"Refusing: {refusal}.")
    if validate.main([str(db.DATA)]) != 0:
        sys.exit("Refusing: validate.py found errors.")
    local = data_files(db.DATA)
    if local == state["files"]:
        print("nothing to push")
        return 0
    commit = api.upload_folder(
        repo_id=repo,
        repo_type="dataset",
        folder_path=db.DATA,
        commit_message=args.message,
        parent_commit=info.sha,  # the hub rejects the commit if someone pushed in the meantime
        allow_patterns=list(DATASET_FILES),
        ignore_patterns=list(SKIP),
        delete_patterns=list(DATASET_FILES),  # files deleted here are deleted there
    )
    save_state(commit.oid, local)
    print(f"pushed {commit.oid[:8]}: {commit.commit_url}")
    return 0


def cmd_fetch(args, repo: str) -> int:
    out = args.out.expanduser()
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} is not empty")
    api, _ = connect(repo)
    download(api, repo, args.revision, out)
    print(f"{len(data_files(out))} files of {args.revision} -> {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--repo", help="dataset ID, overriding HF_DATASET")
    commands = parser.add_subparsers(dest="command", required=True)
    pull = commands.add_parser(
        "pull", help="take the dataset's latest changes into data/"
    )
    pull.add_argument(
        "--force", action="store_true", help="on a conflict, take the dataset's version"
    )
    push = commands.add_parser("push", help="upload data/ as a new commit")
    push.add_argument("-m", "--message", required=True, help="commit message")
    fetch = commands.add_parser(
        "fetch", help="download one exact version into another folder"
    )
    fetch.add_argument("revision", help="commit ID")
    fetch.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    repo = dataset_id(args.repo)
    return {"pull": cmd_pull, "push": cmd_push, "fetch": cmd_fetch}[args.command](
        args, repo
    )


if __name__ == "__main__":
    sys.exit(main())
