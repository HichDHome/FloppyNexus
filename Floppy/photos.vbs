' =====================================================================
'  photos.vbs
'
'  Importe les nouvelles photos du dossier synchronise (telephone)
'  et ouvre un album HTML. Aucune fenetre.
'
'  Ce fichier doit etre dans le MEME dossier que photos.py.
' =====================================================================

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

dossier = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe")
If Not fso.FileExists(pythonw) Then pythonw = "pythonw.exe"

commande = pythonw & " """ & dossier & "\photos.py"""
sh.Run commande, 0, False