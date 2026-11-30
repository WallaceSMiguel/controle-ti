"""Junta os quadros (quadros/sNN) em um MP4 com transições: python montar_video.py"""
import json
import subprocess
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sl = json.loads((AQUI / "slides.json").read_text(encoding="utf-8"))
(AQUI / "clipes").mkdir(exist_ok=True)
durs = []
for i, s in enumerate(sl):
    d = 4.5 if s.get("tipo") == "capa" else 5.5 if s.get("tipo") == "fim" else 6.5 + 0.25 * len(s.get("pontos", []))
    durs.append(d)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", str(AQUI / f"quadros/s{i:02d}/f%03d.png"),
                    "-vf", f"tpad=stop_mode=clone:stop_duration={d - 1.8},format=yuv420p",
                    "-c:v", "libx264", "-crf", "18", "-r", "30", str(AQUI / f"clipes/c{i:02d}.mp4")], check=True)
X = 0.5
ins = []
for i in range(len(sl)):
    ins += ["-i", str(AQUI / f"clipes/c{i:02d}.mp4")]
filtros, prev, off = [], "[0:v]", 0.0
for i in range(1, len(sl)):
    off += durs[i - 1] - X
    filtros.append(f"{prev}[{i}:v]xfade=transition=fade:duration={X}:offset={off:.3f}[v{i}]")
    prev = f"[v{i}]"
total = sum(durs) - X * (len(sl) - 1)
subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=44100:cl=stereo",
                "-filter_complex", ";".join(filtros), "-map", prev, "-map", f"{len(sl)}:a",
                "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-c:a", "aac", "-shortest", str(AQUI / "Guia-Controle-TI.mp4")], check=True)
print(f"Vídeo gerado: {total:.0f} s")
