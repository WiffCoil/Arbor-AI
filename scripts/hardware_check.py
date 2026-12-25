"""Inspect local machine capabilities without contacting external services."""
import platform
import sys
import torch

print(f"Operating system: {platform.platform()}")
print(f"Python: {sys.version.split()[0]}")
print(f"PyTorch: {torch.__version__}")
print(f"CPU logical cores: {__import__('os').cpu_count()}")
print(f"PyTorch CPU threads: {torch.get_num_threads()}")
print(f"CUDA available: {torch.cuda.is_available()}")
if torch.cuda.is_available():
    for i in range(torch.cuda.device_count()):
        props = torch.cuda.get_device_properties(i)
        print(f"CUDA GPU {i}: {props.name}")
        print(f"GPU memory: {props.total_memory / 1024**3:.1f} GiB")
elif torch.version.cuda is None:  # What a plain "pip install torch" gives on Windows.
    print("This PyTorch was made without support for NVIDIA cards, so it finds none, however new the card is.\n"
          "Put the right one in its place:\n"
          f'"{sys.executable}" -m pip install --force-reinstall "torch>=2.5,<3" --index-url https://download.pytorch.org/whl/cu132\n'
          "If that finds nothing to install, https://pytorch.org/get-started/locally/ shows the command for your PC.")
else:
    print("This PyTorch supports NVIDIA cards but finds none. Install the newest driver from nvidia.com/drivers and restart the PC.")
print("Run this program locally and share its output to choose sensible model dimensions.")
