; fork-installer.nsi - the fork's Windows installer, built on Linux with makensis (tools/packaging's own NSIS lane).
;
; The repo's own Windows installer is the Tauri/NSIS bundle built ON Windows (tools/packaging/README.md: "the Windows
; installer is built on Windows"). This script is the fork's from-Linux substitute: the SAME payload the Tauri bundle
; installs (host server + built UI, the pinned node.exe sidecar, the Control component with this fork's Terminal), laid
; out the same per-user way (%LOCALAPPDATA%\Programs, nothing of the user's data touched by the uninstaller), with a
; launcher instead of the Rust shell: it starts the identical Node server and opens its page in the default browser.
;
; The engine stays OUT of the installer exactly as in the repo's own (the engine is a separate, per-card component
; the app's first run offers from its feed); for this fork's sm_61 engine changes, README-FORK.txt carries the build
; line (CUDA 12 with -DSTRATA_EXPERIMENTAL_SM60=ON -DCMAKE_CUDA_ARCHITECTURES=61) and docs/PERF_TABLE_AUDIT.md the
; full audit of what is auto-applied for the GSQ-RCO-IQ3_XXS build.

Unicode true
ManifestDPIAware true
!include "MUI2.nsh"

!ifndef VERSION
!define VERSION "0.1.78"
!endif
!ifndef STAGE
!define STAGE "."
!endif

!define PRODUCTNAME "Strata (fork)"
!define COMPANY "Strata fork (tyam686)"

Name "${PRODUCTNAME} ${VERSION}"
OutFile "Strata-${VERSION}-fork-windows-x64-setup.exe"
InstallDir "$LOCALAPPDATA\Programs\StrataFork"
RequestExecutionLevel user
SetCompressor /SOLID lzma

!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN_TEXT "Start ${PRODUCTNAME} now"
!define MUI_FINISHPAGE_RUN "$INSTDIR\Strata.cmd"
!define MUI_FINISHPAGE_RUN_PARAMETERS ""
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "English"

Section "Strata (fork)"
  SetOutPath "$INSTDIR"
  ; the App Host: the built UI and the server the desktop shell runs (identical to the Tauri bundle's resources)
  SetOutPath "$INSTDIR\host"
  File /r "${STAGE}/host/dist"
  File /r "${STAGE}/host/server"
  File "${STAGE}/host/package.json"
  ; the pinned Node sidecar (24.12.0, digest-verified at fetch)
  SetOutPath "$INSTDIR\node"
  File "${STAGE}/node/node.exe"
  ; Control: the bundled CPython 3.12 + this fork's Terminal (setup, serve, strata_control)
  SetOutPath "$INSTDIR\control"
  File /r "${STAGE}/control/*.*"
  ; the launcher, the audit and the fork's README
  SetOutPath "$INSTDIR"
  File "${STAGE}/Strata.cmd"
  File "${STAGE}/README-FORK.txt"
  SetOutPath "$INSTDIR\docs"
  File "${STAGE}/docs/PERF_TABLE_AUDIT.md"
  ; Start-menu shortcut; nothing is written outside $INSTDIR (the uninstaller leaves the user's data alone)
  CreateDirectory "$SMPROGRAMS\${PRODUCTNAME}"
  CreateShortcut "$SMPROGRAMS\${PRODUCTNAME}\${PRODUCTNAME}.lnk" "$INSTDIR\Strata.cmd" "" "$INSTDIR\Strata.cmd"
  CreateShortcut "$SMPROGRAMS\${PRODUCTNAME}\Uninstall ${PRODUCTNAME}.lnk" "$INSTDIR\uninstall.exe"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StrataFork" "DisplayName" "${PRODUCTNAME} ${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StrataFork" "UninstallString" "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StrataFork" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StrataFork" "Publisher" "${COMPANY}"
SectionEnd

Section "Uninstall"
  RMDir /r "$INSTDIR\host"
  RMDir /r "$INSTDIR\node"
  RMDir /r "$INSTDIR\control"
  RMDir /r "$INSTDIR\docs"
  Delete "$INSTDIR\Strata.cmd"
  Delete "$INSTDIR\README-FORK.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  RMDir /r "$SMPROGRAMS\${PRODUCTNAME}"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StrataFork"
  ; deliberately NOT removed: $LOCALAPPDATA\Strata (models, engine components, settings, chats) - the same rule
  ; the repo's own installer follows (test_nsis_layout.py: the uninstaller never touches the user's data)
SectionEnd
