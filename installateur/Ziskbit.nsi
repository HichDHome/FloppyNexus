; =====================================================================
;  Ziskbit.nsi - Installeur Windows .exe de Ziskbit (NSIS)
;
;  Compile avec makensis depuis la racine du depot :
;      makensis installateur\Ziskbit.nsi
;
;  Necessite le dossier installateur\build prepare au prealable par
;  preparer-build.ps1 (Python embarque, wheels pip, get-pip, Rainmeter)
;  plus la copie du programme dans build\programme (fait par le workflow,
;  ou a la main : Copy-Item Ziskbit installateur\build\programme -Recurse).
;  Tous les chemins File sont relatifs au dossier de ce script, sans '..',
;  pour etre independant du dossier d'execution de makensis.
;  Tout est embarque dans l'exe : l'installation fonctionne hors-ligne.
;
;  L'utilisateur ne voit que des fenetres : pages d'assistant, cases a
;  cocher, aucune console.
; =====================================================================

Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "Sections.nsh"

!define APPNAME "Ziskbit"
!define APPVERSION "1.1.0"
!define PUBLISHER "HichDHome"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Ziskbit"

Name "${APPNAME} ${APPVERSION}"
OutFile "Ziskbit-Setup.exe"
InstallDir "C:\Ziskbit"
InstallDirRegKey HKLM "Software\Ziskbit" "InstallDir"
RequestExecutionLevel admin
SetCompressor /SOLID lzma

VIProductVersion "${APPVERSION}.0"
VIAddVersionKey /LANG=1036 "ProductName" "${APPNAME}"
VIAddVersionKey /LANG=1036 "FileDescription" "Installeur ${APPNAME}"
VIAddVersionKey /LANG=1036 "FileVersion" "${APPVERSION}"
VIAddVersionKey /LANG=1036 "LegalCopyright" "${PUBLISHER}"

!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\lanceur\lance-silencieux.exe"
!define MUI_FINISHPAGE_RUN_FUNCTION "LancerApresInstall"
!define MUI_FINISHPAGE_RUN_TEXT "Lancer Ziskbit maintenant"

Function LancerApresInstall
    ; Lanceur Python : lance-silencieux.exe (sans console) demarre
    ; ziskbit-launcher.py ; le lanceur refusera un second demarrage
    ; grace a son mutex si l'icone est deja en place.
    Exec '"$INSTDIR\lanceur\lance-silencieux.exe" "$INSTDIR\lanceur\ziskbit-launcher.py"'
FunctionEnd

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

Var PKG_LIST

; ---------------------------------------------------------------------
;  Sections (l'ordre de definition = l'ordre d'execution)
; ---------------------------------------------------------------------

Section "${APPNAME} (obligatoire)" SEC_PROG
    SectionIn RO
    SetOutPath "$INSTDIR"
    File /r "build\programme\*.*"
    File /r "qr-apps"
    WriteUninstaller "$INSTDIR\Desinstaller.exe"
SectionEnd

Section /o "Eclairage Tuya / LSC (lampe, mode cours)" SEC_TUYA
    StrCpy $PKG_LIST "$PKG_LIST tinytuya openrgb-python mss"
SectionEnd

Section /o "Photos du telephone (import + album)" SEC_PHOTOS
    StrCpy $PKG_LIST "$PKG_LIST pillow pillow-heif"
SectionEnd

Section /o "Climat Daikin (tableau de bord)" SEC_DAIKIN
    StrCpy $PKG_LIST "$PKG_LIST aiohttp"
SectionEnd

Section /o "Serveur NFC et QR codes" SEC_NFC
    StrCpy $PKG_LIST "$PKG_LIST qrcode"
SectionEnd

Section /o "Controleurs MIDI (pads-lanceurs)" SEC_MIDI
    StrCpy $PKG_LIST "$PKG_LIST mido python-rtmidi pillow"
SectionEnd

Section /o "Surveillance camera IP (personnes, animaux, vehicules arretes)" SEC_CAMERA
    StrCpy $PKG_LIST "$PKG_LIST opencv-python numpy"
SectionEnd

Section /o "Rainmeter (panneau de bureau)" SEC_RAINMETER
    SetOutPath "$INSTDIR\build"
    File "build\Rainmeter.exe"
    DetailPrint "Installation silencieuse de Rainmeter..."
    ExecWait '"$INSTDIR\build\Rainmeter.exe" /S'
    Delete "$INSTDIR\build\Rainmeter.exe"
    SetOutPath "$INSTDIR"
    RMDir "$INSTDIR\build"
SectionEnd

; Section cachee : installe le Python embarque et les bibliotheques
; des composants coches. Rien de tout cela n'est extrait si aucun
; composant n'est selectionne.
Section "-Moteur Python embarque" SEC_PY
    StrCmp "$PKG_LIST" "" fin_python
    SetOutPath "$INSTDIR\build\wheels"
    File /r "build\wheels\*.*"
    SetOutPath "$INSTDIR\runtime\Python"
    File /r "build\python\*.*"
    DetailPrint "Activation de pip (Python embarque)..."
    nsExec::ExecToLog '"$INSTDIR\runtime\Python\python.exe" "$INSTDIR\build\get-pip.py" --no-index --find-links "$INSTDIR\build\wheels" --no-warn-script-location pip'
    Pop $0
    ${If} $0 != 0
        MessageBox MB_ICONEXCLAMATION "L'activation de pip a echoue (code $0).$\nConsultez les details de l'installation."
        Goto fin_python
    ${EndIf}
    DetailPrint "Installation des bibliotheques :$PKG_LIST"
    nsExec::ExecToLog '"$INSTDIR\runtime\Python\python.exe" -m pip install --no-index --find-links "$INSTDIR\build\wheels" --no-warn-script-location$PKG_LIST'
    Pop $0
    ${If} $0 != 0
        MessageBox MB_ICONEXCLAMATION "L'installation des bibliotheques ($PKG_LIST) a echoue (code $0).$\nConsultez les details de l'installation."
    ${EndIf}
    SetOutPath "$INSTDIR"
    RMDir /r "$INSTDIR\build"
fin_python:
SectionEnd

Section "Demarrage automatique avec Windows" SEC_STARTUP
    ; Lanceur Python via lance-silencieux.exe (sans console, icone Ziskbit) ;
    ; le processus apparait comme pythonw.exe dans le Gestionnaire des taches.
    CreateShortCut "$SMSTARTUP\Ziskbit.lnk" "$INSTDIR\lanceur\lance-silencieux.exe" \
        '"$INSTDIR\lanceur\ziskbit-launcher.py"' "$INSTDIR\apps\ziskbit-lightbulb.ico" 0 \
        "" "" "Demarre Ziskbit avec Windows"
    ; Service Gestion reseau : il porte aussi l'ecran du boitier (lcd-soeyi).
    ; lance-silencieux.exe (natif, remplace le wrapper VBScript) : le
    ; service refuse lui-meme un second demarrage si le port repond deja.
    CreateShortCut "$SMSTARTUP\Ziskbit - Gestion reseau.lnk" \
        "$INSTDIR\lanceur\lance-silencieux.exe" '"$INSTDIR\apps\stockage-service.py"' \
        "$INSTDIR\apps\ziskbit-reseau.ico" 0 \
        "" "" "Service Gestion reseau et ecran du boitier"
SectionEnd

Section "Raccourcis menu Demarrer" SEC_MENU
    CreateDirectory "$SMPROGRAMS\Ziskbit"
    CreateShortCut "$SMPROGRAMS\Ziskbit\Ziskbit.lnk" "$INSTDIR\lanceur\lance-silencieux.exe" \
        '"$INSTDIR\lanceur\ziskbit-launcher.py"' "$INSTDIR\apps\ziskbit-lightbulb.ico" 0
    CreateShortCut "$SMPROGRAMS\Ziskbit\Ziskbit - Configuration.lnk" "$INSTDIR\apps\Ziskbit.exe" \
        "" "$INSTDIR\apps\Ziskbit.exe" 0
    CreateShortCut "$SMPROGRAMS\Ziskbit\Desinstaller Ziskbit.lnk" "$INSTDIR\Desinstaller.exe"
SectionEnd

Section /o "Autoriser le serveur NFC dans le pare-feu (reseaux prives)" SEC_FW
    ${If} ${FileExists} "$INSTDIR\runtime\Python\pythonw.exe"
        DetailPrint "Ajout de la regle pare-feu Ziskbit NFC..."
        nsExec::ExecToLog 'netsh advfirewall firewall add rule name="Ziskbit NFC" dir=in action=allow program="$INSTDIR\runtime\Python\pythonw.exe" enable=yes profile=private'
        Pop $0
    ${Else}
        DetailPrint "pythonw.exe introuvable : regle pare-feu ignoree (cochez le composant NFC)."
    ${EndIf}
SectionEnd

Section /o "Installer Rainmeter (personnalisation du bureau)" SEC_RM
    SetOutPath "$TEMP"
    File "build\Rainmeter.exe"
    DetailPrint "Lancement de l'installeur Rainmeter (suivez ses ecrans)..."
    ExecWait '"$TEMP\Rainmeter.exe"' $0
    DetailPrint "Installeur Rainmeter termine (code $0)."
    Delete "$TEMP\Rainmeter.exe"
SectionEnd

Section "-Post-installation" SEC_POST
    WriteRegStr HKLM "Software\Ziskbit" "InstallDir" "$INSTDIR"
    WriteRegStr HKLM "${UNINSTKEY}" "DisplayName" "${APPNAME} ${APPVERSION}"
    WriteRegStr HKLM "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Desinstaller.exe"'
    WriteRegStr HKLM "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\apps\ziskbit-lightbulb.ico"
    WriteRegStr HKLM "${UNINSTKEY}" "Publisher" "${PUBLISHER}"
    WriteRegStr HKLM "${UNINSTKEY}" "DisplayVersion" "${APPVERSION}"
    WriteRegDWORD HKLM "${UNINSTKEY}" "NoModify" 1
    WriteRegDWORD HKLM "${UNINSTKEY}" "NoRepair" 1
SectionEnd

; ---------------------------------------------------------------------
;  Descriptions de la page des composants
; ---------------------------------------------------------------------

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_PROG} "Le lanceur, les disquettes, les scripts et la documentation. Obligatoire."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_TUYA} "Pilotage des lampes Tuya / LSC Smart Connect (disquette lumiere, mode cours, interface). Installe tinytuya."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_PHOTOS} "Import automatique des photos du telephone et album HTML. Installe pillow et pillow-heif."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_DAIKIN} "Panneau climat Daikin Onecta. Installe aiohttp."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_NFC} "Lancement d'applications par tags NFC ou QR codes depuis un telephone. Installe qrcode."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_MIDI} "Pads, faders et knobs en lanceurs physiques, rendu photo-realiste des controleurs. Installe mido, python-rtmidi et pillow."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_STARTUP} "Ziskbit demarre tout seul a l'ouverture de la session."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_MENU} "Raccourcis dans le menu Demarrer (lancer, desinstaller)."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_FW} "Autorise le telephone a joindre le serveur NFC sur les reseaux prives."
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_RM} "Telecharge... non : Rainmeter est embarque dans cet installeur. Son propre assistant s'ouvre a la fin."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

; ---------------------------------------------------------------------
;  Initialisation et desinstallation
; ---------------------------------------------------------------------

Function .onInit
    ClearErrors
    ReadRegStr $0 HKLM "Software\Ziskbit" "InstallDir"
    ${IfNot} ${Errors}
    ${AndIf} "$0" != ""
        StrCpy $INSTDIR "$0"
    ${EndIf}
FunctionEnd

Section "un.Desinstallation"
    Delete "$SMSTARTUP\Ziskbit.lnk"
    Delete "$SMSTARTUP\Ziskbit - Gestion reseau.lnk"
    Delete "$SMPROGRAMS\Ziskbit\Ziskbit.lnk"
    Delete "$SMPROGRAMS\Ziskbit\Desinstaller Ziskbit.lnk"
    RMDir "$SMPROGRAMS\Ziskbit"
    nsExec::Exec 'netsh advfirewall firewall delete rule name="Ziskbit NFC"'
    Pop $0
    MessageBox MB_YESNO|MB_ICONQUESTION \
        "Supprimer aussi vos configurations et donnees (fichiers JSON, journaux, photos importees) ?$\n$\nOui = tout effacer.  Non = les conserver dans $INSTDIR." \
        IDNO garder_donnees
    RMDir /r "$INSTDIR"
    Goto fin_desinst
garder_donnees:
    RMDir /r "$INSTDIR\runtime"
    RMDir /r "$INSTDIR\build"
    CreateDirectory "$TEMP\Ziskbit-sauvegarde"
    CopyFiles "$INSTDIR\*.json" "$TEMP\Ziskbit-sauvegarde"
    CopyFiles "$INSTDIR\*.log" "$TEMP\Ziskbit-sauvegarde"
    CopyFiles "$INSTDIR\*.cfg" "$TEMP\Ziskbit-sauvegarde"
    Delete "$INSTDIR\Desinstaller.exe"
    RMDir /r "$INSTDIR"
    CreateDirectory "$INSTDIR"
    CopyFiles "$TEMP\Ziskbit-sauvegarde\*.*" "$INSTDIR"
    RMDir /r "$TEMP\Ziskbit-sauvegarde"
fin_desinst:
    DeleteRegKey HKLM "${UNINSTKEY}"
    DeleteRegKey HKLM "Software\Ziskbit"
SectionEnd
