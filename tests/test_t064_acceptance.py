"""T-064 Tester acceptance tests: burst goals get [onset - 20, onset + 10]; roar/board goals unchanged."""
import importlib.util, inspect, json, re, subprocess, sys
from pathlib import Path
import numpy as np, pytest
from sportscut.events import scoreboard as sb
from sportscut.models import Segment as S

ROOT, REASON = Path(__file__).resolve().parents[1], "audio peak z=7.1; voiced burst +8.3 dB"
DECISIONS = (ROOT / "docs/superpowers/DECISIONS.md").read_text(encoding="utf-8").splitlines()
CLIP = re.compile(r"(\d\d):(\d\d)–(\d\d):(\d\d)")
CUT, PLAYER = "T-064 (R-010): R-010 real-footage cut after T-064 (IMG_3314)", "## Theo dõi cầu thủ: xuất video tổng hợp (player)"
def burst(n=2317, at=587, seg=(582, 594)):
    r = np.zeros(n); r[at] = 10.0
    return r, S(seg[0], seg[1], 7.1, REASON, "goal", 0.3)
one = lambda marker: (lambda ls: ls[0] if len(ls) == 1 else pytest.fail(f"{len(ls)} lines with {marker!r}"))([l for l in DECISIONS if marker in l])
def test_ac1_constant_and_comment():
    assert (sb.GOAL_BURST_BEFORE, sb.GOAL_BEFORE, sb.GOAL_AFTER) == (20.0, 12.0, 10.0)
    (line,) = [l for l in inspect.getsource(sb).splitlines() if l.startswith("GOAL_BURST_BEFORE")]
    assert "8 s" in line and "IMG_3314" in line
def test_ac2_real_onset_window():
    r, g = burst()
    assert (out := sb.shape_goals([g], r, 2316.74)) == [S(567.0, 597.0, 7.1, REASON, "goal", 0.3)] and out[0].end - out[0].start == 30.0
def test_ac3_roar_board_and_runless_unchanged():
    r = np.zeros(2317); r[580:588] = 10.0
    for conf in (0.4, 0.9):
        assert [(s.start, s.end) for s in sb.shape_goals([S(582, 594, 5.0, "r", "goal", conf)], r, 2316.74)] == [(568.0, 590.0)]
    board, short, (_, g) = S(582, 594, 5.0, "b", "goal", 0.6), S(582, 594, 5.0, "s", "goal", 0.4), burst()
    assert sb.shape_goals([board], r, 2316.74) == [board] and sb.shape_goals([short], burst(at=580)[0], 2316.74) == [short]
    assert sb.shape_goals([g], np.zeros(2317), 2316.74) == [g] and sb.shape_goals([], np.zeros(0), 0.0) == []  # no run
def test_ac4_clamps_and_ratio():
    r, g = burst()
    assert [(s.start, s.end) for s in sb.shape_goals([g], r, 2316.74, max_len=15)] == [(577.0, 592.0)]
    r, g = burst(n=200, at=5, seg=(2, 12))
    assert [(s.start, s.end) for s in sb.shape_goals([g], r, 200)] == [(0.0, 30.0)]
    r, g = burst(at=2310, seg=(2305, 2316))
    (s,) = sb.shape_goals([g], r, 2316.74)
    assert s.end == 2316.74 and s.end - s.start == pytest.approx(30.0)
def test_ac5_merge_and_drop_covered():
    (r, g), covered, kept = burst(), S(570, 582, 3.0, "c"), S(600, 612, 2.0, "k")
    out = sb.shape_goals([kept, g, covered], r, 2316.74)
    assert out == [S(567.0, 597.0, 7.1, REASON, "goal", 0.3), kept] and out == sorted(out, key=lambda s: s.start)
@pytest.mark.parametrize("kind,build", [("broadcast", "eval"), ("phone", "eval_phone")])
def test_ac6_synthetic_evals_byte_identical(require_ffmpeg, tmp_path, kind, build):
    spec = importlib.util.spec_from_file_location(f"t064_{build}", ROOT / f"tests/fixtures/{build}/build.py")
    spec.loader.exec_module(m := importlib.util.module_from_spec(spec)); m.build_all(tmp_path)
    run = subprocess.run([sys.executable, "-m", "sportscut", "eval", str(tmp_path), "--json"], cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert all(one(f"{t} (R-010): {kind} eval after {t}").endswith(": " + run.stdout.strip()) for t in ("T-063", "T-064"))
def test_ac7_ac8_real_lines():
    if "STOP:" not in (real := one("T-064 (R-010): IMG_3314 real eval after T-064")):
        assert (rep := json.loads(real[real.index("{"):])) and (rep["per_event"]["goal"]["precision"], rep["per_event"]["goal"]["recall"], rep["goal_coverage"]) == (1.0, 1.0, 1.0) and rep["f1"] >= 0.16
    assert CLIP.findall(cut := one(CUT)) == [("09", "27", "09", "57")] and "conf 0.3" in cut and "voiced burst" in cut
    assert float(re.search(r"90-min scaled ([\d.]+) s", cut).group(1)) < 600
def test_ac9_readme():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    sec = text[text.index("### Kết quả đo video quay điện thoại (R-010)"):text.index(PLAYER)]
    after = sec.split("Kết quả sau T-059:\n\n```json\n", 1)[1].split("\n```", 1)[1]
    ((p63,), (p64,)) = [[p for p in after.split("\n\n") if p.strip().startswith(f"Từ T-06{k},")] for k in (3, 4)]
    assert all(w in p64 for w in ("20 s", "10 s", "8 s")) and not CLIP.findall(p64) and "12 s trước tiếng hô" not in p63
    assert CLIP.findall(after) == CLIP.findall(one(CUT)) == [("09", "27", "09", "57")]
    (real,) = [l for l in after.splitlines() if l.startswith("Kết quả trên video thật của PO (IMG_3314):")]
    assert "goal_coverage 1,0" in real and "Kết quả sau T-0" not in after and "Baseline đo trong T-055:" not in after
    base = subprocess.run(["git", "show", "ac101cb:README.md"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert text.startswith(base[:base.rindex("```", 0, base.index(PLAYER)) + 3])
def test_ac10_spec_lines():
    lines = lambda p: [l for l in (ROOT / "docs/superpowers/specs" / p).read_text(encoding="utf-8").splitlines() if l.strip()]
    t058, t063 = lines("2026-11-28-t-058-cut-each-goal-as-one-clip-design.md"), lines("2026-11-29-t-063-t-063-retune-the-roar-only-design.md")
    assert t058[-1].startswith("Updated by T-064:") and "GOAL_BURST_BEFORE" in t058[-1] and "CONF_BURST" in t058[-1]
    assert len([l for l in t058 if l.startswith("Updated by T-063:")]) == 1
    assert t063[-1].startswith("Updated by T-064:") and "GOAL_BURST_BEFORE" in t063[-1] and "20" in t063[-1]
    assert "" == subprocess.run(["git", "diff", "--name-only", "d240c01", "--", "docs/superpowers/specs/2026-11-23-t-013-tag-goals-from-scoreboard-region-changes-design.md",
                           "sportscut/diagnose.py", "tests/fixtures"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
