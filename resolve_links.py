#!/usr/bin/env python3
"""Follow DM-bot redirect links and verify what they actually point to on GitHub.

Usage:
    resolve_links.py urls.csv [--out out.json] [--format json|csv] [--token GITHUB_TOKEN]

Input file: one entry per line, either
    https://zorcha.com/l/abc123?c=xyz&iu=someuser
or, to also check against a name you guessed from context:
    https://zorcha.com/l/abc123?c=xyz&iu=someuser,guessed-org/guessed-repo

Blank lines and lines starting with # are ignored.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.parse
from dataclasses import dataclass, field, asdict
from typing import Optional

import requests

GITHUB_API = "https://api.github.com"
USER_AGENT = "resolve-links/1.0 (+local tool, not affiliated with GitHub)"
REQUEST_TIMEOUT = 15
GITHUB_URL_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)"
)


@dataclass
class ResolveResult:
    input_url: str
    guessed_repo: Optional[str] = None
    final_url: Optional[str] = None
    redirect_hops: int = 0
    is_github: bool = False
    org: Optional[str] = None
    repo: Optional[str] = None
    stars: Optional[int] = None
    license: Optional[str] = None
    readme_excerpt: Optional[str] = None
    mismatch: Optional[bool] = None
    error: Optional[str] = None

    def to_row(self) -> dict:
        return asdict(self)


def strip_dotgit(repo: str) -> str:
    return repo[:-4] if repo.endswith(".git") else repo


def parse_github_repo(url: str) -> Optional[tuple[str, str]]:
    m = GITHUB_URL_RE.match(url)
    if not m:
        return None
    org, repo = m.group(1), strip_dotgit(m.group(2))
    if org.lower() in {"sponsors", "marketplace", "topics", "orgs", "settings"}:
        return None
    return org, repo


def follow_redirect(url: str, session: requests.Session) -> tuple[str, int, Optional[str]]:
    """Follow redirects manually so we can count hops; returns (final_url, hops, error)."""
    current = url
    hops = 0
    seen = {url}
    try:
        for _ in range(10):
            resp = session.get(
                current,
                allow_redirects=False,
                timeout=REQUEST_TIMEOUT,
                headers={"User-Agent": USER_AGENT},
            )
            if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("Location")
                if not location:
                    break
                current = urllib.parse.urljoin(current, location)
                hops += 1
                if current in seen:
                    return current, hops, "redirect loop detected"
                seen.add(current)
                continue
            return current, hops, None
        return current, hops, "too many redirects (>10)"
    except requests.RequestException as exc:
        return current, hops, f"request failed: {exc}"


def fetch_github_metadata(org: str, repo: str, session: requests.Session, token: Optional[str]) -> dict:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    out = {"stars": None, "license": None, "readme_excerpt": None, "error": None}

    repo_resp = session.get(f"{GITHUB_API}/repos/{org}/{repo}", headers=headers, timeout=REQUEST_TIMEOUT)
    if repo_resp.status_code == 404:
        out["error"] = "repo not found on GitHub"
        return out
    if repo_resp.status_code == 403:
        out["error"] = "GitHub API rate-limited (set --token or $GITHUB_TOKEN for higher limits)"
        return out
    if repo_resp.status_code != 200:
        out["error"] = f"GitHub API returned {repo_resp.status_code}"
        return out

    data = repo_resp.json()
    out["stars"] = data.get("stargazers_count")
    lic = data.get("license") or {}
    out["license"] = lic.get("spdx_id") or lic.get("name")

    readme_resp = session.get(f"{GITHUB_API}/repos/{org}/{repo}/readme", headers=headers, timeout=REQUEST_TIMEOUT)
    if readme_resp.status_code == 200:
        import base64

        content = readme_resp.json().get("content", "")
        try:
            raw = base64.b64decode(content).decode("utf-8", errors="replace")
        except Exception:
            raw = ""
        out["readme_excerpt"] = first_paragraph(raw)

    return out


def first_paragraph(readme_text: str) -> str:
    lines = readme_text.splitlines()
    para: list[str] = []
    started = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if started:
                break
            continue
        if stripped.startswith("#") or stripped.startswith("!["):
            continue
        para.append(stripped)
        started = True
        if len(" ".join(para)) > 400:
            break
    text = " ".join(para).strip()
    return text[:400]


def normalize_guess(guess: str) -> str:
    return guess.strip().strip("/").lower()


def parse_input_line(line: str) -> tuple[str, Optional[str]]:
    line = line.strip()
    if "," in line:
        url_part, guess_part = line.split(",", 1)
        return url_part.strip(), guess_part.strip() or None
    return line, None


def resolve_one(url: str, guessed: Optional[str], session: requests.Session, token: Optional[str]) -> ResolveResult:
    result = ResolveResult(input_url=url, guessed_repo=guessed)

    final_url, hops, err = follow_redirect(url, session)
    result.final_url = final_url
    result.redirect_hops = hops
    if err:
        result.error = err
        return result

    parsed = parse_github_repo(final_url)
    if not parsed:
        result.is_github = False
        return result

    org, repo = parsed
    result.is_github = True
    result.org = org
    result.repo = repo

    meta = fetch_github_metadata(org, repo, session, token)
    result.stars = meta["stars"]
    result.license = meta["license"]
    result.readme_excerpt = meta["readme_excerpt"]
    if meta["error"]:
        result.error = meta["error"]

    if guessed:
        actual = normalize_guess(f"{org}/{repo}")
        result.mismatch = normalize_guess(guessed) != actual

    return result


def read_entries(path: str) -> list[tuple[str, Optional[str]]]:
    entries = []
    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            entries.append(parse_input_line(line))
    return entries


def write_json(results: list[ResolveResult], out_path: Optional[str]) -> None:
    payload = [r.to_row() for r in results]
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)


def write_csv(results: list[ResolveResult], out_path: Optional[str]) -> None:
    fieldnames = list(ResolveResult.__dataclass_fields__.keys())
    f = open(out_path, "w", newline="", encoding="utf-8") if out_path else sys.stdout
    try:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            writer.writerow(r.to_row())
    finally:
        if out_path:
            f.close()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", help="Path to a text file of redirect URLs (optionally url,guessed-org/repo per line)")
    parser.add_argument("--out", help="Output file path (default: stdout)")
    parser.add_argument("--format", choices=["json", "csv"], default="json")
    parser.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"), help="GitHub token (or set $GITHUB_TOKEN) for higher API rate limits")
    parser.add_argument("--delay", type=float, default=0.5, help="Seconds to sleep between entries (default 0.5)")
    args = parser.parse_args(argv)

    try:
        entries = read_entries(args.input)
    except OSError as exc:
        print(f"error: cannot read {args.input}: {exc}", file=sys.stderr)
        return 1

    if not entries:
        print("error: no URLs found in input file", file=sys.stderr)
        return 1

    session = requests.Session()
    results: list[ResolveResult] = []
    for i, (url, guessed) in enumerate(entries):
        results.append(resolve_one(url, guessed, session, args.token))
        if i < len(entries) - 1 and args.delay:
            time.sleep(args.delay)

    if args.format == "json":
        write_json(results, args.out)
    else:
        write_csv(results, args.out)

    mismatches = sum(1 for r in results if r.mismatch)
    errors = sum(1 for r in results if r.error)
    print(
        f"{len(results)} resolved, {mismatches} mismatch(es), {errors} error(s)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
