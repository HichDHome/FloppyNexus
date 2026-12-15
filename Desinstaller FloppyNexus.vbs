' =====================================================================
'  Desinstaller FloppyNexus.vbs
'
'  Double-clic : retire le demarrage automatique, la regle pare-feu
'  et le dossier d'installation (apres confirmation).
' =====================================================================

Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

dossier = fso.GetParentFolderName(WScript.ScriptFullName)
ps = dossier & "\desinstalleur.ps1"

If Not fso.FileExists(ps) Then
    MsgBox "desinstalleur.ps1 est introuvable a cote de ce fichier.", 16, "FloppyNexus"
    WScript.Quit 1
End If

sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & ps & """", 0, False
