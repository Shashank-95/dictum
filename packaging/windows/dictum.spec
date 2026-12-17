# PyInstaller build of the Dictum for Windows runtime: Python, the libraries
# and boot.py. The app code is NOT frozen in: build.ps1 copies it next to the
# program as plain files, so signed updates can replace it (see boot.py).
import os
import subprocess
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

HERE = os.path.abspath(SPECPATH)
hidden = subprocess.run([sys.executable, os.path.join(HERE, "gen_imports.py")],
                        capture_output=True, text=True, check=True).stdout.split()
hidden += ["pystray._win32", "webview.platforms.edgechromium", "webview.platforms.winforms",
           "comtypes.client", "comtypes.stream", "clr"]

# The setup window runs on .NET (pythonnet) and WebView2: carry their DLLs explicitly.
datas = collect_data_files("webview") + collect_data_files("pythonnet") + collect_data_files("clr_loader")
binaries = collect_dynamic_libs("pythonnet") + collect_dynamic_libs("clr_loader")

a = Analysis([os.path.join(HERE, "boot.py")], pathex=[], hiddenimports=hidden,
             datas=datas, binaries=binaries,
             excludes=["tkinter", "unittest", "pydoc", "test"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Dictum", console=False, upx=False,
          icon=os.path.join(HERE, "..", "..", "dist", "win", "Dictum.ico"),
          version=os.path.join(HERE, "..", "..", "dist", "win", "version_info.txt"))
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="Dictum")
