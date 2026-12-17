' =====================================================================
'  musique.vbs
'
'  Demarre musique.ps1 en arriere-plan, SANS aucune fenetre, en lui
'  transmettant les parametres du launch.cfg (-Drive, -Volume, ...).
'  Ce fichier doit etre dans le MEME dossier que musique.ps1
'  (par exemple C:\Ziskbit\). Aucune modification necessaire.
' =====================================================================

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

' Dossier dans lequel se trouve ce fichier .vbs
dossier = fso.GetParentFolderName(WScript.ScriptFullName)

' Recopie les arguments recus (ex. -Drive A: -Volume 60)
args = ""
For i = 0 To WScript.Arguments.Count - 1
    args = args & " " & WScript.Arguments(i)
Next

' Le "0" = fenetre cachee ; "False" = ne pas attendre la fin
sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & dossier & "\musique.ps1""" & args, 0, False
