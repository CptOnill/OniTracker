// OniTracker.exe du dossier de développement : lance le code Python du dossier où il se trouve.
#include <windows.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR arguments, int show)
{
    // Python 3.12 du PC, sinon celui livré avec Codex.
    static const wchar_t *candidates[] = {
        L"%LocalAppData%\\Programs\\Python\\Python312\\pythonw.exe",
        L"%ProgramFiles%\\Python312\\pythonw.exe",
        L"%UserProfile%\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\python\\pythonw.exe",
        L"%UserProfile%\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\python\\python.exe",
    };
    static wchar_t folder[32768], python[32768], command[32800];
    GetModuleFileNameW(NULL, folder, ARRAYSIZE(folder));
    *wcsrchr(folder, L'\\') = 0;

    for (int i = 0; i < ARRAYSIZE(candidates); i++) {
        ExpandEnvironmentStringsW(candidates[i], python, ARRAYSIZE(python));
        if (GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES)
            continue;
        _snwprintf(command, ARRAYSIZE(command), L"\"%ls\" -B -m onitracker", python);
        STARTUPINFOW startup = {.cb = sizeof startup};
        PROCESS_INFORMATION process;
        if (CreateProcessW(python, command, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, folder, &startup, &process)) {
            AllowSetForegroundWindow(process.dwProcessId);  // la fenêtre s'ouvre devant les autres
            return 0;
        }
    }
    MessageBoxW(NULL, L"Python 3.12 est introuvable. Installe-le avec cette commande, puis relance OniTracker :\n\n"
                      L"winget install Python.Python.3.12", L"OniTracker", MB_ICONERROR);
    return 1;
}
