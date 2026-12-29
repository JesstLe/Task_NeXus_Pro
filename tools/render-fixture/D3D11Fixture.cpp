// 独立 D3D11 呈现证据源，不包含游戏逻辑，不安装组件或修改系统设置。
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <wrl/client.h>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <string>

using Microsoft::WRL::ComPtr;

static std::string utf8(const std::wstring& value) {
    int count = WideCharToMultiByte(CP_UTF8, 0, value.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (count <= 0) return "";
    std::string output(static_cast<size_t>(count), '\0');
    WideCharToMultiByte(CP_UTF8, 0, value.c_str(), -1, output.data(), count, nullptr, nullptr);
    output.pop_back();
    return output;
}
static std::string quote(const std::string& value) {
    std::ostringstream out;
    out << '"';
    for (unsigned char c : value) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 32) out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << static_cast<int>(c);
        else out << c;
    }
    out << '"';
    return out.str();
}
static std::string hr_text(HRESULT hr) {
    std::ostringstream out;
    out << "0x" << std::hex << std::setw(8) << std::setfill('0') << static_cast<unsigned long>(hr);
    return out.str();
}
static std::string object_name(HANDLE handle) {
    wchar_t buffer[512] = {};
    DWORD length = 0;
    if (!GetUserObjectInformationW(handle, UOI_NAME, buffer, sizeof(buffer), &length)) return "unavailable";
    return utf8(buffer);
}
static LRESULT CALLBACK window_proc(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    if (message == WM_DESTROY) { PostQuitMessage(0); return 0; }
    return DefWindowProcW(window, message, wparam, lparam);
}

int wmain(int argc, wchar_t** argv) {
    if (argc != 4) return 64; // 日志路径、运行秒数、hidden/visible。
    int seconds = _wtoi(argv[2]);
    bool visible = std::wstring(argv[3]) == L"visible";
    if (seconds < 5 || seconds > 120 || (!visible && std::wstring(argv[3]) != L"hidden")) return 64;
    std::ofstream log{std::filesystem::path(argv[1])};
    if (!log) return 65;
    auto emit = [&log](const std::string& value) { log << value << '\n'; log.flush(); };
    DWORD session = 0;
    BOOL session_ok = ProcessIdToSessionId(GetCurrentProcessId(), &session);
    STARTUPINFOW startup{};
    GetStartupInfoW(&startup);
    HANDLE token = nullptr;
    TOKEN_ELEVATION elevation{};
    DWORD returned = 0;
    bool elevation_recorded = OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token)
        && GetTokenInformation(token, TokenElevation, &elevation, sizeof(elevation), &returned);
    if (token) CloseHandle(token);
    emit("{\"event\":\"startup\",\"fixture_not_game\":true,\"pid\":" + std::to_string(GetCurrentProcessId())
        + ",\"session_id\":" + (session_ok ? std::to_string(session) : "null")
        + ",\"window_station\":" + quote(object_name(GetProcessWindowStation()))
        + ",\"desktop\":" + quote(object_name(GetThreadDesktop(GetCurrentThreadId())))
        + ",\"remote_session\":" + std::to_string(GetSystemMetrics(SM_REMOTESESSION))
        + ",\"elevated\":" + (elevation_recorded ? std::to_string(elevation.TokenIsElevated) : "null")
        + ",\"startup_flags\":" + std::to_string(startup.dwFlags)
        + ",\"startup_show_window\":" + std::to_string(startup.wShowWindow)
        + ",\"mode\":" + quote(visible ? "visible" : "hidden") + "}");
    HINSTANCE instance = GetModuleHandleW(nullptr);
    WNDCLASSW klass{};
    klass.lpfnWndProc = window_proc;
    klass.hInstance = instance;
    klass.lpszClassName = L"TNControlledD3D11Fixture";
    if (!RegisterClassW(&klass)) {
        emit("{\"event\":\"register_window_failed\",\"win32\":" + std::to_string(GetLastError()) + "}");
        return 66;
    }
    HWND window = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, klass.lpszClassName,
        L"TN D3D11 fixture - not a game", WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU,
        48, 48, 640, 360, nullptr, nullptr, instance, nullptr);
    if (!window) {
        emit("{\"event\":\"create_window_failed\",\"win32\":" + std::to_string(GetLastError()) + "}");
        return 67;
    }
    // 仅显式 visible 模式显示自有窗口，不激活、不点击其他界面。
    if (visible) { ShowWindow(window, SW_SHOWNOACTIVATE); ShowWindow(window, SW_SHOWNOACTIVATE); }
    DXGI_SWAP_CHAIN_DESC desc{};
    desc.BufferDesc.Width = 640;
    desc.BufferDesc.Height = 360;
    desc.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    desc.BufferCount = 2;
    desc.OutputWindow = window;
    desc.Windowed = TRUE;
    desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> context;
    ComPtr<IDXGISwapChain> swap;
    D3D_FEATURE_LEVEL feature{};
    HRESULT hr = D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr,
        D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, &desc,
        &swap, &device, &feature, &context);
    emit("{\"event\":\"device_created\",\"hresult\":" + quote(hr_text(hr))
        + ",\"feature_level\":" + std::to_string(feature) + ",\"driver_type\":\"hardware\",\"swap_effect\":\"flip_discard\"}");
    if (FAILED(hr)) { DestroyWindow(window); return 68; }
    ComPtr<IDXGIDevice> dxgi_device;
    ComPtr<IDXGIAdapter> adapter;
    DXGI_ADAPTER_DESC adapter_desc{};
    HRESULT adapter_hr = device.As(&dxgi_device);
    if (SUCCEEDED(adapter_hr)) adapter_hr = dxgi_device->GetAdapter(&adapter);
    if (SUCCEEDED(adapter_hr)) adapter_hr = adapter->GetDesc(&adapter_desc);
    emit("{\"event\":\"adapter\",\"hresult\":" + quote(hr_text(adapter_hr))
        + ",\"name\":" + quote(utf8(adapter_desc.Description))
        + ",\"vendor_id\":" + std::to_string(adapter_desc.VendorId)
        + ",\"device_id\":" + std::to_string(adapter_desc.DeviceId)
        + ",\"dedicated_video_memory\":" + std::to_string(adapter_desc.DedicatedVideoMemory)
        + ",\"luid_high\":" + std::to_string(adapter_desc.AdapterLuid.HighPart)
        + ",\"luid_low\":" + std::to_string(adapter_desc.AdapterLuid.LowPart) + "}");
    ComPtr<ID3D11Texture2D> buffer;
    ComPtr<ID3D11RenderTargetView> target;
    hr = swap->GetBuffer(0, IID_PPV_ARGS(&buffer));
    if (SUCCEEDED(hr)) hr = device->CreateRenderTargetView(buffer.Get(), nullptr, &target);
    emit("{\"event\":\"render_target_created\",\"hresult\":" + quote(hr_text(hr)) + "}");
    if (FAILED(hr)) { DestroyWindow(window); return 69; }
    const auto start = std::chrono::steady_clock::now();
    auto last_log = start;
    unsigned long long presents = 0, ok = 0, occluded = 0, failed = 0;
    HRESULT last_hr = S_OK;
    bool running = true;
    auto status = [&](const char* event) {
        auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count();
        emit("{\"event\":" + quote(event) + ",\"pid\":" + std::to_string(GetCurrentProcessId())
            + ",\"elapsed_ms\":" + std::to_string(elapsed) + ",\"present_calls\":" + std::to_string(presents)
            + ",\"present_s_ok\":" + std::to_string(ok) + ",\"present_occluded\":" + std::to_string(occluded)
            + ",\"present_failed\":" + std::to_string(failed) + ",\"last_hresult\":" + quote(hr_text(last_hr))
            + ",\"window_visible\":" + std::to_string(IsWindowVisible(window))
            + ",\"window_minimized\":" + std::to_string(IsIconic(window))
            + ",\"device_removed_reason\":" + quote(hr_text(device->GetDeviceRemovedReason())) + "}");
    };
    while (running && std::chrono::steady_clock::now() - start < std::chrono::seconds(seconds)) {
        MSG message;
        while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
            if (message.message == WM_QUIT) running = false;
            TranslateMessage(&message); DispatchMessageW(&message);
        }
        if (!running) break;
        float phase = static_cast<float>(presents % 240) / 240.0f;
        float color[] = {0.1f + phase * 0.7f, 0.2f, 0.7f - phase * 0.5f, 1.0f};
        ID3D11RenderTargetView* view = target.Get();
        context->OMSetRenderTargets(1, &view, nullptr);
        context->ClearRenderTargetView(target.Get(), color);
        last_hr = swap->Present(1, 0);
        ++presents;
        if (last_hr == S_OK) ++ok;
        else if (last_hr == DXGI_STATUS_OCCLUDED) ++occluded;
        else if (FAILED(last_hr)) { ++failed; running = false; }
        if (std::chrono::steady_clock::now() - last_log >= std::chrono::seconds(1)) {
            status("tick"); last_log = std::chrono::steady_clock::now();
        }
        Sleep(last_hr == DXGI_STATUS_OCCLUDED ? 16 : 2);
    }
    status("complete");
    DestroyWindow(window);
    return failed == 0 && presents > 0 ? 0 : 70;
}
