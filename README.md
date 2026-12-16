# clipboard-fix · eNSP 剪贴板污染修复工具

一个零依赖的 Windows 小工具，解决 **eNSP（华为 eNSP 模拟器）/ VirtualBox 等 Qt 程序复制图片后污染系统剪贴板**的问题：复制文本没反应、粘贴出来的还是旧图片，往往只能重启程序。

## 原理

这类程序复制图片时，会向剪贴板写入**延迟渲染（delayed rendering）**数据，并长时间持有剪贴板所有权。源程序一旦无法完成渲染，其他程序再粘贴就会失效。

本工具不重启程序，按以下顺序恢复剪贴板健康状态：

1. `OleFlushClipboard` 强制完成 OLE 延迟渲染，释放源程序留下的数据源；
2. 重试取得剪贴板所有权；
3. （仅 `--kill`）白名单内结束占用的 eNSP / VirtualBox 进程后重试；
4. `EmptyClipboard` 清空所有残留格式；
5. 写入一段干净的 Unicode 文本占位，重建健康剪贴板。

## 环境要求

- Windows 10 / 11
- Python 3.x（仅用标准库 + `ctypes`，**不需要 pip 安装任何依赖**）
- 未安装 Python 时，可使用 `py` 启动器；批处理会自动探测 `python` / `pythonw`，找不到再回退 `py -3` / `pyw`。

## 文件清单

| 文件 | 作用 |
| --- | --- |
| `clipboard_fix.py` | 主程序，含只读 / 一次修复 / 常驻守护三种模式 |
| `fix_once.bat` | 双击：立即修复一次并显示结果 |
| `start_daemon.bat` | 双击：启动后台守护，注册全局热键 |
| `stop_daemon.bat` | 双击：停止后台守护 |
| `.gitignore` | 忽略日志、PID 文件与缓存 |

## 用法

### 方式一：双击批处理

- 修复一次：`fix_once.bat`
- 常驻后台：`start_daemon.bat`，之后按 **Ctrl + Alt + C** 随时修复；停止用 `stop_daemon.bat`

### 方式二：命令行

```bash
# 立即修复一次（默认模式，不结束任何进程）
python clipboard_fix.py --once

# 只查看当前剪贴板持有者和格式，不做任何修改
python clipboard_fix.py --peek

# 常驻后台，按 Ctrl+Alt+C 修复
python clipboard_fix.py --daemon

# 抢不到剪贴板时，允许结束白名单内的 eNSP / VBox 进程
python clipboard_fix.py --once --kill

# 自定义修复后写入的占位文本
python clipboard_fix.py --once --text "clipboard cleared"
```

### 参数说明

| 参数 | 说明 |
| --- | --- |
| `--once` | 修复一次（不传模式时默认） |
| `--peek` | 只读查看，不修改剪贴板 |
| `--daemon` | 常驻守护，全局热键 `Ctrl+Alt+C` 触发修复 |
| `--kill` | 允许结束占用剪贴板的 eNSP / VirtualBox 进程；**默认关闭** |
| `--text "..."` | 修复后写入的占位文本，默认一个空格 |

## 注意事项

- **`--kill` 有代价**：结束 eNSP 客户端会丢失拓扑中**未保存**的配置。默认不杀进程；仅在剪贴板被长期占用、常规刷新无效时，保存好工作后再带 `--kill` 运行。
- 守护进程启动时**不会清空**当前剪贴板，只在你按下热键时才修复。
- 工具只操作剪贴板与白名单进程，不改动系统设置、不写注册表自启。
- 日志写入同目录 `fix.log`，守护 PID 写入 `hotkey.pid`，二者均已被 `.gitignore` 忽略。

## 故障排查

- **热键没反应**：先 `--peek` 确认程序正常；`Ctrl+Alt+C` 可能被其他软件占用，可在源码中修改 `MOD_CONTROL | MOD_ALT` 与 `VK_C`。
- **提示仍无法取得所有权**：占用进程不在 eNSP/VBox 白名单内，手动关闭对应程序后重试；必要时再带 `--kill`。
- **批处理找不到 Python**：确认已安装 Python 并加入 PATH，或安装 `py` 启动器。

## 许可

MIT
