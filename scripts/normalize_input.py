#!/usr/bin/env python3
"""
Normalize protobuf source input into bytes and pretty hex.

Supported input formats:
- hex
- base64
- Java decimal byte array
- Java escape string
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys


JAVA_DECIMAL_ARRAY_RE = re.compile(r"^-?\d+\s*,\s*-?\d+(?:\s*,\s*-?\d+)*$")
JAVA_ESCAPE_RE = re.compile(r'\\[tnrbf"\\]|\\[0-7]{1,3}|\\[xX][0-9a-fA-F]{2}|\\[0-9]{1,3}')


def is_java_decimal_array(text: str) -> bool:
    trimmed = text.strip()
    if len(trimmed) < 3 or "," not in trimmed:
        return False
    if not re.fullmatch(r"[\d\s,\-]+", trimmed):
        return False
    return bool(JAVA_DECIMAL_ARRAY_RE.fullmatch(trimmed))


def is_java_escape_string(text: str) -> bool:
    return "\\" in text and bool(JAVA_ESCAPE_RE.search(text))


def parse_java_decimal_array(text: str) -> bytes:
    values = []
    for part in text.strip().split(","):
        num = int(part.strip())
        if num < 0:
            num = 256 + num
        if not 0 <= num <= 255:
            raise ValueError(f"byte out of range: {part.strip()}")
        values.append(num)
    return bytes(values)


def parse_java_escape_string(text: str) -> bytes:
    output: list[int] = []
    i = 0
    while i < len(text):
        if text[i] != "\\":
            output.append(ord(text[i]) & 0xFF)
            i += 1
            continue

        i += 1
        if i >= len(text):
            break

        ch = text[i]
        if ch == "t":
            output.append(9)
            i += 1
        elif ch == "n":
            output.append(10)
            i += 1
        elif ch == "r":
            output.append(13)
            i += 1
        elif ch == "b":
            output.append(8)
            i += 1
        elif ch == "f":
            output.append(12)
            i += 1
        elif ch == '"':
            output.append(34)
            i += 1
        elif ch == "'":
            output.append(39)
            i += 1
        elif ch == "\\":
            output.append(92)
            i += 1
        elif ch in "01234567":
            octal = []
            j = i
            while j < len(text) and j < i + 3 and text[j] in "01234567":
                octal.append(text[j])
                j += 1
            output.append(int("".join(octal), 8))
            i = j
        elif ch in "xX" and i + 2 < len(text):
            hex_str = text[i + 1 : i + 3]
            if re.fullmatch(r"[0-9a-fA-F]{2}", hex_str):
                output.append(int(hex_str, 16))
                i += 3
            else:
                output.append(ord(ch) & 0xFF)
                i += 1
        elif ch.isdigit():
            dec = []
            j = i
            while j < len(text) and j < i + 3 and text[j].isdigit():
                dec.append(text[j])
                j += 1
            value = int("".join(dec), 10)
            if 0 <= value <= 255:
                output.append(value)
            i = j
        else:
            output.append(ord(ch) & 0xFF)
            i += 1

    return bytes(output)


def is_hex_string(text: str) -> bool:
    return bool(text) and all(ch in "0123456789abcdef" for ch in text)


def detect_input_format(text: str) -> str:
    trimmed = text.strip()
    if is_java_decimal_array(trimmed):
        return "java-decimal-array"
    if is_java_escape_string(trimmed):
        return "java-escape-string"
    normalized = re.sub(r"\s+", "", trimmed)
    normalized_hex = normalized.replace("0x", "").replace("0X", "").lower()
    if is_hex_string(normalized_hex):
        return "hex"
    return "base64"


def parse_input(text: str) -> bytes:
    trimmed = text.strip()
    fmt = detect_input_format(trimmed)
    if fmt == "java-decimal-array":
        return parse_java_decimal_array(trimmed)
    if fmt == "java-escape-string":
        return parse_java_escape_string(trimmed)
    normalized = re.sub(r"\s+", "", trimmed)
    normalized_hex = normalized.replace("0x", "").replace("0X", "")
    if fmt == "hex":
        return bytes.fromhex(normalized_hex)
    return base64.b64decode(normalized, validate=False)


def buffer_to_pretty_hex(data: bytes) -> str:
    return " ".join(f"{b:02x}" for b in data)


def read_input(args: argparse.Namespace) -> str:
    if args.input is not None:
        return args.input
    if args.input_file is not None:
        with open(args.input_file, "r", encoding="utf-8") as fh:
            return fh.read()
    return sys.stdin.read()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Normalize protobuf input into hex.")
    parser.add_argument("--input", help="Inline input string to normalize.")
    parser.add_argument("--input-file", help="Path to a text file containing the input.")
    parser.add_argument("--hex-only", action="store_true", help="Print only pretty hex.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    raw_input = read_input(args)
    if not raw_input.strip():
        print("input is empty", file=sys.stderr)
        return 1

    try:
        fmt = detect_input_format(raw_input)
        data = parse_input(raw_input)
    except Exception as exc:  # pragma: no cover
        print(f"normalize failed: {exc}", file=sys.stderr)
        return 2

    pretty_hex = buffer_to_pretty_hex(data)
    if args.hex_only:
        print(pretty_hex)
        return 0

    result = {
        "input_format": fmt,
        "byte_length": len(data),
        "hex": pretty_hex,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
