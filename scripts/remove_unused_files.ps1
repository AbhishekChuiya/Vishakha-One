# Cleans a local copy of Vishakha One: removes generated and leftover files that are not part of the source code.
# Run from the project folder:  powershell -ExecutionPolicy Bypass -File scripts\remove_unused_files.ps1
# Safe: nothing here is source code. It does NOT touch .env, .env.production, db.sqlite3 or media (those stay on your PC; git ignores them).
$root = Split-Path -Parent $PSScriptRoot
$files = @(
  "UPDATE_28_README.txt", "UPDATE_29_README.txt", "UPDATE_30_README.txt", "UPDATE_31_README.txt", "UPDATE_32_README.txt",
  "translation.log", "translation_status.json",
  "templates\portal\_kudos_card.html", "templates\portal\recognition_give.html",
  "static\assets\branding\vishakha-logo.png", "static\assets\branding\vishakha-logo-original.png",
  "static\favicons\apple-icon-57x57.png", "static\favicons\apple-icon-60x60.png", "static\favicons\apple-icon-72x72.png",
  "static\favicons\apple-icon-76x76.png", "static\favicons\apple-icon-114x114.png", "static\favicons\apple-icon-144x144.png",
  "static\favicons\android-icon-192x192.png"
)
foreach ($f in $files) { $p = Join-Path $root $f; if (Test-Path $p) { Remove-Item $p -Force; Write-Host "removed $f" } }
# Settings files: keep ".env" (your PC) and ".env.production" (server). The old ".env.development" and ".env.staging" are not used any more
# (removed only when ".env" exists, so nothing is lost before you have moved your values across).
if (Test-Path (Join-Path $root ".env")) {
  foreach ($e in @(".env.development", ".env.staging")) { $p = Join-Path $root $e; if (Test-Path $p) { Remove-Item $p -Force; Write-Host "removed $e" } }
}
# Python caches and the generated static folder (python manage.py collectstatic recreates it when needed)
Get-ChildItem $root -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch "vishakha_one_venv|\\venv\\" } | ForEach-Object { Remove-Item $_.FullName -Recurse -Force }
$sf = Join-Path $root "staticfiles"; if (Test-Path $sf) { Remove-Item $sf -Recurse -Force; Write-Host "removed staticfiles\" }
Write-Host "Done. Now run: python manage.py test"
