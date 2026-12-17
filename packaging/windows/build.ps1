# Builds Dictum for Windows: dist\win\Dictum\ (the app) and dist\win\Dictum-Setup.exe.
# Run from the repository root on Windows, with the packages in
# requirements-win.txt and requirements-build.txt installed, and Inno Setup 6.
$ErrorActionPreference = "Stop"
$root = Resolve-Path "$PSScriptRoot\..\.."
Set-Location $root
$version = (python -c "from version import VERSION; print(VERSION)").Trim()
Write-Host "Dictum $version for Windows"
New-Item -ItemType Directory -Force -Path dist\win | Out-Null

python packaging\windows\make_icon.py dist\win\Dictum.ico
$parts = ($version.Split(".") + @("0", "0", "0"))[0..3] -join ", "
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($parts), prodvers=($parts), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'Dictum'), StringStruct('FileDescription', 'Dictum voice dictation'),
    StringStruct('FileVersion', '$version'), StringStruct('InternalName', 'Dictum'),
    StringStruct('OriginalFilename', 'Dictum.exe'), StringStruct('ProductName', 'Dictum'),
    StringStruct('ProductVersion', '$version'), StringStruct('LegalCopyright', 'MIT License')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
"@ | Set-Content -Encoding UTF8 dist\win\version_info.txt

pyinstaller --noconfirm --clean --distpath dist\win --workpath dist\win\build packaging\windows\dictum.spec

# The app code goes next to the program as plain files; boot.py runs it.
$app = "dist\win\Dictum\app"
New-Item -ItemType Directory -Force -Path "$app\win" | Out-Null
foreach ($f in (python packaging\windows\files.py)) { Copy-Item $f "$app\$f" }
Copy-Item packaging\update_key.pem dist\win\Dictum\update_key.pem

# Prove the frozen app carries everything it needs.
$env:DICTUM_SELFTEST = "1"
$env:DICTUM_SELFTEST_OUT = "$root\dist\win\selftest.txt"
Start-Process -FilePath dist\win\Dictum\Dictum.exe -Wait
Remove-Item Env:\DICTUM_SELFTEST
$report = Get-Content dist\win\selftest.txt
Write-Host $report
if ($report -notmatch "modules outside the app: none") { throw "self-test failed" }

& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" "/DAppVersion=$version" packaging\windows\dictum.iss
Write-Host "Built dist\win\Dictum-Setup.exe"
