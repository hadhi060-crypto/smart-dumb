"""Import shim: exposes the stage folders of ai-engine/ as `smartdump_ai.<stage>`.

CLAUDE.md fixes two things that would otherwise clash: the folder layout (ai-engine/acquisition, ai-engine/perception, ...)
and the command `python -m smartdump_ai.run`. Adding ai-engine/ to this package's search path satisfies both
without moving any folders: `smartdump_ai.perception` IS ai-engine/perception.
"""
from pathlib import Path

__path__.append(str(Path(__file__).resolve().parent.parent))  # noqa: F821  (__path__ is provided by the import system)

# Ultralytics would otherwise run `pip install` for missing packages using whichever `pip` is first on PATH,
# which can be a DIFFERENT Python than this venv. Dependencies are pinned in requirements.txt; never auto-install.
import os as _os
_os.environ.setdefault("YOLO_AUTOINSTALL", "False")
