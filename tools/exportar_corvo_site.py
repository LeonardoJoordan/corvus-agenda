"""Grava os movimentos do corvo para a página leobelisario.com/CorvusAgenda.

A página desenha o corvo em vetor (assets/js/corvo.js, tradução de agenda/paperkit/crow/art.py) e
toca estes trechos, tirados do motor do programa. Mudou um movimento ou o desenho, rode de novo:

    .venv/bin/python tools/exportar_corvo_site.py <pasta do site>/CorvusAgenda/assets/js/corvo-dados.js

Tudo olhando para a direita e com os pés em (0, 0); a página espelha e estica o que precisar.
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agenda.paperkit.crow import motion, moves  # noqa: E402

SKIP = 3                                         # 120 passos por segundo → 40 quadros
CHANNELS = {                                     # canal → casas decimais
    "hx": 1, "hy": 1, "fx": 1, "fy": 1, "chao": 0, "pitch": 1, "spin": 1, "head": 1, "front": 0, "squash": 2,
    "yaw": 1, "px": 2, "py": 2, "beak": 1, "ext": 2, "th1": 1, "th2": 1, "fold": 2, "tail": 1, "lid": 2,
    "wide": 2, "neck": 1, "kick": 2, "leg": 2, "shadow": 2, "f0": 1, "f1": 1, "f2": 1, "f3": 1, "anger": 2,
    "size": 3, "fade": 2}


def values(s):
    return (*s.H, *s.foot, int(s.ground), s.pitch, s.spin, s.head, int(s.front), s.squash, s.yaw, *s.pupil, s.beak,
            s.ext, s.th1, s.th2, s.fold, s.tail, s.lid, s.wide, s.neck, s.kick, s.leg, s.shadow, *s.feet, s.anger,
            s.size, s.fade)


def record(make, mood=.3, seed=7):
    c = motion.Crow((0, 0), 0, random.Random(seed))
    c.mood = mood
    rows = []
    for _ in c.stand(.05):
        pass
    c.events.clear()
    t0 = c.t
    for i, _ in enumerate(make(c)):
        if i % SKIP == 0:
            rows.append(values(c.state()))
    rows.append(values(c.state()))
    out = {"n": len(rows), "marcas": [[n, round(t - t0, 3)] for n, t in c.events], "c": {}}
    for k, (name, places) in enumerate(CHANNELS.items()):
        col = [round(float(r[k]), places) for r in rows]
        col = [int(v) if v == int(v) else v for v in col]
        out["c"][name] = col[0] if len(set(col)) == 1 else col
    return out


def main(target):
    clips = {}
    for far in (140, 320, 620):
        for up in (-230, 0, 230):
            clips[f"voa.{far}.{up}"] = record(lambda c: moves.fly_to(c, (far, up), reach=560))
    clips["foge.200"] = record(lambda c: moves.fly_to(c, (200, 0), hurry=2, reach=620))
    clips["chega"] = record(lambda c: moves.arrive(c, (-560, -330), (0, 0)))
    clips["vai"] = record(lambda c: moves.leave(c, (620, -520)))
    clips["bica"] = record(moves.pecks)
    clips["bica.bravo"] = record(moves.pecks, mood=.9)
    clips["martela"] = record(moves.knock)
    clips["festa"] = record(moves.celebrate)
    clips["festa.mortal"] = record(moves.flips)
    clips["vira"] = record(lambda c: c.hop((0, 0), 180, 8, prep=.06, wing=.2))
    clips["pulinhos.frente"] = record(lambda c: moves.little_hops(c, 1, 2, 18))
    clips["pulinhos.tras"] = record(lambda c: moves.little_hops(c, -1, 2, 18))
    seen = []
    for seed in range(200):                      # gestos de espera, todos diferentes e no mesmo lugar
        r = record(lambda c: moves.idle(c, random.Random(seed)), mood=.0 if seed % 3 else .7, seed=seed)
        last = r["c"]["yaw"]
        if isinstance(last, list) or any(abs(r["n"] - n) < 3 for n in seen):
            continue
        seen.append(r["n"])
        clips[f"espera.{len(seen)}"] = r
        if len(seen) == 9:
            break
    data = {"fps": motion.FS // SKIP, "clipes": clips}
    text = ("/* Gerado por tools/exportar_corvo_site.py, do Corvus Agenda: os movimentos do corvo, tirados do motor "
            "do programa (GPL-3.0-only). */\nwindow.CORVO_DADOS=" + json.dumps(data, separators=(",", ":")) + ";\n")
    Path(target).write_text(text, encoding="utf-8")
    print(f"{len(clips)} movimentos, {len(text) // 1024} KB")
    for k, v in clips.items():
        print(f"  {k}: {v['n'] / data['fps']:.1f} s {v['marcas']}")


if __name__ == "__main__":
    main(sys.argv[1])
