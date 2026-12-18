"""Integration test: real multi-hop redirect following + a real GitHub API call.

Spins up a throwaway local HTTP server for the redirect hops (deterministic,
no dependency on a third-party shortener's bot protection) and then makes one
real call to api.github.com for a known, stable public repo.

Requires network access to api.github.com. Run directly: `python3 test_integration.py`.
"""
import sys
import threading
import time
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import requests
from resolve_links import resolve_one
from _local_redirect_server import Handler
import http.server

PORT = 8934


def start_server():
    server = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def test_two_hop_redirect_to_real_github_repo():
    server = start_server()
    try:
        time.sleep(0.3)
        session = requests.Session()
        result = resolve_one(f"http://127.0.0.1:{PORT}/hop1", None, session, token=None)
        assert result.redirect_hops == 2, result
        assert result.is_github is True
        assert result.org == "octocat"
        assert result.repo == "Hello-World"
        assert isinstance(result.stars, int) and result.stars > 0
        assert result.readme_excerpt
        assert result.error is None
    finally:
        server.shutdown()


def test_mismatch_flagged_against_real_resolution():
    server = start_server()
    try:
        time.sleep(0.3)
        session = requests.Session()
        result = resolve_one(f"http://127.0.0.1:{PORT}/hop1", "wrong-org/wrong-repo", session, token=None)
        assert result.mismatch is True, result
    finally:
        server.shutdown()


def test_redirect_loop_detected():
    server = start_server()
    try:
        time.sleep(0.3)
        session = requests.Session()
        result = resolve_one(f"http://127.0.0.1:{PORT}/loop", None, session, token=None)
        assert result.error == "redirect loop detected"
    finally:
        server.shutdown()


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
        except Exception as e:
            failed += 1
            print(f"ERROR {t.__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    raise SystemExit(1 if failed else 0)
