' Launches Ad Shield as administrator (reliable UAC elevation).
' Double-click this file, then click Yes on the Windows prompt.
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
app = here & "\AdShield.pyw"
CreateObject("Shell.Application").ShellExecute "pythonw.exe", """" & app & """", here, "runas", 1
