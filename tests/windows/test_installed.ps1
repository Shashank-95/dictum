# Installs dist\win\Dictum-Setup.exe silently and checks the installed app end to end:
# files and shortcut in place, the frozen app's self-test, an unsigned update refused,
# the app starts and reports ready, a second launch opens the setup window instead of a
# second copy, an upgrade over the top works, and uninstalling removes everything.
$ErrorActionPreference = "Stop"
$fail = 0
function Check($name, $ok, $detail = "") {
  if ($ok) { Write-Host "PASS $name" } else { Write-Host "FAIL $name $detail"; $script:fail = 1 }
}
$setup = Resolve-Path "dist\win\Dictum-Setup.exe"
$appdir = "$env:LOCALAPPDATA\Programs\Dictum"
$exe = "$appdir\Dictum.exe"
$data = "$env:APPDATA\Dictum"

Start-Process $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
Check "installed without administrator rights" (Test-Path $exe)
Check "app code installed next to the program" (Test-Path "$appdir\app\win\main.py")
Check "update key installed" (Test-Path "$appdir\update_key.pem")
Check "Start menu shortcut" (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Dictum.lnk")

$env:DICTUM_SELFTEST = "1"
$env:DICTUM_SELFTEST_OUT = "$env:TEMP\dictum-selftest.txt"
Start-Process $exe -Wait
$report = Get-Content $env:DICTUM_SELFTEST_OUT
Write-Host $report
Check "installed app self-test" ($report -match "modules outside the app: none")

# An update that is not signed with the publisher's key must be ignored.
New-Item -ItemType Directory -Force -Path "$data\updates" | Out-Null
$tmp = New-Item -ItemType Directory -Force -Path "$env:TEMP\fakeupdate"
Copy-Item -Recurse "$appdir\app\*" $tmp
(Get-Content "$tmp\version.py") -replace 'VERSION = ".*"', 'VERSION = "9.9.9"' | Set-Content "$tmp\version.py"
Compress-Archive -Path "$tmp\*" -DestinationPath "$data\updates\dictum-win-9.9.9.zip" -Force
Set-Content -Path "$data\updates\dictum-win-9.9.9.sig" -Value "not a signature"
Start-Process $exe -Wait
$report = Get-Content $env:DICTUM_SELFTEST_OUT
Check "unsigned update refused" ($report -notmatch "9\.9\.9") $report
Remove-Item -Recurse -Force "$data\updates"
Remove-Item Env:\DICTUM_SELFTEST

Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern System.IntPtr FindWindowW(string c, string t);'
# The setup window can take a while: WebView2 may fail its first start and reopen.
function SetupShown {
    for ($i = 0; $i -lt 90; $i++) {
        if ([W.U]::FindWindowW([NullString]::Value, "Set up Dictum") -ne [System.IntPtr]::Zero) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

# Start for real (no keys: it opens the setup window), then open it a second time.
$env:DICTUM_HANG_PROBE = "1"
$p = Start-Process $exe -PassThru
Start-Sleep -Seconds 8
Check "app keeps running" (-not $p.HasExited)
$log = Get-Content "$data\dictum.log" -Raw
Check "app reports ready" ($log -match "ready \(Dictum .* for Windows\)") $log
Check "setup window opened on first launch" (SetupShown)
Get-Process | Where-Object { $_.MainWindowTitle -eq "Set up Dictum" } | Stop-Process -Force
Start-Sleep -Seconds 1
Start-Process $exe
$shown = SetupShown
$copies = @(Get-Process -Name Dictum -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -ne "Set up Dictum" })
Check "second launch shows the setup window" $shown
$log = Get-Content "$data\dictum.log" -Raw
Check "second launch did not start a second copy" ($log -match "already running; opening the setup window")
if ($fail) {
    Start-Sleep -Seconds 20                       # let the hang probe write its report
    Write-Host "---- dictum.log ----"; Write-Host (Get-Content "$data\dictum.log" -Raw)
    Write-Host "---- Dictum windows ----"
    Get-Process -Name Dictum, msedgewebview2 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "$($_.ProcessName) $($_.Id) [$($_.MainWindowTitle)] responding=$($_.Responding)" }
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    New-Item -ItemType Directory -Force -Path dist\win\qa | Out-Null
    $bmp.Save("dist\win\qa\installed_screen.png")
}
Remove-Item Env:\DICTUM_HANG_PROBE

# Upgrade over the top while running.
Start-Process $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
Check "upgrade over a running copy" (Test-Path $exe)

# Uninstall.
Start-Process "$appdir\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
Start-Sleep -Seconds 3
Check "uninstall removes the app" (-not (Test-Path $exe))
Check "uninstall removes the Start menu shortcut" (-not (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Dictum.lnk"))
$run = (Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -ErrorAction SilentlyContinue).Dictum
Check "uninstall removes open at login" (-not $run)
Check "no Dictum process left running" (-not (Get-Process -Name Dictum -ErrorAction SilentlyContinue))
exit $fail
