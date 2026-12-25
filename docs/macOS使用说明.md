# MaaFgo macOS 使用说明（Apple Silicon）

> 2026-12-25：新增 macOS Apple Silicon（arm64）原生桌面支持，内置独立 Python 3.12 运行时、共享 MaaFramework 动态库、MXU（含 BB 迪拜皮肤与 `scan_select` 扩展）及 `打开编队编辑器.command` 启动器。

## 系统与设备要求

- **系统**：macOS 14（Sonoma）或更高版本，Apple Silicon（M1 / M2 / M3 / M4 / M5）芯片。
- **游戏运行方式**：使用支持 ADB 连接的模拟器（如 **MuMu Pro (Mac)**、**BlueStacks Air**）或 USB / 无线 ADB 连接 Android 手机。
- **游戏画面**：保持横屏 **16:9**，推荐分辨率 **1280 × 720**。
- **战斗方式**：默认使用**原生自动战斗**（外置 BBchannel 仅限 Windows）。

## 安装与首次启动

1. 从 GitHub Releases 或 Actions 产物下载 `MaaFgo-macos-aarch64-<版本号>-MXU.tar.gz`。
2. 在本地目录解压（不要把 `MaaFgo.app` 单独拖进 `/Applications`；它需要与同目录的 `interface.json`、`maafw/`、`python/`、`resource/` 保持并列）：

```bash
mkdir -p ~/Apps/MaaFgo
tar -xzf MaaFgo-macos-aarch64-<版本号>-MXU.tar.gz -C ~/Apps/MaaFgo
```

3. **解除 macOS 隔离属性（必须执行）**：由于未经过 Apple Developer ID 公证，直接双击下载解压后的 `.app` 会触发 Gatekeeper 拦截或 App Translocation（导致找不到同目录的 `interface.json` 与 `maafw/`）。运行一次以下命令即可：

```bash
xattr -cr ~/Apps/MaaFgo
```

4. 双击 `~/Apps/MaaFgo/MaaFgo.app` 启动客户端。
5. 在模拟器中开启 **ADB 调试**并启动 FGO，在 MaaFgo 右侧「连接设置」点击刷新设备并选择对应的 ADB 实例。

## 编队与战斗编辑器

- 双击安装目录中的 `打开编队编辑器.command`（或在 MXU 顶部快捷按钮 / 任务列表运行「打开编队与战斗编辑器」），自动在浏览器打开 `http://127.0.0.1:18765/`。
- 关闭弹出的终端窗口不会终止后台编辑服务。
- AI 组队设置会自动读取 MXU 在 macOS 上保存的配置（`~/Library/Application Support/MXU/config/mxu-MaaFgo.json`），也兼容便携目录内的 `config/mxu-MaaFgo.json`。

## 从源码运行

需要 Python 3.12+、Node.js 22+（用于构建编队编辑器前端）：

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r tests/requirements.txt
npm --prefix web/battle-editor ci
npm --prefix web/battle-editor run build
python tools/run_tests.py --suite unit
```

## 已知边界

- 外置 BBchannel 战斗仅支持 Windows；macOS 请使用原生自动战斗，并可在编队编辑器中直接导入既有 BBC 或 Chaldea 配置。
- 当前默认打包 Apple Silicon（`aarch64`）版本；Intel Mac 可参考 `.github/workflows/install.yml` 与 `tools/setup_embed_python.py`（已内置 `x86_64` 独立 Python 配置）自行构建。
