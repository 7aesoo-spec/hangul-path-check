# Hangul Path Check

한글 파일명이 화면에서는 똑같은데 다른 컴퓨터에서 충돌한다면, Git에 저장된 글자 조합부터 확인해 보세요. 예를 들어 `가`는 한 글자(`U+AC00`)로 저장되기도 하고 초성과 중성(`U+1100 U+1161`)으로 저장되기도 합니다. 이 도구는 두 경로를 나란히 보여 주고 원래 글자의 코드 포인트를 표시합니다.

A small, read-only Python tool for spotting filenames that may collide after Unicode normalization, case folding or Windows name trimming. It also finds Windows device names and problematic characters. The script reads names from the Git index or a byte stream. It never renames files, uploads paths or reads tracked file contents.

## 바로 실행하기 · Quick start

Python 3.9 이상을 사용합니다. 외부 패키지는 필요 없습니다. [hangul_paths.py](hangul_paths.py) 하나로 실행할 수 있습니다.

```sh
python hangul_paths.py --demo --lang ko
```

예제에는 일부러 충돌하는 이름과 Windows 예약어를 넣었습니다. 다음과 같은 결과와 함께 종료 코드 1이 나옵니다.

```text
[collision] 같은 경로로 인식될 수 있습니다
  '문서/한글.md'
  '문서/한글.md'
경로 3개 검사, 주의 항목 3개
```

실제 저장소에서는 검사 대상 폴더를 지정하세요. 같은 경로로 보이는 파일은 내용을 먼저 비교하고, 두 파일을 모두 유지해야 한다면 서로 구별되는 이름을 정한 뒤 다시 검사하세요. NFC로 일괄 변경하면 기존 파일과 이름이 겹칠 수 있습니다.

Run from this directory with Python 3.9+ and Git on your PATH. Replace `../my-project` with any directory in the Git working tree you want to check.

```sh
python hangul_paths.py ../my-project --lang ko
python hangul_paths.py ../my-project
python hangul_paths.py ../my-project --json
```

Omitting the directory checks the current repository. The report covers the entire index, including staged additions. Untracked files and the contents of submodules are outside its scope.

## 결과 읽기 · Reading a report

| Code | What to check |
| --- | --- |
| `collision` | Compare the example paths for each spelling of a file or directory. Even `Docs/a` and `docs/b` can merge into a single directory. |
| `non-nfc` | Review the original code points and the suggested NFC spelling before renaming. |
| `windows-name` | Replace a reserved device stem such as `NUL` in `NUL.txt`. |
| `windows-chars` | Check for control characters and punctuation that Windows restricts. |
| `trailing-dot-space` | Inspect the end of each directory and file name for a dot or space. |
| `non-utf8` | Inspect the original bytes in `bytes_hex` before deciding how to decode a path. |

Exit codes are **0** for a clean scan, **1** for findings and **2** for a usage, input or Git error. With `--json`, a clean scan of two files returns `{"checked": 2, "findings": []}`. Each finding has a stable `code` and a list of example `paths`. Identical input paths count once.

## Checking paths before checkout

In a POSIX shell you can inspect a commit without checking out its files. The following example uses Bash with pipeline error checking. The input to `--stdin0` must contain relative paths separated and terminated by NUL bytes.

```bash
set -o pipefail
git ls-tree -r -z --name-only HEAD | python hangul_paths.py --stdin0 --json
```

The comparison applies NFC and Unicode case folding after trimming trailing ASCII spaces and dots on each component. This is a conservative portability check. Filesystem behavior varies, so review warnings on the target platform. Path length, permissions, symlink targets and short-name aliases are outside the checks. See [Git path output](https://git-scm.com/docs/git-ls-files#_output) and [Windows naming conventions](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file#naming-conventions).

## Tests and contributions

```sh
python -m unittest discover -s tests -v
```

When reporting a missed collision, include the operating system, Python version and two short example names. Substitute synthetic paths for private filenames. For a fix, add a regression test in [tests/test_hangul_paths.py](tests/test_hangul_paths.py).

[MIT license](LICENSE)
