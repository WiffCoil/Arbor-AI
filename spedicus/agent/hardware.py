"""What this computer has to work with: its graphics cards, how full and how warm they are, and its own
memory. Everything is looked up on the computer itself, and nothing is sent anywhere.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
# What the settings of Windows call a display adapter.
ADAPTERS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
BRANDS = {"ven_10de": "NVIDIA", "ven_1002": "AMD", "ven_8086": "Intel"}


def _number(text):
    try:
        return float(text)
    except ValueError:  # Such as "[N/A]".
        return None


def _nvidia_tools():
    """Where NVIDIA's own tool can be. Old drivers do not put it on the path, and a 32-bit
    Python does not see the real System32 unless it asks for Sysnative."""
    windows, programs = (os.environ.get(k) or d for k, d in (("SystemRoot", r"C:\Windows"), ("ProgramW6432", r"C:\Program Files")))
    places = [shutil.which("nvidia-smi")]
    if WINDOWS:
        places += [f"{windows}\\System32\\nvidia-smi.exe", f"{windows}\\Sysnative\\nvidia-smi.exe",
                   f"{programs}\\NVIDIA Corporation\\NVSMI\\nvidia-smi.exe"]
    return [p for p in dict.fromkeys(places) if p and os.path.isfile(p)]


def nvidia(timeout=10):
    """(NVIDIA's cards, what went wrong). Memory is in GB, and None if the tool does not say."""
    trouble = ""
    for tool in _nvidia_tools():
        try:
            done = subprocess.run([tool, "--query-gpu=name,memory.total,memory.free,temperature.gpu,driver_version", "--format=csv,noheader,nounits"],
                                  capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
        except subprocess.TimeoutExpired:
            return [], f"NVIDIA's tool nvidia-smi did not answer in {timeout} seconds."
        except (OSError, subprocess.SubprocessError) as exc:
            trouble = f"NVIDIA's tool nvidia-smi did not start: {exc}."
            continue
        found = []
        for line in done.stdout.splitlines():
            if len(parts := [p.strip() for p in line.rsplit(",", 4)]) == 5:
                total, free = _number(parts[1]), _number(parts[2])
                found.append({"name": parts[0], "brand": "NVIDIA", "memory": total and total / 1024,
                              "free": None if free is None else free / 1024, "heat": _number(parts[3]), "driver": parts[4]})
        if found:
            return found, ""
        trouble = "NVIDIA's tool nvidia-smi found no card. It said: " + " ".join((done.stdout + done.stderr).split())[:200]
    return [], trouble


def registered():
    """The cards in the settings of Windows, of every brand. Quick, and it cannot hang. The memory that
    Windows reports elsewhere (AdapterRAM) stops at 4 GB; this one does not."""
    try:
        import winreg
    except ImportError:
        return []
    found = []

    def value(key, name):
        try:
            return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ADAPTERS) as adapters:
            for n in range(64):
                try:
                    with winreg.OpenKey(adapters, f"{n:04}") as key:
                        device, memory = str(value(key, "MatchingDeviceId")).lower(), value(key, "HardwareInformation.qwMemorySize")
                        brand = next((b for sign, b in BRANDS.items() if sign in device), "")
                        if not brand:  # Remote desktops, virtual screens.
                            continue
                        if isinstance(memory, bytes):
                            memory = int.from_bytes(memory, "little")
                        driver = str(value(key, "DriverVersion") or "")
                        if brand == "NVIDIA" and len(digits := driver.replace(".", "")[-5:]) == 5:  # 32.0.15.6614 is 566.14.
                            driver = f"{digits[:3]}.{digits[3:]}"
                        found.append({"name": str(value(key, "DriverDesc") or f"{brand} graphics"), "brand": brand,
                                      "memory": memory / 2 ** 30 if memory else None, "free": None, "heat": None, "driver": driver})
                except OSError:
                    continue
    except OSError:
        pass
    return found


def elsewhere(devices=Path("/sys/class/drm")):
    """The cards of a computer without Windows. NVIDIA's own tool answers there too, so only the others."""
    found = []
    if sys.platform == "darwin":  # The graphics of a Mac use the memory of the computer, and macOS lets them have about two thirds.
        total = ram()
        return [{"name": "Apple graphics", "brand": "Apple", "memory": total and total * 2 / 3, "free": None, "heat": None, "driver": ""}]
    for card in sorted(devices.glob("card[0-9]/device")):
        try:
            brand = BRANDS.get("ven_" + (card / "vendor").read_text().strip()[2:], "")
            total, used = (int((card / f"mem_info_vram_{n}").read_text()) / 2 ** 30 for n in ("total", "used"))  # Only AMD writes these.
        except (OSError, ValueError):
            continue
        warm = next(iter(card.glob("hwmon/hwmon*/temp1_input")), None)
        found.append({"name": f"{brand} graphics", "brand": brand, "memory": total, "free": total - used, "driver": "",
                      "heat": int(warm.read_text()) / 1000 if warm else None})
    return found


def used_on_windows(timeout=10):
    """GB that all programs together hold on the cards of any brand, as the Task Manager of Windows counts it, or None.
    It takes a second or two, so it is only for cards without a tool of their own."""
    if not WINDOWS:
        return None
    ask = "(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory | Measure-Object DedicatedUsage -Sum).Sum"
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ask], capture_output=True, encoding="utf-8",
                              errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    bytes_ = _number(done.stdout.strip())
    return None if bytes_ is None else bytes_ / 2 ** 30


def ram():
    """GB of memory in this computer, or None."""
    try:
        if WINDOWS:
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in "abcdefg"]
            status = Status(length=ctypes.sizeof(Status))
            return status.a / 2 ** 30 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except (OSError, ValueError, AttributeError):
        return None


def look(card, timeout=5):
    """(GB that are free on this card now, its temperature in degrees Celsius), each None if this computer does not tell."""
    if card["brand"] == "NVIDIA":
        now = nvidia(timeout)[0]
    elif WINDOWS:
        used = used_on_windows()
        return (None if used is None or not card["memory"] else max(0, card["memory"] - used)), None
    else:
        now = elsewhere()
    same = next((c for c in now if c["name"] == card["name"]), None)
    return (same["free"], same["heat"]) if same else (None, None)


def cards():
    """(every graphics card that was found, the one with the most memory first; what went wrong)."""
    asked, trouble = nvidia()
    known = registered() if WINDOWS else elsewhere()
    for card in asked:
        card["memory"] = card["memory"] or next((k["memory"] for k in known if k["name"] == card["name"]), None)
    found = asked + [k for k in known if not (asked and k["brand"] == "NVIDIA")]
    if trouble and known and not any(k["brand"] == "NVIDIA" for k in known):
        trouble = ""  # The tool of a card that is no longer there.
    return sorted(found, key=lambda c: -(c["memory"] or 0)), trouble
