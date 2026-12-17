' =====================================================================
'  Installer FloppyNexus.vbs
'
'  Double-cliquez sur ce fichier : il ouvre l'assistant d'installation
'  graphique de FloppyNexus (aucun terminal, rien a installer avant).
'
'  Ce fichier doit etre dans le MEME dossier que installateur.ps1
'  et le sous-dossier "Floppy".
' =====================================================================

Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

dossier = fso.GetParentFolderName(WScript.ScriptFullName)
ps = dossier & "\installateur.ps1"

If Not fso.FileExists(ps) Then
    MsgBox "installateur.ps1 est introuvable a cote de ce fichier." & vbCrLf & _
           "Telechargez le projet complet (dossier ou ZIP) et relancez.", _
           16, "FloppyNexus"
    WScript.Quit 1
End If

' Fenetre console masquee : seule l'interface graphique apparait.
sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File """ & ps & """", 0, False
