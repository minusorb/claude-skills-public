// ed_launcher.exe - WeMod-style game library. Win32 window hosting WebView2; the whole UI is app\ui\index.html.
// Play starts the game and injects ed_cheat.dll; cheats are driven through shared memory "Local\ed_cheat_<pid>".
// Insert shows/hides the window from anywhere.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <dwmapi.h>
#include <tlhelp32.h>
#include <wrl.h>
#include <string>
#include <vector>
#include "WebView2.h"

using namespace Microsoft::WRL;

#define ID_HOTKEY 1
#define TIMER_STATUS 2

struct EdShared {
    volatile LONG god;
    volatile LONG pad;
    volatile double speed;
    volatile LONG found;
    volatile LONG hp;
    volatile LONG hpEnemy;
    volatile LONG round;
    volatile LONG weak;
    volatile LONG skip;
    volatile LONG mult;
    volatile LONG shells;
    volatile LONG noheal;
    volatile LONG selfshot;
    volatile LONG seqLen;
    char seq[16];
};

struct Want { const wchar_t* key; LONG value; };
static Want g_want[] = {{L"god", 0}, {L"weak", 0}, {L"skip", 0}, {L"mult", 1}, {L"shells", 0}, {L"noheal", 0}, {L"selfshot", 0}};

static volatile LONG* field(EdShared* s, const std::wstring& key) {
    if (key == L"god") return &s->god;
    if (key == L"weak") return &s->weak;
    if (key == L"skip") return &s->skip;
    if (key == L"mult") return &s->mult;
    if (key == L"shells") return &s->shells;
    if (key == L"noheal") return &s->noheal;
    if (key == L"selfshot") return &s->selfshot;
    return nullptr;
}

static HWND g_hwnd;
static ComPtr<ICoreWebView2Controller> g_ctrl;
static ComPtr<ICoreWebView2> g_web;
static std::wstring g_dir;
static DWORD g_pid = 0;
static HANDLE g_map = nullptr;
static EdShared* g_sh = nullptr;
static std::wstring g_gameExe;
static double g_wantSpeed = 1.0;

static void apply_wants() {
    if (!g_sh) return;
    for (auto& w : g_want) { auto f = field(g_sh, w.key); if (f) *f = w.value; }
    g_sh->speed = g_wantSpeed;
}

static std::wstring app_dir() {
    wchar_t p[MAX_PATH]; GetModuleFileNameW(nullptr, p, MAX_PATH);
    std::wstring s(p); return s.substr(0, s.find_last_of(L'\\'));
}

static bool write_res(int id, const std::wstring& path) {
    HRSRC r = FindResourceW(nullptr, MAKEINTRESOURCEW(id), MAKEINTRESOURCEW(10));
    if (!r) return false;
    void* p = LockResource(LoadResource(nullptr, r));
    DWORD n = SizeofResource(nullptr, r), w = 0;
    HANDLE f = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
    if (f == INVALID_HANDLE_VALUE) return false;
    WriteFile(f, p, n, &w, nullptr); CloseHandle(f);
    return w == n;
}

// Single-exe build: the DLL, library and UI are embedded and unpacked to %LOCALAPPDATA%\ed.
// A loose dev build (no resources) runs from its own folder.
static std::wstring install_dir() {
    if (!FindResourceW(nullptr, MAKEINTRESOURCEW(101), MAKEINTRESOURCEW(10))) return app_dir();
    wchar_t base[MAX_PATH]; GetEnvironmentVariableW(L"LOCALAPPDATA", base, MAX_PATH);
    std::wstring d = std::wstring(base) + L"\\ed";
    CreateDirectoryW(d.c_str(), nullptr); CreateDirectoryW((d + L"\\ui").c_str(), nullptr);
    write_res(101, d + L"\\ed_cheat.dll");   // fails harmlessly while a game still holds the old one
    write_res(102, d + L"\\library.json");
    write_res(103, d + L"\\ui\\index.html");
    return d;
}

static std::wstring read_file(const std::wstring& path) {
    HANDLE f = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
    if (f == INVALID_HANDLE_VALUE) return L"";
    DWORD n = GetFileSize(f, nullptr), r = 0;
    std::string b(n, '\0'); ReadFile(f, &b[0], n, &r, nullptr); CloseHandle(f);
    int w = MultiByteToWideChar(CP_UTF8, 0, b.data(), (int)r, nullptr, 0);
    std::wstring out(w, L'\0'); MultiByteToWideChar(CP_UTF8, 0, b.data(), (int)r, &out[0], w);
    return out;
}

static std::wstring json_str(const std::wstring& j, const std::wstring& key) {
    size_t k = j.find(L"\"" + key + L"\"");
    if (k == std::wstring::npos) return L"";
    size_t c = j.find(L':', k), q = j.find(L'"', c + 1);
    if (c == std::wstring::npos || q == std::wstring::npos) return L"";
    std::wstring out;
    for (size_t i = q + 1; i < j.size() && j[i] != L'"'; i++) {
        if (j[i] == L'\\' && i + 1 < j.size()) i++;
        out += j[i];
    }
    return out;
}

static double json_num(const std::wstring& j, const std::wstring& key, double def) {
    size_t k = j.find(L"\"" + key + L"\"");
    if (k == std::wstring::npos) return def;
    size_t c = j.find(L':', k);
    return c == std::wstring::npos ? def : _wtof(j.c_str() + c + 1);
}

static std::wstring esc(const std::wstring& s) {
    std::wstring o;
    for (wchar_t c : s) { if (c == L'\\' || c == L'"') o += L'\\'; o += c; }
    return o;
}

static void send(const std::wstring& json) { if (g_web) g_web->PostWebMessageAsJson(json.c_str()); }

static DWORD find_pid(const std::wstring& exe) {
    std::wstring leaf = exe.substr(exe.find_last_of(L'\\') + 1);
    HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    PROCESSENTRY32W pe = {sizeof(pe)}; DWORD pid = 0;
    if (Process32FirstW(s, &pe)) do { if (!_wcsicmp(pe.szExeFile, leaf.c_str())) { pid = pe.th32ProcessID; break; } } while (Process32NextW(s, &pe));
    CloseHandle(s); return pid;
}

static bool has_module(DWORD pid, const wchar_t* name) {
    HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (s == INVALID_HANDLE_VALUE) return false;
    MODULEENTRY32W me = {sizeof(me)}; bool found = false;
    if (Module32FirstW(s, &me)) do { if (!_wcsicmp(me.szModule, name)) { found = true; break; } } while (Module32NextW(s, &me));
    CloseHandle(s); return found;
}

static bool inject(DWORD pid, const std::wstring& dll) {
    HANDLE h = OpenProcess(PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ, FALSE, pid);
    if (!h) return false;
    size_t len = (dll.size() + 1) * sizeof(wchar_t);
    LPVOID mem = VirtualAllocEx(h, nullptr, len, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    bool ok = false;
    if (mem && WriteProcessMemory(h, mem, dll.c_str(), len, nullptr)) {
        auto load = (LPTHREAD_START_ROUTINE)GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "LoadLibraryW");
        HANDLE t = CreateRemoteThread(h, nullptr, 0, load, mem, 0, nullptr);
        if (t) { WaitForSingleObject(t, 8000); DWORD code = 0; GetExitCodeThread(t, &code); ok = code != 0; CloseHandle(t); }
    }
    if (mem) VirtualFreeEx(h, mem, 0, MEM_RELEASE);
    CloseHandle(h);
    return ok;
}

static void close_shared() {
    if (g_sh) UnmapViewOfFile((void*)g_sh);
    if (g_map) CloseHandle(g_map);
    g_sh = nullptr; g_map = nullptr; g_pid = 0;
}

static void open_shared(DWORD pid) {
    close_shared();
    wchar_t name[64]; wsprintfW(name, L"Local\\ed_cheat_%lu", pid);
    g_map = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, sizeof(EdShared), name);
    if (!g_map) return;
    g_sh = (EdShared*)MapViewOfFile(g_map, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(EdShared));
    if (!g_sh) return;
    g_pid = pid;
    apply_wants();
}

static void status(const std::wstring& text) {
    send(L"{\"type\":\"phase\",\"text\":\"" + esc(text) + L"\"}");
}

static DWORD WINAPI play_thread(LPVOID) {
    std::wstring exe = g_gameExe;
    DWORD pid = find_pid(exe);
    if (!pid) {
        PostMessageW(g_hwnd, WM_APP + 1, 0, 0);
        std::wstring dir = exe.substr(0, exe.find_last_of(L'\\'));
        STARTUPINFOW si = {sizeof(si)}; PROCESS_INFORMATION pi = {};
        std::wstring cmd = L"\"" + exe + L"\"";
        if (!CreateProcessW(exe.c_str(), &cmd[0], nullptr, nullptr, FALSE, 0, nullptr, dir.c_str(), &si, &pi)) {
            PostMessageW(g_hwnd, WM_APP + 2, 0, 0); return 0;
        }
        pid = pi.dwProcessId;
        WaitForInputIdle(pi.hProcess, 15000);
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    }
    std::wstring dll = g_dir + L"\\ed_cheat.dll";
    bool ok = has_module(pid, L"ed_cheat.dll") || inject(pid, dll);
    PostMessageW(g_hwnd, WM_APP + 3, ok ? 1 : 0, pid);
    return 0;
}

static void on_message(const std::wstring& m) {
    std::wstring cmd = json_str(m, L"cmd");
    if (cmd == L"play") {
        std::wstring exe = json_str(m, L"exe");
        std::wstring lib = read_file(g_dir + L"\\library.json");
        std::wstring needle = esc(exe);
        if (exe.empty() || lib.find(needle) == std::wstring::npos) { status(L"Game not in library"); return; }
        g_gameExe = exe;
        status(L"Starting");
        CloseHandle(CreateThread(nullptr, 0, play_thread, nullptr, 0, nullptr));
    } else if (cmd == L"set") {
        std::wstring key = json_str(m, L"key");
        double v = json_num(m, L"value", 0);
        if (key == L"speed") g_wantSpeed = v < 0.1 ? 0.1 : (v > 10 ? 10 : v);
        for (auto& w : g_want) if (key == w.key) w.value = (LONG)v;
        apply_wants();
    } else if (cmd == L"library") {
        std::wstring lib = read_file(g_dir + L"\\library.json");
        if (!lib.empty() && lib[0] == 0xFEFF) lib.erase(0, 1);
        send(L"{\"type\":\"library\",\"data\":" + (lib.empty() ? std::wstring(L"{\"games\":[]}") : lib) + L"}");
    } else if (cmd == L"hide") {
        ShowWindow(g_hwnd, SW_HIDE);
    }
}

static void push_status() {
    if (g_pid) {
        HANDLE h = OpenProcess(SYNCHRONIZE, FALSE, g_pid);
        bool alive = h && WaitForSingleObject(h, 0) == WAIT_TIMEOUT;
        if (h) CloseHandle(h);
        if (!alive) { close_shared(); status(L"Game closed"); }
    }
    wchar_t b[320];
    if (g_sh) {
        wchar_t seq[17] = {};
        LONG n = g_sh->seqLen; if (n < 0 || n > 16) n = 0;
        for (LONG i = 0; i < n; i++) seq[i] = g_sh->seq[i] == 'L' ? L'L' : L'B';
        swprintf_s(b, L"{\"type\":\"status\",\"running\":true,\"found\":%d,\"hp\":%d,\"dealer\":%d,\"seq\":\"%s\"}",
                   (int)g_sh->found, (int)g_sh->hp, (int)g_sh->hpEnemy, seq);
    }
    else
        swprintf_s(b, L"{\"type\":\"status\",\"running\":false}");
    send(b);
}

static void toggle_window() {
    if (IsWindowVisible(g_hwnd) && GetForegroundWindow() == g_hwnd) { ShowWindow(g_hwnd, SW_HIDE); return; }
    ShowWindow(g_hwnd, SW_SHOW);
    SetWindowPos(g_hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE);
    SetWindowPos(g_hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE);
    keybd_event(VK_MENU, 0, 0, 0); keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0);
    SetForegroundWindow(g_hwnd);
    if (g_ctrl) g_ctrl->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
}

static std::wstring steam_cache() {
    wchar_t v[MAX_PATH] = {}; DWORD n = sizeof(v);
    if (RegGetValueW(HKEY_CURRENT_USER, L"Software\\Valve\\Steam", L"SteamPath", RRF_RT_REG_SZ, nullptr, v, &n) != ERROR_SUCCESS) return L"";
    std::wstring s(v); for (auto& c : s) if (c == L'/') c = L'\\';
    return s + L"\\appcache\\librarycache";
}

static void create_webview() {
    std::wstring data = g_dir + L"\\data";
    CreateCoreWebView2EnvironmentWithOptions(nullptr, data.c_str(), nullptr,
        Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>([](HRESULT, ICoreWebView2Environment* env) -> HRESULT {
            if (!env) return E_FAIL;
            env->CreateCoreWebView2Controller(g_hwnd, Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
                [](HRESULT, ICoreWebView2Controller* c) -> HRESULT {
                    if (!c) return E_FAIL;
                    g_ctrl = c; g_ctrl->get_CoreWebView2(&g_web);
                    ComPtr<ICoreWebView2Controller2> c2;
                    if (SUCCEEDED(g_ctrl.As(&c2))) c2->put_DefaultBackgroundColor({255, 14, 14, 18});
                    ComPtr<ICoreWebView2Settings> st; g_web->get_Settings(&st);
                    st->put_AreDevToolsEnabled(FALSE); st->put_AreDefaultContextMenusEnabled(FALSE); st->put_IsStatusBarEnabled(FALSE);
                    ComPtr<ICoreWebView2_3> w3;
                    if (SUCCEEDED(g_web.As(&w3))) {
                        w3->SetVirtualHostNameToFolderMapping(L"app.ed", g_dir.c_str(), COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_DENY_CORS);
                        std::wstring sc = steam_cache();
                        if (!sc.empty()) w3->SetVirtualHostNameToFolderMapping(L"steam.ed", sc.c_str(), COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_DENY_CORS);
                    }
                    RECT r; GetClientRect(g_hwnd, &r); g_ctrl->put_Bounds(r);
                    EventRegistrationToken tok;
                    g_web->add_WebMessageReceived(Callback<ICoreWebView2WebMessageReceivedEventHandler>(
                        [](ICoreWebView2*, ICoreWebView2WebMessageReceivedEventArgs* a) -> HRESULT {
                            LPWSTR s = nullptr;
                            if (SUCCEEDED(a->get_WebMessageAsJson(&s)) && s) { on_message(s); CoTaskMemFree(s); }
                            return S_OK;
                        }).Get(), &tok);
                    g_web->Navigate(L"https://app.ed/ui/index.html");
                    return S_OK;
                }).Get());
            return S_OK;
        }).Get());
}

static LRESULT CALLBACK WndProc(HWND h, UINT m, WPARAM w, LPARAM l) {
    switch (m) {
        case WM_SIZE: if (g_ctrl) { RECT r; GetClientRect(h, &r); g_ctrl->put_Bounds(r); } return 0;
        case WM_HOTKEY: if (w == ID_HOTKEY) toggle_window(); return 0;
        case WM_TIMER: if (w == TIMER_STATUS) push_status(); return 0;
        case WM_APP + 1: status(L"Launching game"); return 0;
        case WM_APP + 2: status(L"Could not start the game"); return 0;
        case WM_APP + 3:
            if (w) { open_shared((DWORD)l); status(L"Cheats attached"); }
            else status(L"Attach failed");
            return 0;
        case WM_GETMINMAXINFO: { auto mm = (MINMAXINFO*)l; mm->ptMinTrackSize = {820, 540}; return 0; }
        case WM_DESTROY: UnregisterHotKey(h, ID_HOTKEY); PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(h, m, w, l);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE, LPWSTR, int) {
    HANDLE single = CreateMutexW(nullptr, TRUE, L"Local\\ed_launcher_single");
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        HWND other = FindWindowW(L"ed_launcher", nullptr);
        if (other) { ShowWindow(other, SW_SHOW); SetForegroundWindow(other); }
        return 0;
    }
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    g_dir = install_dir();
    WNDCLASSW wc = {}; wc.lpfnWndProc = WndProc; wc.hInstance = inst; wc.lpszClassName = L"ed_launcher";
    wc.hbrBackground = CreateSolidBrush(RGB(14, 14, 18)); wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.hIcon = LoadIconW(inst, MAKEINTRESOURCEW(1));
    RegisterClassW(&wc);
    UINT dpi = GetDpiForSystem();
    g_hwnd = CreateWindowW(L"ed_launcher", L"ed", WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT,
                           MulDiv(1100, dpi, 96), MulDiv(680, dpi, 96), nullptr, nullptr, inst, nullptr);
    BOOL dark = TRUE; DwmSetWindowAttribute(g_hwnd, 20, &dark, sizeof(dark));
    COLORREF cap = RGB(14, 14, 18); DwmSetWindowAttribute(g_hwnd, 35, &cap, sizeof(cap));
    ShowWindow(g_hwnd, SW_SHOW);
    create_webview();
    RegisterHotKey(g_hwnd, ID_HOTKEY, MOD_NOREPEAT, VK_INSERT);
    SetTimer(g_hwnd, TIMER_STATUS, 500, nullptr);
    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0)) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    close_shared();
    if (single) CloseHandle(single);
    return 0;
}
