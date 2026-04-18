import os
import sys


def setup():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    src_dir = os.path.join(base_dir, "src")

    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)