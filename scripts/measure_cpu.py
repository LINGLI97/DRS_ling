"""Fresh-process CPU benchmark wrapper; no dependency on GNU time."""
import resource
import os
import subprocess
import sys
from pathlib import Path

memory, limit, *command = sys.argv[1:]
def limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if os.environ.get('BENCH_MEMORY_GIB'):
        size = int(os.environ['BENCH_MEMORY_GIB']) * 1024 ** 3
        resource.setrlimit(resource.RLIMIT_AS, (size, size))

try:
    result = subprocess.run(command, timeout=float(limit), preexec_fn=limits)
    code = result.returncode if result.returncode >= 0 else 128 - result.returncode
except subprocess.TimeoutExpired:
    code = 124
Path(memory).write_text(str(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss))
sys.exit(code)
