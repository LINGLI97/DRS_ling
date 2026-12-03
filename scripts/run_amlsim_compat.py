"""Run pinned AMLSim Python scripts with isolated NetworkX 1.11 on Python 3.12.

Only removed Python APIs are adapted. Unordered sample populations are sorted
to keep the seeded run reproducible across processes.
"""
import collections.abc
import fractions
import math
from pathlib import Path
import random
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
fractions.gcd = math.gcd
sys.path.insert(0, str(ROOT / 'build/amlsim_python_deps'))
sys.path.insert(0, str(ROOT / 'build/vendor/AMLSim/scripts'))
original_sample = random.sample


def compatible_sample(population, k, *, counts=None):
    if not isinstance(population, collections.abc.Sequence):
        population = sorted(population)
    return original_sample(population, k, counts=counts)


random.sample = compatible_sample
script = Path(sys.argv[1]).resolve()
sys.argv = sys.argv[1:]
runpy.run_path(str(script), run_name='__main__')
