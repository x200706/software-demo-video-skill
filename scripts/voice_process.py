"""Replace a demo video's soundtrack with a human voice recording.

Steps: align the first spoken word to the video -> optionally splice in re-recorded takes ->
high-pass + FFT denoise -> remove breaths / mic bumps between phrases (voice-band gate + pitch check)
-> even out and raise loudness -> mux into the video -> optionally swap the video embedded in a .pptx.

Usage (PowerShell):
  python voice_process.py --video demo.mp4 --voice "錄製 (23).m4a" --out demo_voice.mp4 `
      [--align-to 0.8] [--replace "22.84-31.40=錄製 (27).m4a"] [--mute "116.7-118.2"] [--lufs -14] `
      [--pptx deck.pptx] [--workdir voice_work]

  --align-to   video time (s) where the first spoken word should land. Default: first narration start in
               rec.json next to the video (if present), else 0.8.
  --replace    "START-END=take.m4a": silence START..END (video time) and drop the take's speech in at the
               first speech onset of the old line. Repeatable.
  --mute       "START-END": extra span to silence. Repeatable.
  --pptx       swap the embedded .mp4 in this deck (the one identical to --video, or the only one).
Requires ffmpeg on PATH and numpy.
"""
import argparse, hashlib, json, os, shutil, subprocess, wave, zipfile
import numpy as np

SR = 48000


def run(*args):
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *args], check=True)


def load(path, workdir, name):
    out = os.path.join(workdir, name + '.wav')
    run('-i', path, '-ac', '1', '-ar', str(SR), out)
    w = wave.open(out)
    return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def save(path, a):
    w = wave.open(path, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def frame_db(a, hop=0.01, win=0.02):
    h, n = int(hop * SR), int(win * SR)
    k = max(0, (len(a) - n) // h)
    return np.array([10 * np.log10(np.mean(a[i * h:i * h + n] ** 2) + 1e-12) for i in range(k)])


def speech_onset(a, th=-35, hold=0.2):
    """First time the level stays above th dBFS for `hold` seconds (skips clicks at the start)."""
    db = frame_db(a); need = int(hold / 0.01)
    above = db > th
    for i in range(len(above) - need):
        if above[i:i + need].mean() > 0.8:
            while i > 0 and db[max(0, i - 15):i].max() > th - 15:   # back up to the soft first syllable
                i -= 1
            return i * 0.01
    return 0.0


def speech_span(a):
    db = frame_db(a); idx = np.where(db > -35)[0]
    return (idx[0] * 0.01, idx[-1] * 0.01 + 0.02) if len(idx) else (0, len(a) / SR)


def analyse(a):
    """Per 10 ms frame: voice-band (300-7500 Hz) level, low-band (<250 Hz) level, voiced (has pitch 75-400 Hz)."""
    hop, N = int(0.01 * SR), 1024
    n = (len(a) - N) // hop
    fr = np.fft.rfftfreq(N, 1 / SR); band = (fr >= 300) & (fr <= 7500); low = fr < 250
    win = np.hanning(N); lo_lag, hi_lag = int(SR / 400), int(SR / 75)
    bdb = np.empty(n); ldb = np.empty(n); voiced = np.zeros(n, bool)
    for i in range(n):
        x = a[i * hop:i * hop + N]
        S = np.abs(np.fft.rfft(x * win)) ** 2 / N
        bdb[i] = 10 * np.log10(S[band].sum() / N + 1e-12); ldb[i] = 10 * np.log10(S[low].sum() / N + 1e-12)
        if bdb[i] > -45:
            y = x - x.mean(); ac = np.correlate(y, y, 'full')[N - 1:]
            voiced[i] = ac[0] > 0 and ac[lo_lag:hi_lag].max() / ac[0] > 0.45
    return bdb, ldb, voiced


def runs(mask, max_gap=0):
    out = []; i = 0; n = len(mask)
    while i < n:
        if mask[i]:
            j = i + 1; k = i + 1; gap = 0
            while k < n and gap <= max_gap:
                if mask[k]: j = k + 1; gap = 0
                else: gap += 1
                k += 1
            out.append((i, j)); i = k
        else:
            i += 1
    return out


def build_mask(bdb, voiced, mute_spans):
    """Keep voice-band activity (+120 ms before / 200 ms after); drop unvoiced chunks (breath, bumps) and mute spans."""
    n = len(bdb)
    speech = bdb > -42
    for i, j in runs(speech):                       # blips < 50 ms
        if j - i < 5: speech[i:j] = False
    noises = []
    for i, j in runs(speech, max_gap=30):           # isolated chunks (>= 300 ms from other speech)
        if voiced[i:j].mean() < 0.3 and (j - i) < 200:  # mostly unpitched -> breath / bump
            speech[i:j] = False; noises.append((i / 100, j / 100))
    for s, e in mute_spans:
        speech[int(s * 100):int(e * 100)] = False
    keep = speech.copy()
    for k in np.where(speech)[0]:
        keep[max(0, k - 12):k + 20] = True
    for s, e in mute_spans + noises:
        keep[int(s * 100):int(e * 100)] = False
    return speech, keep, noises


def phrase_spread(x, speech):
    lv = [10 * np.log10(np.mean(x[i * 480:j * 480] ** 2) + 1e-12) for i, j in runs(speech, max_gap=25) if j - i > 50]
    lv = np.array(lv)
    return (lv.mean(), lv.max() - lv.min()) if len(lv) else (0, 0)


def swap_pptx_video(pptx, old_video, new_video):
    new = open(new_video, 'rb').read(); old_md5 = hashlib.md5(open(old_video, 'rb').read()).hexdigest()
    z = zipfile.ZipFile(pptx)
    mp4s = [i.filename for i in z.infolist() if i.filename.lower().endswith('.mp4')]
    target = [f for f in mp4s if hashlib.md5(z.read(f)).hexdigest() == old_md5] or (mp4s if len(mp4s) == 1 else [])
    if not target:
        z.close(); raise SystemExit(f'no matching embedded video in {pptx}: {mp4s}')
    shutil.copy(pptx, pptx + '.bak')
    tmp = pptx + '.tmp'
    with zipfile.ZipFile(tmp, 'w') as out:
        for info in z.infolist():
            data = new if info.filename in target else z.read(info.filename)
            out.writestr(info, data, compress_type=zipfile.ZIP_STORED if info.filename in target else info.compress_type)
    z.close(); os.replace(tmp, pptx)
    print(f'pptx: replaced {target} (backup {pptx}.bak)')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True); ap.add_argument('--voice', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--align-to', type=float); ap.add_argument('--replace', action='append', default=[])
    ap.add_argument('--mute', action='append', default=[]); ap.add_argument('--lufs', type=float, default=-14)
    ap.add_argument('--pptx'); ap.add_argument('--workdir', default='voice_work')
    a = ap.parse_args()
    os.makedirs(a.workdir, exist_ok=True)

    align = a.align_to
    if align is None:
        rj = os.path.join(os.path.dirname(os.path.abspath(a.video)), 'rec.json')
        if os.path.exists(rj):
            r = json.load(open(rj)); align = r['timeline'][0][1] - r['T0']
        else:
            align = 0.8
    vdur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', a.video],
                                capture_output=True, text=True).stdout)

    raw = load(a.voice, a.workdir, 'raw')
    onset = speech_onset(raw); shift = onset - align
    print(f'first word at {onset:.2f}s in the recording -> placed at {align:.2f}s (shift {shift:+.2f}s)')
    track = raw[int(shift * SR):] if shift >= 0 else np.concatenate([np.zeros(int(-shift * SR), np.float32), raw])
    track = np.concatenate([track, np.zeros(max(0, int(vdur * SR) - len(track)), np.float32)])[:int(vdur * SR)].copy()

    for k, spec in enumerate(a.replace):
        span, take = spec.split('=', 1); s, e = map(float, span.split('-'))
        old_on = s + speech_onset(track[int(s * SR):int(e * SR)])
        t = load(take, a.workdir, f'take{k}'); ts, te = speech_span(t)
        clip = t[max(0, int((ts - 0.05) * SR)):int((te + 0.05) * SR)].copy()
        f = int(0.03 * SR); clip[:f] *= np.linspace(0, 1, f); clip[-f:] *= np.linspace(1, 0, f)
        track[int(s * SR):int(e * SR)] = 0
        st = int(old_on * SR); end = min(st + len(clip), int(e * SR))
        track[st:end] = clip[:end - st]
        note = '' if st + len(clip) <= int(e * SR) else '  (take longer than the span: its end was cut, widen the span)'
        print(f'replace {s:.2f}-{e:.2f}s with {os.path.basename(take)} ({len(clip) / SR:.2f}s at {old_on:.2f}s){note}')

    spliced = os.path.join(a.workdir, 'spliced.wav'); save(spliced, track)
    proc = os.path.join(a.workdir, 'proc.wav'); lev = os.path.join(a.workdir, 'leveled.wav')
    run('-i', spliced, '-af', 'highpass=f=90,afftdn=nf=-35,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000', '-ac', '1', proc)
    run('-i', spliced, '-af', f'highpass=f=90,afftdn=nf=-35,dynaudnorm=f=300:g=11:p=0.9:m=8:r=0.5,'
        f'acompressor=threshold=-20dB:ratio=3:attack=10:release=150:makeup=2,loudnorm=I={a.lufs}:TP=-1:LRA=6,aresample=48000',
        '-ac', '1', lev)
    w = wave.open(proc); P = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    w = wave.open(lev); L = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    m = min(len(P), len(L)); P, L = P[:m], L[:m]

    bdb, ldb, voiced = analyse(P)
    mutes = [tuple(map(float, x.split('-'))) for x in a.mute]
    speech, keep, noises = build_mask(bdb, voiced, mutes)
    hop = int(0.01 * SR)
    g = np.repeat(keep.astype(np.float32), hop); g = np.concatenate([g, np.zeros(m - len(g), np.float32)])
    r = int(0.015 * SR); g = np.convolve(g, np.ones(r) / r, 'same')
    out = L * g
    gaps = [(i / 100, j / 100) for i, j in runs(~keep) if max(ldb[i:j].max(), bdb[i:j].max()) > -50]
    print(f'silenced {len(gaps)} noisy gaps between phrases; unvoiced noises removed: '
          + (', '.join(f'{s:.2f}-{e:.2f}s' for s, e in noises) or 'none'))
    b_mean, b_spread = phrase_spread(P * g, speech); a_mean, a_spread = phrase_spread(out, speech)
    print(f'phrase loudness spread {b_spread:.1f} dB -> {a_spread:.1f} dB (mean {b_mean:.1f} -> {a_mean:.1f} dB)')
    final = os.path.join(a.workdir, 'final.wav'); save(final, out)

    run('-i', a.video, '-i', final, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', 'apad', '-c:a', 'aac', '-b:a', '192k',
        '-shortest', '-movflags', '+faststart', a.out)
    print('video:', a.out)
    if a.pptx:
        swap_pptx_video(a.pptx, a.video, a.out)


if __name__ == '__main__':
    main()
