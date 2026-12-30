#!/usr/bin/env python3
"""Say what a game's log tells: how fast it ran, where it was slow and why, what went wrong.
  srw-log.py <log>...          logs of srw-*/srwz-display ([perf], [slow], [slow:draw], [store] lines)
  srw-log.py --selftest
Several slow lines in a row with the same cause are one stretch. Older logs without [slow] lines work too:
the cause is worked out from the counters then."""
import collections
import re
import statistics
import sys

NUM = re.compile(r'([a-zA-Z0-9/]+)=(-?[0-9]+(?:\.[0-9]+)?)')
WHY = {
    "gpu": "그래픽 칩이 못 따라감 (칠하는 넓이가 큼)",
    "draw-thread": "그리기 명령을 만드는 스레드가 꽉 참",
    "readback": "그림을 GPU에서 되읽음",
    "shader": "셰이더를 새로 만듦 (처음 한 번)",
    "game": "게임 코드가 느림",
    "display": "화면에 내보내는 때를 놓침",
    "game-rate": "게임이 새 그림을 덜 만듦 (원래 그런 장면일 수 있음)",
}
BAD = ("[crash]", "missing-target", "FATAL", "[ps2xIOP:error]", "unmapped", "[watchdog]")


def cause(p):
    get = lambda k: p.get(k, 0.0)
    if get("gpuwait") >= 10: return "gpu"
    if get("readback") > 4 * (get("presents") + 1): return "readback"
    if get("progs") >= 1: return "shader"
    if get("gsbusy") >= 85: return "draw-thread"
    if get("vblank/s") < 58: return "game"
    if get("host") < 59: return "display"
    return "game-rate"


def read(lines):
    perf, draws, bad, clocks = [], collections.defaultdict(list), collections.Counter(), []
    head, picture, ended = [], None, False
    for line in lines:
        # Older builds print a whole [crash] report when a thread of the game simply comes to its end.
        if "[ee:thread-end]" in line:
            ended = True
            continue
        if ended and line.startswith("[crash]"):
            continue
        ended = False
        if line.startswith("[perf]"):
            p = {k: float(v) for k, v in NUM.findall(line)}
            p["why"] = cause(p)
            perf.append(p)
        elif line.startswith("[slow]") and perf:
            m = re.search(r"why=(\S+)", line)
            perf[-1]["why"] = m[1] if m else perf[-1]["why"]
            m = re.search(r"game=(\S*)", line)
            perf[-1]["game"] = m[1] if m else ""
        elif line.startswith("[slow:picture]"):
            picture = line[14:].strip()
        elif line.startswith("[slow:draw]") and picture:
            draws[picture].append(line[11:].strip())
        elif line.startswith("chosen:") or "display build=" in line:
            head.append(line.strip())
        elif "[overlay] clock" in line:
            clocks.append(line.strip())
        elif any(b in line for b in BAD) and not line.startswith("[crash]   "):
            bad[line.strip()[:110]] += 1
    return head, perf, draws, bad, clocks


def report(name, lines, out=print):
    head, perf, draws, bad, clocks = read(lines)
    out(f"== {name}")
    for h in head:
        out("  " + h)
    play = [p for p in perf if p.get("t", 0) > 6]
    if not play:
        out("  속도 기록 없음")
        return
    fps = [p["fps"] for p in play]
    out(f"  {play[-1]['t']:.0f}초, fps 중앙값 {statistics.median(fps):.0f}, 57 이상 {100 * sum(f >= 57 for f in fps) / len(fps):.0f}%, 30 미만 {sum(f < 30 for f in fps) * 2}초")
    out(f"  화면이 밀린 구간(한 장이 25ms 넘음) {100 * sum(p.get('worst', 0) > 25 for p in play) / len(play):.0f}%, "
        f"소리 늘임 {sum(p.get('stretched', 0) > 0 for p in play) * 2}초, 소리 끊김 {sum(p.get('silent', 0) > 0 for p in play) * 2}초, "
        f"최고 {max(p.get('tempC', 0) for p in play):.0f}도")
    runs = []
    for p in play:
        if p["fps"] >= 55:
            continue
        if runs and runs[-1]["why"] == p["why"] and p["t"] - runs[-1]["end"] < 4.5:
            r = runs[-1]
            r["end"], r["fps"] = p["t"], min(r["fps"], p["fps"])
        else:
            runs.append({"why": p["why"], "start": p["t"], "end": p["t"], "fps": p["fps"], "p": p})
    runs.sort(key=lambda r: (r["fps"] - 55) * (r["end"] - r["start"] + 2))
    out(f"  느린 구간 {len(runs)}개, 손해가 큰 것부터:")
    for r in runs[:8]:
        p = r["p"]
        out(f"   {r['start']:.0f}~{r['end']:.0f}초 tick {p.get('tick', 0):.0f}: 최저 {r['fps']:.0f}fps, {WHY.get(r['why'], r['why'])}"
            f" [그리기 {p.get('gsbusy', 0):.0f}% GPU대기 {p.get('gpuwait', 0):.0f}% 그리기수 {p.get('draws/s', 0) / max(p['fps'], 1):.0f}/장"
            f" 되읽기 {p.get('readback', 0):.0f} {p.get('cpuMHz', 0):.0f}MHz{' 코드 ' + p['game'] if p.get('game') else ''}]")
    for picture, kinds in list(draws.items())[:6]:
        out("  그림 구성 " + picture)
        for k in kinds:
            out("     " + k)
    if bad:
        out("  오류:")
        for line, n in bad.most_common(8):
            out(f"   {n}번 {line}")


def selftest():
    a = "[perf] t=%ds tick=%d fps=%s vblank/s=60.0 host=%s worst=%s gs=gpu gsbusy=%d%% stretched=0%% silent=0%% draws/s=600 readback=%d progs=0 presents=60 gpuwait=%d%% cpuMHz=1608 tempC=60"
    log = [a % (8, 480, "60.0", "60.0", "16.9ms", 40, 0, 0), a % (10, 600, "15.0", "15.0", "80.0ms", 100, 0, 62),
           "[slow] tick=600 why=gpu late=20 game=0x1234:50%", "[slow:picture] tick=600 draws=3 fill=40.0 screens, 1 kinds", "[slow:draw] fill=40.0 draws=3 rt0",
           a % (12, 720, "16.0", "16.0", "80.0ms", 100, 0, 60), a % (14, 840, "50.0", "50.0", "33.0ms", 40, 900, 0), "[ee:thread-end] thread 2", "[crash] fine", "x", "[crash] boom"]
    text = []
    report("selftest", log, text.append)
    text = "\n".join(text)
    for want in ("10~12초", "최저 15fps", WHY["gpu"], WHY["readback"], "0x1234:50%", "rt0", "boom", "느린 구간 2개"):
        assert want in text, (want, text)
    assert "fine" not in text
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    else:
        for path in sys.argv[1:]:
            report(path.split("/")[-1], open(path, errors="replace").read().splitlines())
