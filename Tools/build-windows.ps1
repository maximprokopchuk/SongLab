$ErrorActionPreference = 'Stop'
$TaskRoot = Split-Path $PSScriptRoot -Parent
$BuildDir = if ($env:SONGLAB_BUILD_DIR) { $env:SONGLAB_BUILD_DIR } else { Join-Path $TaskRoot 'Build\windows' }
$DistDir = if ($env:SONGLAB_DIST_DIR) { $env:SONGLAB_DIST_DIR } else { Join-Path $TaskRoot 'Installers' }
$App = Join-Path $BuildDir 'SongLab'
New-Item -ItemType Directory -Force $BuildDir,$DistDir | Out-Null
function Check-Native { if ($LASTEXITCODE -ne 0) { throw "Native command failed: $LASTEXITCODE" } }
$env:PYTHONUTF8='1'
uv python install 3.11; Check-Native
$PythonBase = Split-Path ((uv python find --managed-python 3.11).Trim()) -Parent
$Venv = Join-Path $BuildDir 'venv'
uv venv --python (Join-Path $PythonBase 'python.exe') $Venv; Check-Native
$Python = Join-Path $Venv 'Scripts\python.exe'
uv pip install --python $Python -r "$TaskRoot\requirements-windows-lock.txt" --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match; Check-Native

$Archive=Join-Path $BuildDir 'soundtouch-2.3.3.tar.gz'
Invoke-WebRequest https://www.surina.net/soundtouch/soundtouch-2.3.3.tar.gz -OutFile $Archive
if ((Get-FileHash $Archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne '43b23dfac2f64a3aff55d64be096ffc7b73842c3f5665caff44975633a975a99') { throw 'SoundTouch source checksum mismatch' }
tar -xzf $Archive -C $BuildDir; Check-Native
$SoundSource=Join-Path $BuildDir 'soundtouch'
# Correct upstream build flag placement; DSP sources remain unmodified.
$CmakeFile=Join-Path $SoundSource 'CMakeLists.txt'
(Get-Content $CmakeFile -Raw).Replace('set(COMPILE_DEFINITIONS /O2 /fp:fast)','list(APPEND COMPILE_OPTIONS /O2 /fp:fast)') | Set-Content $CmakeFile -Encoding utf8
$SoundBuild=Join-Path $BuildDir 'soundtouch-build'
cmake -S $SoundSource -B $SoundBuild -G 'Visual Studio 17 2022' -A x64 -DSOUNDTOUCH_DLL=ON -DSOUNDSTRETCH=OFF -DOPENMP=OFF -DBUILD_SHARED_LIBS=OFF; Check-Native
cmake --build $SoundBuild --config Release --parallel 4; Check-Native

if (Test-Path $App) { Remove-Item $App -Recurse -Force }
New-Item -ItemType Directory -Force "$App\runtime","$App\engine","$App\audio","$App\models\hub\checkpoints","$App\Licences" | Out-Null
robocopy $PythonBase "$App\runtime" /E /NFL /NDL /NJH /NJS /XD __pycache__ /XF *.pyc | Out-Null
if ($LASTEXITCODE -gt 7) { throw 'Python runtime copy failed' }
robocopy "$Venv\Lib\site-packages" "$App\runtime\Lib\site-packages" /E /NFL /NDL /NJH /NJS /XD __pycache__ /XF *.pyc | Out-Null
if ($LASTEXITCODE -gt 7) { throw 'Dependency copy failed' }
Copy-Item "$TaskRoot\songlab" "$App\engine" -Recurse
Get-ChildItem "$App\engine" -Directory -Recurse -Filter __pycache__ | Remove-Item -Recurse -Force
Copy-Item "$TaskRoot\Licences\*" "$App\Licences" -Recurse
Copy-Item "$TaskRoot\LICENSE" "$App\Licences\SongLab-LICENSE.txt"
Copy-Item $Archive "$App\Licences\SoundTouch-source-2.3.3.tar.gz"
Copy-Item "$SoundSource\COPYING.TXT" "$App\Licences\SoundTouch-LGPL-2.1.txt"
Copy-Item "$TaskRoot\windows\INSTALL-WINDOWS-RU.txt" "$App\INSTALL-RU.txt"
Copy-Item "$SoundBuild\Release\SoundTouchDLL.dll" "$App\audio\SoundTouchDLL.dll"
$env:SONGLAB_DATA=Join-Path $BuildDir 'model-data'
$env:TORCH_HOME="$App\models"
$env:SONGLAB_MODELS="$App\models"
$env:PYTHONPATH=$TaskRoot
& $Python -c 'from songlab.audio import separator; separator()'; Check-Native
& $Python -c "from PIL import Image; Image.open(r'$TaskRoot\Assets\songlab-1024.png').save(r'$App\SongLab.ico',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"; Check-Native
$VsWhere="${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$VsRoot=(& $VsWhere -latest -products '*' -property installationPath).Trim()
$Crt=Get-ChildItem "$VsRoot\VC\Redist\MSVC\*\x64\Microsoft.VC143.CRT" -Directory | Sort-Object FullName -Descending | Select-Object -First 1
if (!$Crt) { throw 'Visual C++ runtime redistributables not found' }
Copy-Item "$($Crt.FullName)\*.dll" "$App\runtime" -Force
$csc="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /codepage:65001 /target:winexe /platform:x64 /reference:System.Windows.Forms.dll "/win32icon:$App\SongLab.ico" "/win32manifest:$TaskRoot\windows\Launcher.manifest" "/out:$App\SongLab.exe" "$TaskRoot\windows\Launcher.cs"; Check-Native

# Include notices and exact versions for Windows-only packages too.
& $Python "$TaskRoot\Tools\windows-notices.py" "$App\Licences" "$VsRoot"; Check-Native
$env:PYTHONHOME="$App\runtime";$env:PYTHONPATH="$App\engine";$env:PYTHONDONTWRITEBYTECODE='1'
Push-Location "$App\engine"
& "$App\runtime\python.exe" -c 'import numpy,torch,PySide6.QtWidgets,verovio,resvg_py,sounddevice; from songlab.windows.playback import SoundTouch; s=SoundTouch(); s.close(); print("Windows embedded runtime and DSP verified")'; Check-Native
Pop-Location
Remove-Item Env:PYTHONHOME
$Iscc="${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $Iscc)) { throw 'Inno Setup 6 must be installed on the Windows build runner' }
& $Iscc "/DAppRoot=$App" "/DOutputDir=$DistDir" "$TaskRoot\windows\installer.iss"; Check-Native
$Package=Join-Path $DistDir 'SongLab-0.2.1-beta.1-windows.2-x64-setup.exe'
$Hash=(Get-FileHash $Package -Algorithm SHA256).Hash.ToLowerInvariant()
[IO.File]::WriteAllText((Join-Path $DistDir 'SHA256SUMS-windows.txt'),"$Hash  $(Split-Path $Package -Leaf)`n",[Text.UTF8Encoding]::new($false))
Write-Output "Built $Package"
