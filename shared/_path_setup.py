"""
Import this module as the very first import in any file.
It ensures the project root (rbac_system/) is always on sys.path,
regardless of working directory or how uvicorn is launched.
"""
import sys
import os

# Walk up until we find the folder that contains both "shared" and "data_service"
_here = os.path.dirname(os.path.abspath(__file__))          # shared/
_root = os.path.dirname(_here)                               # rbac_system/

if _root not in sys.path:
    sys.path.insert(0, _root)
