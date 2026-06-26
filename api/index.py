import sys
import os

# Tambahkan root project ke path supaya app.py bisa diimport
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app

# Handler untuk Vercel serverless
handler = app
