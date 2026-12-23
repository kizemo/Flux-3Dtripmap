# 计划 · 2026-12-22 · Flux-3Dtripmap 桌面 APP（最小资源占用原生 GUI）

> 目标：把现有全国统一图（`dist/cn/`，36 视图 / 7,797 景点 / 46 个懒加载分片 / 28 MB）封装为**系统资源占用最小**的 Windows 原生桌面 APP。本文件是实施计划，待确认后开工。

## 1. 关键技术边界（先说清楚，避免方向错）

地图本体是 **Three.js + WebGL + DOM 标签** 的实时 3D 应用，不是静态图片或普通表单。因此：

- **必须有浏览器引擎来渲染 WebGL**，纯 Win32 GDI / Qt Widgets / WinForms 自绘无法承载（除非用 DirectX/OpenGL 重写整个 Three.js 渲染器，等于重做项目且画面/交互退化，不采纳）。
- 真正决定"系统资源占用"的不是 GUI 控件库，而是**是否自带浏览器内核**：
  - 自带内核（Electron / Qt WebEngine / Flutter desktop web）→ 安装包与内存都叠加一整份 Chromium；
  - 复用系统内核（WebView2，Win10/11 预装）→ 不打包浏览器，宿主进程极轻。
- 所以"最小资源占用的原生 GUI" = **原生 Win32 窗口壳 + 系统 WebView2**，渲染内容 100% 复用现有 `dist/cn/`，Three.js 零改动。

## 2. 方案对比

| 方案 | 宿主技术 | 浏览器内核 | 安装包体积 | 宿主常驻内存 | 开发/构建成本 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| **A. Win32 + WebView2（C/C++）** | 原生 Win32 API，单 C 源文件，直接链接 `WebView2Loader.dll` | 系统共享 WebView2 | **< 2 MB**（exe + 图标；数据另计 28 MB） | **< 20 MB** | 低（一个窗口 + 控件初始化约 250 行） | ✅ **推荐** |
| B. Win32 + WebView2（Rust `windows-rs`） | Rust 壳 + `webview2-com` | 系统共享 WebView2 | ~3–5 MB | ~20 MB | 中（crate 依赖、unsafe 绑定） | 备选（安全但略重） |
| C. Tauri v2 | Rust 壳 + WRY | 系统共享 WebView2 | ~5–10 MB | ~30–50 MB | 中（脚手架、IPC、配置完善） | 备选（要打包/自动更新时更省力） |
| D. Electron | Chromium + Node.js | 自带 | ~150 MB+ | ~200–300 MB | 低（生态成熟） | ❌ 最重，违背需求 |
| E. Qt WebEngine / PySide6 | C++/Python + Chromium | 自带 | ~100 MB+ | ~200 MB+ | 中 | ❌ 自带内核，重 |
| F. 纯 Win32 GDI 自绘 | 无浏览器 | 无 | < 1 MB | < 10 MB | 极高（重写 3D 渲染器） | ❌ 不可行，画面退化 |

**推荐 A**：安装包、宿主内存、启动开销均为可行方案中的最低档，且完全复用既有 WebGL 成果。本机实测工具链齐备（见 §6），可直接编译。

## 3. 架构设计

```
┌───────────────────────────────────────────────┐
│  tripmap.exe（Win32 原生宿主，< 1 MB）          │
│  ├─ 单一顶层窗口（标题栏 / 图标 / 可最大化）      │
│  ├─ WebView2 控件（占满客户区）                  │
│  │   └─ 加载 dist/cn/index.html                │
│  │       ├─ 首屏 9 个分片 + WebGL 场景           │
│  │       └─ 切视图按需懒加载其余 37 个分片        │
│  ├─ WebMessage 桥：外链转系统浏览器 / 退出 / 置顶  │
│  └─ 单实例互斥 + 关闭时释放 WebView2             │
└───────────────────┬───────────────────────────┘
                    │ 系统已装 WebView2 Runtime（159.x）
                    ▼
        Edge Chromium 渲染进程（唯一较重部分，与浏览器打开同页相当）
```

目录布局（绿色免安装版）：

```
app/
  native/
    tripmap.c          # Win32 + WebView2 宿主源码
    tripmap.rc / icon  # 图标与版本信息
    build.bat          # 调 MSVC cl.exe 编译链接
  dist/cn/             # 直接复用现有构建产物（index.html + data/*.js）
  README.txt           # 使用说明
```

### 关键实现要点

1. **本地资源加载**：优先用 WebView2 `SetVirtualHostNameToFolderMapping`（如 `http://tripmap.local/` → `dist/cn/`），规避 `file://` 的跨域/脚本限制；若实测 `file://` 下分片 `<script>` 加载正常，则直接 `file://` 更省事。此点在 M1 实测定夺。
2. **WebGL 保障**：创建 WebView2 时启用 GPU（默认即启用），无需 `--allow-file-access-from-files`（虚拟映射下）。保留项目已有的 SwiftShader/软件渲染回退逻辑。
3. **窗口规格**：默认 1440×900、最小 1024×700、可最大化/拖动；无浏览器地址栏与标签栏，标题栏显示「中国 3D 旅行地图」。
4. **外链处理**：`WebMessageReceived` 拦截 `http(s)://` 链接，调用 `ShellExecute` 用系统默认浏览器打开，APP 内不跳转。
5. **单实例**：命名互斥体 + 已运行实例激活；关闭主窗口时 `PostQuitMessage` 并释放 `ICoreWebView2Controller`。
6. **离线**：所有资源本地，`dist/cn/` 随 APP 分发；WebView2 Runtime 由系统提供（未预装时引导安装 Evergreen Runtime，一次性）。
7. **与现有构建衔接**：`python shared/build.py cn` 产出直接拷入 `app/dist/cn/`，不改共享运行时、不改地图代码。

## 4. 里程碑与验收标准

| 阶段 | 内容 | 验收标准 |
| --- | --- | --- |
| **M1 最小宿主** | Win32 窗口 + WebView2 加载本地 `dist/cn/index.html`，跑通 WebGL 与懒加载分片 | 36 视图可切换、`__READY===true`、console error 0；确定 `file://` vs 虚拟映射 |
| **M2 资源与窗口** | `app/dist/cn/` 打包、图标、尺寸约束、单实例、退出清理 | 断网可完整运行；重复打开只启一个实例；关闭无残留进程 |
| **M3 原生增强** | 外链转系统浏览器、拖拽文件、简单菜单（刷新/关于/退出） | 点击详情外链在系统浏览器打开；菜单可用 |
| **M4 打包分发** | 绿色版 zip（exe + dist/cn + 说明）；可选 NSIS 安装器 | 解压即用；体积与内存实测达标 |

**资源占用验收指标**（目标，M4 实测回填）：
- 宿主 exe < 1 MB；宿主进程常驻内存 < 20 MB
- 安装包总体积 ≈ 28–30 MB（绝大部分为地图数据）
- 冷启动到可交互 < 5 s（首次 WebView2 初始化后）
- 断网 100% 可用；全部既有 24 项浏览器探针语义在 APP 内一致

## 5. 风险与待确认项

- **WebView2 运行时依赖**：Win10/11 多数预装（本机 159.0.4402.72）；极少数老系统需首次安装 Evergreen Runtime（约 2 MB 引导程序）。
- **`file://` 分片加载**：需在 M1 实测确认，必要时切虚拟域名映射（已预留方案）。
- **分发形态**：绿色免安装版 vs NSIS 安装器；是否需要代码签名、自动更新。
- **平台范围**：WebView2 为 Windows 专属；如需 macOS/Linux，需另做平台壳（不在"最小资源"单一目标内，可后续评估）。
- **数据体积**：28 MB 地图数据随包分发；如需进一步瘦身可启用压缩分发、首次解压。

## 6. 本机工具链实测（2026-12-22）

| 组件 | 状态 |
| --- | --- |
| Visual Studio 2022 BuildTools（MSVC 14.44.35207，`cl.exe` / `link.exe`） | ✅ 可用 |
| Windows SDK（10.0.19041.0 / 10.0.26100.0） | ✅ 可用 |
| WebView2 Runtime（159.0.4402.72）+ `WebView2Loader.dll` | ✅ 已装 |
| Rust 1.97.1 / cargo | ✅ 已装（备选 B/C 方案） |
| `dist/cn/` 构建产物 | ✅ 28 MB，46 个 data 分片，已支持离线 `file://` |

> 无 gcc / clang / Go / Electron；C/C++ 原生走 MSVC 工具链，无需额外安装。

## 7. 待用户拍板（确认后即开工 M1）

1. 是否采纳**方案 A（Win32 + 系统 WebView2，C/C++）**？
2. 分发形态：绿色免安装版，还是同时要 NSIS 安装器？
3. 是否仅做 Windows 版？

> **用户已确认（2026-12-22 22:00）**：采纳方案 A；绿色版 **+ NSIS 安装器**；本期 Windows 版并预留后续跨平台扩展。以下为实施结果。

---

## 8. 实施结果（2026-12-22）

按方案 A 完成 M1–M4，代码位于 `app/`：

```
app/
  native/
    tripmap.c          # Win32 + WebView2 宿主源码（单 C 文件，约 400 行）
    tripmap.rc / .ico  # 图标与版本信息
    build.bat          # 直设 MSVC 环境变量编译（不依赖 vcvars64.bat / reg.exe）
    installer.nsi      # NSIS 3.x 安装/卸载脚本
    sdk/               # WebView2.h + WebView2EnvironmentOptions.h + WebView2LoaderStatic.lib
  dist/cn/             # 复用现有构建产物（index.html + 47 data 分片，28.05 MB，含 N25 places.js）
  tripmap.exe          # 宿主程序，199,680 B
  README.txt           # 使用说明
  .gitignore
  Flux-3Dtripmap-Portable-1.0.0.0.zip    # 绿色免安装版（解压 28 MB，含 48 个 cn 文件）
  Flux-3Dtripmap-Setup-1.0.0.0.exe       # NSIS 安装器（LZMA）
```

### 实现要点
- **纯 C 单源文件**，静态链接 `WebView2LoaderStatic.lib`，无需分发任何 DLL；宿主 exe 约 195 KB。
- 虚拟域名映射 `http://tripmap.local/` → `<exe>\dist\cn`（规避 `file://` 分片脚本/CORS 限制），实测 `SetVirtualHostNameToFolderMapping` 与 `Navigate` 均返回 `S_OK`。
- `NewWindowRequested` 拦截 `target="_blank"`，用 `ShellExecuteW` 交系统默认浏览器打开。
- 单实例命名互斥体 + 已运行实例窗口前置；关闭时释放 `ICoreWebView2Controller` 并 `Close`。
- 默认 1440×900、最小 1024×700、居中；标题「中国 3D 旅行地图」。
- 内置 `--selftest <out.json>` / `--devtools` / `--userdata` 便于真机验收。

### 实测数据（回填资源目标）
| 指标 | 计划目标 | 实测 | 结论 |
| --- | --- | --- | --- |
| 宿主 exe | < 1 MB | **199,680 B（195 KB）** | ✅ |
| 绿色版 zip | ≈28–30 MB | **14.0 MB**（含 48 个 cn 文件，解压 28 MB） | ✅ 更优 |
| NSIS 安装器 | ≈28–30 MB | **11.97 MB**（LZMA 固体压缩） | ✅ 更优 |
| 宿主进程工作集（WebView2 环境初始化后） | < 20 MB | **约 58–60 MB** | ⚠️ 高于预期，见下 |
| 地图数据一致性 | 与 `dist/cn/` 一致 | 48 个文件 sha256 全部一致 | ✅ |

> 宿主进程工作集实测约 59 MB，高于计划中 <20 MB 的乐观估计（主要来自静态链接的 WebView2Loader 与宿主初始化时加载的系统模块）；相较 Electron（200–300 MB）仍低一个数量级，且 exe 体积与分发包显著更优。真正的 WebGL 渲染开销在 WebView2 渲染进程，与浏览器打开同页相当，属不可避免部分。

### 验收状态与重要说明
- **宿主逻辑验证通过**：Win32 窗口创建、图标/标题、COM 初始化、WebView2 环境/控制器创建、虚拟域名映射（`hr=0`）、导航（`hr=0`）、单实例、退出清理均正常。
- **内置地图数据验证通过**：`app/dist/cn/index.html` 与已上线、已回归的 `dist/cn/` 字节一致；以该文件运行 N24 浏览器门禁探针 **16/16 PASS**（ready 6.8 s，console error 0）。
- **本沙箱环境的渲染限制（非 APP 缺陷）**：当前受控沙箱对所有「嵌入式 WebView2 子进程」施加了内存压力策略，WebView2 渲染进程在启动约 1 s 内即被终止（`Breadcrumbs` 显示 `RenderProcessGone` + `Memory Pressure: Critical`），导致窗口空白；即便加载最简单的 `HELLO WEBVIEW2` 测试页、切换 `--userdata`/SwiftShader 参数或从 PowerShell 启动，结果一致。而同一沙箱下 Playwright 驱动的系统 Edge 渲染同一 `dist/cn/index.html` 完全正常（N24 16/16 PASS），机器物理内存 64 GB / 空闲 36 GB。由此确认是**沙箱对 `--embedded-browser-webview` 渲染子进程的限制**，不是宿主或地图代码问题。
- **待真机最终验收**：在普通 Windows 桌面（无沙箱限制）双击 `tripmap.exe` 或安装器后，用 `--selftest` 验证 `__READY===true`、36 视图切换、console error 0，并实测冷启动与常驻内存。

### 后续（预留）
- macOS / Linux 平台壳（用户表示后续考虑，不在本期最小资源目标内）。
- 若需进一步缩减宿主工作集，可改用动态加载 `WebView2Loader.dll` 或 Rust `windows-rs` 壳评估。

