#!/usr/bin/env python3
"""Validate Chinese-canonical Qt translation dictionaries (.json or .ts).

Checks:
  1. Valid strings, non-empty translations, no NUL bytes, no unfinished .ts entries.
  2. Placeholder (%1..%99) multiset consistency between source and target.
  3. Residual Chinese characters or fullwidth Chinese punctuation in non-Chinese targets.
  4. Glossary term conformance (--glossary glossary.json).
  5. Visual width expansion ratio warning (--max-ratio) for truncation risk triage.
  6. Optional .inc synchronization check (--check-inc).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Tuple

PLACEHOLDER_RE = re.compile(r"%([1-9][0-9]?)")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
ZH_PUNCT_RE = re.compile(r"[，。：；（）！？【】、]")

DEFAULT_MAX_RATIO = {
    "en": 2.0,
    "ru": 2.4,
}


def visual_width(text: str) -> float:
    """Estimate visual width of the longest line (CJK=2.0, Latin/Cyrillic=1.0)."""
    longest = 0.0
    for line in text.split("\n"):
        w = 0.0
        for ch in line:
            code = ord(ch)
            if 0x4E00 <= code <= 0x9FFF or 0x3000 <= code <= 0x303F or 0xFF00 <= code <= 0xFFEF:
                w += 2.0
            else:
                w += 1.0
        if w > longest:
            longest = w
    return longest


def load_json_pairs(path: Path) -> List[Tuple[str, str, str]]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("JSON dictionary root must be an object mapping Chinese key -> translation.")
    pairs: List[Tuple[str, str, str]] = []
    for k, v in raw.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise ValueError(f"Non-string entry found for key {k!r}")
        pairs.append(("", k, v))
    return pairs


def load_ts_pairs(path: Path, allow_unfinished: bool) -> Tuple[List[Tuple[str, str, str]], List[str]]:
    tree = ET.parse(path)
    root = tree.getroot()
    pairs: List[Tuple[str, str, str]] = []
    errors: List[str] = []

    for ctx_elem in root.findall("context"):
        ctx_name = ctx_elem.findtext("name") or ""
        for msg in ctx_elem.findall("message"):
            src_elem = msg.find("source")
            tr_elem = msg.find("translation")
            if src_elem is None or src_elem.text is None:
                continue
            src = src_elem.text
            tr_type = tr_elem.attrib.get("type", "") if tr_elem is not None else "unfinished"
            if tr_type in {"obsolete", "vanished"}:
                continue
            dst = "".join(tr_elem.itertext()) if tr_elem is not None else ""
            if tr_type == "unfinished" and not allow_unfinished:
                errors.append(f"[{ctx_name}] Unfinished .ts entry for {src!r}")
            pairs.append((ctx_name, src, dst))
    return pairs, errors


def load_glossary(path: Path, lang: str) -> Dict[str, List[str]]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("Glossary must be a JSON object.")
    result: Dict[str, List[str]] = {}
    for zh_term, mapping in raw.items():
        if isinstance(mapping, dict) and lang in mapping:
            val = mapping[lang]
            if isinstance(val, str):
                result[zh_term] = [val]
            elif isinstance(val, list):
                result[zh_term] = [str(item) for item in val]
    return result


def parse_inc_dict(path: Path) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("//"):
            continue
        if not (line.startswith("{") and line.endswith("},")):
            raise ValueError(f"{path}:{line_no}: unexpected .inc syntax: {line}")
        arr = json.loads("[" + line[1:-2] + "]")
        if len(arr) != 2 or not isinstance(arr[0], str) or not isinstance(arr[1], str):
            raise ValueError(f"{path}:{line_no}: expected pair of strings")
        parsed[arr[0]] = arr[1]
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate Chinese-canonical Qt translation files (.json or .ts)."
    )
    parser.add_argument("target", type=Path, help="Path to .json dictionary or Qt .ts file")
    parser.add_argument("--lang", required=True, help="Target language code (e.g. en, ru, de, zh)")
    parser.add_argument("--glossary", type=Path, help="Optional glossary.json path")
    parser.add_argument("--max-ratio", type=float, default=None, help="Visual width expansion warning threshold")
    parser.add_argument("--min-source-width", type=float, default=4.0, help="Skip ratio warning for very short sources")
    parser.add_argument("--allow-unfinished", action="store_true", help="Allow unfinished entries in .ts")
    parser.add_argument("--check-inc", type=Path, help="Verify that generated .inc matches the JSON dictionary")
    parser.add_argument("--strict-warnings", action="store_true", help="Treat warnings as errors")
    args = parser.parse_args()

    if not args.target.is_file():
        print(f"[ERROR] Target file not found: {args.target}", file=sys.stderr)
        return 2

    lang = args.lang.lower()
    max_ratio = args.max_ratio if args.max_ratio is not None else DEFAULT_MAX_RATIO.get(lang, 2.2)

    errors: List[str] = []
    warnings: List[str] = []

    if args.target.suffix.lower() == ".ts":
        pairs, ts_errors = load_ts_pairs(args.target, allow_unfinished=args.allow_unfinished)
        errors.extend(ts_errors)
    else:
        pairs = load_json_pairs(args.target)

    glossary: Dict[str, List[str]] = {}
    if args.glossary:
        glossary = load_glossary(args.glossary, lang)

    for ctx, src, dst in pairs:
        prefix = f"[{ctx}] " if ctx else ""

        if "\0" in src or "\0" in dst:
            errors.append(f"{prefix}NUL byte found in entry {src!r}")
        if not src.strip():
            errors.append(f"{prefix}Empty source key found")
        if not dst.strip():
            errors.append(f"{prefix}Empty translation for {src!r}")
            continue

        src_ph = sorted(PLACEHOLDER_RE.findall(src))
        dst_ph = sorted(PLACEHOLDER_RE.findall(dst))
        if src_ph != dst_ph:
            errors.append(
                f"{prefix}Placeholder mismatch for {src!r}: source={src_ph} vs target={dst_ph} ({dst!r})"
            )

        if lang != "zh":
            if CJK_RE.search(dst):
                errors.append(f"{prefix}Residual Chinese characters in {lang} translation for {src!r}: {dst!r}")
            if ZH_PUNCT_RE.search(dst):
                warnings.append(f"{prefix}Chinese fullwidth punctuation in {lang} translation for {src!r}: {dst!r}")

        if src in glossary:
            allowed = glossary[src]
            normalized_dst = dst.replace("\n", " ")
            if dst not in allowed and normalized_dst not in allowed:
                errors.append(
                    f"{prefix}Glossary mismatch for {src!r}: got {dst!r}, expected one of {allowed!r}"
                )

        if "\n" not in src and "\n" in dst:
            warnings.append(
                f"{prefix}Added explicit line break for single-line source {src!r} -> {dst!r} (verify widget supports multi-line)"
            )

        src_w = visual_width(src)
        dst_w = visual_width(dst)
        if src_w >= args.min_source_width and (dst_w / src_w) > max_ratio:
            warnings.append(
                f"{prefix}High width expansion ({dst_w / src_w:.2f}x > {max_ratio:.2f}x) for {src!r} -> {dst!r}; check widget width/wrapping"
            )

    if args.check_inc:
        if args.target.suffix.lower() != ".json":
            errors.append("--check-inc can only be used with a JSON dictionary source.")
        elif not args.check_inc.is_file():
            errors.append(f"Generated .inc file not found: {args.check_inc}")
        else:
            json_map = {src: dst for _, src, dst in pairs}
            inc_map = parse_inc_dict(args.check_inc)
            only_json = sorted(set(json_map.keys()) - set(inc_map.keys()))
            only_inc = sorted(set(inc_map.keys()) - set(json_map.keys()))
            changed = sorted(k for k in (set(json_map.keys()) & set(inc_map.keys())) if json_map[k] != inc_map[k])
            if only_json or only_inc or changed:
                errors.append(
                    f".inc out of sync with JSON ({args.check_inc}): "
                    f"missing_in_inc={len(only_json)}, extra_in_inc={len(only_inc)}, value_diff={len(changed)}"
                )

    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}", file=sys.stderr)

    print(
        f"Validated {len(pairs)} entries in {args.target.name} (lang={lang}): "
        f"{len(errors)} error(s), {len(warnings)} warning(s)."
    )

    if errors or (args.strict_warnings and warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
