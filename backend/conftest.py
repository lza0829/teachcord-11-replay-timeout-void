"""pytest 根配置：保证从任意目录起跑都能 import app。"""
import sys
from pathlib import Path

根 = Path(__file__).resolve().parent
if str(根) not in sys.path:
    sys.path.insert(0, str(根))
