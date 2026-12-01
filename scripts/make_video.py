"""Compose rec.json frames + tts/*.wav + subtitles (from lines.py) into an mp4. Run in the work dir.
Usage: python make_video.py out.mp4"""
import json, wave, subprocess, sys, os
import numpy as np
sys.path.insert(0, os.getcwd())
from lines import LINES

OUT = sys.argv[1] if len(sys.argv) > 1 else 'demo.mp4'
rec = json.load(open('rec.json'))
T0, T1, frames = rec['T0'], rec['T1'], rec['frames']
start = dict(rec['timeline'])
sub = {k: (s or sp) for k, sp, s in LINES}

# ---- video: variable-duration frames -> concat list
with open('frames.txt', 'w', encoding='utf-8') as f:
    times = [max(t - T0, 0) for t, _ in frames]
    times[0] = 0.0
    for i, (t, fn) in enumerate(frames):
        nxt = times[i + 1] if i + 1 < len(frames) else T1 - T0
        f.write(f"file '{fn.replace(os.sep, '/')}'\nduration {max(nxt - times[i], 0.001):.4f}\n")
    f.write(f"file '{frames[-1][1].replace(os.sep, '/')}'\n")

# ---- audio: place each clip at its start time
sr = None; total = T1 - T0 + 1
mix = None
for k, _, _ in LINES:
    if k not in start:          # line not reached in this recording
        continue
    with wave.open(f'tts/{k}.wav') as w:
        sr = sr or w.getframerate(); ch = w.getnchannels()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
        if ch > 1: a = a.reshape(-1, ch).mean(axis=1)
    if mix is None: mix = np.zeros(int(total * sr), np.float32)
    o = int((start[k] - T0) * sr); mix[o:o + len(a)] += a[:len(mix) - o]
with wave.open('narration.wav', 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(np.clip(mix, -32768, 32767).astype(np.int16).tobytes())

# ---- subtitles (ASS)
dur = json.load(open('tts/dur.json'))
def ts(x):
    h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"
ass = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1920", "PlayResY: 1080", "",
       "[V4+ Styles]",
       "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
       "Style: Sub,Microsoft JhengHei,46,&H00FFFFFF,&H00FFFFFF,&H80202020,&H99202020,1,0,0,0,100,100,0,0,3,14,0,2,80,80,70,1",
       "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
keys = [k for k, _, _ in LINES if k in start]
for i, k in enumerate(keys):
    s = start[k] - T0; e = s + dur[k] + 0.25
    if i + 1 < len(keys): e = min(e, start[keys[i + 1]] - T0 - 0.02)
    ass.append(f"Dialogue: 0,{ts(s)},{ts(e)},Sub,,0,0,0,,{sub[k]}")
open('subs.ass', 'w', encoding='utf-8-sig').write('\n'.join(ass) + '\n')

cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', 'frames.txt', '-i', 'narration.wav',
       '-vf', "fps=30,scale=1920:1080,format=yuv420p,ass=subs.ass:fontsdir=C\\\\:/Windows/Fonts",
       '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-c:a', 'aac', '-b:a', '160k', '-shortest',
       '-movflags', '+faststart', OUT]
subprocess.run(cmd, check=True)
print('ok', OUT, round(T1 - T0, 1), 's')
