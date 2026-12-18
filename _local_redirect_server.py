"""Throwaway local HTTP server for testing redirect-following deterministically."""
import http.server
import sys


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/hop1":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:8934/hop2")
            self.end_headers()
        elif self.path == "/hop2":
            self.send_response(302)
            self.send_header("Location", "https://github.com/octocat/Hello-World")
            self.end_headers()
        elif self.path == "/loop":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:8934/loop")
            self.end_headers()
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"no redirect")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    server = http.server.HTTPServer(("127.0.0.1", 8934), Handler)
    server.serve_forever()
