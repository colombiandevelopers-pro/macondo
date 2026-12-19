# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Shared helpers for NES Mesen/build fixtures."""

import shutil
from pathlib import Path


def copy_example(root, folder, source_dir):
    """Copy an example under a temp folder keeping repo-relative includes valid.

    Several examples include ``../../common/*.maco`` relative to their source
    directory.  Copying the example into the same nested layout and bringing
    ``examples/common`` along keeps those includes working without touching the
    repository tree.
    """
    root = Path(root).resolve()
    source_dir = Path(source_dir).resolve()
    rel = source_dir.relative_to(root)
    project = Path(folder) / rel
    project.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_dir, project)
    common = root / 'examples' / 'common'
    if common.is_dir():
        shutil.copytree(common, project.parent.parent / 'common')
    return project
