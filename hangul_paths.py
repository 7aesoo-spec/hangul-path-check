"""Check Git paths for Unicode and Windows portability problems. Python 3.9+."""

import argparse
from collections import defaultdict
import json
import re
import subprocess
import sys
import unicodedata


DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³])", re.I | re.ASCII)
BAD_CHAR = re.compile(r'[\x00-\x1f<>:"\\|?*]')
BAD_BYTE = re.compile(r"[\udc80-\udcff]")
MESSAGES = {
    "collision": ("Names may resolve to the same path", "같은 경로로 인식될 수 있습니다"),
    "non-nfc": ("Check Unicode normalization", "유니코드 조합 형식(NFC)을 확인하세요"),
    "windows-name": ("Reserved Windows device name", "Windows 예약 장치 이름입니다"),
    "windows-chars": ("Unsupported Windows character", "Windows에서 쓸 수 없는 문자가 있습니다"),
    "trailing-dot-space": ("Name ends with a dot or space", "이름이 마침표나 공백으로 끝납니다"),
    "non-utf8": ("Invalid UTF-8 bytes", "UTF-8로 읽을 수 없는 바이트가 있습니다"),
}


def nfc(text):
    return unicodedata.normalize("NFC", text)


def inspect_paths(paths):
    """Return stable, grouped findings for slash-separated relative paths."""
    findings = []
    # Intern each folded prefix as a number. Keep one witness per spelling of
    # a component, so a directory collision is reported once, even in large trees.
    nodes = {}
    spellings = defaultdict(dict)
    for path in sorted(set(paths)):
        parts = path.split("/")
        if any(part in ("", ".", "..") for part in parts) or "\0" in path:
            raise ValueError("Expected relative Git paths with non-empty components")
        flags = set()
        if BAD_BYTE.search(path):
            flags.add("non-utf8")
        if not unicodedata.is_normalized("NFC", path):
            flags.add("non-nfc")
        if BAD_CHAR.search(path):
            flags.add("windows-chars")
        parent = 0
        for part in parts:
            stem = part.partition(".")[0].rstrip(" ")
            if DEVICE.fullmatch(stem):
                flags.add("windows-name")
            trimmed = part.rstrip(" .")
            if trimmed != part:
                flags.add("trailing-dot-space")
            key = (parent, nfc(nfc(trimmed).casefold()))
            parent = nodes.setdefault(key, len(nodes) + 1)
            spellings[parent].setdefault(part, path)
        for code in sorted(flags):
            item = {"code": code, "paths": [path]}
            if code == "non-nfc":
                item["nfc"] = nfc(path)
            if code == "non-utf8":
                item["bytes_hex"] = path.encode("utf-8", "surrogateescape").hex()
            findings.append(item)
    collisions = {tuple(sorted(group.values())) for group in spellings.values() if len(group) > 1}
    for pair_or_group in collisions:
        findings.append({"code": "collision", "paths": list(pair_or_group)})
    return sorted(findings, key=lambda item: (item["paths"], item["code"]))


def read_paths(directory):
    if directory is None:
        data = sys.stdin.buffer.read()
    else:
        command = [
            "git", "-C", directory, "-c", "core.fsmonitor=false",
            "ls-files", "--cached", "--full-name", "-z", "--", ":/",
        ]
        data = subprocess.run(
            command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        ).stdout
    if not data:
        return set()
    if not data.endswith(b"\0"):
        raise ValueError("Missing final NUL byte. Use git ls-files -z")
    return {raw.decode("utf-8", "surrogateescape") for raw in data[:-1].split(b"\0")}


def render(paths, findings, lang):
    ko = lang == "ko"
    for finding in findings:
        code = finding["code"]
        print(f"[{code}] {MESSAGES[code][int(ko)]}")
        for path in finding["paths"]:
            # Keep newlines, escape sequences and other control codes inert.
            print("  " + repr(path))
        if "nfc" in finding:
            print("  NFC -> " + repr(finding["nfc"]))
            print("  " + " ".join(f"U+{ord(ch):04X}" for ch in finding["paths"][0]))
        if "bytes_hex" in finding:
            print("  hex -> " + finding["bytes_hex"])
    if ko:
        print(f"경로 {len(paths)}개 검사, 주의 항목 {len(findings)}개")
    else:
        print(f"Checked {len(paths)} paths, {len(findings)} findings")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", help="a Git working tree (default: current)")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--stdin0", action="store_true", help="read NUL-terminated paths from stdin")
    source.add_argument("--demo", action="store_true", help="check three example paths without Git")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    parser.add_argument("--lang", choices=("en", "ko"), default="en", help="report language")
    args = parser.parse_args(argv)
    if (args.stdin0 or args.demo) and args.directory is not None:
        parser.error("--stdin0 and --demo cannot be combined with a directory")
    try:
        if args.demo:
            paths = {"문서/한글.md", "문서/" + unicodedata.normalize("NFD", "한글.md"), "NUL.txt"}
        else:
            paths = read_paths(None if args.stdin0 else args.directory or ".")
        findings = inspect_paths(paths)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            error = "Git could not list tracked paths. Check the repository and access rights."
        elif isinstance(exc, OSError):
            error = "Could not read paths. Check the input and Git installation."
        else:
            error = str(exc)
        print(error, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"checked": len(paths), "findings": findings}, ensure_ascii=True))
    else:
        render(paths, findings, args.lang)
    return 1 if findings else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
