"""Local screenshot OCR. The normalized image travels to the recognizer on stdin."""

import base64
import os
from pathlib import Path
import shutil
import subprocess
import sys

MAX_TEXT = 6000

# Windows PowerShell 5.1 provides the WinRT type projection used by this script.
_WINDOWS_RECOGNIZE = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.DataWriter, Windows.Storage.Streams, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 } |
    Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } |
    Select-Object -First 1
function Await-Result($operation, [Type]$resultType) {
    $task = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))
    $task.Wait()
    return $task.Result
}
$ocr = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $ocr) { exit 3 }
$bytes = [Convert]::FromBase64String([Console]::In.ReadToEnd())
$stream = [Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
$writer = [Windows.Storage.Streams.DataWriter]::new($stream)
$bitmap = $null
try {
    $writer.WriteBytes($bytes)
    $null = Await-Result ($writer.StoreAsync()) ([uint32])
    $null = $writer.DetachStream()
    $stream.Seek(0)
    $decoder = Await-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Await-Result ($ocr.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    foreach ($line in $result.Lines) { [Console]::WriteLine($line.Text) }
} finally {
    if ($bitmap) { $bitmap.Dispose() }
    $writer.Dispose()
    $stream.Dispose()
}
"""


class OCRError(ValueError):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def engine():
    if sys.platform == "win32":
        windows = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        powershell = windows / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        if powershell.is_file():
            return "Windows OCR", str(powershell)
    executable = shutil.which("tesseract")
    return ("Tesseract", executable) if executable else (None, None)


def read(png: bytes) -> dict:
    name, executable = engine()
    if not executable:
        raise OCRError("Local OCR is unavailable. Install Tesseract or use Windows OCR.", 503)
    data = png
    args = [executable, "stdin", "stdout"]
    if name == "Windows OCR":
        args = [executable, "-NoProfile", "-NonInteractive", "-EncodedCommand",
                base64.b64encode(_WINDOWS_RECOGNIZE.encode("utf-16-le")).decode("ascii")]
        data = base64.b64encode(png)
    try:
        result = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except subprocess.TimeoutExpired:
        raise OCRError("Local OCR took too long. Try a smaller screenshot.") from None
    except OSError:
        raise OCRError("The local OCR program could not start.", 503) from None
    if name == "Windows OCR" and result.returncode == 3:
        raise OCRError("Windows OCR needs an installed recognition language.", 503)
    if result.returncode:
        raise OCRError("Local OCR could not read this screenshot.")
    text = result.stdout.decode("utf-8", errors="replace").replace("\x0c", "").strip()
    return {"text": text[:MAX_TEXT], "truncated": len(text) > MAX_TEXT}
