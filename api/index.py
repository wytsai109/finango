from http.server import BaseHTTPRequestHandler
import os
import sys

# Ensure project root is on sys.path so server.py and quant_engine.py can be imported
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from server import IntegratedServerHandler


class handler(IntegratedServerHandler, BaseHTTPRequestHandler):
    """Vercel Python Serverless Function entrypoint for Finango APIs."""
    pass
