# 便携发布

`scripts/release.mjs portable` 读取 `package.json` 的版本号，输出到 `release/portable/<version>/`。本轮版本为 4.2.0；脚本不改版本、不编译项目，打包前必须完成 GUI 与 CLI 的 release 构建。

输出结构：

```text
release/portable/4.2.0/
  TaskNexus.exe
  tn-cli.exe
  SHA256SUMS.txt
  tools/presentmon/
    PresentMon.exe
    LICENSE.txt
    README.md
  docs/performance/
    README.md
    validation.md
    reference/index.html
    ...本目录及子目录全部文档、研究条目与页面
```

- GUI 只取 `src-tauri/target/release/task-nexus.exe`，CLI 只取同目录的 `tn-cli.exe`，不猜测最新修改的其他 EXE。
- 固定官方 PresentMon 2.6.0 x64 Console，SHA256：`b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af`。
- 性能文档递归打包，包括 [研究参考手册](reference/index.html)、条目 JSON、验收与操作说明；本地 ignored `artifacts/` 原始证据不复制进便携包。引用中的本机证据路径用于追溯，不表示包内含有这些原件。
- 复制前检查应用、工具、许可和文档全部存在且非空，并校验工具哈希；缺失或不匹配立即报错。
- 每个目标文件复制后重新计算 SHA256，与本次输入快照比对；全部通过后才生成 `SHA256SUMS.txt` 并报告成功。清单采用包内相对路径和 SHA256，不包含清单自身。
- 已有 4.0.0、4.1.0 及其他版本目录不动。重打同一版本仅覆盖该版本的预期产物；检测到额外文件时拒绝继续，避免混入陈旧文件。
- 不删除输出目录。复制失败不会保留旧成功清单；失败信息直接返回非零退出码。
- Installer 输出路径及打包行为保持 `release/installer`。

本轮已完成 4.2.0 Windows release GUI 与 CLI 构建。非游戏功能验收包括 debug CLI 12/12、React DOM + mockIPC 14/14、官方 2.6.0 应用模式 30 秒采集（1944 有效帧、0 无效帧）及预热取消后恢复。详细范围和原始路径见 [验证记录](validation.md)，这些结果不等同原生 GUI 或真实游戏验收。

当前尚未完成原生窗口交互、真实游戏收益与判定窗口验证；完整显示跟踪在持续 S_OK 的自有 D3D11 场景仍无 CSV。应用模式只报告观测到的 Present/CPU 帧间隔，不提供显示帧率或输入到光子延迟。没有生成本轮 MSI/NSIS 安装器。

4.2.0 便携目录已生成，32 个载荷文件及 1 份清单。复制校验后另行逐条读取清单复核，32/32 一致，目录没有清单以外的额外文件（清单自身除外）。记录：`artifacts/acceptance/release-4.2.0-package.json`。

| 程序 | 字节 | SHA256 |
| --- | ---: | --- |
| `TaskNexus.exe` | 12,015,104 | `a9932884b8cfd69b2210e0edb3f45e92e3555096b9fa8c4cbc5b7419a76e5a2f` |
| `tn-cli.exe` | 1,744,896 | `60f7b06258c5df107592280636516b40c543f06e5b0fa51ab384102a17bcf6f1` |

包内 CLI 的只读 `--build-info` 返回 `version=4.2.0, debug=false, data_override_supported=false`。正式版运行确认与 debug 隔离功能验收分别记录。

发布脚本输出便携目录与清单，不自动生成 ZIP。分发归档使用 `release/portable/TaskNexus-4.2.0-portable.zip`，另附同名 `.sha256.txt`；ZIP 指纹在归档外保存，避免把自身指纹写进归档形成循环依赖。归档生成与条目逐项复核由主流程记录在 `artifacts/acceptance/release-4.2.0-zip.json`。
