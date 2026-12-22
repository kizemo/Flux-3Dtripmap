/*
 * Flux-3Dtripmap Windows native host (Win32 + system WebView2)
 * ============================================================
 * Minimal-resource desktop shell around dist/cn/index.html.
 *   - Single Win32 window, no browser chrome
 *   - System WebView2 Runtime (no bundled Chromium): exe ~200 KB
 *   - Virtual host mapping http://tripmap.local/ -> <exe>\dist\cn
 *     (avoids file:// script/CORS restrictions on lazy chunks)
 *   - External links (target="_blank") open in the system browser
 *   - Single-instance mutex; clean WebView2 release on exit
 *   - Optional --selftest <out.json>: polls window.__READY and writes a report
 *
 * Build: build.bat (MSVC cl.exe; links sdk/WebView2LoaderStatic.lib)
 * SDK:   sdk/WebView2.h, sdk/WebView2LoaderStatic.lib
 *        extracted from Microsoft.Web.WebView2 1.0.4402.50 (NuGet, MIT)
 */
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <wchar.h>
#include <stdio.h>
#include <shlobj.h>
#include <shellapi.h>
#include "sdk/WebView2.h"

#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "advapi32.lib")

#define APP_CLASS      L"Flux3DTripmapClass"
#define APP_TITLE      L"\u4e2d\u56fd 3D \u65c5\u884c\u5730\u56fe"
#define VIRTUAL_HOST   L"tripmap.local"
#define MUTEX_NAME     L"Local\\Flux3DTripmap_SingleInstance"
#define DEF_W          1440
#define DEF_H          900
#define MIN_W          1024
#define MIN_H          700

/* ---- globals ---- */
static HWND                     g_hwnd = NULL;
static ICoreWebView2Controller *g_ctrl = NULL;
static ICoreWebView2           *g_web = NULL;
static WCHAR                    g_distDir[MAX_PATH];
static WCHAR                    g_userData[MAX_PATH];
static WCHAR                    g_selftestOut[MAX_PATH];
static BOOL                     g_selftest = FALSE;
static BOOL                     g_devtools = FALSE;
static BOOL                     g_userDataSet = FALSE;
static BOOL                     g_reported = FALSE;
static BOOL                     g_probePending = FALSE;
static int                      g_probeTicks = 0;
static UINT_PTR                 g_selftestTimer = 0;

static const WCHAR *INIT_SCRIPT =
    L"window.__APP_ERRORS=[];"
    L"(function(){"
    L"var _e=console.error;"
    L"console.error=function(){try{window.__APP_ERRORS.push(Array.prototype.map.call(arguments,String).join(' '));}catch(x){}return _e.apply(console,arguments);};"
    L"window.addEventListener('error',function(ev){try{window.__APP_ERRORS.push(String(ev.message||'error'));}catch(x){}});"
    L"window.addEventListener('unhandledrejection',function(ev){try{window.__APP_ERRORS.push(String(ev.reason||'rejection'));}catch(x){}});"
    L"})();";

static const WCHAR *PROBE_SCRIPT =
    L"JSON.stringify({ready:window.__READY===true,"
    L"views:(window.__VIEWS||[]).length,"
    L"errors:window.__APP_ERRORS||[],"
    L"href:String(location.href)})";

static void get_exe_dir(WCHAR *out, DWORD cap) {
    DWORD n = GetModuleFileNameW(NULL, out, cap);
    if (n == 0 || n >= cap) { out[0] = 0; return; }
    WCHAR *slash = wcsrchr(out, L'\\');
    if (slash) *slash = 0;
}

static void write_utf8_file(const WCHAR *path, const char *text) {
    HANDLE h = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD written = 0;
    WriteFile(h, text, (DWORD)strlen(text), &written, NULL);
    CloseHandle(h);
}

/* ---- COM callback objects ---- */
typedef struct EnvCb { ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler iface; LONG refs; } EnvCb;
typedef struct CtrlCb { ICoreWebView2CreateCoreWebView2ControllerCompletedHandler iface; LONG refs; } CtrlCb;
typedef struct NewWinCb { ICoreWebView2NewWindowRequestedEventHandler iface; LONG refs; } NewWinCb;
typedef struct ScriptCb { ICoreWebView2ExecuteScriptCompletedHandler iface; LONG refs; } ScriptCb;

#define DEFINE_COM_BASE(IType, SType, IIID) \
    static HRESULT STDMETHODCALLTYPE IType##_qi(IType *self, REFIID riid, void **ppv) { \
        if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &(IIID))) { \
            *ppv = (void*)self; self->lpVtbl->AddRef(self); return S_OK; \
        } \
        *ppv = NULL; return E_NOINTERFACE; \
    } \
    static ULONG STDMETHODCALLTYPE IType##_addref(IType *self) { \
        return InterlockedIncrement(&((SType*)self)->refs); \
    } \
    static ULONG STDMETHODCALLTYPE IType##_release(IType *self) { \
        ULONG r = InterlockedDecrement(&((SType*)self)->refs); \
        if (r == 0) HeapFree(GetProcessHeap(), 0, self); \
        return r; \
    }

DEFINE_COM_BASE(ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler, EnvCb, IID_ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler)
DEFINE_COM_BASE(ICoreWebView2CreateCoreWebView2ControllerCompletedHandler, CtrlCb, IID_ICoreWebView2CreateCoreWebView2ControllerCompletedHandler)
DEFINE_COM_BASE(ICoreWebView2NewWindowRequestedEventHandler, NewWinCb, IID_ICoreWebView2NewWindowRequestedEventHandler)
DEFINE_COM_BASE(ICoreWebView2ExecuteScriptCompletedHandler, ScriptCb, IID_ICoreWebView2ExecuteScriptCompletedHandler)

static HRESULT STDMETHODCALLTYPE EnvCb_Invoke(
    ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler *self,
    HRESULT hr, ICoreWebView2Environment *env);
static HRESULT STDMETHODCALLTYPE CtrlCb_Invoke(
    ICoreWebView2CreateCoreWebView2ControllerCompletedHandler *self,
    HRESULT hr, ICoreWebView2Controller *controller);
static HRESULT STDMETHODCALLTYPE NewWinCb_Invoke(
    ICoreWebView2NewWindowRequestedEventHandler *self,
    ICoreWebView2 *sender, ICoreWebView2NewWindowRequestedEventArgs *args);
static HRESULT STDMETHODCALLTYPE ScriptCb_Invoke(
    ICoreWebView2ExecuteScriptCompletedHandler *self,
    HRESULT hr, LPCWSTR resultAsJson);

static ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandlerVtbl g_envV;
static ICoreWebView2CreateCoreWebView2ControllerCompletedHandlerVtbl g_ctrlV;
static ICoreWebView2NewWindowRequestedEventHandlerVtbl g_newV;
static ICoreWebView2ExecuteScriptCompletedHandlerVtbl g_scriptV;

static void build_vtables(void) {
    ZeroMemory(&g_envV, sizeof(g_envV));
    g_envV.QueryInterface = ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler_qi;
    g_envV.AddRef = ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler_addref;
    g_envV.Release = ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler_release;
    g_envV.Invoke = EnvCb_Invoke;

    ZeroMemory(&g_ctrlV, sizeof(g_ctrlV));
    g_ctrlV.QueryInterface = ICoreWebView2CreateCoreWebView2ControllerCompletedHandler_qi;
    g_ctrlV.AddRef = ICoreWebView2CreateCoreWebView2ControllerCompletedHandler_addref;
    g_ctrlV.Release = ICoreWebView2CreateCoreWebView2ControllerCompletedHandler_release;
    g_ctrlV.Invoke = CtrlCb_Invoke;

    ZeroMemory(&g_newV, sizeof(g_newV));
    g_newV.QueryInterface = ICoreWebView2NewWindowRequestedEventHandler_qi;
    g_newV.AddRef = ICoreWebView2NewWindowRequestedEventHandler_addref;
    g_newV.Release = ICoreWebView2NewWindowRequestedEventHandler_release;
    g_newV.Invoke = NewWinCb_Invoke;

    ZeroMemory(&g_scriptV, sizeof(g_scriptV));
    g_scriptV.QueryInterface = ICoreWebView2ExecuteScriptCompletedHandler_qi;
    g_scriptV.AddRef = ICoreWebView2ExecuteScriptCompletedHandler_addref;
    g_scriptV.Release = ICoreWebView2ExecuteScriptCompletedHandler_release;
    g_scriptV.Invoke = ScriptCb_Invoke;
}

static HRESULT create_controller(ICoreWebView2Environment *env) {
    CtrlCb *cb = (CtrlCb*)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(CtrlCb));
    if (!cb) return E_OUTOFMEMORY;
    cb->iface.lpVtbl = &g_ctrlV;
    cb->refs = 1;
    return env->lpVtbl->CreateCoreWebView2Controller(env, g_hwnd,
        (ICoreWebView2CreateCoreWebView2ControllerCompletedHandler*)cb);
}

static HRESULT STDMETHODCALLTYPE EnvCb_Invoke(
    ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler *self,
    HRESULT hr, ICoreWebView2Environment *env) {
    (void)self;
    if (FAILED(hr) || !env) {
        MessageBoxW(NULL,
            L"WebView2 \u73af\u5883\u521d\u59cb\u5316\u5931\u8d25\u3002\u8bf7\u786e\u4fdd\u5df2\u5b89\u88c5 WebView2 Runtime\u3002",
            APP_TITLE, MB_ICONERROR);
        PostQuitMessage(1);
        return S_OK;
    }
    return create_controller(env);
}

static HRESULT register_new_window(ICoreWebView2 *web) {
    NewWinCb *cb = (NewWinCb*)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(NewWinCb));
    if (!cb) return E_OUTOFMEMORY;
    cb->iface.lpVtbl = &g_newV;
    cb->refs = 1;
    EventRegistrationToken tok;
    return web->lpVtbl->add_NewWindowRequested(web,
        (ICoreWebView2NewWindowRequestedEventHandler*)cb, &tok);
}

static HRESULT STDMETHODCALLTYPE CtrlCb_Invoke(
    ICoreWebView2CreateCoreWebView2ControllerCompletedHandler *self,
    HRESULT hr, ICoreWebView2Controller *controller) {
    (void)self;
    if (FAILED(hr) || !controller) {
        MessageBoxW(NULL, L"WebView2 \u63a7\u4ef6\u521b\u5efa\u5931\u8d25\u3002", APP_TITLE, MB_ICONERROR);
        PostQuitMessage(1);
        return S_OK;
    }
    g_ctrl = controller;
    controller->lpVtbl->AddRef((IUnknown*)controller);

    ICoreWebView2 *web = NULL;
    if (FAILED(controller->lpVtbl->get_CoreWebView2(controller, &web)) || !web) {
        PostQuitMessage(1); return S_OK;
    }
    g_web = web;

    web->lpVtbl->AddScriptToExecuteOnDocumentCreated(web, INIT_SCRIPT, NULL);

    ICoreWebView2_3 *wv3 = NULL;
    if (SUCCEEDED(((IUnknown*)web)->lpVtbl->QueryInterface((IUnknown*)web,
            &IID_ICoreWebView2_3, (void**)&wv3)) && wv3) {
        wv3->lpVtbl->SetVirtualHostNameToFolderMapping(wv3,
            VIRTUAL_HOST, g_distDir, COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_ALLOW);
        wv3->lpVtbl->Release((IUnknown*)wv3);
    }

    register_new_window(web);
    if (g_devtools) web->lpVtbl->OpenDevToolsWindow(web);

    RECT rc; GetClientRect(g_hwnd, &rc);
    controller->lpVtbl->put_Bounds(controller, rc);
    WCHAR url[MAX_PATH + 32];
    swprintf(url, MAX_PATH + 32, L"http://%s/index.html", VIRTUAL_HOST);
    web->lpVtbl->Navigate(web, url);

    if (g_selftest) g_selftestTimer = SetTimer(g_hwnd, 1, 500, NULL);
    return S_OK;
}

static HRESULT STDMETHODCALLTYPE NewWinCb_Invoke(
    ICoreWebView2NewWindowRequestedEventHandler *self,
    ICoreWebView2 *sender, ICoreWebView2NewWindowRequestedEventArgs *args) {
    (void)self; (void)sender;
    LPWSTR uri = NULL;
    if (SUCCEEDED(args->lpVtbl->get_Uri(args, &uri)) && uri) {
        ShellExecuteW(NULL, L"open", uri, NULL, NULL, SW_SHOWNORMAL);
        args->lpVtbl->put_Handled(args, TRUE);
        CoTaskMemFree(uri);
    }
    return S_OK;
}

static void finish_selftest(const char *json) {
    write_utf8_file(g_selftestOut, json);
    g_reported = TRUE;
    if (g_selftestTimer) { KillTimer(g_hwnd, g_selftestTimer); g_selftestTimer = 0; }
    PostQuitMessage(0);
}

static HRESULT STDMETHODCALLTYPE ScriptCb_Invoke(
    ICoreWebView2ExecuteScriptCompletedHandler *self,
    HRESULT hr, LPCWSTR resultAsJson) {
    (void)self;
    g_probePending = FALSE;
    if (SUCCEEDED(hr) && resultAsJson && !g_reported) {
        char buf[16384];
        int len = WideCharToMultiByte(CP_UTF8, 0, resultAsJson, -1, buf, sizeof(buf) - 1, NULL, NULL);
        if (len > 0) {
            buf[len - 1] = 0;
            char *s = buf;
            if (*s == '"') s++;
            size_t sl = strlen(s);
            if (sl > 0 && s[sl - 1] == '"') s[sl - 1] = 0;
            char out[16384];
            size_t o = 0;
            for (size_t i = 0; s[i] && o < sizeof(out) - 2; i++) {
                if (s[i] == '\\' && s[i + 1] == '"') { out[o++] = '"'; i++; }
                else if (s[i] == '\\' && s[i + 1] == '\\') { out[o++] = '\\'; i++; }
                else out[o++] = s[i];
            }
            out[o] = 0;
            if (strstr(out, "\"ready\":true")) {
                finish_selftest(out);
                return S_OK;
            }
        }
    }
    if (++g_probeTicks > 120) { /* 120 * 500ms = 60s timeout */
        finish_selftest("{\"ready\":false,\"error\":\"timeout\"}");
    }
    return S_OK;
}

static void run_selftest_probe(void) {
    if (!g_web || g_reported || g_probePending) return;
    g_probePending = TRUE;
    ScriptCb *cb = (ScriptCb*)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(ScriptCb));
    if (!cb) { g_probePending = FALSE; return; }
    cb->iface.lpVtbl = &g_scriptV;
    cb->refs = 1;
    g_web->lpVtbl->ExecuteScript(g_web, PROBE_SCRIPT,
        (ICoreWebView2ExecuteScriptCompletedHandler*)cb);
}

static LRESULT CALLBACK WndProc(HWND h, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_SIZE:
        if (g_ctrl) { RECT rc; GetClientRect(h, &rc); g_ctrl->lpVtbl->put_Bounds(g_ctrl, rc); }
        return 0;
    case WM_GETMINMAXINFO: {
        MINMAXINFO *mm = (MINMAXINFO*)lp;
        mm->ptMinTrackSize.x = MIN_W;
        mm->ptMinTrackSize.y = MIN_H;
        return 0;
    }
    case WM_TIMER:
        if (wp == 1) run_selftest_probe();
        return 0;
    case WM_CLOSE:
        if (g_web) { g_web->lpVtbl->Release((IUnknown*)g_web); g_web = NULL; }
        if (g_ctrl) { g_ctrl->lpVtbl->Close(g_ctrl); g_ctrl->lpVtbl->Release((IUnknown*)g_ctrl); g_ctrl = NULL; }
        DestroyWindow(h);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    default:
        return DefWindowProcW(h, msg, wp, lp);
    }
}

int WINAPI wWinMain(HINSTANCE hinst, HINSTANCE hprev, PWSTR cmdline, int show) {
    (void)hprev; (void)cmdline;

    int argc = 0;
    LPWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    for (int i = 1; argv && i < argc; i++) {
        if (wcscmp(argv[i], L"--selftest") == 0 && i + 1 < argc) {
            g_selftest = TRUE;
            wcsncpy(g_selftestOut, argv[++i], MAX_PATH - 1);
        } else if (wcscmp(argv[i], L"--devtools") == 0) {
            g_devtools = TRUE;
        } else if (wcscmp(argv[i], L"--userdata") == 0 && i + 1 < argc) {
            wcsncpy(g_userData, argv[++i], MAX_PATH - 1);
            g_userDataSet = TRUE;
        }
    }
    if (argv) LocalFree(argv);

    HANDLE mutex = CreateMutexW(NULL, TRUE, MUTEX_NAME);
    if (mutex && GetLastError() == ERROR_ALREADY_EXISTS) {
        HWND other = FindWindowW(APP_CLASS, NULL);
        if (other) { ShowWindow(other, SW_RESTORE); SetForegroundWindow(other); }
        CloseHandle(mutex);
        return 0;
    }

    WCHAR exeDir[MAX_PATH];
    get_exe_dir(exeDir, MAX_PATH);
    swprintf(g_distDir, MAX_PATH, L"%s\\dist\\cn", exeDir);
    WCHAR indexHtml[MAX_PATH];
    swprintf(indexHtml, MAX_PATH, L"%s\\index.html", g_distDir);
    DWORD attr = GetFileAttributesW(indexHtml);
    if (attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_DIRECTORY)) {
        MessageBoxW(NULL, L"\u672a\u627e\u5230 dist\\cn\\index.html\u3002\u8bf7\u786e\u4fdd\u6570\u636e\u76ee\u5f55\u4e0e exe \u540c\u7ea7\u3002",
            APP_TITLE, MB_ICONERROR);
        if (mutex) CloseHandle(mutex);
        return 1;
    }
    if (!g_userDataSet) swprintf(g_userData, MAX_PATH, L"%s\\WebView2Data", exeDir);

    build_vtables();
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);

    WNDCLASSW wc;
    ZeroMemory(&wc, sizeof(wc));
    wc.lpfnWndProc = WndProc;
    wc.hInstance = hinst;
    wc.hIcon = LoadIconW(NULL, IDI_APPLICATION);
    wc.hCursor = LoadCursorW(NULL, IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    wc.lpszClassName = APP_CLASS;
    RegisterClassW(&wc);

    int sw = GetSystemMetrics(SM_CXSCREEN), sh = GetSystemMetrics(SM_CYSCREEN);
    int w = (sw > DEF_W) ? DEF_W : (sw - 40);
    int h = (sh > DEF_H) ? DEF_H : (sh - 80);
    int x = (sw - w) / 2, y = (sh - h) / 2;
    g_hwnd = CreateWindowExW(0, APP_CLASS, APP_TITLE, WS_OVERLAPPEDWINDOW,
        x, y, w, h, NULL, NULL, hinst, NULL);
    if (!g_hwnd) { CoUninitialize(); if (mutex) CloseHandle(mutex); return 1; }
    ShowWindow(g_hwnd, show);
    UpdateWindow(g_hwnd);

    EnvCb *envcb = (EnvCb*)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(EnvCb));
    envcb->iface.lpVtbl = &g_envV;
    envcb->refs = 1;
    HRESULT hr = CreateCoreWebView2EnvironmentWithOptions(NULL, g_userData, NULL,
        (ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler*)envcb);
    if (FAILED(hr)) {
        MessageBoxW(NULL, L"\u65e0\u6cd5\u542f\u52a8 WebView2 Runtime\u3002\u8bf7\u5b89\u88c5 Microsoft Edge WebView2 Runtime\u3002",
            APP_TITLE, MB_ICONERROR);
        envcb->iface.lpVtbl->Release((IUnknown*)envcb);
        CoUninitialize();
        if (mutex) CloseHandle(mutex);
        return 1;
    }

    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }

    if (g_web) { g_web->lpVtbl->Release((IUnknown*)g_web); g_web = NULL; }
    if (g_ctrl) { g_ctrl->lpVtbl->Release((IUnknown*)g_ctrl); g_ctrl = NULL; }
    CoUninitialize();
    if (mutex) CloseHandle(mutex);
    return (int)msg.wParam;
}
