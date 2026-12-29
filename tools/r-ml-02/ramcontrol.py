"""Only the backing of synthetic images changes. Keep requests and flushes intact."""
import runpy,tempfile
from types import SimpleNamespace
from transfer import base,T
base.tempfile=SimpleNamespace(TemporaryDirectory=lambda dir: tempfile.TemporaryDirectory(dir="/dev/shm"))
runpy.run_path(str(T/"pause.py"),run_name="__main__")
