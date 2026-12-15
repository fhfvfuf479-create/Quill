"""
Pytest configuration.
Ensures src/ is on sys.path so `import quill` works without installing the package.
"""

import sys
from pathlib import Path

# Add src/ to sys.path so `from quill.xxx import yyy` resolves in tests
src_path = Path(__file__).parent.parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))
