#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""K12 学习卡片高亮跟读视频生成器。

把一份词表做成「整表一屏 + 读到哪条哪条放大发亮」的跟读视频。
本地生成，免费，不消耗积分，不需要 API Key。

用法：
  python make_video.py --input words.tsv --preset english --out out.mp4
  python make_video.py --input words.tsv --preset chinese --preview
"""
import argparse
import asyncio
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import wave
from functools import lru_cache

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit("缺少 Pillow，请先运行: pip install pillow")
try:
    import numpy as np
except ImportError:
    sys.exit("缺少 numpy，请先运行: pip install numpy")
try:
    import edge_tts
except ImportError:
    sys.exit("缺少 edge-tts，请先运行: pip install edge-tts")

W, H, FPS, SR = 720, 1280, 24, 44100

# ---------------------------------------------------------------- 预设
# 每个预设定义：主项/辅助项/释义的含义、朗读方式与音色
PRESETS = {
    "chinese": {
        "label_main": "语文",
        "hint_name": "拼音 / 注音",
        "meaning_name": "释义",
        "footer": "读到哪里，哪个字就放大发亮",
        "main_voice": "zh-CN-XiaoxiaoNeural",
        "main_lang": "zh",
        "meaning_voice": "zh-CN-XiaoxiaoNeural",
        "read_main": True,
        "read_meaning": True,
    },
    "english": {
        "label_main": "英语",
        "hint_name": "音标",
        "meaning_name": "中文",
        "footer": "读到哪里，哪个单词就放大发亮",
        "main_voice": "en-US-AriaNeural",
        "main_lang": "en",
        "meaning_voice": "zh-CN-XiaoxiaoNeural",
        "read_main": True,
        "read_meaning": True,
    },
    "math": {
        "label_main": "数学",
        "hint_name": "读法",
        "meaning_name": "结果",
        "footer": "读到哪里，哪条算式就放大发亮",
        "main_voice": "zh-CN-XiaoxiaoNeural",
        "main_lang": "zh",
        "meaning_voice": "zh-CN-XiaoxiaoNeural",
        "read_main": True,
        "read_meaning": True,
    },
    "poem": {
        "label_main": "古诗文",
        "hint_name": "作者 / 朝代",
        "meaning_name": "译文",
        "footer": "读到哪里，哪句诗就放大发亮",
        "main_voice": "zh-CN-YunxiNeural",
        "main_lang": "zh",
        "meaning_voice": "zh-CN-XiaoxiaoNeural",
        "read_main": True,
        "read_meaning": True,
    },
    "general": {
        "label_main": "知识点",
        "hint_name": "标注",
        "meaning_name": "说明",
        "footer": "读到哪里，哪条就放大发亮",
        "main_voice": "zh-CN-XiaoxiaoNeural",
        "main_lang": "zh",
        "meaning_voice": "zh-CN-XiaoxiaoNeural",
        "read_main": True,
        "read_meaning": True,
    },
}

COLORS = {
    "bg1": [10, 14, 34], "bg2": [30, 22, 58],
    "cyan": [150, 200, 255], "purple": [190, 160, 245],
    "green": [150, 225, 195], "gold": [255, 216, 150],
    "white": [242, 243, 252], "muted": [130, 142, 175],
    "panel": [26, 34, 64],
}


# ---------------------------------------------------------------- 字体与文本
def _font_dirs():
    if sys.platform == "win32":
        return [os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")]
    if sys.platform == "darwin":
        return ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
    return ["/usr/share/fonts/truetype", "/usr/share/fonts", "/usr/local/share/fonts"]


def find_font(names):
    for d in _font_dirs():
        for root, _dirs, files in os.walk(d):
            for name in names:
                if name in files:
                    return os.path.join(root, name)
    return None


FONT_CN = find_font(["msyh.ttc", "msyhbd.ttc", "simhei.ttf", "simsun.ttc",
                     "PingFang.ttc", "NotoSansCJK-Regular.ttc", "wqy-zenhei.ttc"])
FONT_EN = find_font(["arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"])
if not FONT_CN and not FONT_EN:
    sys.exit("未找到可用字体。Windows 请确认 C:/Windows/Fonts 存在；Linux 请安装 fonts-noto-cjk。")


def has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def pick_font(text, bold=False):
    if has_cjk(text):
        return FONT_CN or FONT_EN
    return FONT_EN or FONT_CN


@lru_cache(maxsize=1024)
def _render_text(text, size, rgb, bold):
    path = pick_font(text, bold)
    font = ImageFont.truetype(path, size)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    box = probe.textbbox((0, 0), text, font=font)
    w = max(1, box[2] - box[0] + 6)
    h = max(1, box[3] - box[1] + 6)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((3 - box[0], 3 - box[1]), text, font=font, fill=(*rgb, 255))
    return img


def paste_text(img, text, center, size, color_name, bold=False, stroke=0):
    col = COLORS.get(color_name, color_name)
    tile = _render_text(text, size, tuple(col), bold)
    x = int(center[0] - tile.width / 2)
    y = int(center[1] - tile.height / 2)
    img.paste(tile, (x, y), tile)


# ---------------------------------------------------------------- 词表
def load_cards(path):
    """读取 TSV 词表：main  hint  meaning  [speak_main]  [speak_meaning]
    以 # 开头的行是注释/元信息，忽略。"""
    cards = []
    # utf-8-sig: 兼容 Excel / 记事本另存时带 BOM 的 TSV，避免首行首列混入 \ufeff
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.rstrip("\n").rstrip("\r")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cols = [c.strip() for c in line.split("\t")]
            if len(cols) < 2:
                continue
            main = cols[0]
            hint = cols[1] if len(cols) > 1 else ""
            meaning = cols[2] if len(cols) > 2 else ""
            speak_main = cols[3] if len(cols) > 3 and cols[3] else main
            speak_meaning = cols[4] if len(cols) > 4 and cols[4] else meaning
            cards.append({
                "main": main, "hint": hint, "meaning": meaning,
                "speak_main": speak_main, "speak_meaning": speak_meaning,
            })
    if not cards:
        sys.exit(f"词表为空或格式错误: {path}")
    return cards


def clean_speak(text):
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.sub(r"[（(].*?[)）]", "", text)
    text = re.sub(r"\s*=\s*.*$", "", text)
    text = re.sub(r"[\[\]/]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def build_cues(cards, preset, lead, per_card):
    cfg = PRESETS[preset]
    cues = []
    for i, card in enumerate(cards):
        base = lead + i * per_card
        parts = []
        if cfg["read_main"]:
            parts.append({"at": round(base + 0.15, 3),
                          "text": clean_speak(card["speak_main"]),
                          "voice": cfg["main_voice"]})
        if cfg["read_meaning"] and card["speak_meaning"]:
            offset = 0.15 + (per_card * 0.5 if cfg["main_lang"] == "en" and cfg["read_main"] else 0.9)
            parts.append({"at": round(base + offset, 3),
                          "text": clean_speak(card["speak_meaning"]) + "。",
                          "voice": cfg["meaning_voice"]})
        cues.extend(parts)
    return cues


# ---------------------------------------------------------------- 画面
def make_bg():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        r = y / H
        c = tuple(int(COLORS["bg1"][i] * (1 - r) + COLORS["bg2"][i] * r) for i in range(3))
        d.line([(0, y), (W, y)], fill=c)
    return img


def make_particles(seed=7, n=55):
    rng = random.Random(seed)
    return [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.4, 1.6),
             rng.uniform(0, 6.28)) for _ in range(n)]


def fit_size(text, base, limit):
    size = base
    while size > 20:
        probe = ImageFont.truetype(pick_font(text), size)
        if probe.getlength(text) <= limit:
            return size
        size -= 2
    return size


def render_frame(ctx, t, cards, preset, title, lead, per_card, footer):
    img = ctx["bg"].copy()
    d = ImageDraw.Draw(img, "RGBA")
    for x, y, r, ph in ctx["particles"]:
        a = int(28 + 24 * math.sin(t * 0.7 + ph))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(150, 190, 255, max(0, a)))

    n = len(cards)
    idx = int((t - lead) / per_card)
    cur = idx if 0 <= idx < n else (n - 1 if t >= lead else 0)

    paste_text(img, title, (W / 2, 56), 30, "cyan", bold=True)
    paste_text(img, f"正在读  {cur + 1} / {n}", (W / 2, 100), 22, "muted")
    d = ImageDraw.Draw(img, "RGBA")

    card = cards[cur]
    d.rounded_rectangle([60, 130, W - 60, 320], radius=24,
                        fill=(*COLORS["panel"], 215), outline=(*COLORS["gold"], 255), width=3)
    main_sz = fit_size(card["main"], 82, W - 160)
    paste_text(img, card["main"], (W / 2, 180), main_sz, "gold", bold=True, stroke=1)
    if card["hint"]:
        hint_sz = fit_size(card["hint"], 34, W - 160)
        paste_text(img, card["hint"], (W / 2, 244), hint_sz, "purple")
    if card["meaning"]:
        mean_sz = fit_size(card["meaning"], 40, W - 160)
        paste_text(img, card["meaning"], (W / 2, 292), mean_sz, "white")

    # 整表列表：列数自适应；条目少时垂直居中，避免下方大片空白
    cols = max(2 if n >= 6 else 1, min(6, math.ceil(n / 20)))
    rows = math.ceil(n / cols)
    avail_h = 852.0                       # 列表可用区域：y = 348 ~ 1200
    row_h = min(34, avail_h / max(rows, 1))
    top = 348 + max(0, (avail_h - rows * row_h) / 2)
    col_w = (W - 120) / cols
    for i, c in enumerate(cards):
        col, row = divmod(i, rows)
        x = 60 + col * col_w + col_w / 2
        y = top + row * row_h + row_h / 2
        active = (i == cur)
        label = c["main"]
        if len(label) > 10:
            label = label[:9] + "."
        sz = 17 if active else 13
        if active:
            d.rounded_rectangle([x - col_w / 2 + 3, y - 11, x + col_w / 2 - 3, y + 11],
                                radius=7, fill=(*COLORS["panel"], 235),
                                outline=(*COLORS["gold"], 240), width=2)
        paste_text(img, label, (x, y), sz, "gold" if active else "muted", bold=active)

    paste_text(img, footer, (W / 2, 1244), 20, "muted")
    return img.convert("RGB")


def ffmpeg_bin(name):
    p = shutil.which(name)
    if p:
        return p
    for base in ["C:/Program Files/ffmpeg/bin", "C:/ffmpeg/bin", "/usr/bin", "/usr/local/bin"]:
        cand = os.path.join(base, name + ".exe" if sys.platform == "win32" else name)
        if os.path.isfile(cand):
            return cand
    sys.exit(f"未找到 {name}，请先安装 ffmpeg 并加入 PATH。")


def render_silent(ctx, cards, preset, title, lead, per_card, footer, out):
    cmd = [ffmpeg_bin("ffmpeg"), "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
           "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    total = int(ctx["duration"] * FPS)
    try:
        for i in range(total):
            p.stdin.write(render_frame(ctx, i / FPS, cards, preset, title,
                                       lead, per_card, footer).tobytes())
            if i % 2400 == 0:
                print(f"  渲染 {i}/{total} 帧", flush=True)
    finally:
        p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg 画面渲染失败")
    print(f"无声视频完成: {out} ({os.path.getsize(out)} bytes)", flush=True)


# ---------------------------------------------------------------- 语音与混音
def _cue_key(cue):
    """缓存键包含音色与文本：同一目录换词表重跑时不会误用上一次的语音。"""
    raw = f'{cue["voice"]}|{cue["text"]}'.encode("utf-8")
    return hashlib.md5(raw).hexdigest()[:12]


async def synth_all(cues, tmp, concurrency=4):
    sem = asyncio.Semaphore(concurrency)
    paths = [os.path.join(tmp, f"cue_{i:03d}_{_cue_key(c)}.mp3")
             for i, c in enumerate(cues)]

    async def one(i):
        p = paths[i]
        if os.path.isfile(p) and os.path.getsize(p) > 800:
            return p
        for attempt in range(5):
            async with sem:
                try:
                    await edge_tts.Communicate(cues[i]["text"], cues[i]["voice"],
                                               rate="-8%").save(p)
                    if os.path.isfile(p) and os.path.getsize(p) > 800:
                        return p
                except Exception as e:
                    if attempt == 4:
                        print(f"  语音 {i} 失败: {type(e).__name__}", flush=True)
            await asyncio.sleep(0.5 * (attempt + 1))
        return None

    return await asyncio.gather(*[one(i) for i in range(len(cues))]), paths


def decode(path):
    cmd = [ffmpeg_bin("ffmpeg"), "-v", "error", "-i", path,
           "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "1", "-ar", str(SR), "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    return np.frombuffer(raw, dtype="<f4").astype(np.float64)


def soft_bgm(duration):
    t = np.arange(int(duration * SR)) / SR
    # 极简柔和三音和弦垫，避免版权与外链
    wave_ = (np.sin(2 * np.pi * 220 * t) + np.sin(2 * np.pi * 277.18 * t) * 0.6
             + np.sin(2 * np.pi * 329.63 * t) * 0.4)
    env = 0.5 + 0.5 * np.sin(2 * np.pi * 0.08 * t)
    return wave_ * env * 0.012


def mix_audio(cues, paths, duration, tmp, out_wav, bgm_on):
    n = int(duration * SR)
    track = np.zeros(n, dtype=np.float64)
    for i, cue in enumerate(cues):
        if paths[i] is None or not os.path.isfile(paths[i]):
            continue
        audio = decode(paths[i])
        start = float(cue["at"])
        nxt = float(cues[i + 1]["at"]) if i + 1 < len(cues) else duration
        budget = max(0.2, nxt - start - 0.1)
        actual = len(audio) / SR
        if actual > budget:
            idx = np.arange(len(audio)) * (actual / budget)
            audio = np.interp(idx, np.arange(len(audio)), audio)
        s0 = int(start * SR)
        s1 = min(n, s0 + len(audio))
        track[s0:s1] += audio[:s1 - s0]
        if i % 100 == 0:
            print(f"  混音 {i}/{len(cues)}", flush=True)
    mixed = track + (soft_bgm(duration) if bgm_on else 0)
    mixed = np.tanh(mixed * 1.05) * 0.95
    pcm = (np.clip(mixed, -1, 1) * 32767).astype("<i2")
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"音轨完成: {out_wav}", flush=True)


def mux(silent, wav, out, duration):
    cmd = [ffmpeg_bin("ffmpeg"), "-y", "-i", silent, "-i", wav,
           "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
           "-t", str(duration), "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:])
        raise RuntimeError("音视频合成失败")
    print(f"成片: {out} ({os.path.getsize(out)} bytes)", flush=True)


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser(description="K12 学习卡片高亮跟读视频生成器")
    ap.add_argument("--input", required=True, help="词表 TSV 文件")
    ap.add_argument("--preset", default="general", choices=PRESETS.keys(), help="科目预设")
    ap.add_argument("--title", default="", help="视频标题")
    ap.add_argument("--out", default="output.mp4", help="输出视频路径")
    ap.add_argument("--per-card", type=float, default=3.0, help="每张卡片停留秒数")
    ap.add_argument("--lead", type=float, default=1.0, help="开头留白秒数")
    ap.add_argument("--tail", type=float, default=1.0, help="结尾留白秒数")
    ap.add_argument("--no-bgm", action="store_true", help="关闭背景音乐")
    ap.add_argument("--preview", action="store_true", help="只渲染预览帧，不做语音与成片")
    args = ap.parse_args()

    cards = load_cards(args.input)
    cfg = PRESETS[args.preset]
    title = args.title or f"{cfg['label_main']} · {len(cards)} 条"
    footer = cfg["footer"]
    duration = args.lead + len(cards) * args.per_card + args.tail
    cues = build_cues(cards, args.preset, args.lead, args.per_card)
    print(f"词表 {len(cards)} 条，时长 {duration:.0f}s，语音 {len(cues)} 段，预设 {args.preset}", flush=True)

    out_dir = os.path.dirname(os.path.abspath(args.out)) or "."
    os.makedirs(out_dir, exist_ok=True)
    tmp = os.path.join(out_dir, "_k12_tmp")
    os.makedirs(tmp, exist_ok=True)
    ctx = {"bg": make_bg(), "particles": make_particles(), "duration": duration}

    if args.preview:
        pdir = os.path.join(out_dir, "_preview")
        os.makedirs(pdir, exist_ok=True)
        marks = [args.lead + i * args.per_card + 0.5 for i in
                 [0, len(cards) // 3, 2 * len(cards) // 3, len(cards) - 1]]
        for t in marks:
            render_frame(ctx, t, cards, args.preset, title, args.lead,
                         args.per_card, footer).save(os.path.join(pdir, f"t{int(t):04d}.png"))
        print(f"预览帧已保存到 {pdir}", flush=True)
        return

    silent = os.path.join(tmp, "silent.mp4")
    render_silent(ctx, cards, args.preset, title, args.lead, args.per_card, footer, silent)

    results, paths = asyncio.run(synth_all(cues, tmp))
    paths = [p if r else None for p, r in zip(paths, results)]
    print(f"语音合成完成，失败 {sum(p is None for p in paths)} 段", flush=True)

    wav = os.path.join(tmp, "mixed.wav")
    mix_audio(cues, paths, duration, tmp, wav, not args.no_bgm)
    mux(silent, wav, args.out, duration)

    report = {
        "title": title, "preset": args.preset, "cards": len(cards),
        "duration": round(duration, 2), "voice_segments": len(cues),
        "output": os.path.abspath(args.out),
    }
    with open(os.path.join(out_dir, "build_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("完成报告:", json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
