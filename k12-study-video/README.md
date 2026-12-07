# k12-study-video · 快速上手

把一份词表做成**竖屏跟读视频**：整份词表一屏全部列出，读到哪条，那条就放大变成金色高亮，上方大字卡同步显示「主内容 + 音标/拼音/读法 + 释义」，语音逐条朗读。

面向中小学生，**语文、数学、英语、古诗文，以及其他学科都能用**。完全本地生成，免费、不消耗积分、不需要 API Key 或账号。

## 一、电脑要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10+ / macOS / Linux |
| CPU / 显卡 | 任意双核以上；**不需要显卡** |
| 内存 | 4GB 以上（10 分钟以上长视频建议 8GB） |
| 硬盘 | 预留 2GB 以上 |
| 网络 | 生成语音时需联网（微软 Edge 免费语音），画面与合成本机完成 |

## 二、三步安装

1. 安装 **Python 3.10+**（安装时勾选 Add Python to PATH）
2. 安装依赖：`pip install pillow numpy edge-tts`
3. 安装 **ffmpeg** 并加入 PATH（Windows 下载 https://www.gyan.dev/ffmpeg/builds/ ，macOS `brew install ffmpeg`，Linux `sudo apt install ffmpeg`）

验证：`python --version`、`ffmpeg -version` 都有输出即可。中文字体 Windows/macOS 自带，Linux 装 `fonts-noto-cjk`。

## 三、30 秒试跑

把本文件夹整个解压到 `~/.workbuddy/skills/`（或任意目录），在本文件夹内执行：

```
python scripts/make_video.py --input assets/template_english.tsv --preset english --preview
```

`_preview/` 下出现几张 PNG 就说明画面链路正常。确认排版后正式出片：

```
python scripts/make_video.py --input assets/template_english.tsv --preset english --title "三年级英语" --out out.mp4
```

## 四、换成自己的词表

复制 `assets/` 下对应模板，用 Tab 分隔，每行三条：

```
主内容<TAB>辅助标注<TAB>释义
moon	/muːn/	月亮
天	tiān	天空
一一得一	yī yī dé yī	1×1=1
```

- 以 `#` 开头的行是注释，自动跳过。
- 可选第 4、5 列指定「朗读文本」（显示与朗读不同时用，如 `1/2` 读作「二分之一」）。
- 预设：`english` / `chinese` / `poem` / `math` / `general`，科学、历史、地理等学科用 `general` 即可。
- 常用参数：`--per-card 3.0` 每条秒数、`--title` 标题、`--no-bgm` 关背景垫音、`--preview` 只出预览图。
- 超过 250 条建议分集，每集 100~120 条效果最好。

完整说明见 `references/setup.md`（配置与排错）和 `references/data-format.md`（格式与预设）。

## 五、成本与边界

- 语音用微软 Edge 免费在线神经语音（edge-tts）：不限量、不计费、不需要 Key；**需要联网**，并非纯离线。
- 画面、混音、视频合成全在本机完成，**不消耗平台积分**、不需要 GPU。
- 输出 720×1280 竖屏 H.264 + AAC MP4，纯文字卡片，无插画素材（这正是零成本的原因）。
- 脚本内置 5 次重试，个别语音失败会留静音填充，不影响整体时长。

## 六、文件清单

```
SKILL.md                      技能说明与工作流
README.md                     本文件
scripts/make_video.py         自包含生成脚本（渲染 + 语音 + 混音 + 合成）
references/setup.md           电脑配置、安装步骤、常见问题
references/data-format.md     词表五列格式、预设、参数、音色对照
assets/template_english.tsv   英语模板
assets/template_chinese.tsv   语文识字模板
assets/template_math.tsv      数学模板
assets/template_poem.tsv      古诗文模板
```
