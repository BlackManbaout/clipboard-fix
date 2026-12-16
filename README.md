# clipboard-fix · eNSP 剪贴板污染修复工具

一个零依赖的 Windows 小工具，解决 **eNSP（华为 eNSP 模拟器）/ VirtualBox 等 Qt 程序复制图片后污染系统剪贴板**的问题：复制文本没反应、粘贴出来的还是旧图片，往往只能重启程序。

**最终用户无需安装 Python**：发布包内已打包好独立 exe，解压后双击批处理即可使用。

## 原理

这类程序复制图片时，会向剪贴板写入**延迟渲染（delayed rendering）**数据，并长时间持有剪贴板所有权。源程序一旦无法完成渲染，其他程序再粘贴就会失效。

本工具不重启程序，按以下顺序恢复剪贴板健康状态：

1. `OleFlushClipboard` 强制完成 OLE 延迟渲染，释放源程序留下的数据源；
2. 重试取得剪贴板所有权；
3. （仅 `--kill`）白名单内结束占用的 eNSP / VirtualBox 进程后重试；
4. `EmptyClipboard` 清空所有残留格式；
5. 写入一段干净的 Unicode 文本占位，重建健康剪贴板。

## 最终用户：免安装使用

1. 解压发布包，保持以下文件在同一目录：
   - `clipboard_fix.exe` —— 一次性修复 / 查看（带控制台窗口）
   - `clipboard_fix_daemon.exe` —— 后台常驻守护（无窗口）
   - `fix_once.bat`、`start_daemon.bat`、`stop_daemon.bat`
2. **修复一次**：双击 `fix_once.bat`
3. **常驻后台**：双击 `start_daemon.bat`，之后按 **Ctrl + Alt + C** 随时修复；停止用 `stop_daemon.bat`

> 两个 exe 必须与三个 bat 放在同一目录；日志 `fix.log` 和守护 PID `hotkey.pid` 会自动写在该目录。

## 命令行 / 源码开发者

源码运行需要 Python 3（仅标准库 + `ctypes`，不依赖第三方包）：

```bash
# 立即修复一次（默认模式，不结束任何进程）
python clipboard_fix.py --once

# 只查看当前剪贴板持有者和格式，不做修改
python clipboard_fix.py --peek

# 常驻后台，按 Ctrl+Alt+C 修复
python clipboard_fix.py --daemon

# 抢不到剪贴板时，允许结束白名单内的 eNSP / VBox 进程
python clipboard_fix.py --once --kill

# 自定义修复后写入的占位文本
python clipboard_fix.py --once --text "clipboard cleared"
```

打包独立 exe（PyInstaller）：

```bash
python -m PyInstaller --onefile --console --name clipboard_fix clipboard_fix.py
python -m PyInstaller --onefile --windowed --name clipboard_fix_daemon clipboard_fix.py
```

## 参数说明

| 参数 | 说明 |
| --- | --- |
| `--once` | 修复一次（不传模式时默认） |
| `--peek` | 只读查看，不修改剪贴板 |
| `--daemon` | 常驻守护，全局热键 `Ctrl+Alt+C` 触发修复 |
| `--kill` | 允许结束占用剪贴板的 eNSP / VirtualBox 进程；**默认关闭** |
| `--text "..."` | 修复后写入的占位文本，默认一个空格 |

## 文件清单（源码仓）

| 文件 | 作用 |
| --- | --- |
| `clipboard_fix.py` | 主程序，含只读 / 一次修复 / 常驻守护三种模式 |
| `fix_once.bat` | 一键修复（调 `clipboard_fix.exe`） |
| `start_daemon.bat` | 启动后台守护（调 `clipboard_fix_daemon.exe`） |
| `stop_daemon.bat` | 停止后台守护 |
| `.gitignore` | 忽略日志、PID、打包产物与缓存 |

## 注意事项

- **`--kill` 有代价**：结束 eNSP 客户端会丢失拓扑中**未保存**的配置。默认不杀进程；仅在剪贴板被长期占用、常规刷新无效时，保存好工作后再带 `--kill` 运行。
- 守护进程启动时**不会清空**当前剪贴板，只在你按下热键时才修复。
- 工具只操作剪贴板与白名单进程，不改动系统设置、不写注册表自启。
- 控制台输出为英文，避免不同代码页下乱码；运行日志写在同目录 `fix.log`（UTF-8）。

## 故障排查

- **热键没反应**：先跑 `fix_once.bat` 确认程序正常；`Ctrl+Alt+C` 可能被其他软件占用，可在源码中修改 `MOD_CONTROL | MOD_ALT` 与 `VK_C`。
- **提示仍无法取得所有权**：占用进程不在 eNSP/VBox 白名单内，手动关闭对应程序后重试；必要时再带 `--kill`。
- **exe 被 SmartScreen 拦截**：本工具未做代码签名，可选择“仍要运行”；如需分发建议自行签名。

## 许可

MIT
