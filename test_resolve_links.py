"""Offline unit tests for the parsing/matching logic (no network calls)."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))

from resolve_links import (
    parse_github_repo,
    parse_input_line,
    normalize_guess,
    first_paragraph,
)


def test_parse_github_repo_basic():
    assert parse_github_repo("https://github.com/octocat/Hello-World") == ("octocat", "Hello-World")


def test_parse_github_repo_trailing_path():
    assert parse_github_repo("https://github.com/octocat/Hello-World/blob/main/README.md") == (
        "octocat",
        "Hello-World",
    )


def test_parse_github_repo_dotgit():
    assert parse_github_repo("https://github.com/octocat/Hello-World.git") == ("octocat", "Hello-World")


def test_parse_github_repo_www():
    assert parse_github_repo("https://www.github.com/octocat/Hello-World") == ("octocat", "Hello-World")


def test_parse_github_repo_reserved_namespace_rejected():
    assert parse_github_repo("https://github.com/sponsors/octocat") is None


def test_parse_github_repo_non_github():
    assert parse_github_repo("https://gitlab.com/octocat/Hello-World") is None


def test_parse_input_line_with_guess():
    url, guess = parse_input_line("https://zorcha.com/l/abc?c=1,ai-job-search-dev/ai-job-search")
    assert url == "https://zorcha.com/l/abc?c=1"
    assert guess == "ai-job-search-dev/ai-job-search"


def test_parse_input_line_without_guess():
    url, guess = parse_input_line("https://zorcha.com/l/abc?c=1")
    assert url == "https://zorcha.com/l/abc?c=1"
    assert guess is None


def test_normalize_guess():
    assert normalize_guess(" MadsLorentzen/ai-job-search/ ") == "madslorentzen/ai-job-search"


def test_mismatch_detection_logic():
    guessed = "MadsLorentzen/ai-job-search"
    actual_org, actual_repo = "ai-job-search-dev", "ai-job-search"
    actual = normalize_guess(f"{actual_org}/{actual_repo}")
    assert normalize_guess(guessed) != actual  # this is the exact case reported by instagram-reels-harvest


def test_first_paragraph_skips_heading_and_image():
    readme = """# My Project

![badge](https://example.com/badge.svg)

This is the real description of the project, spanning one paragraph.
It continues on this second line of the same paragraph.

## Installation
pip install my-project
"""
    para = first_paragraph(readme)
    assert para.startswith("This is the real description")
    assert "Installation" not in para


def test_first_paragraph_truncates_long_paragraph():
    long_para = "word " * 200
    readme = f"# Title\n\n{long_para}\n"
    para = first_paragraph(readme)
    assert len(para) <= 400


if __name__ == "__main__":
    import inspect

    mod = sys.modules[__name__]
    tests = [obj for name, obj in vars(mod).items() if name.startswith("test_") and inspect.isfunction(obj)]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    raise SystemExit(1 if failed else 0)
