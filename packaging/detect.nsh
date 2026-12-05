; detect.nsh - shared by the installer and the uninstaller (Phase 21, D-08, PKG-02, PKG-03).
;
; DetectGit looks for Git for Windows in the app's own order (kicad_lib_manager/gitops.py installed_git):
; PATH, the user's then the machine's GitForWindows InstallPath (64-bit registry view), Program Files,
; the per-user Programs folder. Only an existing cmd\git.exe counts. It only reads; it never installs Git.
;
; IsAppRunning and un.IsAppRunning look for the named mutex the app creates at start
; (kicad_lib_manager/running_marker.py MUTEX_NAME). A test keeps the two names equal.

!include "LogicLib.nsh"
!include "WordFunc.nsh"
!insertmacro VersionCompare

!define MUTEX_NAME "Local\KiCadLibraryManager.Running"

; Output: $R0 = full path of git.exe or "", $R1 = PATH | HKCU | HKLM | ProgramFiles | LocalAppData
Function DetectGit
  Push $0
  StrCpy $R0 ""
  StrCpy $R1 ""
  SearchPath $0 "git.exe"
  ${If} $0 != ""
    StrCpy $R0 $0
    StrCpy $R1 "PATH"
    Goto detect_done
  ${EndIf}
  SetRegView 64
  ReadRegStr $0 HKCU "Software\GitForWindows" "InstallPath"
  ${If} $0 != ""
  ${AndIf} ${FileExists} "$0\cmd\git.exe"
    StrCpy $R0 "$0\cmd\git.exe"
    StrCpy $R1 "HKCU"
    Goto detect_done
  ${EndIf}
  ReadRegStr $0 HKLM "Software\GitForWindows" "InstallPath"
  ${If} $0 != ""
  ${AndIf} ${FileExists} "$0\cmd\git.exe"
    StrCpy $R0 "$0\cmd\git.exe"
    StrCpy $R1 "HKLM"
    Goto detect_done
  ${EndIf}
  ${If} ${FileExists} "$PROGRAMFILES64\Git\cmd\git.exe"
    StrCpy $R0 "$PROGRAMFILES64\Git\cmd\git.exe"
    StrCpy $R1 "ProgramFiles"
    Goto detect_done
  ${EndIf}
  ${If} ${FileExists} "$LOCALAPPDATA\Programs\Git\cmd\git.exe"
    StrCpy $R0 "$LOCALAPPDATA\Programs\Git\cmd\git.exe"
    StrCpy $R1 "LocalAppData"
  ${EndIf}
  detect_done:
  ; the installer's own keys are always read and written in the default view
  SetRegView default
  Pop $0
FunctionEnd

; Output: $R2 = 1 when the app's mutex exists, else 0. The uninstaller can only call un. functions,
; so the check is defined twice by one macro.
!macro DEFINE_RUNNING_CHECK PREFIX
Function ${PREFIX}IsAppRunning
  Push $0
  StrCpy $R2 0
  System::Call 'kernel32::OpenMutexW(i 0x00100000, i 0, w "${MUTEX_NAME}") p .r0'
  ${If} $0 <> 0
    StrCpy $R2 1
    System::Call 'kernel32::CloseHandle(p r0)'
  ${EndIf}
  Pop $0
FunctionEnd
!macroend
!insertmacro DEFINE_RUNNING_CHECK ""
!insertmacro DEFINE_RUNNING_CHECK "un."
