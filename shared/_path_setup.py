"""
Import this as the very first statement in every entry-point file.
It adds the project root (rbac_system/) to sys.path so that
`shared.*`, `auth_service.*`, and `data_service.*` always resolve
correctly — regardless of working directory or OS.
"""
import sys
import os

_here = os.path.dirname(os.path.abspath(__file__))   # .../rbac_system/shared/
_root = os.path.dirname(_here)                        # .../rbac_system/

if _root not in sys.path:
    sys.path.insert(0, _root)
