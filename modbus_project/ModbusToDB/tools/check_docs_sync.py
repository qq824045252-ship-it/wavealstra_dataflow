from __future__ import annotations

import argparse
import subprocess
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
MODBUS_ROOT = REPO_ROOT / "ModbusToDB"
INDEX_DOC = MODBUS_ROOT / "文档索引.md"
ZERO_SHA = "0000000000000000000000000000000000000000"


@dataclass(frozen=True)
class Change:
    status: str
    path: Path
    old_path: Path | None = None


def _run_git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed with exit code {result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )
    return result.stdout


def _parse_name_status(output: str) -> list[Change]:
    changes: list[Change] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split("\t")
        status = parts[0]
        if status[:1] in {"R", "C"} and len(parts) >= 3:
            old_path = Path(parts[1])
            new_path = Path(parts[2])
            changes.append(Change(status=status, path=new_path, old_path=old_path))
        elif len(parts) >= 2:
            changes.append(Change(status=status, path=Path(parts[1])))
    return changes


def _collect_changes(staged: bool, from_ref: str | None, to_ref: str | None) -> list[Change]:
    if staged:
        output = _run_git(
            "diff",
            "--cached",
            "--name-status",
            "--diff-filter=ACMRTUXB",
        )
        return _parse_name_status(output)

    if not from_ref or not to_ref:
        raise ValueError("either --staged or both --from-ref/--to-ref must be provided")

    if from_ref == ZERO_SHA:
        root_commits = _run_git("rev-list", "--max-parents=0", to_ref).splitlines()
        if not root_commits:
            raise RuntimeError(f"unable to determine root commit for {to_ref}")
        from_ref = root_commits[-1]

    output = _run_git(
        "diff",
        "--name-status",
        "--diff-filter=ACMRTUXB",
        f"{from_ref}..{to_ref}",
    )
    return _parse_name_status(output)


def _is_under_modbus_to_db(path: Path) -> bool:
    parts = path.as_posix().split("/")
    return len(parts) >= 2 and parts[0] == "ModbusToDB"


def _normalized_modbus_path(path: Path) -> Path:
    return Path(*path.as_posix().split("/"))


def _is_python(path: Path) -> bool:
    return _is_under_modbus_to_db(path) and path.suffix == ".py"


def _is_markdown(path: Path) -> bool:
    return _is_under_modbus_to_db(path) and path.suffix == ".md"


def _expected_doc_for_py(path: Path) -> Path:
    return path.with_suffix(".md")


def _format_path(path: Path) -> str:
    return path.as_posix()


def _path_in_changes(target: Path, changes: list[Change]) -> bool:
    for change in changes:
        if _normalized_modbus_path(change.path) == target:
            return True
        if change.old_path and _normalized_modbus_path(change.old_path) == target:
            return True
    return False


def check_docs_sync(changes: list[Change]) -> list[str]:
    errors: list[str] = []

    python_changes = [
        _normalized_modbus_path(change.path)
        for change in changes
        if _is_python(change.path)
    ]

    for py_path in python_changes:
        expected_doc = _expected_doc_for_py(py_path)
        if not _path_in_changes(expected_doc, changes):
            errors.append(
                f"Python 文件已修改，但对应文档未同步: {_format_path(py_path)} -> 需要同步 {_format_path(expected_doc)}"
            )

    index_rel = INDEX_DOC.relative_to(REPO_ROOT)
    index_needed = False
    for change in changes:
        if change.status[:1] in {"A", "D"} and _is_markdown(change.path):
            if _normalized_modbus_path(change.path) != index_rel:
                index_needed = True
                break
        if change.status[:1] in {"R", "C"}:
            if change.old_path and _is_markdown(change.old_path) and _normalized_modbus_path(change.old_path) != index_rel:
                index_needed = True
                break
            if _is_markdown(change.path) and _normalized_modbus_path(change.path) != index_rel:
                index_needed = True
                break

    if index_needed and not _path_in_changes(index_rel, changes):
        errors.append(
            "检测到 ModbusToDB 下的 .md 文件新增、删除或重命名，但没有同步更新 "
            f"{_format_path(index_rel)}"
        )

    return errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="检查 ModbusToDB 中的 Python 代码修改是否同步更新对应的 Markdown 文档。"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--staged",
        action="store_true",
        help="检查 git 暂存区的变更，适合 pre-commit。",
    )
    mode.add_argument("--from-ref", help="起始 git ref，用于 CI 或本地对比。")
    parser.add_argument(
        "--to-ref",
        help="结束 git ref，与 --from-ref 配合使用。未指定时默认使用 HEAD。",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    from_ref = None if args.staged else args.from_ref
    to_ref = None if args.staged else (args.to_ref or "HEAD")
    changes = _collect_changes(args.staged, from_ref, to_ref)

    modbus_changes = [change for change in changes if _is_under_modbus_to_db(change.path)]
    modbus_changes.extend(
        change
        for change in changes
        if change.old_path and _is_under_modbus_to_db(change.old_path)
    )
    # Preserve order while dropping duplicates that may arise from rename handling.
    unique_changes: list[Change] = []
    seen: set[tuple[str, str | None, str | None]] = set()
    for change in modbus_changes:
        key = (
            change.status,
            _format_path(_normalized_modbus_path(change.path)),
            _format_path(_normalized_modbus_path(change.old_path)) if change.old_path else None,
        )
        if key in seen:
            continue
        seen.add(key)
        unique_changes.append(
            Change(
                status=change.status,
                path=_normalized_modbus_path(change.path),
                old_path=_normalized_modbus_path(change.old_path) if change.old_path else None,
            )
        )

    if not unique_changes:
        print("ModbusToDB docs sync: no relevant changes detected.")
        return 0

    errors = check_docs_sync(unique_changes)
    if errors:
        print("ModbusToDB 文档同步检查失败:")
        for item in errors:
            print(f"- {item}")
        print("")
        print("受影响文件:")
        for change in unique_changes:
            if change.old_path:
                print(f"- {change.status}\t{_format_path(change.old_path)} -> {_format_path(change.path)}")
            else:
                print(f"- {change.status}\t{_format_path(change.path)}")
        return 1

    print("ModbusToDB docs sync: passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
