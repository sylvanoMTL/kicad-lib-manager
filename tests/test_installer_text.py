"""Text checks of packaging/installer.nsi and packaging/detect.nsh (Phase 21, D-08, PKG-02, PKG-03).

The installer cannot run in the quick suite and must never run on a developer's account, so every rule of the
installer and the uninstaller is pinned here as text, with comment lines removed first (a commented-out line must
not satisfy a check). The behaviour on a real Windows account is checked by the CI installer check.
"""

import re

from runfixtures import REPO_ROOT

PACKAGING = REPO_ROOT / "packaging"

# built from pieces: the test file itself must not hold the old displayed name or a KiCad path whole
OLD_NAME = "KiCad External" + " Lib Manager"
UNINSTALL_VALUES = (
    "DisplayName", "DisplayVersion", "Publisher", "InstallLocation", "DisplayIcon", "UninstallString",
    "QuietUninstallString", "URLInfoAbout",
)
UNINSTALL_DWORDS = ("NoModify", "NoRepair", "EstimatedSize")
# the one line that lets the installed version's own uninstaller remove its files before an upgrade or a repair
OLD_UNINSTALLER_RUN = "ExecWait '\"$INSTDIR\\uninstall.exe\" /S _?=$INSTDIR'"
# the two settings folders after a Yes: nothing near the install folder is ever removed recursively
ALLOWED_RECURSIVE_DELETES = (
    '"$APPDATA\\KiCadExtLibManager"',
    '"$LOCALAPPDATA\\KiCadExtLibManager"',
)


def _script(name: str) -> str:
    """packaging/<name> without its comment lines and the text after a ` ;` comment."""
    path = PACKAGING / name
    assert path.is_file(), f"packaging/{name} must exist"
    kept = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith((";", "#")):
            continue
        kept.append(line.split(" ;", 1)[0].rstrip())
    return "\n".join(kept)


def _installer() -> str:
    return _script("installer.nsi")


def _detect() -> str:
    return _script("detect.nsh")


def _both() -> str:
    return _installer() + "\n" + _detect()


def _position(text: str, needle: str, start: int = 0) -> int:
    """Where the needle first occurs at or after start; it must occur."""
    found = text.find(needle, start)
    assert found >= 0, f"{needle!r} must occur" + (f" after position {start}" if start else "")
    return found


def _section(text: str, start: str, end: str) -> str:
    """The text between the line that starts with `start` and the next line that starts with `end`."""
    first = _position(text, start)
    return text[first + len(start): _position(text, end, first + len(start))]


def _function(text: str, name: str) -> str:
    return _section(text, f"Function {name}\n", "FunctionEnd")


def _write_lines(body: str) -> list[str]:
    return [line.strip() for line in body.splitlines() if re.match(r"\s*Write(Reg\w+)\s", line)]


def test_per_user_install():
    text = _installer()
    assert text.count("RequestExecutionLevel user") == 1
    assert "RequestExecutionLevel admin" not in text and "RequestExecutionLevel highest" not in text
    assert 'InstallDir "$LOCALAPPDATA\\Programs\\${APP_NAME}"' in text
    assert 'InstallDirRegKey HKCU "${APP_KEY}" "InstallDir"' in text
    assert "SetShellVarContext all" not in text
    assert _function(text, ".onInit").count("SetShellVarContext current") == 1
    assert _function(text, "un.onInit").count("SetShellVarContext current") == 1
    # nothing is written or deleted in the machine hive; HKLM is only read, and only by the Git detection
    assert not re.search(r"\b(Write|Delete)Reg\w*\s+HKLM\b", _both())
    assert not re.search(r"\b(Write|Delete)Reg\w*\s+HKCR\b", _both())
    assert "$PROGRAMFILES\\" not in text and "$PROGRAMFILES64\\" not in text


def test_name_is_kicad_library_manager():
    text = _installer()
    assert '!define APP_NAME "KiCad Library Manager"' in text
    assert 'Name "${APP_NAME}"' in text
    assert 'OutFile "${OUTDIR}\\KiCad-Library-Manager-${APPVERSION}-setup.exe"' in text
    assert 'CreateShortCut "$SMPROGRAMS\\${APP_NAME}.lnk" "$INSTDIR\\${APP_EXE}"' in text
    assert 'WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"' in text
    assert '!define APP_KEY "Software\\KiCadLibraryManager"' in text
    assert '!define UNINSTALL_KEY "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\KiCadLibraryManager"' in text
    assert OLD_NAME.lower() not in _both().lower()
    # the welcome text says what the installer will and will not touch
    welcome = _section(text, "!define MUI_WELCOMEPAGE_TEXT", "\n!")
    assert "this Windows account only" in welcome
    assert "administrator" in welcome
    assert "KiCad's settings" in welcome and "library collection" in welcome


def test_version_comes_from_the_command_line():
    text = _installer()
    for name in ("APPVERSION", "DISTDIR", "OUTDIR", "UNINSTALL_LIST"):
        guard = _position(text, f"!ifndef {name}\n")
        assert "!error" in text[guard: _position(text, "!endif", guard)], f"{name} needs a clear !error when missing"
    assert not re.search(r"\b\d+\.\d+\.\d+\b", _both()), "no literal version number: the version comes from /DAPPVERSION"
    assert 'VIProductVersion "${APPVERSION}.0"' in text
    for key in ("ProductName", "CompanyName", "FileDescription", "FileVersion", "ProductVersion", "LegalCopyright"):
        assert f'VIAddVersionKey "{key}"' in text


def test_uninstall_key_values():
    text = _installer()
    install = _section(text, 'Section "Install"', "SectionEnd")
    for value in UNINSTALL_VALUES:
        assert re.search(rf'WriteRegStr HKCU "\$\{{UNINSTALL_KEY\}}" "{value}" ', install), value
    for value in UNINSTALL_DWORDS:
        assert re.search(rf'WriteRegDWORD HKCU "\$\{{UNINSTALL_KEY\}}" "{value}" ', install), value
    assert 'WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1' in install
    assert 'WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1' in install
    assert '"QuietUninstallString" "$\\"$INSTDIR\\uninstall.exe$\\" /S"' in install
    assert '"UninstallString" "$\\"$INSTDIR\\uninstall.exe$\\""' in install
    assert '"DisplayIcon" "$INSTDIR\\${APP_EXE}"' in install
    assert "${GetSize}" in install
    assert '!define PUBLISHER "sylvanoMTL"' in text
    assert '!define APP_URL "https://github.com/sylvanoMTL/kicad-lib-manager"' in text


def test_finish_page_ticks():
    text = _installer()
    assert '!define MUI_FINISHPAGE_RUN "$INSTDIR\\${APP_EXE}"' in text
    assert '!define MUI_FINISHPAGE_RUN_TEXT "Start KiCad Library Manager"' in text
    assert "MUI_FINISHPAGE_RUN_NOTCHECKED" not in text, "the start tick is on by default"
    assert '!define MUI_FINISHPAGE_SHOWREADME_TEXT "Create a desktop shortcut"' in text
    assert "!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED" in text
    assert "!define MUI_FINISHPAGE_SHOWREADME_FUNCTION CreateDesktopShortcut" in text
    shortcut = _function(text, "CreateDesktopShortcut")
    assert 'CreateShortCut "$DESKTOP\\${APP_NAME}.lnk" "$INSTDIR\\${APP_EXE}"' in shortcut
    # a silent install skips the finish page, so the desktop shortcut is made only by that function
    assert text.count("$DESKTOP") == text.count("$DESKTOP\\${APP_NAME}.lnk")
    install = _section(text, 'Section "Install"', "SectionEnd")
    assert "$DESKTOP" not in install and "Exec" not in install.replace(OLD_UNINSTALLER_RUN, "")
    assert text.count('CreateShortCut "$DESKTOP\\') == 1, "the desktop shortcut is created only by CreateDesktopShortcut"
    assert text.index("MUI_FINISHPAGE_RUN ") < text.index("!insertmacro MUI_PAGE_FINISH")


def test_running_check_comes_first():
    text = _installer()
    init = _function(text, ".onInit")
    call = _position(init, "Call IsAppRunning")
    for later in ("ReadRegStr", "${VersionCompare}", "Call DetectGit", "StrCpy $GitPath"):
        assert call < _position(init, later), f"the running check must come before {later}"
    assert init[:call].replace("SetShellVarContext current", "").strip() == "running_loop:"
    assert "/SD IDCANCEL" in init and "SetErrorLevel 5" in init and "IDRETRY" in init
    assert "KiCad Library Manager is running. Close it, then choose Retry." in init

    uninit = _function(text, "un.onInit")
    ucall = _position(uninit, "Call un.IsAppRunning")
    assert "Call IsAppRunning" not in uninit, "the uninstaller can only call un. functions"
    assert uninit[:ucall].replace("SetShellVarContext current", "").strip() == "running_loop:"
    assert "/SD IDCANCEL" in uninit and "SetErrorLevel 5" in uninit and "IDRETRY" in uninit
    # nothing is written before the check in either function
    for body, at in ((init, call), (uninit, ucall)):
        assert not re.search(r"\b(Write\w+|Delete\w*|RMDir|CreateShortCut)\b", body[:at])
    # the install section runs only after .onInit, so the check also precedes every file written
    assert _position(text, "Function .onInit") < _position(text, 'Section "Install"')


def test_mutex_name_is_the_apps():
    from kicad_lib_manager import running_marker

    detect = _detect()
    match = re.search(r'(?m)^!define MUTEX_NAME "([^"]+)"$', detect)
    assert match, "detect.nsh must define MUTEX_NAME"
    assert match.group(1) == running_marker.MUTEX_NAME
    assert detect.count(running_marker.MUTEX_NAME) == 1, "the name is written once, as the define"
    assert "kernel32::OpenMutexW(i 0x00100000, i 0, w \"${MUTEX_NAME}\")" in detect
    assert "kernel32::CloseHandle" in detect
    assert re.search(r"Function \$\{PREFIX\}IsAppRunning", detect)
    assert '!insertmacro DEFINE_RUNNING_CHECK ""' in detect
    assert '!insertmacro DEFINE_RUNNING_CHECK "un."' in detect


def test_downgrade_is_refused_numerically():
    init = _function(_installer(), ".onInit")
    compare = _position(init, "${VersionCompare}")
    assert re.search(r'\$\{VersionCompare\} "\$0" "\$\{APPVERSION\}" \$1', init), "installed version first, this installer second"
    after = init[compare:_position(init, "Call DetectGit")]
    assert after.count("MessageBox") == 1, "only the result 1 asks anything; same version and older upgrade silently"
    branch = _section(after, "${If} $1 == 1\n", "${EndIf}")
    assert "MessageBox" in branch and "/SD IDOK" in branch
    assert "SetErrorLevel 4" in branch and "Abort" in branch
    assert "is installed, which is newer than this installer (${APPVERSION})" in branch
    assert "$1 == 0" not in after and "$1 == 2" not in after
    # the numeric compare comes from WordFunc, never a string compare
    assert "${VersionCompare}" in _detect() or "WordFunc.nsh" in _detect()
    assert "StrCmp" not in init


def test_upgrade_writes_files_before_the_version():
    install = _section(_installer(), 'Section "Install"', "SectionEnd")
    remember = _position(install, "Call RememberDesktopShortcut")
    guard = _position(install, '${If} ${FileExists} "$INSTDIR\\uninstall.exe"')
    old_run = _position(install, OLD_UNINSTALLER_RUN)
    old_delete = _position(install, 'Delete "$INSTDIR\\uninstall.exe"')
    files = _position(install, 'File /r "${DISTDIR}\\*.*"')
    uninstaller = _position(install, 'WriteUninstaller "$INSTDIR\\uninstall.exe"')
    assert remember < guard < old_run < old_delete < files < uninstaller
    writes = _write_lines(install)
    assert len(writes) >= 12
    assert writes[-2].startswith('WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion"')
    assert writes[-1].startswith('WriteRegStr HKCU "${APP_KEY}" "Version"')
    others = [line for line in writes[:-2] if '"DisplayVersion"' in line or '"Version"' in line]
    assert others == [], "the two version writes are the only version writes"
    last_other = max(install.index(line) for line in writes[:-2])
    assert uninstaller < last_other < install.index(writes[-2]) < install.index(writes[-1])
    assert "RMDir" not in install, "the install section removes no folder: the old uninstaller removes the old files"


def test_upgrade_runs_the_old_uninstaller_silently_in_place():
    text = _installer()
    assert text.count(OLD_UNINSTALLER_RUN) == 1, "one line in the whole script"
    install = _section(text, 'Section "Install"', "SectionEnd")
    assert OLD_UNINSTALLER_RUN in install
    assert " /S " in OLD_UNINSTALLER_RUN and "_?=$INSTDIR" in OLD_UNINSTALLER_RUN
    guarded = _section(install, '${If} ${FileExists} "$INSTDIR\\uninstall.exe"\n', "${EndIf}")
    assert OLD_UNINSTALLER_RUN in guarded and 'Delete "$INSTDIR\\uninstall.exe"' in guarded
    # the version rule and the running check ran in .onInit before this section can start
    assert _position(text, "Function .onInit") < _position(text, 'Section "Install"')
    # the uninstaller's settings question answers No when silent, so settings and backups survive an upgrade
    uninstall = _section(text, 'Section "Uninstall"', "SectionEnd")
    assert "/SD IDNO" in uninstall


def test_upgrade_keeps_a_desktop_shortcut():
    text = _installer()
    assert text.count("Var KeepDesktopShortcut") == 1
    remember = _function(text, "RememberDesktopShortcut")
    zero = _position(remember, "StrCpy $KeepDesktopShortcut 0")
    exists = _position(remember, '${If} ${FileExists} "$DESKTOP\\${APP_NAME}.lnk"', zero)
    assert zero < exists < _position(remember, "StrCpy $KeepDesktopShortcut 1", exists)
    install = _section(text, 'Section "Install"', "SectionEnd")
    after = install[_position(install, 'WriteUninstaller "$INSTDIR\\uninstall.exe"'):]
    again = _position(after, "${If} $KeepDesktopShortcut == 1")
    assert again < _position(after, "Call CreateDesktopShortcut", again) < _position(after, "${EndIf}", again)
    # only the function CreateDesktopShortcut makes the shortcut, so a fresh silent install makes none
    assert install.count("CreateDesktopShortcut") == 1


def test_no_recursive_delete_outside_the_app_folders():
    text = _both()
    targets = re.findall(r"(?m)^\s*RMDir\s+/r\s+(.+?)\s*$", text)
    assert targets, "the scripts remove the two settings folders"
    for target in targets:
        assert target in ALLOWED_RECURSIVE_DELETES, f"RMDir /r on {target} is not one of the app's own folders"
    assert not re.search(r"RMDir\s+/r\s+\"?\$INSTDIR\"?\s*$", text, re.M)
    plain = [line.strip() for line in text.splitlines() if re.match(r"\s*RMDir\s+\"\$INSTDIR\"\s*$", line)]
    assert plain == ['RMDir "$INSTDIR"'], "the install folder is removed only by one plain RMDir"
    assert not re.search(r"(?m)^\s*Delete\b.*\*", text), "no wildcard Delete"
    assert not re.search(r"RMDir\s+/r\b.*(\$DESKTOP|\$SMPROGRAMS|\$PROFILE|\$DOCUMENTS|\$TEMP)", text)
    # the folder removed last is the install folder, after the files of the build and before the keys
    uninstall = _section(text, 'Section "Uninstall"', "SectionEnd")
    assert uninstall.index('!include "${UNINSTALL_LIST}"') < uninstall.index('RMDir "$INSTDIR"')
    # in the uninstall section only the two settings folders are removed recursively, and only after the question
    recursive = [line.strip() for line in uninstall.splitlines() if re.match(r"\s*RMDir\s+/r\b", line)]
    assert recursive == ['RMDir /r "$APPDATA\\KiCadExtLibManager"', 'RMDir /r "$LOCALAPPDATA\\KiCadExtLibManager"']
    assert uninstall.index(recursive[0]) > uninstall.index("MessageBox MB_YESNO")


def test_uninstall_list_is_included_once_in_the_uninstall_section():
    text = _installer()
    assert text.count('!include "${UNINSTALL_LIST}"') == 1, "the list is included once, in the whole script"
    uninstall = _section(text, 'Section "Uninstall"', "SectionEnd")
    include = _position(uninstall, '!include "${UNINSTALL_LIST}"')
    assert _position(uninstall, 'Delete "$INSTDIR\\${APP_EXE}"') < include < _position(uninstall, 'Delete "$INSTDIR\\uninstall.exe"')
    guard = _section(text, "!ifndef UNINSTALL_LIST\n", "!endif")
    assert "!error" in guard and "/DUNINSTALL_LIST=" in guard
    assert text.index("!ifndef UNINSTALL_LIST") < text.index('!include "${UNINSTALL_LIST}"'), "the guard comes before the use"


def test_settings_are_removed_only_after_yes():
    uninstall = _section(_installer(), 'Section "Uninstall"', "SectionEnd")
    question = _position(uninstall, "MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2")
    line = uninstall[question: uninstall.index("\n", question)]
    assert "/SD IDNO" in line and "IDYES remove_settings" in line
    assert "Also remove your KiCad Library Manager settings, saved scans and backups?" in line
    for needle in ("$APPDATA\\KiCadExtLibManager", "$LOCALAPPDATA\\KiCadExtLibManager"):
        assert needle in line, needle
    assert "Your library collections and KiCad's own settings are never removed." in line
    after = uninstall[question + len(line):]
    skip = _position(after, "Goto keep_settings")
    yes = _position(after, "remove_settings:")
    assert skip < yes, "the No path jumps over the removal"
    for folder in ('RMDir /r "$APPDATA\\KiCadExtLibManager"', 'RMDir /r "$LOCALAPPDATA\\KiCadExtLibManager"'):
        assert uninstall.count(folder) == 1
        assert uninstall.index(folder) > question + len(line) + yes
    assert "keep_settings:" in after
    # the question is only asked when one of the two folders exists
    guard = uninstall[:question]
    assert "${If} ${FileExists} \"$APPDATA\\KiCadExtLibManager\"" in guard
    assert "${OrIf} ${FileExists} \"$LOCALAPPDATA\\KiCadExtLibManager\"" in guard
    assert guard.rindex("${If} ${FileExists}") > guard.rindex("RMDir \"$INSTDIR\"")
    # the settings are removed nowhere else
    assert _both().count("KiCadExtLibManager\"") == 4  # two in the guard, two removals; the text of the question is longer


def test_uninstaller_removes_its_own_keys_and_shortcuts():
    uninstall = _section(_installer(), 'Section "Uninstall"', "SectionEnd")
    for needle in (
        'Delete "$INSTDIR\\${APP_EXE}"',
        'Delete "$INSTDIR\\uninstall.exe"',
        'Delete "$SMPROGRAMS\\${APP_NAME}.lnk"',
        'Delete "$DESKTOP\\${APP_NAME}.lnk"',
        'DeleteRegKey HKCU "${UNINSTALL_KEY}"',
        'DeleteRegKey HKCU "${APP_KEY}"',
    ):
        assert uninstall.count(needle) == 1, needle
    assert len(re.findall(r"DeleteReg\w+", _both())) == 2, "only the two keys of this app are ever deleted"
    assert "DeleteRegKey HKLM" not in _both()
    assert "SetShellVarContext" not in uninstall or "all" not in uninstall


def test_nothing_touches_kicad_or_a_collection():
    text = _both()
    lowered = text.lower()
    for needle in ("kicad_common", "\\kicad\\", "documents\\kicad", "3rdparty", "kicad.exe", "sym-lib-table", "fp-lib-table"):
        assert needle not in lowered, needle
    # the variables KiCad's settings carry: upper case only, since the icon path is ..\kicad_lib_manager\resources
    assert not re.search(r"KICAD\d*_", text)
    assert "KICAD_LIB_GITHUB" not in text
    # no collection folder: a Custom path segment (the NSIS keyword `Page custom` is not a path)
    assert not re.search(r"[\\/]Custom\b", text)
    assert not re.search(r"\b3DModels\b|\.pretty\b|\.kicad_sym\b", text)
    # the app's own folders and the icon are the only paths of the app the scripts name
    assert "kicad_lib_manager" in text and text.count("kicad_lib_manager") == 2  # MUI_ICON and MUI_UNICON


def test_git_detection_order_matches_the_app(_no_installed_git):
    detect = _detect()
    body = _function(detect, "DetectGit")
    order = [
        '"git.exe"',
        "SetRegView 64",
        'ReadRegStr $0 HKCU "Software\\GitForWindows" "InstallPath"',
        'ReadRegStr $0 HKLM "Software\\GitForWindows" "InstallPath"',
        '$PROGRAMFILES64\\Git\\cmd\\git.exe',
        '$LOCALAPPDATA\\Programs\\Git\\cmd\\git.exe',
    ]
    at = 0
    for needle in order:
        at = _position(body, needle, at) + len(needle)
    assert "SearchPath $0" in body
    assert body.rindex("SetRegView default") > body.index("SetRegView 64")
    assert body.index("detect_done:") < body.rindex("SetRegView default") < len(body), "every path ends with the default view again"
    for source in ("PATH", "HKCU", "HKLM", "ProgramFiles", "LocalAppData"):
        assert f'StrCpy $R1 "{source}"' in body
    assert detect.index("Function DetectGit") < detect.index("SetRegView default")
    # only an existing cmd\git.exe counts for a registry InstallPath
    assert body.count('${FileExists} "$0\\cmd\\git.exe"') == 2
    # the app's own order (gitops.installed_git) lists the same four places in the same order
    seen = []

    def exists(path: str) -> bool:
        seen.append(path)
        return False

    _no_installed_git.real(
        read_install_path=lambda hive: "reg-" + hive,
        environ={"ProgramW6432": "pf", "LOCALAPPDATA": "local"},
        exists=exists,
        platform="win32",
    )
    assert [part.split("\\")[0].split("/")[0] for part in seen] == ["reg-HKCU", "reg-HKLM", "pf", "local"]


def test_git_page_explains_links_and_continues():
    from kicad_lib_manager.catalog import ops

    text = _installer()
    assert f'!define GIT_URL "{ops.GIT_DOWNLOAD_URL}"' in text
    assert _position(text, "Page custom GitPageShow GitPageLeave") < _position(text, "!insertmacro MUI_PAGE_INSTFILES")
    assert _position(text, "!insertmacro MUI_PAGE_DIRECTORY") < _position(text, "Page custom GitPageShow GitPageLeave")
    show = _function(text, "GitPageShow")
    assert re.search(r"\$\{If\} \$GitPath != \"\"\s+Abort\s+\$\{EndIf\}", show), "no page when Git was found"
    assert "Git for Windows was not found" in show
    assert "library catalog downloads" in show and "Commit steps" in show
    assert "installs and runs without Git" in show
    assert "Next continues the installation and Cancel stops it without installing anything" in show
    assert "${NSD_CreateLink}" in show and "${GIT_URL}" in show
    link = _function(text, "GitLinkClick")
    assert 'ExecShell "open" "${GIT_URL}"' in link
    assert text.count("ExecShell") == 1
    leave = _function(text, "GitPageLeave")
    assert leave.replace("Function GitPageLeave", "").strip() == ""
    # the advisory result for the CI check: the found source, or `not found`
    install = _section(text, 'Section "Install"', "SectionEnd")
    record = _position(install, '"GitAtInstall"')
    before = install[:record]
    assert '"not found"' in before[before.rindex("${If}"):]
    assert 'WriteRegStr HKCU "${APP_KEY}" "GitAtInstall" "$0"' in install
    init = _function(text, ".onInit")
    assert "StrCpy $GitPath $R0" in init and "StrCpy $GitSource $R1" in init


def test_no_bundled_git():
    text = _both()
    files = [line.strip() for line in text.splitlines() if re.match(r"\s*File\b", line)]
    assert files == ['File /r "${DISTDIR}\\*.*"'], "the only File line is the app folder"
    assert not re.search(r"(?i)\bgit[-_ ]?(for[-_ ]windows[-_ ])?\d[\w.-]*\.exe\b", text)
    execs = [line.strip() for line in text.splitlines() if "ExecWait" in line]
    assert execs == [OLD_UNINSTALLER_RUN], "the only program the installer starts is the installed version's own uninstaller"
    for forbidden in ("nsExec", "Exec ", "inetc", "NSISdl", "InetLoad", "winget"):
        assert forbidden not in text, forbidden
    assert re.search(r"(?i)\bportable ?git\b|PortableGit", text) is None


def test_no_bundle_folder_is_named():
    # built from pieces: this file must not hold the old bundle folder's name or the old tool's name whole
    for name in ("_inter" + "nal", "Py" + "Installer"):
        for script in ("installer.nsi", "detect.nsh"):
            assert name not in (PACKAGING / script).read_text(encoding="utf-8"), f"{name} in {script}, comments included"
