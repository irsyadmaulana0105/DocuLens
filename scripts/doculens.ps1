# DocuLens helper menu (Windows PowerShell 5.1+).
# Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File scripts\doculens.ps1
# Real field documents must stay outside the repo; just type their path when asked.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"
$DevSubset = Join-Path $Root "data\processed\sroie_dev"

if (-not (Test-Path $Python)) {
    Write-Host "Python venv not found: $Python" -ForegroundColor Red
    Write-Host "Create it first: cd backend; uv venv; uv pip install -e "".[dev,ocr]"""
    exit 1
}
if (-not $env:TESSERACT_CMD) {
    $env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
}
$env:PYTHONPATH = Join-Path $Root "backend"
Set-Location $Root

function Select-Engine {
    Write-Host ""
    Write-Host "  1) paddleocr       PP-OCRv6 medium, most accurate (~25 s/receipt)"
    Write-Host "  2) paddleocr-fast  PP-OCRv5 mobile, fast (~3 s/receipt)"
    Write-Host "  3) tesseract       baseline (~1 s/receipt)"
    $choice = Read-Host "Engine [1]"
    switch ($choice) {
        "2" { return "paddleocr-fast" }
        "3" { return "tesseract" }
        default { return "paddleocr" }
    }
}

function Invoke-OcrImage {
    $image = (Read-Host "Image path (drag the file here)").Trim('"', "'", " ")
    if (-not (Test-Path $image)) { Write-Host "File not found: $image" -ForegroundColor Red; return }
    $engine = Select-Engine
    $textOnly = Read-Host "Text only, without score and box? (y/N)"
    $extra = @()
    if ($textOnly -eq "y") { $extra = @("--text-only") }
    & $Python scripts\ocr_image.py $image --engine $engine @extra
}

function Invoke-E1 {
    Write-Host ""
    Write-Host "  1) All engines (cached results are reused)"
    Write-Host "  2) Quick check: 5 receipts"
    Write-Host "  3) Pick one engine"
    $choice = Read-Host "Option [1]"
    $runArgs = @("eval\run_e1_ocr.py", "--subset", $DevSubset)
    switch ($choice) {
        "2" { $runArgs += @("--limit", "5") }
        "3" { $runArgs += @("--engines", (Select-Engine)) }
    }
    & $Python @runArgs
    Write-Host "Report: eval\reports\e1_ocr_dev.md" -ForegroundColor Green
}

function Invoke-Tests {
    Push-Location (Join-Path $Root "backend")
    try {
        & $Python -m pytest -q
        & (Join-Path $Root "backend\.venv\Scripts\ruff.exe") check .
    } finally { Pop-Location }
}

while ($true) {
    Write-Host ""
    Write-Host "=== DocuLens ===" -ForegroundColor Cyan
    Write-Host "  1) OCR one image"
    Write-Host "  2) Run experiment E1 (compare OCR engines on the dev set)"
    Write-Host "  3) Run tests + lint"
    Write-Host "  4) Open progress notes (docs\progress.md)"
    Write-Host "  q) Quit"
    $menu = Read-Host "Choose"
    try {
        switch ($menu) {
            "1" { Invoke-OcrImage }
            "2" { Invoke-E1 }
            "3" { Invoke-Tests }
            "4" { Start-Process (Join-Path $Root "docs\progress.md") }
            "q" { exit 0 }
            default { Write-Host "Unknown option" -ForegroundColor Yellow }
        }
    } catch {
        Write-Host "Error: $_" -ForegroundColor Red
    }
}
