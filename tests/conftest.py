"""pytest 配置:把仓库根目录加入 sys.path,便于导入 RunTimeConfig 与 bilibili。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
