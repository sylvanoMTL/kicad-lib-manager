# PyInstaller spec of KiCad Library Manager: one folder (onedir), windowed, no UPX.
# Built by scripts/build_installer.py, which first writes build/version_info.txt and the generated
# kicad_lib_manager/_build_info.py (the one hidden import below), then runs PyInstaller on this file.
import os

here = os.path.dirname(os.path.abspath(SPEC))
root = os.path.dirname(here)
res = os.path.join(root, "kicad_lib_manager", "resources")

a = Analysis(
    [os.path.join(root, "kicad_lib_manager.py")],
    pathex=[root],
    datas=[
        (res, "kicad_lib_manager/resources"),
        (os.path.join(root, "LICENSE"), "kicad_lib_manager/resources/notices"),
    ],
    hiddenimports=["kicad_lib_manager._build_info"],
    excludes=["tkinter"],
    noarchive=False,
)

# Q1 trim (measured in the spike: 104 MB to 70 MB, installer 29.7 MB to 21.6 MB): the app is widgets-only,
# so the software OpenGL library and the Qt translations (the app installs no QTranslator) are left out.
# To revert, delete the next two lines.
a.binaries = [b for b in a.binaries if not b[0].lower().endswith("opengl32sw.dll")]
a.datas = [d for d in a.datas if "translations" not in d[0].replace("\\", "/").split("/")]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="KiCadLibraryManager",
    console=False,
    upx=False,
    version=os.path.join(root, "build", "version_info.txt"),
    icon=os.path.join(res, "app_icon.ico"),
)

COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="KiCadLibraryManager",
)
