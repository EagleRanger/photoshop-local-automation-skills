"""Write once, expose the completed file only. Scratch stays on the target volume."""
from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import TemporaryDirectory

@contextmanager
def staged_new(path):
    path=Path(path)
    if path.exists() or path.is_symlink(): raise FileExistsError(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as scratch:
        staged=Path(scratch)/path.name
        yield staged
        # Windows rename refuses an existing target. POSIX rename would replace it.
        (os.rename if os.name=="nt" else os.link)(staged,path)
