' =====================================================================
'  Construire l'installeur.vbs
'
'  Double-clic : construit FloppyNexus-Setup.exe sur ce PC, sans
'  GitHub et sans terminal (telechargements + compilation automatiques).
'  Necessite internet la premiere fois. Le fichier produit se trouve
'  dans le dossier "installateur".
' =====================================================================

Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

dossier = fso.GetParentFolderName(WScript.ScriptFullName)
ps = dossier & "\installateur\construire-installeur.ps1"

If Not fso.FileExists(ps) Then
    MsgBox "installateur\construire-installeur.ps1 est introuvable." & vbCrLf & _
           "Telechargez le projet complet (ZIP) et relancez.", 16, "FloppyNexus"
    WScript.Quit 1
End If

' Fenetre console masquee : seule l'interface graphique apparait.
sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File """ & ps & """", 0, False
