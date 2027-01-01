"""Standalone offline Blender mesh cleanup and triangle-budget reporting tool."""
from pathlib import Path
import shutil
import os

TOOL_VERSION = '0.6.0'
SCHEMA_VERSION = 1

def find_blender(custom=None):
    """Locate an installed Blender executable without installing anything."""
    candidates = []
    if custom:
        candidates.append(Path(custom))
    if os.environ.get('BLENDER_EXE'):
        candidates.append(Path(os.environ['BLENDER_EXE']))
    on_path = shutil.which('blender')
    if on_path:
        candidates.append(Path(on_path))
    for path in candidates:
        if path.is_file():
            return path.resolve()
    return None
