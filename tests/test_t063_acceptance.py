"""T-063 Tester acceptance tests: a short voiced burst far above the match p95 is a goal when no roar exists."""
import importlib.util, inspect, json, re, shutil, subprocess, sys, wave
from pathlib import Path
import numpy as np, pytest
from sportscut import detect
from sportscut.events import scoreboard as sb
from sportscut.models import Segment as S

ROOT, SR = Path(__file__).resolve().parents[1], 16000
DECISIONS = (ROOT / "docs/superpowers/DECISIONS.md").read_text(encoding="utf-8").splitlines()
PHONE_H, PLAYER = "### Kết quả đo video quay điện thoại (R-010)", "## Theo dõi cầu thủ: xuất video tổng hợp (player)"
def tone(n, spans, hz=1000.0):  # n s of zeros with an amp-0.1 sine over each [a, b)
    x, t = np.zeros(n * SR, np.float32), np.arange(n * SR) / SR
    for a, b in spans:
        x[a * SR:b * SR] = 0.1 * np.sin(2 * np.pi * hz * t[a * SR:b * SR])
    return x
def spike(base, n=200, **at):
    r = np.full(n, base, dtype=float)
    for k, v in at.items(): r[int(k[1:])] = v
    return r
ev = lambda r, seg, samples: [s.event for s in sb.match_goals([seg], r, None, len(r), samples=samples)]
SEG = S(95, 107, 6.0, "p")
def test_ac1_constants_and_signature():
    assert (sb.BURST_DB, sb.CONF_BURST, sb.ROAR_DB, sb.ROAR_SEC, sb.VOICE_SHARE) == (7.8, 0.3, 6.0, 6, 0.5)
    assert (sb.VOICE_LOW, sb.VOICE_HIGH, sb.GOAL_BEFORE, sb.GOAL_AFTER) == (300.0, 3000.0, 12.0, 10.0)
    sig = inspect.signature(sb.match_goals)
    assert list(sig.parameters) == ["segments", "residual", "changes", "duration", "min_len", "max_len", "samples"]
    assert (p := sig.parameters["samples"]).kind is inspect.Parameter.KEYWORD_ONLY and p.default is None
def test_ac2_voiced_vs_rumble_and_empty():
    r, v = spike(0.0, i100=10.0), tone(200, [(100, 101)])
    assert sb.match_goals([SEG], r, None, 200, samples=v) == [S(95, 107, 6.0, "p; voiced burst +10.0 dB", "goal", 0.3)]
    assert sb.match_goals([SEG], r, None, 200, samples=tone(200, [(100, 101)], 100.0)) == [SEG]
    assert sb.match_goals([], r, None, 200, samples=v) == []
    assert sb.match_goals([SEG], np.zeros(0), None, 200, samples=v) == [SEG]
    assert sb.match_goals([SEG], np.zeros(200), None, 200, samples=np.zeros(200 * SR, np.float32)) == [SEG]  # silent
def test_ac3_inclusive_p95_relative_and_real_values():
    v = tone(200, [(100, 101)])
    for base, peak, want in ((0.0, 7.8, "goal"), (0.0, 7.79, "other"), (4.0, 11.7, "other"), (4.0, 11.9, "goal")):
        assert ev(spike(base, i100=peak), SEG, v) == [want], (base, peak)
    r, v = spike(4.87, n=2317, i600=13.14, i1200=12.2), tone(2317, [(600, 601), (1200, 1201)])
    goal, near = S(595, 607, 7.05, "g"), S(1195, 1207, 6.55, "n")
    out = sb.match_goals([near, goal], r, None, 2317, samples=v)
    assert [(s.start, s.event, s.event_confidence) for s in out] == [(595, "goal", 0.3), (1195, "other", near.event_confidence)]
    assert out[0].reason == "g; voiced burst +8.3 dB" and out[1] == near
def test_ac4_off_when_match_has_a_roar():
    r, v = spike(0.0, i100=10.0), tone(200, [(18, 30), (100, 101)])
    r[20:26] = 10.0
    out = sb.match_goals([S(18, 30, 5.0, "r"), SEG], r, None, 200, samples=v)
    assert out == [S(18, 30, 5.0, "r; sustained roar 6s", "goal", 0.4), SEG]
def test_ac5_voice_share_calls_and_old_paths(monkeypatch):
    r, v = spike(0.0, i100=10.0), tone(200, [(100, 101)])
    monkeypatch.setattr(sb, "voice_share", lambda *a: pytest.fail("voice_share called"))
    assert sb.match_goals([SEG], r, None, 200) == [SEG]
    assert sb.match_goals([SEG], r, [100.0], 200, samples=v) == sb.match_goals([SEG], r, [100.0], 200)
    assert ev(spike(-5.0, i100=4.0), SEG, v) == ["other"]  # +9 dB over p95 but below ROAR_DB: no call
    calls = []
    monkeypatch.setattr(sb, "voice_share", lambda s, l, rr: calls.append((s, l, rr)) or 0.9)
    r = spike(0.0, i100=10.0, i101=9.0, i150=7.0, i15=12.0, i60=7.79)
    segs = [S(145, 157, 4.0, "q"), SEG, S(10, 20, 1.0, "s", "save", 0.6), S(55, 65, 2.0, "m")]
    snapshot = list(segs)
    out = sb.match_goals(segs, r, None, 200, samples=v)
    assert segs == snapshot and len(out) == 4 and out == sorted(out, key=lambda s: (s.start, s.end))
    assert len(calls) == 1 and calls[0][0] is v and calls[0][1:] == (100, 102)
    assert [s.event for s in out] == ["save", "other", "goal", "other"] and out[3] == segs[0]
def test_ac6_shape_burst_and_unchanged_short_roar():
    r = spike(0.0, i100=10.0)
    burst = S(95, 107, 6.0, "p; voiced burst +10.0 dB", "goal", 0.3)
    assert sb.shape_goals([burst], r, 200) == [S(80.0, 110.0, 6.0, burst.reason, "goal", 0.3)]
    quiet = S(95, 107, 6.0, "x", "goal", 0.3)
    assert sb.shape_goals([quiet], spike(0.0), 200) == [quiet]  # no run: not reshaped
    r[30:35] = 10.0
    short, board = S(28, 40, 5.0, "r", "goal", 0.4), S(150, 170, 3.0, "b", "goal", 0.6)
    assert sb.shape_goals([short, board], r, 200) == [short, board]
def _wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
def _band(rng, n, lo, hi):
    spec, f = np.fft.rfft(rng.standard_normal(n)), np.fft.rfftfreq(n, 1 / SR)
    spec[(f < lo) | (f > hi)] = 0
    return (x := np.fft.irfft(spec, n)) / x.std()
def test_ac7_players_only_clip(require_ffmpeg, tmp_path):
    rng, n = np.random.default_rng(63), 180 * SR
    x = 0.02 * _band(rng, n, 300, 3000)
    for (a, b), db, lo, hi in (((90, 92), 16, 300, 3000), ((40, 43), 6, 300, 3000), ((140, 142), 16, 30, 300)):
        x[a * SR:b * SR] = 0.02 * 10 ** (db / 20) * _band(rng, (b - a) * SR, lo, hi)
    _wav(wav := tmp_path / "a.wav", x); v = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "color=black:s=160x120:r=5:d=180", "-i", str(wav),
                    "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", str(v)], check=True, capture_output=True)
    goals = [s for s in sb.tag_goals(v, detect.find_highlights(v, top=None)) if s.event == "goal"]
    assert len(goals) == 1, goals
    assert (g := goals[0]).event_confidence == 0.3 and "voiced burst +" in g.reason and g.start <= 80 and g.end >= 92 and g.start <= 90
    assert not [s for s in goals if any(s.start < b and a < s.end for a, b in ((40, 43), (140, 142)))]
@pytest.mark.parametrize("kind,build", [("broadcast", "eval"), ("phone", "eval_phone")])
def test_ac8_synthetic_gates_unchanged(require_ffmpeg, tmp_path, kind, build):
    spec = importlib.util.spec_from_file_location(f"t063_{build}", ROOT / f"tests/fixtures/{build}/build.py")
    spec.loader.exec_module(m := importlib.util.module_from_spec(spec))
    m.build_all(tmp_path)
    run = subprocess.run([sys.executable, "-m", "sportscut", "eval", str(tmp_path), "--json"], cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    line = run.stdout.strip()
    (old,) = [l for l in DECISIONS if f"T-059 (R-010): {kind} eval after T-059" in l]
    (new,) = [l for l in DECISIONS if f"T-063 (R-010): {kind} eval after T-063" in l]
    assert old.endswith(": " + line) and new.endswith(": " + line)
CLIP = re.compile(r"(\d\d):(\d\d)–(\d\d):(\d\d)")
def _cut_line():
    (line,) = [l for l in DECISIONS if "T-063 (R-010): R-010 real-footage cut after T-063 (IMG_3314)" in l]
    return line
def test_ac9_ac10_real_lines():
    (real,) = [l for l in DECISIONS if "T-063 (R-010): IMG_3314 real eval after T-063" in l]
    if "STOP:" in real:
        assert sb.BURST_DB == 7.8
    else:
        rep = json.loads(real[real.index("{"):])
        assert rep["per_event"]["goal"]["precision"] >= 0.8 and rep["per_event"]["goal"]["recall"] >= 0.9 and rep["f1"] >= 0.16
    line = _cut_line()
    clips = sorted((int(a) * 60 + int(b), int(c) * 60 + int(d)) for a, b, c, d in CLIP.findall(line))
    assert clips and all(s < e for s, e in clips) and all(e1 <= s2 for (_, e1), (s2, _) in zip(clips, clips[1:]))
    assert float(re.search(r"90-min scaled ([\d.]+) s", line).group(1)) < 600
def test_ac11_readme_block():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text[text.index(PHONE_H):text.index(PLAYER)]
    after = section.split("Kết quả sau T-059:\n\n```json\n", 1)[1].split("\n```", 1)[1]
    paras = [p for p in after.split("\n\n") if p.strip().startswith("Từ T-063,")]
    assert len(paras) == 1 and all(w in paras[0] for w in ("7,8 dB", "p95", "300–3000 Hz", "tạm thời"))
    (real,) = [l for l in after.splitlines() if l.startswith("Kết quả trên video thật của PO (IMG_3314):")]
    assert CLIP.findall(after) == CLIP.findall([l for l in DECISIONS if "R-010 real-footage cut after T-0" in l][-1])
    assert all(w in after for w in ("labels.csv", "start,end,type", "python -m sportscut eval data/eval --json"))
    assert "Kết quả sau T-0" not in after and "Baseline đo trong T-055:" not in after
@pytest.mark.skipif(shutil.which("git") is None, reason="git is required on PATH")
def test_ac11_earlier_readme_blocks_byte_unchanged():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    base = subprocess.run(["git", "show", "ac101cb:README.md"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert text.startswith(base[:base.rindex("```", 0, base.index(PLAYER)) + 3])  # up to the T-059 JSON block
def test_ac12_spec_lines():
    t013 = (ROOT / "docs/superpowers/specs/2026-11-23-t-013-tag-goals-from-scoreboard-region-changes-design.md").read_text(encoding="utf-8").rstrip("\n").splitlines()
    (i,) = [k for k, l in enumerate(t013) if l.startswith("Updated by T-063:")]
    assert all(w in t013[i] for w in ("BURST_DB 7.8", "p95", "CONF_BURST 0.3", "voiced burst", "no sustained roar"))
    assert t013[i + 1].startswith("Updated by T-059:") and t013[i + 2].startswith("Updated by T-057:")
    assert [l[:18] for l in t013[-3:]] == ["Updated by T-057: ", "Updated by T-058: ", "Updated by T-055: "]
    t058 = [l for l in (ROOT / "docs/superpowers/specs/2026-11-28-t-058-cut-each-goal-as-one-clip-design.md").read_text(encoding="utf-8").splitlines() if l.strip()]
    (t63,) = [l for l in t058 if l.startswith("Updated by T-063:")]
    assert "CONF_BURST" in t63 and "shape_goals" in t63
