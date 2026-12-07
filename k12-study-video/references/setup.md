# 环境配置说明

本 Skill 完全本地生成，**不消耗积分、不需要任何 API Key 或账号**。只需一台普通电脑。

## 一、电脑最低配置

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10+ / macOS / Linux 均可 |
| CPU | 任意双核以上（不需要显卡、不需要 GPU） |
| 内存 | 4GB 以上；10 分钟以上长视频建议 8GB |
| 硬盘 | 预留 2GB 以上（视频渲染临时文件） |
| 网络 | 生成语音时需联网（edge-tts 连接微软免费语音服务）；画面与视频合成本机完成 |

> 说明：语音由微软 Edge 的免费在线语音服务合成（edge-tts），无需注册、不计费、**不消耗 WorkBuddy 积分**。画面渲染、语音混流、视频合成全部在本机完成，不需要 GPU。
>
> 边界提醒：edge-tts 是联网服务而非纯离线引擎，若微软调整免费策略，语音环节可能受影响；届时只需替换脚本里 `PRESETS` 的 voice 字段或换用其他本地 TTS，画面与视频链路不受影响。

## 二、安装步骤

### 1. 安装 Python 3.10 或更高版本
到 https://www.python.org/downloads/ 下载安装，安装时勾选 "Add Python to PATH"。

验证：打开命令行输入 `python --version`，显示版本号即可。

### 2. 安装 Python 依赖
在命令行执行：

```
pip install pillow numpy edge-tts
```

### 3. 安装 ffmpeg
- Windows：到 https://www.gyan.dev/ffmpeg/builds/ 下载 `ffmpeg-release-essentials.zip`，解压后把 `bin` 目录加入系统 PATH。
- macOS：`brew install ffmpeg`
- Linux：`sudo apt install ffmpeg`

验证：命令行输入 `ffmpeg -version`，有版本输出即可。

### 4. 中文字体
- Windows / macOS：系统自带，无需处理。
- Linux：`sudo apt install fonts-noto-cjk`

## 三、验证环境是否就绪

在本 Skill 目录执行：

```
python scripts/make_video.py --input assets/template_english.tsv --preset english --preview
```

若 `_preview/` 下生成了 PNG 预览图，说明画面渲染链路正常。

## 四、常见问题

| 问题 | 解决 |
|---|---|
| 提示缺少 Pillow / numpy / edge-tts | 重新执行第 2 步安装命令 |
| 提示未找到 ffmpeg | 确认 ffmpeg 已加入 PATH，重开命令行窗口 |
| 提示未找到字体 | Linux 安装 fonts-noto-cjk；Windows 确认 C:/Windows/Fonts 存在 |
| 语音合成报网络错 | 检查网络；脚本自带 5 次重试，个别失败会留静音填充 |
| 中文显示为方框 | 安装中文字体，或换系统自带字体的环境 |
| 长视频（10 分钟以上）渲染慢或内存吃紧 | 词表拆成多集，每集 100~120 条；加 `--no-bgm` 减少运算；内存建议 8GB |
