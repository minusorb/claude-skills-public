// ed_cheat.dll - injected into an offline single-player game by ed_launcher.exe.
// State comes from shared memory "Local\ed_cheat_<pid>" (EdShared), written by the launcher.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdint>
#include <cstring>

struct EdShared {
    volatile LONG god;
    volatile LONG pad;
    volatile double speed;
    volatile LONG found;
    volatile LONG hp;
    volatile LONG hpEnemy;
    volatile LONG round;
    volatile LONG weak;       // dealer kept at 1 charge
    volatile LONG skip;       // dealer stays cuffed: skips every turn
    volatile LONG mult;       // damage multiplier (1 = game's own)
    volatile LONG shells;     // 0 normal, 1 all live, 2 all blank
    volatile LONG noheal;     // dealer's charges never go up (cigarettes, medicine)
    volatile LONG selfshot;   // dealer always shoots himself
    volatile LONG seqLen;     // x-ray: shells left in the gun
    char seq[16];             // 'L' / 'B' per shell, next one first
};

static EdShared* g_sh = nullptr;
static volatile bool g_run = true;

// ---------- speed: IAT hook of QueryPerformanceCounter, rebased on every change ----------
typedef BOOL(WINAPI* QPC_t)(LARGE_INTEGER*);
static QPC_t g_realQPC = nullptr;
static SRWLOCK g_qpcLock = SRWLOCK_INIT;
static LONGLONG g_lastReal = 0;
static double g_lastVirt = 0;
static double g_curSpeed = 1.0;

static BOOL WINAPI hook_qpc(LARGE_INTEGER* out) {
    LARGE_INTEGER real;
    BOOL ok = g_realQPC(&real);
    if (!ok || !out) { if (out) *out = real; return ok; }
    AcquireSRWLockExclusive(&g_qpcLock);
    if (g_lastReal == 0) { g_lastReal = real.QuadPart; g_lastVirt = (double)real.QuadPart; }
    double v = g_lastVirt + (double)(real.QuadPart - g_lastReal) * g_curSpeed;
    g_lastReal = real.QuadPart;
    g_lastVirt = v;
    double want = g_sh ? g_sh->speed : 1.0;
    if (want >= 0.1 && want <= 20.0) g_curSpeed = want;
    ReleaseSRWLockExclusive(&g_qpcLock);
    out->QuadPart = (LONGLONG)v;
    return TRUE;
}

static bool hook_iat(HMODULE mod, const char* fn, void* hook, void** orig) {
    auto base = (BYTE*)mod;
    auto nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    auto& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!dir.VirtualAddress) return false;
    bool done = false;
    for (auto imp = (IMAGE_IMPORT_DESCRIPTOR*)(base + dir.VirtualAddress); imp->Name; imp++) {
        auto thunk = (IMAGE_THUNK_DATA*)(base + imp->FirstThunk);
        auto name = (IMAGE_THUNK_DATA*)(base + (imp->OriginalFirstThunk ? imp->OriginalFirstThunk : imp->FirstThunk));
        for (; name->u1.AddressOfData; name++, thunk++) {
            if (IMAGE_SNAP_BY_ORDINAL(name->u1.Ordinal)) continue;
            auto ibn = (IMAGE_IMPORT_BY_NAME*)(base + name->u1.AddressOfData);
            if (strcmp((char*)ibn->Name, fn)) continue;
            DWORD old;
            VirtualProtect(&thunk->u1.Function, sizeof(void*), PAGE_READWRITE, &old);
            if (!*orig) *orig = (void*)thunk->u1.Function;
            thunk->u1.Function = (ULONG_PTR)hook;
            VirtualProtect(&thunk->u1.Function, sizeof(void*), old, &old);
            done = true;
        }
    }
    return done;
}

// ---------- Godot 4 script members ----------
// Variant = {int32 type; pad; 16 bytes data}, 24 bytes. OBJECT data = {ObjectID, Object*}.
// Object+0x68 -> GDScriptInstance, +0x28 -> members (Variant[]), measured on Buckshot Roulette 2.2.0.
// Array data -> ArrayPrivate, +16 -> Variant[]; CowData header: -8 refcount u32, -4 size u32.
// Strings are shared UTF-32 CowData buffers; swapped ones are never unref'd (a leak beats a race with the game).
enum { T_BOOL = 1, T_INT = 2, T_STRING = 4, T_OBJECT = 24, T_ARRAY = 28 };
static const int SIG[] = {24,24,24,24,24,24,24,24,24,24,24, 2,2, 28,28, 24,24, 2,2, 24};
static const int SIG_N = sizeof(SIG) / sizeof(SIG[0]);
enum { RM_HP = 11, RM_HP_EN = 12, RM_SHELLSPAWNER = 15, RM_ROUND = 17, RM_DEALERAI = 20,
       RM_DAMAGE = 46, RM_DEALER_CUFFED = 49, RM_SAWED = 53 };
enum { SS_SEQUENCE = 16 };
enum { DAI_SHELLSPAWNER = 3, DAI_ROUNDMANAGER = 6, DAI_BREAKFREE = 29, DAI_TARGET = 32 };

struct FakeStr { uint64_t cap; uint32_t rc; uint32_t size; char32_t s[8]; };
static __declspec(align(16)) FakeStr g_live = {32, 0x40000000, 5, U"live"};
static __declspec(align(16)) FakeStr g_blank = {32, 0x40000000, 6, U"blank"};
static __declspec(align(16)) FakeStr g_self = {32, 0x40000000, 5, U"self"};

static inline int32_t tag(BYTE* var) { return *(int32_t*)var; }
static inline int64_t& ival(BYTE* var) { return *(int64_t*)(var + 8); }
static inline BYTE* member(BYTE* base, int i) { return base + 24 * i; }

static BYTE* members_of(BYTE* objVar) {
    if (tag(objVar) != T_OBJECT) return nullptr;
    BYTE* obj = *(BYTE**)(objVar + 16);
    if (!obj) return nullptr;
    BYTE* si = *(BYTE**)(obj + 0x68);
    if (!si) return nullptr;
    return *(BYTE**)(si + 0x28);
}

static bool match_at(BYTE* p) {
    for (int i = 0; i < SIG_N; i++)
        if (*(int32_t*)(p + 24 * i) != SIG[i]) return false;
    int64_t hp = *(int64_t*)(p + 24 * RM_HP + 8), en = *(int64_t*)(p + 24 * RM_HP_EN + 8);
    return hp >= 0 && hp <= 10 && en >= 0 && en <= 10;
}

static bool safe_match(BYTE* p) {
    __try { return match_at(p); } __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
}

static BYTE* scan_region(BYTE* base, SIZE_T size) {
    __try {
        BYTE* end = base + size - 24 * SIG_N;
        for (BYTE* p = base; p < end; p += 8)
            if (*(int32_t*)p == T_OBJECT && match_at(p)) return p;
    } __except (EXCEPTION_EXECUTE_HANDLER) {}
    return nullptr;
}

static BYTE* find_round_manager() {
    MEMORY_BASIC_INFORMATION mbi;
    BYTE* a = nullptr;
    while (VirtualQuery(a, &mbi, sizeof(mbi)) == sizeof(mbi)) {
        if (mbi.State == MEM_COMMIT && mbi.Type == MEM_PRIVATE && mbi.Protect == PAGE_READWRITE) {
            BYTE* r = scan_region((BYTE*)mbi.BaseAddress, mbi.RegionSize);
            if (r) return r;
        }
        a = (BYTE*)mbi.BaseAddress + mbi.RegionSize;
        if ((ULONG_PTR)a >= 0x7FFFFFFF0000ULL) break;
    }
    return nullptr;
}

static char32_t first_char(BYTE* strVar) { char32_t* s = *(char32_t**)(strVar + 8); return s ? s[0] : 0; }
static void set_str(BYTE* strVar, FakeStr& f) { *(char32_t**)(strVar + 8) = f.s; }

static void shells(BYTE* ssm) {
    BYTE* seqVar = member(ssm, SS_SEQUENCE);
    if (tag(seqVar) != T_ARRAY) { g_sh->seqLen = 0; return; }
    BYTE* ap = *(BYTE**)(seqVar + 8);
    BYTE* el = ap ? *(BYTE**)(ap + 16) : nullptr;
    uint32_t n = el ? *(uint32_t*)(el - 4) : 0;
    if (n > 16) n = 0;
    LONG mode = g_sh->shells;
    for (uint32_t k = 0; k < n; k++) {
        BYTE* v = el + 24 * k;
        if (tag(v) != T_STRING) { n = k; break; }
        char32_t c = first_char(v);
        if (mode == 1 && c != U'l') { set_str(v, g_live); c = U'l'; }
        if (mode == 2 && c != U'b') { set_str(v, g_blank); c = U'b'; }
        g_sh->seq[k] = c == U'l' ? 'L' : 'B';
    }
    g_sh->seqLen = (LONG)n;
}

static int64_t target = 0, lastEn = -1;

static void tick(BYTE* rm) {
    BYTE* hpv = member(rm, RM_HP);
    BYTE* env = member(rm, RM_HP_EN);
    int64_t round = ival(member(rm, RM_ROUND));
    if (ival(hpv) > target) target = ival(hpv);
    if (g_sh->god && target > 0 && ival(hpv) < target) ival(hpv) = target;
    if (g_sh->weak && ival(env) > 1) ival(env) = 1;
    BYTE* dv = member(rm, RM_DAMAGE);
    if (tag(dv) == T_INT) {
        static bool owned = false;
        LONG m = g_sh->mult < 1 ? 1 : (g_sh->mult > 10 ? 10 : g_sh->mult);
        BYTE* sv = member(rm, RM_SAWED);
        int64_t base = (tag(sv) == T_BOOL && *(sv + 8)) ? 2 : 1;
        if (m > 1) { ival(dv) = base * m; owned = true; }
        else if (owned) { ival(dv) = base; owned = false; }
    }
    if (g_sh->noheal && lastEn > 0 && ival(env) > lastEn) ival(env) = lastEn;
    lastEn = ival(env);
    if (g_sh->skip && tag(member(rm, RM_DEALER_CUFFED)) == T_BOOL) *(member(rm, RM_DEALER_CUFFED) + 8) = 1;
    g_sh->hp = (LONG)ival(hpv); g_sh->hpEnemy = (LONG)ival(env); g_sh->round = (LONG)round;

    BYTE* ssm = members_of(member(rm, RM_SHELLSPAWNER));
    if (ssm) shells(ssm); else g_sh->seqLen = 0;

    BYTE* dai = members_of(member(rm, RM_DEALERAI));
    if (dai && tag(member(dai, DAI_SHELLSPAWNER)) == T_OBJECT && tag(member(dai, DAI_ROUNDMANAGER)) == T_OBJECT) {
        BYTE* bf = member(dai, DAI_BREAKFREE);
        if (g_sh->skip && tag(bf) == T_BOOL) *(bf + 8) = 0;
        BYTE* tg = member(dai, DAI_TARGET);
        if (g_sh->selfshot && tag(tg) == T_STRING && first_char(tg) != U's') set_str(tg, g_self);
    }
}

static DWORD WINAPI worker(LPVOID) {
    wchar_t name[64];
    wsprintfW(name, L"Local\\ed_cheat_%lu", GetCurrentProcessId());
    HANDLE map = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, sizeof(EdShared), name);
    if (!map) return 0;
    g_sh = (EdShared*)MapViewOfFile(map, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(EdShared));
    if (!g_sh) return 0;
    if (g_sh->speed < 0.1) g_sh->speed = 1.0;
    hook_iat(GetModuleHandleW(nullptr), "QueryPerformanceCounter", (void*)hook_qpc, (void**)&g_realQPC);

    BYTE* rm = nullptr;
    DWORD lastScan = 0;
    while (g_run) {
        if (rm && !safe_match(rm)) rm = nullptr;
        if (!rm && GetTickCount() - lastScan > 700) { lastScan = GetTickCount(); rm = find_round_manager(); target = 0; lastEn = -1; }
        g_sh->found = rm ? 1 : 0;
        if (rm) { __try { tick(rm); } __except (EXCEPTION_EXECUTE_HANDLER) { rm = nullptr; } }
        else g_sh->seqLen = 0;
        Sleep(1);
    }
    return 0;
}

extern "C" __declspec(dllexport) int EDVersion() { return 3; }

BOOL APIENTRY DllMain(HMODULE h, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        HANDLE t = CreateThread(nullptr, 0, worker, nullptr, 0, nullptr);
        if (t) CloseHandle(t);
    } else if (reason == DLL_PROCESS_DETACH) {
        g_run = false;
    }
    return TRUE;
}
