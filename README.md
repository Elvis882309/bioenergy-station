# 生物能源试验站

中国农业大学烟台研究院 · AgriHackathon 主赛道作品。用同一套厌氧消化模型比较农业废弃物进料方案，查看每天的产气、甲烷占比和 pH，以及整段时间累计多产或少产了多少气。

[公开演示](https://elvis882309.github.io/bioenergy-station/) · [初赛固定版本 v2.0.0-agri](https://github.com/Elvis882309/bioenergy-station/tree/v2.0.0-agri)

## 评委体验路径

打开进料罐，保留默认配方并读取第一份记录。将玉米青贮增加 1 m³/d，保持相同天数，读取第二份记录。点“方案对比”看两份方案，也可以切到“三通道分步”，在同一时刻比较不同求解方法和累计气量。增加进料也增加原料投入，总产气变化应与 pH、甲烷占比一起读。

公开版使用 Python 服务生成的真实记录。单罐支持青贮 11.4、12.4、13.4 m³/d，猪粪 6.1 和牛粪 5.0 m³/d，在 42 °C 的默认条件下分别提供 30、150、300 天轨迹。科研页面提供其预置案例。同一组输入才可读取相应记录。气泡和设备剖面用于解释过程，数值属于模型仿真。估计与标定使用合成观测。

## 界面说明

顶栏把入口分为「沙盘 / 模型分析 / 科研工具 / 原仪表盘」四组。键盘 Tab 可聚焦模块标签，←/→/Home/End 切换，地址栏同步 `?view=`，浏览器前进后退可用；「原仪表盘」保留原有页面，通过 iframe 嵌入。

试验站工作台右侧是操作台与读数区。读取记录前，读数区显示空态，草稿不会被当作结果；读取成功后，读数移到操作台上方。回放条显示当前时刻和总窗口，没有结果时不能回放。未收录工况会明确提示，并保留上一次结果。

音效与静态模式有两组独立作用域：「工作台」只对当前页面生效、不持久化；「本页」属于原仪表盘，沿用原有的 localStorage 设置。静态模式或系统「减少动态」会关闭界面过渡与动画，三维场景的交互与渲染方式不变。

本次界面改版（2026-11）只涉及控制台外壳与 DOM 微动效；模型、数据、记录和公开版语义未变：公开版仍读取预计算记录，不在浏览器里现场求解。

## 从源码运行站长版

当前 `main` 是站长版。沙盘支持从 13 种底物中选配、从 CSV 导入进料台账，并用 ADM1 预检进料方案。回放时可查看模拟酸化预警及发生时刻，并从同一罐内状态推演四档进料量下的 72 小时结果。拟真模式通过随机种子复算进料扰动。站长浮窗还支持从当前游标状态向前推演，提前判断未来是否会出现酸化预警，并给出建议减量比例与最晚启动时间，把补救提前到 pH 跌破 6.5 之前；站长面板顶部还有来自之前视觉追踪项目的机器人“小试”虚拟形象，眼睛会跟随鼠标并根据待命/思考/预警切换状态。

建议使用 Python 3.12，在仓库根目录的虚拟环境中执行：

```sh
python -m pip install . fastapi uvicorn
python webdemo/app.py --port 8848
```

启动后[打开本机沙盘](http://127.0.0.1:8848/static/station/index.html)。单罐使用 SciPy，Julia 通道还需要 juliacall 及其 Julia 项目依赖，详见 `_setup_julia.py`。演示步骤与预警口径见[站长使用说明](webdemo/STATIONMASTER.md)。

### 站长问答的 DeepSeek 一次性设置

站长浮窗默认可用规则问答；连接 DeepSeek 后，回答会结合当前草稿、预检结果、游标读数、规则预警、事件与补救推演，并在资料不足时明确说明。首次使用：站长浮窗 →「未连接 DeepSeek · 一次性连接」→ 粘贴 API Key →「保存并测试」。密钥只保存在本机配置目录（源码运行时为仓库根目录的 `.stationmaster.local.json`，安装版为 `%LOCALAPPDATA%\BioenergyStation\.stationmaster.local.json`），不会进入网页、日志或仓库；之后启动自动生效，无需再次输入。也可以启动前运行 `powershell -ExecutionPolicy Bypass -File tools/set-deepseek-key.ps1` 预置一次；环境变量 `STATIONMASTER_API_KEY` / `DEEPSEEK_API_KEY` 优先级更高。若返回 401/402，请在 DeepSeek 平台检查密钥或余额，站长会自动退回规则问答。

## 离线桌面版（Windows）

`packaging/` 可以把站长版打包成 Windows 桌面程序：PyInstaller 单文件夹程序 + 7zSD 自解压安装包。安装后双击桌面图标即可打开，本机启动服务并用默认浏览器打开页面；不需要安装 Python、不需要命令行。模型仿真、进料预检、酸化预警、补救推演和规则问答完全离线可用，只有 DeepSeek 问答需要联网。

- 安装位置：`%LOCALAPPDATA%\Programs\BioenergyStation`；数据、日志与 DeepSeek 配置：`%LOCALAPPDATA%\BioenergyStation`
- 构建：`powershell -ExecutionPolicy Bypass -File packaging/build_windows.ps1`（依赖 PyInstaller 与 7-Zip 的 7zr/7zSD；输出到 `农客松\发布\离线版-站长版\`）
- 产物：`生物能源试验站-站长版-Setup.exe`（安装包）、`生物能源试验站-站长版-便携版.zip`（解压即用）、`SHA256SUMS.txt`
- 离线版不包含 Julia 求解通道；参数标定/状态估计的可选依赖也未打包，点击时会提示不可用。站长、单罐、预检、预警、补救和方案对比不受影响。

## 复核公开演示的结果

`docs/records/index.json` 保存每条请求的 URL、输入快照、压缩文件名和响应原文 SHA-256。用 gzip 解压对应文件即可查看数值。时间游标上的累计量由相邻记录点梯形积分计算。初赛公开版的记录导出与静态构建脚本见 `v2.0.0-agri`。

模型、底物库及配套科研模块基于 [PyADM1ODE](https://github.com/dgaida/PyADM1ODE)、[PyADM1ODE_calibration](https://github.com/dgaida/PyADM1ODE_calibration) 和 [PyADM1ODE_estimate](https://github.com/dgaida/PyADM1ODE_estimate)。上游许可见 LICENSE。三维界面使用 Three.js，轨迹界面注明了 [HALOFLUX](https://github.com/Ryder191/haloflux) 的非商业视觉参考。参赛工作围绕进料台账、设备交互、求解轨迹观察和方案比较展开。
