#!/usr/bin/env python3
"""Extract Simplified Chinese UI keys from Qt .ui, .cpp, and .h files.

Usage:
    python extract_zh_keys.py <project_root> --out extracted_zh.json
    python extract_zh_keys.py <project_root> --dict translations/en_dictionary.json --missing-only
    python extract_zh_keys.py <project_root> --ts translations/app_ru.ts --missing-only
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Set

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

DEFAULT_SKIP_DIRS = {
    ".git",
    ".svn",
    ".hg",
    ".vs",
    ".vscode",
    "CMakeFiles",
    "__pycache__",
    "node_modules",
}

UI_SKIP_PROPERTIES = {
    "styleSheet",
    "objectName",
    "font",
    "icon",
    "pixmap",
    "accessibleName",
}

LOG_LINE_RE = re.compile(
    r"\b(qDebug|qInfo|qWarning|qCritical|qFatal|qCDebug|qCInfo|qCWarning|qCCritical|"
    r"std::cout|std::cerr|fprintf|printf|static_assert)\b"
)

CPP_STRING_RE = re.compile(
    r'(?:u8|u|U|L)?(?:"((?:\\.|[^"\\])*)"|R"([^\s()\\]*)\((.*?)\)\2")',
    re.DOTALL,
)


def should_skip_dir(name: str, extra_skips: Set[str]) -> bool:
    lower = name.lower()
    if name in DEFAULT_SKIP_DIRS or name in extra_skips:
        return True
    if lower.startswith("build") or lower.startswith("cmake-build"):
        return True
    return False


def strip_cpp_comments(source: str) -> str:
    """Remove // and /* */ comments while preserving string literals and newlines."""
    out: List[str] = []
    i = 0
    n = len(source)
    in_string = False
    in_char = False
    escaped = False

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue

        if in_char:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == "'":
                in_char = False
            i += 1
            continue

        if ch == "/" and nxt == "/":
            i += 2
            while i < n and source[i] != "\n":
                i += 1
            continue

        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (source[i] == "*" and source[i + 1] == "/"):
                if source[i] == "\n":
                    out.append("\n")
                i += 1
            i += 2
            continue

        if ch == '"':
            in_string = True
        elif ch == "'":
            in_char = True
        out.append(ch)
        i += 1

    return "".join(out)


def unescape_cpp_string(raw: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        seq = match.group(0)
        mapping = {
            r"\n": "\n",
            r"\r": "\r",
            r"\t": "\t",
            r"\"": '"',
            r"\\": "\\",
        }
        return mapping.get(seq, seq)

    return re.sub(r"\\.", _replace, raw)


def extract_from_ui(path: Path) -> List[tuple[str, int]]:
    results: List[tuple[str, int]] = []
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        print(f"[WARN] Failed to parse UI XML {path}: {exc}", file=sys.stderr)
        return results

    root = tree.getroot()
    parent_map = {child: parent for parent in root.iter() for child in parent}

    for elem in root.iter("string"):
        if elem.attrib.get("notr") == "true":
            continue
        text = elem.text or ""
        if not CJK_RE.search(text):
            continue
        parent = parent_map.get(elem)
        if parent is not None and parent.tag == "property":
            if parent.attrib.get("name") in UI_SKIP_PROPERTIES:
                continue
        results.append((text, 0))
    return results


def extract_from_cpp(path: Path, include_logs: bool) -> List[tuple[str, int]]:
    results: List[tuple[str, int]] = []
    content = path.read_text(encoding="utf-8", errors="replace")
    cleaned = strip_cpp_comments(content)
    lines = cleaned.splitlines()

    for line_no, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if not include_logs and LOG_LINE_RE.search(line):
            continue
        for match in CPP_STRING_RE.finditer(line):
            if match.group(1) is not None:
                text = unescape_cpp_string(match.group(1))
            else:
                text = match.group(3) or ""
            if CJK_RE.search(text):
                results.append((text, line_no))
    return results


def load_existing_from_json(path: Path) -> Set[str]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Dictionary must be a JSON object: {path}")
    return set(data.keys())


def load_existing_from_ts(path: Path) -> Set[str]:
    tree = ET.parse(path)
    root = tree.getroot()
    keys: Set[str] = set()
    for message in root.iter("message"):
        source = message.find("source")
        translation = message.find("translation")
        if source is None or not source.text:
            continue
        if translation is not None and translation.attrib.get("type") == "obsolete":
            continue
        keys.add(source.text)
    return keys


def iter_source_files(root: Path, skip_dirs: Set[str], skip_tests: bool) -> Iterable[Path]:
    exts = {".ui", ".cpp", ".cc", ".cxx", ".h", ".hpp"}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in exts:
            continue
        rel_parts = path.relative_to(root).parts[:-1]
        if any(should_skip_dir(part, skip_dirs) for part in rel_parts):
            continue
        lower_name = path.name.lower()
        if skip_tests and (
            lower_name.endswith("_tests.cpp")
            or lower_name.endswith("_test.cpp")
            or lower_name.endswith("_regression.cpp")
            or "smoke" in lower_name
        ):
            continue
        yield path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract Simplified Chinese UI keys from Qt .ui/.cpp/.h files."
    )
    parser.add_argument("root", type=Path, help="Qt project root directory")
    parser.add_argument("--dict", dest="dict_path", type=Path, help="Existing JSON dictionary to diff against")
    parser.add_argument("--ts", dest="ts_path", type=Path, help="Existing Qt .ts file to diff against")
    parser.add_argument("--missing-only", action="store_true", help="Only output keys missing from --dict / --ts")
    parser.add_argument("--with-locations", action="store_true", help="Output source file locations instead of empty value map")
    parser.add_argument("--include-tests", action="store_true", help="Include *_tests.cpp / *_regression.cpp files")
    parser.add_argument("--include-logs", action="store_true", help="Include qDebug/qWarning/std::cout lines")
    parser.add_argument("--exclude-dir", action="append", default=[], help="Additional directory names to skip")
    parser.add_argument("--out", type=Path, help="Write JSON output to file (UTF-8)")
    args = parser.parse_args()

    root = args.root.resolve()
    if not root.is_dir():
        print(f"[ERROR] Root directory does not exist: {root}", file=sys.stderr)
        return 2

    existing: Set[str] = set()
    if args.dict_path:
        existing |= load_existing_from_json(args.dict_path)
    if args.ts_path:
        existing |= load_existing_from_ts(args.ts_path)

    occurrences: Dict[str, List[str]] = defaultdict(list)
    skip_dirs = set(args.exclude_dir)
    scanned_files = 0

    for file_path in iter_source_files(root, skip_dirs, skip_tests=not args.include_tests):
        scanned_files += 1
        rel = file_path.relative_to(root).as_posix()
        items = (
            extract_from_ui(file_path)
            if file_path.suffix.lower() == ".ui"
            else extract_from_cpp(file_path, include_logs=args.include_logs)
        )
        for text, line_no in items:
            loc = f"{rel}:{line_no}" if line_no > 0 else rel
            if loc not in occurrences[text]:
                occurrences[text].append(loc)

    keys = sorted(occurrences.keys())
    if args.missing_only and (args.dict_path or args.ts_path):
        keys = [k for k in keys if k not in existing]

    if args.with_locations:
        payload = {k: occurrences[k] for k in keys}
    else:
        payload = {k: "" for k in keys}

    rendered = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"Scanned {scanned_files} files -> wrote {len(keys)} Chinese keys to {args.out}")
    else:
        sys.stdout.write(rendered)
        print(f"# Scanned {scanned_files} files, found {len(keys)} Chinese keys", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
