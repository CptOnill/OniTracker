@echo off
setlocal
cd /d "%~dp0"
rem Chercher Python 3.12 : celui du PC, sinon celui livre avec Codex.
for %%P in (
  "%LocalAppData%\Programs\Python\Python312\pythonw.exe"
  "%ProgramFiles%\Python312\pythonw.exe"
  "%UserProfile%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\pythonw.exe"
  "%UserProfile%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
) do if exist %%P (
  start "" /b %%P -B -m onitracker
  exit /b
)
echo Python 3.12 est introuvable. Installe-le avec cette commande, puis relance OniTracker :
echo     winget install Python.Python.3.12
pause
