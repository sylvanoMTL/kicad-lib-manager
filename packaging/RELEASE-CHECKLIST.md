# Release checklist

How a version of KiCad Library Manager is tested by hand and released. The wording of the README, the User Guide and the release notes about SmartScreen and Smart App Control is read here once, by the owner, before the first release.

## Before the first release: the hand test (D-05)

The installer is never run by a test and never on the account you develop in. This hand test is the one real run on a clean Windows account.

### Prepare

1. Run the full gate: `env/Scripts/python.exe -m pytest --full`, then `scripts/check_skip_budget.py` and `scripts/prepublish_scan.py --tree --history`. All green.
2. Build locally once: `env/Scripts/python.exe scripts/build_installer.py`. It exits 0 and leaves the installer and its `.sha256` in `dist`.
3. Run the release workflow as a dry run: `gh workflow run release.yml --ref main`, then `gh run watch`. The run must be green. It builds, checks the installer (with Git present and hidden) and uploads the files as a workflow artifact; it publishes nothing, because the release job runs only for a pushed tag.
4. Download the artifact of that run. Its installer is the second build, used for the upgrade step below. The first build is the one from your own machine (or the workflow's installer of an earlier run).
5. Check that Smart App Control is Off (Windows Security > App & browser control > Smart App Control). It applies to every account on the PC, so this must be done before you sign in to the test account. If it is On, an unsigned installer is blocked with no Run anyway; turn it off for the test and decide afterwards whether to turn it back on.
6. Create a new local Windows user account (Settings > Accounts > Other users > Add account, then "I don't have this person's sign-in information", then "Add a user without a Microsoft account") and sign in to it. It has no per-user Python, no app settings and no KiCad settings, which is exactly what a new user has.

### The steps

Each step says what you should see. Anything else is a finding to write down.

1. Check the SHA-256: `Get-FileHash .\KiCad-Library-Manager-<version>-setup.exe -Algorithm SHA256` equals the `.sha256` file.
2. Run the installer. Windows may show "Windows protected your PC": More info, then Run anyway, as the README says. The wizard shows the welcome page, the licence, the Git for Windows page when Git is not installed (Next continues without it), the folder (`%LOCALAPPDATA%\Programs\KiCad Library Manager`) and the finish page.
3. Finish with the Start tick on. The app opens. Close it, then start it again from the Start menu (entry `KiCad Library Manager`).
4. With no collection the first-run window opens (Set Up Your Library Folder). Choose New Library Collection... and create one in Documents.
5. The main window shows the empty collection and the scan finishes. Open the User Guide (`F1`) and look at Installing and Updating.
6. Do one import: Import Part... with a vendor package or a folder of loose files, then commit the part. Import a second part and close the window without committing: **Commit Changes (1)** shows in the action bar, and Git > Commit Changes... commits it. Import the first package again: the window offers Replace the installed part. No console window may flash on screen during the git and kicad-cli steps.
7. Look at every window you opened: the build ships no software OpenGL library, so a blank or black window on this PC is a finding. Write down the window, the Windows version and the graphics adapter.
8. Close the app and start it again: the log says `Showing the saved scan`.
9. With the app still open, run the installer of the second build. It must stop with the message that the app is running and offer Retry or Cancel. Close the app, then choose Retry: it upgrades in place. Start the app: it works, and your settings, the collection and a desktop shortcut (if you made one) are still there.
10. Do the uninstall from Settings > Apps > Installed apps. Answer No to the question about your settings. The app, the Start menu entry and the desktop shortcut are gone; the settings folders and the collection remain.
11. Remove the test account (Settings > Accounts > Other users) and, if you changed it, set Smart App Control back.

### Report

Note what you saw for each step. Say what Windows version and what graphics adapter the PC has when a window draws blank.

## Releasing a version

1. `kicad_lib_manager/_version.py` and `pyproject.toml` hold the new version (a test keeps them equal). Update the notes template `packaging/release-notes.md` if the install text changed.
2. The gate is green (the quick run, the skip budget, the pre-publish scan).
3. Push the commits.
4. Push the tag `v<version>`; for the first release it is `v3.0.0`. The tag must equal `v` plus the version, or the build stops before it compiles.
5. Watch the release workflow (`gh run watch`). It builds, checks the installer and publishes the release with the installer, its `.sha256` and the notes.
6. Check the published release: the installer, the `.sha256` and the notes are there, and `Get-FileHash` of the downloaded installer equals the `.sha256`.
7. Optionally scan the installer with Microsoft Defender (`MpCmdRun -Scan -ScanType 3 -File <installer> -DisableRemediation`) or upload it to VirusTotal, and note the result.

An existing release is never replaced: the workflow stops when the release already exists, so a fix needs a new version.
