' =====================================================================
'  lanceur-disquettes.vbs
'  Lance le moteur PowerShell sans fenêtre, depuis le même dossier.
' =====================================================================
Option Explicit

Dim fso, sh, dossier, scriptPath, powershell, args, i, arg
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

dossier = fso.GetParentFolderName(WScript.ScriptFullName)
scriptPath = fso.BuildPath(dossier, "ziskbit-launcher.ps1")
powershell = sh.ExpandEnvironmentStrings("%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe")

' Seule option prise en charge par le script : -Restart.
args = ""
For i = 0 To WScript.Arguments.Count - 1
    arg = WScript.Arguments(i)
    If LCase(arg) = "-restart" Then args = " -Restart"
Next

' 0 masque la fenêtre ; False rend immédiatement la main au lanceur.
sh.Run """" & powershell & """ -STA -NoProfile -ExecutionPolicy Bypass -File """ & scriptPath & """" & args, 0, False
