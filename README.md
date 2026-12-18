# resolve-links

A small CLI that follows DM-bot / shortener redirect links in batch and tells you what they
actually point to, instead of opening each one by hand in a browser tab.

Built for a concrete case: Instagram accounts that gate a tool behind "comment KEYWORD and
I'll DM you the link," where the DM contains a tracking redirect (e.g.
`zorcha.com/l/<id>?c=<code>&iu=<username>`) that forwards to the real destination, usually a
GitHub repo. A repo name guessed from context/comments is not always right — this tool
verifies it against the real page the link resolves to.

## What it does

For each URL in your input file:
1. Follows every redirect hop (manually, so it can count hops and detect loops) to the final URL.
2. If the final URL is a GitHub repo page, extracts `org/repo`.
3. Calls the GitHub API for star count, license, and the README's first paragraph.
4. If you supplied a guessed `org/repo` alongside the URL, flags whether it matches the real one.

## Usage

```bash
pip install -r requirements.txt
python3 resolve_links.py example_urls.csv --format json
python3 resolve_links.py example_urls.csv --format csv --out results.csv
```

Optional: set `GITHUB_TOKEN` (or pass `--token`) to raise the GitHub API rate limit above the
unauthenticated 60 requests/hour.

### Input format

One entry per line in a plain text/CSV file:

```
https://zorcha.com/l/abc123?c=xyz&iu=someuser
https://zorcha.com/l/def456?c=xyz&iu=someuser,ai-job-search-dev/ai-job-search
```

The part after the first comma, if present, is the `org/repo` you guessed from context — it
gets checked against the real resolution and the `mismatch` field tells you if it was wrong.
Blank lines and lines starting with `#` are ignored.

### Output fields

`input_url`, `guessed_repo`, `final_url`, `redirect_hops`, `is_github`, `org`, `repo`, `stars`,
`license`, `readme_excerpt`, `mismatch` (`true`/`false`/`null` if no guess was given), `error`.

## Limitations

- GitHub's unauthenticated API is rate-limited to 60 requests/hour; use `--token` for batches
  bigger than that.
- Only recognizes `github.com/<org>/<repo>` destinations as "is_github" — a redirect that lands
  on a non-GitHub page (landing page, Linktree, etc.) resolves `final_url` but leaves `org`/`repo`
  empty, so you can still see where it actually went.
- Each redirect hop is a live network request; resolving a long list takes real time (there's a
  `--delay` between entries, default 0.5s, to be polite to the redirect host).

## Tests

```bash
python3 test_resolve_links.py   # offline: URL parsing, mismatch logic, README excerpt extraction
python3 test_integration.py     # live: real multi-hop redirect + real GitHub API call
```

## License

MIT
