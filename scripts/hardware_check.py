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
print("Run this program locally and share its output to choose sensible model dimensions.")
