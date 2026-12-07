# Build APK WebView cho Jetson. Dùng lại Gradle 8.13 và Android SDK của android_app.
param([string]$SdkRoot = "$env:LOCALAPPDATA\Android\Sdk")
$ErrorActionPreference = "Stop"
$root = [System.IO.Path]::GetFullPath($PSScriptRoot)
$gradle = [System.IO.Path]::GetFullPath((Join-Path $root "..\..\android_app\.local\gradle-8.13\bin\gradle.bat"))
if (-not (Test-Path -LiteralPath $gradle)) { throw "Chạy android_app\build.ps1 một lần để tải Gradle 8.13" }
$env:ANDROID_HOME = $SdkRoot
& $gradle --no-daemon -p $root :app:assembleDebug
if ($LASTEXITCODE -ne 0) { throw "Gradle assembleDebug failed" }
$apk = Join-Path $root "build\DeafConnect-Jetson-WebView.apk"
New-Item -ItemType Directory -Path (Split-Path $apk) -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $root "app\build\outputs\apk\debug\app-debug.apk") -Destination $apk -Force
Get-FileHash -LiteralPath $apk -Algorithm SHA256 | Format-List Path, Hash
