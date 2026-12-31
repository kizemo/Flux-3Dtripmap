; Flux-3Dtripmap NSIS installer
; Requires NSIS 3.x (makensis.exe)
; Build from app/ directory: makensis native\installer.nsi

!define APPNAME "China 3D Travel Map"
!define APPNAME_CN "中国 3D 旅行地图"
!define VERSION "1.1.0.0"
!define PUBLISHER "Flux-3Dtripmap"
!define EXE "tripmap.exe"

Name "${APPNAME_CN}"
OutFile "..\Flux-3Dtripmap-Setup-${VERSION}.exe"
InstallDir "$LOCALAPPDATA\Flux-3Dtripmap"
InstallDirRegKey HKCU "Software\Flux-3Dtripmap" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
Unicode true

; Icon for installer/uninstaller
!define ICON_FILE "..\native\tripmap.ico"
Icon "${ICON_FILE}"
UninstallIcon "${ICON_FILE}"

Page directory
Page instfiles

UninstPage uninstConfirm
UninstPage instfiles

Section "${APPNAME_CN}" SEC_MAIN
  SetOutPath "$INSTDIR"
  File "..\${EXE}"
  File "..\README.txt"
  ; N47 fix: File /r "..\dist\cn" extracted to $INSTDIR\cn; host needs $INSTDIR\dist\cn\index.html
  SetOutPath "$INSTDIR\dist\cn"
  File /r "..\dist\cn\*.*"
  ; Write uninstaller + registry
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\Flux-3Dtripmap" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Flux-3Dtripmap" "DisplayName" "${APPNAME_CN} ${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Flux-3Dtripmap" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Flux-3Dtripmap" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Flux-3Dtripmap" "Publisher" "${PUBLISHER}"
  ; Start menu shortcut
  CreateDirectory "$SMPROGRAMS\${APPNAME_CN}"
  CreateShortCut "$SMPROGRAMS\${APPNAME_CN}\${APPNAME_CN}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\${EXE}" 0
  CreateShortCut "$SMPROGRAMS\${APPNAME_CN}\Uninstall.lnk" "$INSTDIR\uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\${APPNAME_CN}\${APPNAME_CN}.lnk"
  Delete "$SMPROGRAMS\${APPNAME_CN}\Uninstall.lnk"
  RMDir "$SMPROGRAMS\${APPNAME_CN}"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\README.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir /r "$INSTDIR\dist\cn"
  RMDir "$INSTDIR\dist"
  ; cleanup legacy layout from old installer ($INSTDIR\cn)
  RMDir /r "$INSTDIR\cn"
  RMDir /r "$INSTDIR\WebView2Data"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "Software\Flux-3Dtripmap"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Flux-3Dtripmap"
SectionEnd
