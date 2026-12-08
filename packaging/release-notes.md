# KiCad Library Manager $version

KiCad Library Manager imports vendor parts into your own KiCad library collection, checks them against the atomic rule, writes the library lists of your KiCad project, keeps third-party libraries up to date, and commits and saves your collection on GitHub from its Git menu, without a terminal.

## Install

1. Download `$installer` and `$installer.sha256` from the list of files below.
2. Check the download (next section).
3. Run `$installer`. It installs for your Windows account only, needs no administrator rights, upgrades an earlier version in place and keeps your settings.

## Check the download

Open PowerShell in the folder that holds the download and run:

```
Get-FileHash .\$installer -Algorithm SHA256
```

The hash it prints must be exactly this one (it is also in `$installer.sha256`):

```
$sha256
```

If the two differ, do not run the installer: download it again.

## Windows warnings

The installer and the app are not code-signed, so Windows may warn you:

- SmartScreen may show "Windows protected your PC". Choose **More info**, then **Run anyway**.
- Smart App Control (Windows 11) blocks unsigned apps and offers no **Run anyway**. Turn it off in Windows Security > App & browser control > Smart App Control, or run the app from source instead: see https://github.com/sylvanoMTL/kicad-lib-manager#readme

## Git

The library catalog downloads, the Git menu (Git > Commit Changes..., Check Remote, Push, Pull, Remote..., History..., Git Name and Email...) and the Commit steps need Git for Windows from https://git-scm.com/download/win. The installer and the app both tell you when it is missing; the rest of the app works without it. The app never asks for your GitHub password: when GitHub wants a sign-in, Git opens a browser window.

## Uninstall

Use Settings > Apps > Installed apps. The uninstaller asks before it removes your settings, saved scans and backups, and it never removes a library collection or KiCad's own settings.
