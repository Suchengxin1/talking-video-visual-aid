from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "pylibs"
TARGET.mkdir(exist_ok=True)
subprocess.run([
    sys.executable, "-m", "pip", "install", "--target", str(TARGET),
    "numpy", "opencv-python-headless", "pillow",
], check=True)
print(f"dependencies ready: {TARGET}")
