# Nyvorra installer. Started by "Install Nyvorra.bat".
# Safe to run again: every step checks what is already done and carries on from there.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
try { $Host.UI.RawUI.WindowTitle = 'Nyvorra installer' } catch {}

$Root = Split-Path -Parent $PSScriptRoot
$App  = Join-Path $Root 'app'
$RT   = Join-Path $Root 'runtime'
$Log  = Join-Path $PSScriptRoot 'install-log.txt'
New-Item -ItemType Directory -Force -Path $RT, (Join-Path $App 'data') | Out-Null
try { Start-Transcript -Path $Log -Append | Out-Null } catch {}

$env:PYTHONUTF8 = '1'
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'

function Say([string]$Text, [string]$Color = 'Gray') { Write-Host $Text -ForegroundColor $Color }
function Step([int]$N, [string]$Text) { Write-Host ''; Write-Host "[$N/7] $Text" -ForegroundColor Cyan }
function Quit([string]$Message) {
    Write-Host ''
    Write-Host "  Problem: $Message" -ForegroundColor Red
    Write-Host '  The full log is in installer\install-log.txt'
    try { Stop-Transcript | Out-Null } catch {}
    Read-Host '  Press Enter to close' | Out-Null
    exit 1
}
function Ask([string]$Question) {
    $a = Read-Host "  $Question (y/n)"
    return ($a -match '^[yY]')
}
function Get-File([string]$Url, [string]$Dest) {
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path $curl) {
        $resume = @()
        if (Test-Path $Dest) { $resume = @('-C', '-') }
        & $curl -L --fail --retry 5 --retry-delay 3 @resume -# -o "$Dest" "$Url"
        if ($LASTEXITCODE -eq 0) { return }
        Say "  The download stopped (curl code $LASTEXITCODE). Trying again another way..." 'Yellow'
        Remove-Item -Force $Dest -ErrorAction SilentlyContinue
    }
    Invoke-WebRequest -Uri $Url -OutFile $Dest -UseBasicParsing
}

Clear-Host
Write-Host ''
Write-Host '   ___                       ' -ForegroundColor Cyan
Write-Host '  / _ \ _ ____   _______  __ ' -ForegroundColor Cyan
Write-Host ' | | | | `__\ \ / / _ \ \/ / ' -ForegroundColor Magenta
Write-Host ' | |_| | |   \ V /  __/>  <  ' -ForegroundColor Magenta
Write-Host '  \___/|_|    \_/ \___/_/\_\   installer' -ForegroundColor White
Write-Host ''
Say '  This sets up Nyvorra, a local AI that runs on this PC. It downloads about 25 GB,'
Say '  so it can take an hour or more on slower internet. You can stop at any time and'
Say '  run "Install Nyvorra.bat" again later: it carries on where it stopped.'

# ------------------------------------------------------------------------------------------
# Use at your own risk: asked once, before anything is downloaded.
$settingsFile = Join-Path $App 'data\settings.json'
$agreedBefore = (Test-Path $settingsFile) -and ((Get-Content $settingsFile -Raw -ErrorAction SilentlyContinue) -match '"agreed"')
if (-not $agreedBefore) {
    Write-Host ''
    Say '  BEFORE YOU INSTALL - PLEASE READ' 'Yellow'
    Say '  Nyvorra is free software provided AS IS, with NO WARRANTY. You use it at your own risk.'
    Say '  - AI answers can be wrong or made up. Do not rely on them for medical, legal, money or safety decisions.'
    Say '  - It downloads 10 to 30 GB of AI models from other websites, each with its own licence.'
    Say '  - Making pictures and songs works the PC hard and makes it hot.'
    Say '  - Fix my PC only changes things after you agree each time. You are responsible for what you allow.'
    Say '  - The authors are not responsible for any damage, data loss or other problems.'
    Say '  Full terms: https://h6frfm866w-web.github.io/Orbit-Local-Ai/terms.html'
    Write-Host ''
    $ans = Read-Host '  Type I AGREE and press Enter to continue (anything else stops)'
    if (($ans -replace '\s+', ' ').Trim().TrimEnd('.').ToUpper() -ne 'I AGREE') {
        Say '  OK, nothing was installed.'
        try { Stop-Transcript | Out-Null } catch {}
        Read-Host '  Press Enter to close' | Out-Null
        exit 0
    }
    Say '  Thank you.' 'Green'
}

# ------------------------------------------------------------------------------------------
Step 1 'Checking your PC'
if (-not [Environment]::Is64BitOperatingSystem) { Quit 'Nyvorra needs 64-bit Windows 10 or 11.' }
$build = [Environment]::OSVersion.Version.Build
if ($build -lt 17763) { Quit 'Nyvorra needs Windows 10 (version 1809 or newer) or Windows 11.' }
$drive = (Get-Item $Root).PSDrive
$freeGB = [math]::Round($drive.Free / 1GB, 1)
Say "  Nyvorra folder: $Root"
Say "  Free space on drive $($drive.Name): $freeGB GB"
$already = 0
try { $already = [math]::Round(((Get-ChildItem $Root -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum) / 1GB, 1) } catch {}
if (($freeGB + $already) -lt 32) {
    Say '  Nyvorra needs about 30 GB of free space when it is finished.' 'Yellow'
    if (-not (Ask 'Continue anyway?')) { Quit 'Not enough free space. Move the Nyvorra folder to a drive with more room and run the installer again.' }
}
if ($Root -match 'OneDrive') {
    Say '  This folder is inside OneDrive, which would try to upload 25 GB of AI models.' 'Yellow'
    Say '  It is better to move the Nyvorra folder somewhere like C:\Nyvorra first.' 'Yellow'
    if (-not (Ask 'Install here anyway?')) { Quit 'Move the Nyvorra folder out of OneDrive (for example to C:\Nyvorra) and run the installer again.' }
}

# ------------------------------------------------------------------------------------------
Step 2 'Finding your graphics card'
$gpuName = ''; $vram = 0; $driver = ''
$smi = $null
$cmd = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
if ($cmd) { $smi = $cmd.Source }
if (-not $smi) {
    $c = Join-Path $env:ProgramFiles 'NVIDIA Corporation\NVSMI\nvidia-smi.exe'
    if (Test-Path $c) { $smi = $c }
}
if ($smi) {
    try {
        $line = & $smi --query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits | Select-Object -First 1
        if ($line) {
            $parts = "$line".Split(',')
            $gpuName = $parts[0].Trim()
            $vram = [int][double]($parts[1].Trim())
            $driver = $parts[2].Trim()
        }
    } catch { Say '  Could not ask the NVIDIA driver about the card.' 'Yellow' }
}
if (-not $gpuName) {
    try {
        $vc = Get-CimInstance Win32_VideoController -ErrorAction Stop | Select-Object -First 1
        if ($vc) { $gpuName = "$($vc.Name)" }
    } catch {}
}
$isNvidia = ($gpuName -match 'NVIDIA') -and ($vram -gt 0)
$tier = 'cpu'
if ($isNvidia) {
    if ($vram -lt 3000) { $tier = 'cpu' }
    elseif ($vram -lt 7500) { $tier = 'low' }
    elseif ($vram -lt 11500) { $tier = 'mid' }
    else { $tier = 'high' }
}
$labels = @{ cpu = 'Processor only (slow pictures)'; low = 'Balanced for 4-6 GB cards'; mid = 'Balanced for 8-11 GB cards'; high = 'Balanced for 12 GB+ cards' }
if ($gpuName) { Say "  Graphics card: $gpuName" } else { Say '  Graphics card: none found' }
if ($isNvidia) { Say ("  Video memory: {0:N1} GB   Driver: {1}" -f ($vram / 1024), $driver) }
Say "  Setup chosen: $($labels[$tier])" 'Green'
if (-not $isNvidia) {
    Say '  No NVIDIA card was found, so chat runs on the processor and pictures will be slow.' 'Yellow'
}
if ($isNvidia -and $driver) {
    $major = 0
    try { $major = [int]($driver.Split('.')[0]) } catch {}
    if ($major -gt 0 -and $major -lt 528) {
        Say '  Your NVIDIA driver is old. Update it from nvidia.com (or the NVIDIA app) so pictures can use the card.' 'Yellow'
    }
}

# ------------------------------------------------------------------------------------------
Step 3 'Getting a private copy of Python (only Nyvorra uses it)'
$uvDir = Join-Path $RT 'uv'
$uv = Join-Path $uvDir 'uv.exe'
if (-not (Test-Path $uv)) {
    $zip = Join-Path $RT 'uv.zip'
    Get-File 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' $zip
    New-Item -ItemType Directory -Force -Path $uvDir | Out-Null
    Expand-Archive -Force -Path $zip -DestinationPath $uvDir
    Remove-Item -Force $zip
    if (-not (Test-Path $uv)) {
        $found = Get-ChildItem $uvDir -Recurse -Filter 'uv.exe' | Select-Object -First 1
        if ($found) { Move-Item -Force $found.FullName $uv }
    }
    if (-not (Test-Path $uv)) { Quit 'Could not get the Python setup tool (uv).' }
}
$env:UV_PYTHON_INSTALL_DIR = Join-Path $RT 'python'
$env:UV_CACHE_DIR = Join-Path $RT 'uv-cache'
$env:UV_LINK_MODE = 'copy'
$venv = Join-Path $App 'venv'
$py = Join-Path $venv 'Scripts\python.exe'
if (Test-Path $py) {
    $pyOk = $false
    try { & $py -c "import sys"; $pyOk = ($LASTEXITCODE -eq 0) } catch { $pyOk = $false }
    if (-not $pyOk) {
        Say '  The old Python copy is broken (was the folder moved?). Making a new one.' 'Yellow'
        Remove-Item -Recurse -Force $venv
    }
}
if (-not (Test-Path $py)) {
    & $uv python install 3.12 --python-preference only-managed
    if ($LASTEXITCODE -ne 0) { Quit 'Python could not be downloaded. Check your internet connection and run the installer again.' }
    & $uv venv $venv --python 3.12 --python-preference only-managed
    if ($LASTEXITCODE -ne 0) { Quit 'Could not set up Python for Nyvorra.' }
}
Say '  Python is ready.' 'Green'

# ------------------------------------------------------------------------------------------
Step 4 'Installing the AI libraries (about 5 GB)'
if ($tier -eq 'cpu') { $torchIndex = 'https://download.pytorch.org/whl/cpu' } else { $torchIndex = 'https://download.pytorch.org/whl/cu126' }
& $uv pip install --python $py 'torch==2.7.1' --index-url $torchIndex
if ($LASTEXITCODE -ne 0) { Quit 'PyTorch could not be installed. Check your internet connection and run the installer again.' }
& $uv pip install --python $py -r (Join-Path $App 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Quit 'The AI libraries could not be installed. Check your internet connection and run the installer again.' }
$cudaOk = "$(& $py -c 'import torch; print(torch.cuda.is_available())')".Trim()
if ($tier -ne 'cpu') {
    if ($cudaOk -eq 'True') { Say '  Pictures will use your graphics card.' 'Green' }
    else { Say '  PyTorch cannot see your NVIDIA card yet. Update the NVIDIA driver, then pictures get much faster. Until then they use the processor.' 'Yellow' }
}
& $uv cache clean | Out-Null
Say '  Libraries are ready.' 'Green'

# ------------------------------------------------------------------------------------------
Step 5 'Getting the AI engine (Ollama)'
$ollamaArg = 'auto'; $bundled = 0
$bundleDir = Join-Path $RT 'ollama'
$bundleExe = Join-Path $bundleDir 'ollama.exe'
$running = $false
try { Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/version' -TimeoutSec 3 | Out-Null; $running = $true } catch {}
$sysOllama = $null
$cmd = Get-Command ollama.exe -ErrorAction SilentlyContinue
if ($cmd) { $sysOllama = $cmd.Source }
if (-not $sysOllama) {
    $c = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    if (Test-Path $c) { $sysOllama = $c }
}
if (Test-Path $bundleExe) {
    $ollamaArg = 'runtime/ollama/ollama.exe'; $bundled = 1
    Say '  The AI engine is already here.' 'Green'
} elseif ($running -or $sysOllama) {
    if ($sysOllama) { $ollamaArg = $sysOllama }
    Say '  Using the Ollama that is already installed on this PC.' 'Green'
} else {
    $zip = Join-Path $RT 'ollama.zip'
    Say '  Downloading Ollama (about 1.6 GB)...'
    Get-File 'https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip' $zip
    New-Item -ItemType Directory -Force -Path $bundleDir | Out-Null
    Say '  Unpacking...'
    $tar = Join-Path $env:SystemRoot 'System32\tar.exe'
    if (Test-Path $tar) { & $tar -xf $zip -C $bundleDir }
    if (-not (Test-Path $bundleExe)) { Expand-Archive -Force -Path $zip -DestinationPath $bundleDir }
    if (-not (Test-Path $bundleExe)) { Quit 'The AI engine could not be unpacked.' }
    Remove-Item -Force $zip
    $ollamaArg = 'runtime/ollama/ollama.exe'; $bundled = 1
    Say '  The AI engine is ready.' 'Green'
}

# Roblox script checker (the Luau compiler, about 1.5 MB)
$luauDir = Join-Path $RT 'luau'
if (-not (Test-Path (Join-Path $luauDir 'luau-compile.exe'))) {
    try {
        $zip = Join-Path $RT 'luau.zip'
        Get-File 'https://github.com/luau-lang/luau/releases/latest/download/luau-windows.zip' $zip
        New-Item -ItemType Directory -Force -Path $luauDir | Out-Null
        Expand-Archive -Force -Path $zip -DestinationPath $luauDir
        Remove-Item -Force $zip
        Say '  Roblox script checker is ready.' 'Green'
    } catch { Say '  Could not get the Roblox script checker. Roblox games still work, just unchecked.' 'Yellow' }
}

# ------------------------------------------------------------------------------------------
Step 6 'Downloading the AI models (about 17 GB, the longest part)'
$gpuArg = $gpuName; if (-not $gpuArg) { $gpuArg = 'None' }
$driverArg = $driver; if (-not $driverArg) { $driverArg = 'unknown' }
& $py (Join-Path $App 'server.py') --setup --tier $tier --gpu-name "$gpuArg" --vram $vram --driver "$driverArg" --ollama-exe "$ollamaArg" --ollama-bundled $bundled
$setupCode = $LASTEXITCODE
if ($setupCode -eq 1) { Quit 'The AI engine would not start. Look in app\data\ollama.log for the reason.' }
if ($setupCode -ne 0 -and $setupCode -ne 2) { Quit "Downloading the models failed (code $setupCode)." }

# ------------------------------------------------------------------------------------------
Step 7 'Adding Nyvorra to your desktop and Start menu'
try {
    $ws = New-Object -ComObject WScript.Shell
    foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
        if (-not $dir) { continue }
        $lnk = $ws.CreateShortcut((Join-Path $dir 'Nyvorra.lnk'))
        # cmd.exe as the target makes the shortcut pinnable to the taskbar (a .bat target can't be pinned)
        $lnk.TargetPath = Join-Path $env:SystemRoot 'System32\cmd.exe'
        $lnk.Arguments = '/c "' + (Join-Path $Root 'Start Orbit.bat') + '"'
        $lnk.WorkingDirectory = $Root
        $lnk.IconLocation = (Join-Path $App 'ui\orbit.ico') + ',0'
        $lnk.WindowStyle = 7
        $lnk.Description = 'Nyvorra, local AI on your PC'
        $lnk.Save()
    }
    Say '  Shortcut added: look for Nyvorra on your desktop.' 'Green'
} catch { Say '  Could not add the shortcut. You can start Nyvorra with "Start Orbit.bat" instead.' 'Yellow' }

$size = 0
try { $size = ((Get-ChildItem $Root -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum) / 1GB } catch {}
Write-Host ''
if ($setupCode -eq 2) {
    Say '  Nyvorra is installed, but some downloads did not finish (see the messages above).' 'Yellow'
    Say '  Run "Install Nyvorra.bat" again later to finish them. Everything else already works.' 'Yellow'
} else {
    Say '  All done. Nyvorra is installed.' 'Green'
}
Say ("  Nyvorra uses {0:N1} GB in {1}" -f $size, $Root)
if ($bundled -eq 0) { Say '  (Its chat models are stored by your existing Ollama install, in your user folder.)' }
Say '  Tip: the first time Nyvorra starts, Windows may ask about the firewall. Tick "Private networks"'
Say '  and click Allow, so your phone can connect.'
try { Stop-Transcript | Out-Null } catch {}
Write-Host ''
if (Ask 'Start Nyvorra now?') {
    Start-Process -FilePath (Join-Path $Root 'Start Orbit.bat') -WorkingDirectory $Root -WindowStyle Minimized
}
exit 0
