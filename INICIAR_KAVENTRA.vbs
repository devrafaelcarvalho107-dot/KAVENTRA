' KAVENTRA - arranca o servidor em segundo plano (sem janela), com icone junto ao relogio.
' Na primeira vez prepara o ambiente Python com o INSTALAR.bat (janela visivel).
Option Explicit
Dim fso, sh, pasta, pythonw
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = pasta
pythonw = pasta & "\venv\Scripts\pythonw.exe"

If Not fso.FileExists(pythonw) Then
    If sh.Run("cmd /c """ & pasta & "\INSTALAR.bat""", 1, True) <> 0 Then
        MsgBox "Nao foi possivel preparar o KAVENTRA. Confirme que o Python 3.11+ esta instalado.", 16, "KAVENTRA"
        WScript.Quit 1
    End If
End If

sh.Run """" & pythonw & """ """ & pasta & "\servidor_tray.py"" --abrir", 0, False
