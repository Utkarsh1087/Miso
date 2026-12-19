Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
repoDir = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = repoDir
electronExe = repoDir & "\node_modules\electron\dist\electron.exe"
If Not fso.FileExists(electronExe) Then
  MsgBox "Electron not found at: " & electronExe & vbCrLf & "Run npm install in the Riku folder first.", 16, "Miso Launcher"
  WScript.Quit 1
End If

' Stop any previous Miso Electron/Python instances from this folder so ports 8080/8081 never collide
cleanupCmd = "powershell -NoProfile -WindowStyle Hidden -Command ""Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'electron.exe' -and $_.CommandLine -like '*electron_pet.js*') -or ($_.Name -eq 'python.exe' -and $_.CommandLine -like '*main.py*') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"""
shell.Run cleanupCmd, 0, True

' Clear ELECTRON_RUN_AS_NODE if inherited from an IDE
On Error Resume Next
Set env = shell.Environment("PROCESS")
env.Remove "ELECTRON_RUN_AS_NODE"
On Error GoTo 0

shell.Run """" & electronExe & """ --log-level=3 """ & repoDir & "\electron_pet.js""", 0, False
