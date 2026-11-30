from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, urlencode
import os
import sys

# Ensure project root is on sys.path so server.py and quant_engine.py can be imported
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from server import IntegratedServerHandler


class handler(IntegratedServerHandler, BaseHTTPRequestHandler):
    """Vercel Python Serverless Function entrypoint for Finango APIs."""

    def _restore_original_path(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query, keep_blank_values=True)
        if "__api_path" in qs:
            real_path = qs.pop("__api_path")[0]
            if not real_path.startswith("/"):
                real_path = "/" + real_path
            remaining = urlencode(qs, doseq=True)
            self.path = f"{real_path}?{remaining}" if remaining else real_path

    def do_GET(self):
        self._restore_original_path()
        return super().do_GET()

    def do_POST(self):
        self._restore_original_path()
        return super().do_POST()

    def do_DELETE(self):
        self._restore_original_path()
        return super().do_DELETE()

    def do_OPTIONS(self):
        self._restore_original_path()
        return super().do_OPTIONS()
