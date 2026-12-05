; installer.nsi - the per-user installer and uninstaller of KiCad Library Manager (Phase 21, D-08, PKG-02, PKG-03).
;
; Compile from this folder: makensis /DAPPVERSION=<x.y.z> /DDISTDIR=<absolute app folder> /DOUTDIR=<output folder>
; /DUNINSTALL_LIST=<absolute path of the uninstall list the build writes> installer.nsi
; (scripts/build_installer.py does exactly that). The app folder is Nuitka's flat folder: the exe, the DLLs, the .pyd
; files, PySide6\, shiboken6\ and kicad_lib_manager\resources\. The uninstaller deletes the files of the list one by
; one and removes the folders of the list non-recursively; it never removes a folder recursively except the two
; settings folders after a Yes.
;
; Rules: per user, nothing in the machine hive, the install folder is never removed recursively, the settings
; and backups are removed only after an explicit Yes, KiCad's settings and the library collections are never
; named here, and Git is advised about but never bundled or installed. Exit codes: 4 a newer version is
; installed, 5 the app is running (silent runs).

!ifndef APPVERSION
  !error "APPVERSION is not defined: compile with /DAPPVERSION=<x.y.z>"
!endif
!ifndef DISTDIR
  !error "DISTDIR is not defined: compile with /DDISTDIR=<absolute path of the app folder>"
!endif
!ifndef OUTDIR
  !error "OUTDIR is not defined: compile with /DOUTDIR=<folder for the setup file>"
!endif
!ifndef UNINSTALL_LIST
  !error "UNINSTALL_LIST is not defined: compile with /DUNINSTALL_LIST=<absolute path of the uninstall list the build writes>"
!endif

!define APP_NAME "KiCad Library Manager"
!define APP_EXE "KiCadLibraryManager.exe"
!define APP_KEY "Software\KiCadLibraryManager"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\KiCadLibraryManager"
!define PUBLISHER "sylvanoMTL"
!define APP_URL "https://github.com/sylvanoMTL/kicad-lib-manager"
!define GIT_URL "https://git-scm.com/download/win"

Unicode true
ManifestDPIAware true
SetCompressor /SOLID lzma
RequestExecutionLevel user
Name "${APP_NAME}"
OutFile "${OUTDIR}\KiCad-Library-Manager-${APPVERSION}-setup.exe"
InstallDir "$LOCALAPPDATA\Programs\${APP_NAME}"
InstallDirRegKey HKCU "${APP_KEY}" "InstallDir"
BrandingText "${APP_NAME} ${APPVERSION}"
VIProductVersion "${APPVERSION}.0"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "FileDescription" "${APP_NAME} setup"
VIAddVersionKey "FileVersion" "${APPVERSION}"
VIAddVersionKey "ProductVersion" "${APPVERSION}"
VIAddVersionKey "LegalCopyright" "MIT License, ${PUBLISHER}"

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "nsDialogs.nsh"
!include "detect.nsh"
!insertmacro GetSize

Var GitPath
Var GitSource
Var GitDialog
Var GitLink
Var KeepDesktopShortcut

!define MUI_ICON "..\kicad_lib_manager\resources\app_icon.ico"
!define MUI_UNICON "..\kicad_lib_manager\resources\app_icon.ico"
!define MUI_ABORTWARNING

; ---- installer pages ----
!define MUI_WELCOMEPAGE_TEXT "This wizard installs ${APP_NAME} for this Windows account only. It needs no administrator rights.$\r$\n$\r$\nIt never changes KiCad's settings, and it never creates, changes or removes a library collection.$\r$\n$\r$\nClick Next to continue."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\LICENSE"
!insertmacro MUI_PAGE_DIRECTORY
Page custom GitPageShow GitPageLeave
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Start KiCad Library Manager"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Create a desktop shortcut"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION CreateDesktopShortcut
!insertmacro MUI_PAGE_FINISH

; ---- uninstaller pages ----
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

; ---- the Git page: shown only when Git was not found; advice only, Next continues, Cancel stops ----
Function GitPageShow
  ${If} $GitPath != ""
    Abort
  ${EndIf}
  !insertmacro MUI_HEADER_TEXT "Git for Windows was not found" "KiCad Library Manager can be installed without it."
  nsDialogs::Create 1018
  Pop $GitDialog
  ${If} $GitDialog == error
    Abort
  ${EndIf}
  ${NSD_CreateLabel} 0 0 100% 62u "KiCad Library Manager installs and runs without Git. Its library catalog downloads and the Commit steps need Git for Windows.$\r$\n$\r$\nInstall it from the link below now or later, then start KiCad Library Manager again. Next continues the installation and Cancel stops it without installing anything."
  Pop $0
  ${NSD_CreateLink} 0 70u 100% 12u "${GIT_URL}"
  Pop $GitLink
  ${NSD_OnClick} $GitLink GitLinkClick
  nsDialogs::Show
FunctionEnd

Function GitLinkClick
  Pop $0
  ExecShell "open" "${GIT_URL}"
FunctionEnd

Function GitPageLeave
  ; nothing to check: the page is advice only
FunctionEnd

Function CreateDesktopShortcut
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
FunctionEnd

; a desktop shortcut the user already has: the installed version's uninstaller removes it, so it is remembered here and made again
Function RememberDesktopShortcut
  StrCpy $KeepDesktopShortcut 0
  ${If} ${FileExists} "$DESKTOP\${APP_NAME}.lnk"
    StrCpy $KeepDesktopShortcut 1
  ${EndIf}
FunctionEnd

; ---- start: the running check first, then the version rule, then Git ----
Function .onInit
  SetShellVarContext current
  running_loop:
  Call IsAppRunning
  ${If} $R2 == 1
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "KiCad Library Manager is running. Close it, then choose Retry." /SD IDCANCEL IDRETRY running_loop
    SetErrorLevel 5
    Abort
  ${EndIf}
  ReadRegStr $0 HKCU "${APP_KEY}" "Version"
  ${If} $0 != ""
    ${VersionCompare} "$0" "${APPVERSION}" $1
    ${If} $1 == 1
      MessageBox MB_ICONSTOP|MB_OK "KiCad Library Manager $0 is installed, which is newer than this installer (${APPVERSION}). This installer does not replace a newer version. Uninstall it first if you want this version." /SD IDOK
      SetErrorLevel 4
      Abort
    ${EndIf}
  ${EndIf}
  Call DetectGit
  StrCpy $GitPath $R0
  StrCpy $GitSource $R1
FunctionEnd

Section "Install"
  SetOutPath "$INSTDIR"
  Call RememberDesktopShortcut
  ; the app folder is flat, so stale files of an older build could stay beside the new ones: the installed version's own
  ; uninstaller removes exactly the files it wrote first. _?= makes it run in place, so ExecWait returns when it is done;
  ; it is silent, so its settings question answers No and the settings and backups stay. The running check passed in .onInit.
  ${If} ${FileExists} "$INSTDIR\uninstall.exe"
    ExecWait '"$INSTDIR\uninstall.exe" /S _?=$INSTDIR'
    Delete "$INSTDIR\uninstall.exe"
  ${EndIf}
  File /r "${DISTDIR}\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
  ; the old uninstaller removed the desktop shortcut the user had; only a shortcut that was there is made again
  ${If} $KeepDesktopShortcut == 1
    Call CreateDesktopShortcut
  ${EndIf}
  WriteRegStr HKCU "${APP_KEY}" "InstallDir" "$INSTDIR"
  StrCpy $0 $GitSource
  ${If} $0 == ""
    StrCpy $0 "not found"
  ${EndIf}
  WriteRegStr HKCU "${APP_KEY}" "GitAtInstall" "$0"
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" "$\"$INSTDIR\uninstall.exe$\""
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" "$\"$INSTDIR\uninstall.exe$\" /S"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "URLInfoAbout" "${APP_URL}"
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" "$0"
  ; the version comes last: an interrupted upgrade still shows the old version, so running the installer again repairs it
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${APPVERSION}"
  WriteRegStr HKCU "${APP_KEY}" "Version" "${APPVERSION}"
SectionEnd

; ---- uninstall: only what the installer wrote, and the settings only after a Yes ----
Function un.onInit
  SetShellVarContext current
  running_loop:
  Call un.IsAppRunning
  ${If} $R2 == 1
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "KiCad Library Manager is running. Close it, then choose Retry." /SD IDCANCEL IDRETRY running_loop
    SetErrorLevel 5
    Abort
  ${EndIf}
FunctionEnd

Section "Uninstall"
  Delete "$INSTDIR\${APP_EXE}"
  ; the files and folders of the build, one by one (written by scripts/build_installer.py); a folder that still holds a user file stays
  !include "${UNINSTALL_LIST}"
  Delete "$INSTDIR\uninstall.exe"
  Delete "$SMPROGRAMS\${APP_NAME}.lnk"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  ; not recursive: a folder that still holds anything of the user stays
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  DeleteRegKey HKCU "${APP_KEY}"
  ${If} ${FileExists} "$APPDATA\KiCadExtLibManager"
  ${OrIf} ${FileExists} "$LOCALAPPDATA\KiCadExtLibManager"
    MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also remove your KiCad Library Manager settings, saved scans and backups?$\n$\nSettings and saved scans: $APPDATA\KiCadExtLibManager$\nBackups: $LOCALAPPDATA\KiCadExtLibManager$\n$\nYour library collections and KiCad's own settings are never removed." /SD IDNO IDYES remove_settings
    Goto keep_settings
    remove_settings:
    RMDir /r "$APPDATA\KiCadExtLibManager"
    RMDir /r "$LOCALAPPDATA\KiCadExtLibManager"
    keep_settings:
  ${EndIf}
SectionEnd
