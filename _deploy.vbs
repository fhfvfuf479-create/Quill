Dim objShell, objFSO, pythonExe, scriptPath, distPath, targetPath
Set objShell = CreateObject("WScript.Shell")
Set objFSO = CreateObject("Scripting.FileSystemObject")

pythonExe = "C:\Users\Lenovo\.workbuddy\binaries\python\versions\3.13.12\python.exe"
scriptPath = "d:\Workbuddy Home\Quill\Quill-v0.2.0\_download_and_bundle.py"
distPath = "d:\Workbuddy Home\Quill\Quill-v0.2.0\dist\Quill"
targetPath = "D:\AISoftware\Quill\v0.2.0"

' Step 1: Run Python to download FFmpeg + yt-dlp
WScript.Echo "Step 1: Downloading FFmpeg + yt-dlp..."
objShell.Run """" & pythonExe & """ """" & scriptPath & """", 1, True
WScript.Echo "Download complete."

' Step 2: Remove old target
WScript.Echo "Step 2: Cleaning old target..."
If objFSO.FolderExists(targetPath) Then
    objFSO.DeleteFolder targetPath, True
End If

' Step 3: Copy dist to target
WScript.Echo "Step 3: Copying to " & targetPath & " ..."
objShell.Run "robocopy """" & distPath & """ """" & targetPath & """ /E /NFL /NDL /NJH /NJS /NC /NS /NP", 1, True

' Step 4: Verify
WScript.Echo ""
WScript.Echo "========================================"
WScript.Echo "Verification:"
If objFSO.FileExists(targetPath & "\Quill.exe") Then
    WScript.Echo "  Quill.exe: OK"
Else
    WScript.Echo "  Quill.exe: MISSING!"
End If
If objFSO.FileExists(targetPath & "\_internal\tools\ffmpeg\ffmpeg.exe") Then
    WScript.Echo "  FFmpeg: OK"
Else
    WScript.Echo "  FFmpeg: MISSING!"
End If
If objFSO.FileExists(targetPath & "\_internal\tools\ytdlp\yt-dlp.exe") Then
    WScript.Echo "  yt-dlp: OK"
Else
    WScript.Echo "  yt-dlp: MISSING!"
End If
If objFSO.FileExists(targetPath & "\_internal\frontend\dist\index.html") Then
    WScript.Echo "  Frontend: OK"
Else
    WScript.Echo "  Frontend: MISSING!"
End If
WScript.Echo "========================================"
WScript.Echo "Done! You can now run Quill.exe from:"
WScript.Echo "  " & targetPath
WScript.Echo ""
MsgBox "Deploy complete! Check the console for details." & vbCrLf & _
       "Then go to:" & vbCrLf & targetPath & vbCrLf & _
       "and double-click Quill.exe", _
       vbInformation, "Quill v0.2.0 Deploy"
