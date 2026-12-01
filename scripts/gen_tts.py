"""Synthesize every narration line in lines.py to tts/<key>.wav and write tts/dur.json.
Usage: python gen_tts.py [--voice Yating|Zhiwei|Hanhan] [--rate 1.08]   (run in the work dir)"""
import argparse, json, os, subprocess, sys, wave

sys.path.insert(0, os.getcwd())
from lines import LINES  # noqa: E402  [(key, spoken, subtitle_or_None), ...]

ap = argparse.ArgumentParser()
ap.add_argument('--voice', default='Yating'); ap.add_argument('--rate', default='1.08')
ap.add_argument('--only', nargs='*', help='regenerate only these keys')
a = ap.parse_args()
ps1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tts.ps1')
os.makedirs('tts', exist_ok=True)
dur = json.load(open('tts/dur.json')) if os.path.exists('tts/dur.json') else {}
for k, spoken, _ in LINES:
    if a.only and k not in a.only:
        continue
    out = os.path.abspath(os.path.join('tts', k + '.wav'))
    subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps1, '-text', spoken,
                    '-out', out, '-voice', a.voice, '-rate', a.rate], check=True)
    with wave.open(out) as w:
        dur[k] = w.getnframes() / w.getframerate()
dur = {k: dur[k] for k, _, _ in LINES if k in dur}
json.dump(dur, open('tts/dur.json', 'w'), indent=1)
print({k: round(v, 1) for k, v in dur.items()}, 'total', round(sum(dur.values()), 1), 's')
