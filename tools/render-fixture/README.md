# 非游戏渲染例程

## D3D11 实际呈现证据源

`D3D11Fixture.cpp` 直接创建硬件 D3D11 device、flip-discard swapchain，并在每次清屏后调用 `IDXGISwapChain::Present(1, 0)`。日志记录 PID、SessionId、window station/desktop、窗口可见性、适配器、设备 HRESULT、成功/遮挡/失败 Present 计数；没有 WARP 回退。它不是游戏，不用于收益或输入延迟结论。

```powershell
& ./tools/render-fixture/Build-D3D11Fixture.ps1
& ./tools/render-fixture/Run-D3D11Capture.ps1 -Mode hidden -CaptureMode full -Seconds 12
& ./tools/render-fixture/Run-D3D11Capture.ps1 -Mode visible -CaptureMode full -Seconds 12
```

MSVC BuildTools 和 Windows SDK 必须已经安装；脚本不安装它们。默认生成文件均位于 `artifacts/acceptance`。工具隐藏启动，`visible` 仅要求渲染器显示自己的无激活测试窗口，不进行桌面自动点击或修改其他应用。

`full` 使用与产品一致的固定 2.3.1 参数；`minimal` 额外关闭 GPU/display tracking，用于分离跟踪路径。可通过 `-ToolPath` 对照官方 2.6.0 独立文件，脚本只接受两个已记录 SHA256，不替换产品工具。每次均使用新唯一 ETW session 和自有 PID，失败时只清理自身 session/子进程。工具退出码 0 但无 CSV 或零行仍视为失败。

原始 JSONL、CSV、工具 stdout/stderr、参数和结果保存在每轮独立目录。当前调查证据及限制见 `docs/performance/capture-diagnosis.md`。

## 旧 WPF 例程

`RenderFixture.cs` 是独立 WPF 动画窗口，25 秒自动退出，仅供检查 PresentMon 是否能够取得外部渲染帧。它不是永劫无间，不用于 FPS 或输入延迟比较，也不会安装驱动、服务或覆盖层。

本次使用 Windows 自带 .NET Framework 4.x 的 `csc.exe` 编译到 `artifacts/acceptance/render-fixture/RenderFixture.exe`，引用 `System.Xaml.dll` 和 WPF 的 `PresentationFramework.dll`、`PresentationCore.dll`、`WindowsBase.dll`。

PresentMon 2.3.1 按本次创建的 PID 定向采集 15 秒、预热 2 秒、使用唯一 ETW 会话名。分别尝试常规隐藏启动和独立无控制台子进程启动，工具正常退出，但没有产生 CSV。没有确认原因，不能把工具退出码 0 计为有效采样。原始日志保留在相同 artifact 目录；本次不存在有效渲染性能结论。
