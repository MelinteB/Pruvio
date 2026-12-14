"""Install the standalone APK, test an offline split and capture Play listing images."""
import os
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = "io.pruvs.core.qa"
OUT = Path(os.environ["ANDROID_SCREENSHOT_DIR"])
OUT.mkdir(parents=True, exist_ok=True)


def adb(*args, binary=False):
    return subprocess.check_output(["adb", *args], text=not binary, timeout=30)


def nodes():
    adb("shell", "uiautomator", "dump", "/sdcard/window.xml")
    return ET.fromstring(adb("exec-out", "cat", "/sdcard/window.xml")).iter("node")


def find(label, widget=None):
    for attempt in range(12):
        for node in nodes():
            if (not widget or node.get("class") == widget) and label in (node.get("text"), node.get("content-desc")):
                return node
        time.sleep(1)
    raise RuntimeError(f"Missing visible label: {label}")


def tap(node):
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2))


def capture(name):
    (OUT / name).write_bytes(adb("exec-out", "screencap", "-p", binary=True))


adb("install", "-r", os.environ["ANDROID_QA_APK"])
adb("shell", "svc", "wifi", "disable")
adb("shell", "svc", "data", "disable")
adb("shell", "am", "start", "-W", "-n", PACKAGE + "/io.pruvs.core.MainActivity")
find("Open Core")
capture("01-home.png")
tap(find("Total (RON)", "android.widget.EditText"))
adb("shell", "input", "text", "19.99")
adb("shell", "input", "keyevent", "KEYCODE_BACK")
find("Share split")
if not any("9.99" in node.get("text", "") and "10.00" in node.get("text", "") for node in nodes()):
    raise RuntimeError("The offline split does not match the entered total.")
capture("02-offline-split.png")
tap(find("Română"))
find("Deschide Core")
capture("03-imparte-nota.png")
print("Standalone launch, offline splitting and Romanian interface passed.")
