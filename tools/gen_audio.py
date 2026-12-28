"""Sintetiza todo o áudio do jogo (original, sem amostras de terceiros).

    python3 tools/gen_audio.py

Os laços são periódicos por construção (eventos dão a volta e os filtros são
aplicados no domínio da frequência), por isso não há estalo na emenda. O ponto
de laço vai gravado no próprio WAV (bloco "smpl"). A música sai em OGG (ffmpeg).
"""
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parents[1] / "assets" / "audio"
RNG = np.random.default_rng(20261228)


def write_wav(path, data, loop=False):
    data = np.asarray(data, dtype=np.float64)
    channels = 1 if data.ndim == 1 else data.shape[1]
    pcm = (np.clip(data, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
    frames = data.shape[0]
    fmt = struct.pack("<HHIIHH", 1, channels, SR, SR * channels * 2, channels * 2, 16)
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(pcm)) + pcm
    if loop:
        smpl = struct.pack("<9I", 0, 0, int(1e9 / SR), 60, 0, 0, 0, 1, 0)
        smpl += struct.pack("<6I", 0, 0, 0, frames - 1, 0, 0)
        chunks += b"smpl" + struct.pack("<I", len(smpl)) + smpl
    path.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks)


def normalize(x, peak):
    return x * (peak / max(1e-9, np.abs(x).max()))


def shaped(x, response):
    """Filtro circular: multiplica o espectro pela resposta (em função de Hz)."""
    spectrum = np.fft.rfft(x, axis=0)
    freq = np.fft.rfftfreq(x.shape[0], 1.0 / SR)
    gain = response(freq)
    if x.ndim == 2:
        gain = gain[:, None]
    return np.fft.irfft(spectrum * gain, n=x.shape[0], axis=0)


def lowpass(cut, order=2):
    return lambda f: 1.0 / np.sqrt(1.0 + (f / cut) ** (2 * order))


def highpass(cut, order=2):
    return lambda f: 1.0 - 1.0 / np.sqrt(1.0 + (np.maximum(f, 1e-6) / cut) ** (2 * order))


def peak(center, width):
    return lambda f: 1.0 / (1.0 + ((f - center) / width) ** 2)


def chain(*parts):
    def response(f):
        g = np.ones_like(f)
        for part in parts:
            g = g * part(f)
        return g
    return response


def band(lo, hi):
    return chain(highpass(lo), lowpass(hi))


def noise(n):
    return RNG.standard_normal(n)


def add_wrapped(target, start, piece):
    idx = (np.arange(len(piece)) + int(start)) % len(target)
    np.add.at(target, idx, piece)


def periodic_lfo(n, cycles, phase=0.0):
    return np.sin(2 * np.pi * cycles * np.arange(n) / n + phase)


# ---------------------------------------------------------------- motor

def engine(rpm, seconds, brightness):
    rev_hz = rpm / 60.0
    cycles = max(1, round(seconds * rev_hz / 2))          # ciclos de 2 voltas
    n = int(round(cycles * 2 / rev_hz * SR))
    events = cycles * 8                                    # 8 explosões por ciclo (V8)
    spacing = n / events
    pattern = np.array([1.0, 0.70, 0.90, 0.76, 0.97, 0.68, 0.84, 0.80])  # virabrequim cruzado
    pulses = np.zeros(n)
    tail = int(SR * min(0.05, 2.6 / (rev_hz * 4)))
    t = np.arange(tail) / SR
    for k in range(events):
        amp = pattern[k % 8] * (1.0 + 0.09 * RNG.standard_normal())
        f0 = 95.0 * (1.0 + 0.06 * RNG.standard_normal()) + rpm * 0.012
        body = np.sin(2 * np.pi * f0 * t) * np.exp(-t * (2.2 / t[-1]))
        crack = noise(tail) * np.exp(-t * (9.0 / t[-1])) * brightness
        add_wrapped(pulses, k * spacing + RNG.normal(0, spacing * 0.02), amp * (body + 0.55 * crack))
    # meias ordens do virabrequim: o "borbulhar" grave
    time = np.arange(n)
    drone = np.zeros(n)
    for order in range(1, 17):
        freq_cycles = cycles * order                       # inteiro => periódico
        level = (1.0 if order % 8 == 0 else 0.55 if order % 4 == 0 else 0.25) / order ** 0.6
        drone += level * np.sin(2 * np.pi * freq_cycles * time / n + RNG.uniform(0, 2 * np.pi))
    x = normalize(pulses, 1.0) + 0.45 * normalize(drone, 1.0)
    x += 0.10 * brightness * shaped(noise(n), band(600, 5200)) * (1.0 + 0.6 * periodic_lfo(n, events // 2))
    exhaust = lambda f: (lowpass(1800 + 4200 * brightness, 2)(f) * highpass(38, 3)(f)
                         * (1.0 + 2.2 * peak(115, 45)(f) + 1.5 * peak(390, 120)(f) + 1.1 * peak(1150, 320)(f)))
    x = shaped(x, exhaust)
    x = np.tanh(normalize(x, 1.0) * 2.1)                   # saturação do escapamento
    x = shaped(x, chain(highpass(35, 2), lowpass(9000, 2)))
    return normalize(x, 0.72)


# ---------------------------------------------------------------- pneus, vento, nitro

def skid():
    n = SR * 2
    hiss = shaped(noise(n), band(1400, 5500))
    tones = np.zeros(n)
    for hz, level in ((910, 1.0), (1180, 0.7), (1720, 0.45)):
        wobble = 0.010 * periodic_lfo(n, 11 + int(hz) % 5, RNG.uniform(0, 6)) + 0.004 * shaped(noise(n), lowpass(25)) * 8
        phase = np.cumsum(2 * np.pi * hz * (1.0 + wobble) / SR)
        phase += (np.round(phase[-1] / (2 * np.pi)) * 2 * np.pi - phase[-1]) * np.arange(n) / n  # fecha o ciclo
        tones += level * np.sin(phase)
    tones *= 0.75 + 0.25 * periodic_lfo(n, 23)
    return normalize(normalize(tones, 1.0) * 0.55 + normalize(hiss, 1.0) * 0.75, 0.6)


def gravel():
    n = SR * 2
    x = 0.18 * shaped(noise(n), band(200, 1800))
    for _ in range(520):
        length = int(RNG.uniform(0.002, 0.012) * SR)
        click = noise(length) * np.exp(-np.linspace(0, 6, length))
        add_wrapped(x, RNG.integers(n), click * RNG.uniform(0.15, 1.0) ** 2 * 2.0)
    return normalize(shaped(x, band(250, 4200)), 0.7)


def water():
    n = SR * 2
    x = shaped(noise(n), band(1500, 8000)) * (0.8 + 0.2 * periodic_lfo(n, 7) * periodic_lfo(n, 3, 1.0))
    return normalize(x, 0.55)


def wind():
    n = SR * 4
    low = shaped(noise(n), chain(highpass(70), lowpass(520, 2)))
    air = shaped(noise(n), band(900, 2600))
    gust = 0.72 + 0.18 * periodic_lfo(n, 3) + 0.10 * periodic_lfo(n, 7, 2.0)
    return normalize((normalize(low, 1.0) + 0.22 * normalize(air, 1.0)) * gust, 0.6)


def nitro():
    n = SR * 2
    jet = shaped(noise(n), chain(highpass(250), lowpass(3800), lambda f: 1.0 + 3.0 * peak(900, 250)(f)))
    rumble = shaped(noise(n), band(35, 160))
    flutter = 0.85 + 0.15 * periodic_lfo(n, 46)
    return normalize((normalize(jet, 1.0) + 0.8 * normalize(rumble, 1.0)) * flutter, 0.68)


def nitro_start():
    n = int(SR * 0.7)
    t = np.linspace(0, 1, n)
    sweep = np.zeros(n)
    for i, (lo, hi) in enumerate(((200, 700), (500, 1600), (1100, 3600))):
        layer = shaped(noise(n), band(lo, hi))
        sweep += normalize(layer, 1.0) * np.exp(-((t - 0.18 - i * 0.16) / 0.18) ** 2)
    boom = np.sin(2 * np.pi * np.cumsum(np.linspace(95, 45, n)) / SR) * np.exp(-t * 6)
    return normalize(sweep + 1.4 * boom, 0.8) * np.minimum(1.0, (1 - t) * 6)


def impact(variant):
    n = int(SR * 0.6)
    t = np.arange(n) / SR
    thud = np.sin(2 * np.pi * np.cumsum(70 + 60 * np.exp(-t * 30) + variant * 6) / SR) * np.exp(-t * 11)
    crash = shaped(noise(n), band(150, 3200 + variant * 700)) * np.exp(-t * 18)
    metal = np.zeros(n)
    for hz in RNG.uniform(380, 2600, 7):
        metal += np.sin(2 * np.pi * hz * t + RNG.uniform(0, 6)) * np.exp(-t * RNG.uniform(9, 22))
    x = normalize(thud, 1.0) + 0.8 * normalize(crash, 1.0) + 0.35 * normalize(metal, 1.0)
    fade = np.minimum(1.0, np.arange(n) / (0.001 * SR)) * np.minimum(1.0, (n - np.arange(n)) / (0.05 * SR))
    return normalize(np.tanh(x * 1.3), 0.82) * fade


# ---------------------------------------------------------------- interface

def tone(hz, seconds, decay=8.0, harmonics=((1, 1.0), (2, 0.25), (3, 0.1))):
    t = np.arange(int(SR * seconds)) / SR
    x = sum(a * np.sin(2 * np.pi * hz * k * t) for k, a in harmonics)
    env = np.minimum(1.0, t / 0.004) * np.exp(-t * decay) * np.minimum(1.0, (seconds - t) / 0.01)
    return x * env


def sequence(notes, step, length, decay):
    total = np.zeros(int(SR * (step * (len(notes) - 1) + length)))
    for i, hz in enumerate(notes):
        piece = tone(hz, length, decay)
        start = int(SR * step * i)
        total[start:start + len(piece)] += piece
    return total


def interface():
    click = tone(1250, 0.05, 70.0)
    click[:90] += noise(90) * 0.25
    return {
        "ui_click": normalize(click, 0.45),
        "beep": normalize(tone(660, 0.22, 10.0), 0.6),
        "go": normalize(tone(990, 0.6, 4.0, ((1, 1.0), (2, 0.4), (3, 0.2))), 0.7),
        "record": normalize(sequence([523.25, 659.25, 783.99, 1046.5], 0.09, 0.45, 6.0), 0.6),
    }


# ---------------------------------------------------------------- música

def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def saw(hz, t, partials=14):
    x = np.zeros_like(t)
    for k in range(1, partials + 1):
        if hz * k > 9000:
            break
        x += np.sin(2 * np.pi * hz * k * t) / k
    return x


def voice(hz, seconds, kind, attack, release, detune=0.0):
    n = int(SR * (seconds + release))
    t = np.arange(n) / SR
    if kind == "pad":
        x = saw(hz * (1 - detune), t, 10) + saw(hz * (1 + detune), t, 10)
    elif kind == "bass":
        x = saw(hz, t, 9) + 1.3 * np.sin(2 * np.pi * hz * t)
        x *= 0.45 + 0.55 * np.exp(-t * 9)
    elif kind == "pluck":
        x = (np.sin(2 * np.pi * hz * t) + 0.5 * np.sin(4 * np.pi * hz * t) * np.exp(-t * 18)
             + 0.25 * np.sin(6 * np.pi * hz * t) * np.exp(-t * 26)) * np.exp(-t * 9)
    else:  # solo
        vib = 1.0 + 0.004 * np.sin(2 * np.pi * 5.4 * t) * np.clip((t - 0.15) * 4, 0, 1)
        phase = 2 * np.pi * np.cumsum(hz * vib) / SR
        x = np.sin(phase) + 0.45 * np.sin(2 * phase) + 0.25 * np.sin(3 * phase) + 0.12 * np.sin(5 * phase)
    env = np.minimum(1.0, t / attack) * np.clip((seconds + release - t) / release, 0, 1)
    return x * env


def music():
    bpm = 118.0
    beat = 60.0 / bpm
    bars = 16
    n = int(round(SR * beat * 4 * bars))
    at = lambda bar, b: int(round(SR * beat * (bar * 4 + b)))
    stems = {name: np.zeros((n, 2)) for name in ("drums", "bass", "pad", "pluck", "lead")}

    def put(name, start, x, pan=0.0, gain=1.0):
        left = np.cos((pan + 1) * np.pi / 4) * np.sqrt(2)
        right = np.sin((pan + 1) * np.pi / 4) * np.sqrt(2)
        add_wrapped(stems[name][:, 0], start, x * gain * left)
        add_wrapped(stems[name][:, 1], start, x * gain * right)

    t_kick = np.arange(int(SR * 0.32)) / SR
    kick = np.sin(2 * np.pi * np.cumsum(46 + 120 * np.exp(-t_kick * 34)) / SR) * np.exp(-t_kick * 11)
    clap_n = int(SR * 0.22)
    t_clap = np.arange(clap_n) / SR
    clap_env = np.exp(-t_clap * 24)
    for d in (0.0, 0.011, 0.023):
        clap_env += 0.7 * np.where(t_clap > d, np.exp(-(t_clap - d) * 120), 0)
    clap = normalize(shaped(noise(clap_n) * clap_env, band(800, 6000)), 1.0)
    hat_n = int(SR * 0.09)
    hat = normalize(shaped(noise(hat_n), highpass(7000, 3)) * np.exp(-np.arange(hat_n) / SR * 55), 1.0)

    # Lá menor: Am - F - C - G, um acorde por compasso
    chords = [(45, (57, 60, 64)), (41, (57, 60, 65)), (48, (55, 60, 64)), (43, (55, 59, 62))]
    for bar in range(bars):
        root, notes = chords[bar % 4]
        for b in range(4):
            put("drums", at(bar, b), kick, gain=0.95)
            put("drums", at(bar, b + 0.5), hat, pan=0.25, gain=0.30)
            put("drums", at(bar, b + 0.75), hat, pan=-0.25, gain=0.13)
        for b in (1, 3):
            put("drums", at(bar, b), clap, gain=0.50)
        if bar % 8 == 7:  # virada
            for i in range(4):
                put("drums", at(bar, 3 + i / 4), clap, pan=(i - 1.5) / 4, gain=0.20 + 0.08 * i)
        for i in range(8):
            octave = 12 if i in (3, 6) else 0
            put("bass", at(bar, i / 2), voice(midi(root - 12 + octave), beat * 0.42, "bass", 0.004, 0.05), gain=0.55)
        for j, note in enumerate(notes):
            put("pad", at(bar, 0), voice(midi(note), beat * 3.8, "pad", 0.25, 0.5, 0.004), pan=(j - 1) * 0.5, gain=0.16)
        if bar >= 4:
            order = [0, 1, 2, 1, 3, 2, 1, 2]
            scale = list(notes) + [notes[0] + 12]
            for i in range(16):
                put("pluck", at(bar, i / 4), voice(midi(scale[order[i % 8]] + 12), beat * 0.2, "pluck", 0.002, 0.12),
                    pan=0.5 if i % 2 else -0.5, gain=0.20 if i % 4 == 0 else 0.13)

    # melodia original nos compassos 9-16 (tempo em batidas, duração, nota)
    phrase = [(0, 1.5, 76), (1.5, 0.5, 74), (2, 1, 72), (3, 1, 69),
              (4, 1.5, 72), (5.5, 0.5, 74), (6, 2, 72),
              (8, 1, 67), (9, 0.5, 72), (9.5, 1.5, 76), (11, 1, 74),
              (12, 1.5, 74), (13.5, 0.5, 71), (14, 2, 67)]
    for repeat in range(2):
        for start, length, note in phrase:
            up = 12 if repeat == 1 and start >= 12 else 0
            x = voice(midi(note + up), beat * length * 0.92, "lead", 0.012, 0.18)
            put("lead", at(8 + repeat * 4, start), x, pan=0.1, gain=0.21)
            put("lead", at(8 + repeat * 4, start + 0.75), x, pan=-0.6, gain=0.055)  # eco

    duck = np.ones(n)  # o bumbo "abre espaço" no baixo e no acorde
    dip_t = np.arange(int(SR * beat)) / SR
    dip = 1.0 - 0.55 * np.exp(-dip_t * 9)
    for i in range(bars * 4):
        a = at(0, i)
        duck[a:a + len(dip)] = dip[: max(0, min(len(dip), n - a))]
    mix = (shaped(stems["drums"], chain(highpass(32), lowpass(13000)))
           + shaped(stems["bass"], lowpass(900, 2)) * duck[:, None]
           + shaped(stems["pad"], band(180, 2600)) * duck[:, None]
           + shaped(stems["pluck"], band(300, 6500))
           + shaped(stems["lead"], band(250, 5200)))
    mix = np.tanh(normalize(mix, 1.0) * 1.5)
    return normalize(mix, 0.82)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    loops = {
        "engine_low": engine(1800, 2.0, 0.25),
        "engine_mid": engine(4000, 1.6, 0.55),
        "engine_high": engine(6500, 1.4, 0.90),
        "skid": skid(), "gravel": gravel(), "water": water(), "wind": wind(), "nitro": nitro(),
    }
    shots = {"nitro_start": nitro_start()}
    shots.update({f"impact_{i + 1}": impact(i) for i in range(3)})
    shots.update(interface())
    for name, data in loops.items():
        write_wav(OUT / f"{name}.wav", data, loop=True)
    for name, data in shots.items():
        write_wav(OUT / f"{name}.wav", data)
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "music.wav"
        write_wav(raw, music())
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-c:a", "libvorbis", "-q:a", "4",
                        str(OUT / "music.ogg")], check=True)
    for path in sorted(OUT.glob("*.[wo][ag][vg]")):
        print(f"{path.name:18s} {path.stat().st_size / 1024:8.0f} KB")


if __name__ == "__main__":
    main()
