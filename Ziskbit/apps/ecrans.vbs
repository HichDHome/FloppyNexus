' =====================================================================
'  ecrans.vbs
'
'  Demarre ecrans.ps1 en arriere-plan, SANS aucune fenetre.
'  Ce fichier doit etre dans le MEME dossier que ecrans.ps1
'  (par exemple C:\Ziskbit\).
' =====================================================================

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

' Dossier dans lequel se trouve ce fichier .vbs
dossier = fso.GetParentFolderName(WScript.ScriptFullName)

' Le "0" final = fenetre cachee ; "False" = ne pas attendre la fin
sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & dossier & "\ecrans.ps1"" -Action toggle", 0, False
