' Demarrage silencieux du service Gestion reseau (stockage) FloppyNexus.
' A placer dans shell:startup (Win+R -> shell:startup) pour un demarrage auto.
' Ne fait rien si le service repond deja sur son port.
Option Explicit
Dim shell, fso, base, script, http, port, cands, cand, python
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
script = fso.BuildPath(base, "stockage-service.py")
If Not fso.FileExists(script) Then WScript.Quit 1
port = 8415
On Error Resume Next
Err.Clear
Set http = CreateObject("MSXML2.XMLHTTP.6.0")
http.open "GET", "http://127.0.0.1:" & port & "/status", False
http.send
Dim deja
deja = False
If Err.Number = 0 Then
  If http.status = 200 Then deja = True
End If
On Error GoTo 0
If deja Then WScript.Quit 0
cands = Array( _
  "C:\Floppy\runtime\Python\pythonw.exe", _
  shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"))
python = "pythonw.exe"
For Each cand In cands
  If fso.FileExists(cand) Then
    python = cand
    Exit For
  End If
Next
shell.Run """" & python & """ """ & script & """", 0, False
