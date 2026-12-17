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

' Ordre de recherche : Python embarque de l'installeur, Python installe,
' puis le PATH. Aucune fenetre noire dans tous les cas.
pythonw = dossier & "\runtime\Python\pythonw.exe"
If Not fso.FileExists(pythonw) Then
    pythonw = fso.GetParentFolderName(dossier) & "\runtime\Python\pythonw.exe"
End If
If Not fso.FileExists(pythonw) Then
    pythonw = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe")
End If
If Not fso.FileExists(pythonw) Then pythonw = "pythonw.exe"

commande = pythonw & " """ & dossier & "\photos.py"""
sh.Run commande, 0, False
