"""Isolated CPU fit using the project's recorded subject landmarks and Chinese audio features."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

os.environ.update(CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4",
                  OPENBLAS_NUM_THREADS="3", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
import numpy as np

HERE=Path.cwd()
TRAINED=HERE.parent/'personal'
MOTION=HERE
CORPUS=HERE.parent/'corpus'
def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def read(path):
    return Path(path).read_text(encoding="utf-8-sig")

def write(path, value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf8")
