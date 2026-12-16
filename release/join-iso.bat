@echo off
rem Join the Madz OS ISO parts back into one file (Windows).
rem Put this file next to the downloaded parts and double-click it.
cd /d "%~dp0"
setlocal enabledelayedexpansion
set ISO=
set LIST=
for %%f in (madz-os-*-amd64.iso.part-*) do (
  set "P=%%f"
  if "!ISO!"=="" set "ISO=!P:~0,-8!"
  if "!LIST!"=="" (set "LIST=%%f") else (set "LIST=!LIST!+%%f")
)
if "%ISO%"=="" (echo No madz-os-*-amd64.iso.part-* files here. & pause & exit /b 1)
echo Joining into %ISO% ...
copy /b %LIST% "%ISO%" >nul
echo Checksum (compare with SHA256SUMS):
certutil -hashfile "%ISO%" SHA256
echo Done: %ISO%
pause
