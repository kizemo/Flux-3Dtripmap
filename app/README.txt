============================================================
  中国 3D 旅行地图 · Windows 桌面版 (v1.1.0.0)
============================================================

一、简介
  本程序是 Flux-3Dtripmap 全国统一 3D 旅行地图的 Windows 原生桌面封装。
  采用「Win32 原生窗口 + 系统 WebView2」方案，不打包 Chromium，
  宿主程序仅约 200 KB，系统资源占用极低；所有地图数据均为本地离线文件，
  断网可完整使用。

  内容：全国 36 个视图、7,809 个景点、390 个城市、34 个省级行政区，
  三种底图模式（矢量地图 / 卫星影像 / 手绘羊皮纸）、
  真 3D 地形、高清水系与海域场、南海诸岛与九段线、四级公路与铁路、
  5A 渐进式景点标签、全国地名 9,005 条（省/市/县/镇）、省级地市边界
  与悬停交互（点击可进入地市全景）、GPS / 网络双模定位（定位只标点、不改视图）
  等，与网页版
  (https://www.aiec.fun/tripmap/cn/index.html) 完全一致。

二、运行要求
  - Windows 10 / 11 (x64)
  - Microsoft Edge WebView2 Runtime（Win10/11 多数已预装；
    若首次提示缺失，安装 "Microsoft Edge WebView2 Runtime" Evergreen 版即可，
    一次安装约 2 MB，永久共用）

三、绿色免安装版使用
  1. 解压到任意目录，保持目录结构：
       tripmap.exe
       README.txt
       dist\cn\  (index.html 及 data\*.js 等地图数据)
  2. 双击 tripmap.exe 启动。
  3. 首次运行会在 exe 同级生成 WebView2Data\（浏览器缓存），属正常现象；
     卸载时直接删除整个文件夹即可，无注册表残留。
  4. 外链（如景点详情携程页）会自动用系统默认浏览器打开，不在 APP 内跳转。
  5. 重复双击只会唤醒已运行的窗口，不会开多个实例。

四、安装版使用
  运行 Flux-3Dtripmap-Setup-1.1.0.0.exe，按提示安装到
  %LOCALAPPDATA%\Flux-3Dtripmap，支持开始菜单快捷方式与「添加/删除程序」卸载。

五、命令行参数（可选，供调试）
  --devtools              启动时打开 WebView2 开发者工具
  --userdata <目录>       指定 WebView2 用户数据目录
  --selftest <输出.json>  等待地图就绪并写出诊断报告后自动退出

六、数据与版权
  地图数据来自 OpenStreetMap / OpenFreeMap、DataV.GeoAtlas 及公开景区资料，
  仅供学习与旅行规划参考。本地图为个人非营利示意地图，非测绘成果，
  未取得测绘资质，未报送审核，无审图号。
  详细合规说明见项目仓库 README.md。

七、合规说明
  本程序及地图仅供个人旅行规划参考，不得用于导航、行政或出版。
  如需商用，请使用自然资源部标准地图（https://bzdt.ch.mnr.gov.cn）。
  合规详情：docs/map-compliance-personal-site-2026-12-23.md

八、源码与构建
  宿主源码：native\tripmap.c（Win32 + WebView2，单 C 文件）
  构建脚本：native\build.bat（调用本机 MSVC cl.exe，链接 WebView2LoaderStatic.lib）
  安装脚本：native\installer.nsi（NSIS 3.x）
  地图数据构建：python -X utf8 shared\build.py cn，将 dist\cn 拷入本目录。
