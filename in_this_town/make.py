"""One command for the whole clip:   python make.py stories/<story>.json [--preview]
Runs the four steps in order and prints how long each took (also saved to build/timings.json).
  1 rt_voice.py   voice + word timings        (plain Python, needs internet for the free voice)
  2 rt_faces.py   drawn textures              (plain Python)
  3 rt_render.py  the frames                  (Blender, two copies side by side)
  4 rt_finish.py  captions, glow, mp4         (plain Python + ffmpeg)
--preview renders at half size (about a quarter of the time)."""
import sys, os, json, time, subprocess, glob
HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = os.environ.get("BLENDER", r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")


def run(name, cmd, timings):
    t = time.time(); print(f"--- {name}", flush=True)
    subprocess.check_call(cmd, cwd=HERE); timings[name] = round(time.time() - t, 1); print(f"    {timings[name]} s", flush=True)


def main():
    story = sys.argv[1]; preview = "--preview" in sys.argv; timings = {}
    run("1 voice", [sys.executable, "rt_voice.py", story], timings)
    run("2 textures", [sys.executable, "rt_faces.py"], timings)
    for f in glob.glob(os.path.join(HERE, "build", "frames", "f_*.jpg")): os.remove(f)   # never mix old frames into a new clip
    t = time.time(); print("--- 3 render", flush=True)
    base = [BLENDER, "-b", "--factory-startup", "--python", "rt_render.py", "--", story]
    if not os.path.exists(BLENDER):   # no Blender app (e.g. Linux): use the bpy module from pip if it is installed
        try: import bpy  # noqa: F401
        except ImportError: raise SystemExit(f"Blender not found at {BLENDER}; set the BLENDER environment variable")
        base = [sys.executable, "rt_render.py", "--", story]
    if preview: procs = [subprocess.Popen(base + ["--scale", "50"], cwd=HERE, stdout=subprocess.DEVNULL)]
    else: procs = [subprocess.Popen(base + ["--part", f"{k}/2"], cwd=HERE, stdout=subprocess.DEVNULL) for k in range(2)]
    for p in procs:
        if p.wait() != 0: raise SystemExit("Blender failed; run the rt_render.py command by hand to see why")
    timings["3 render"] = round(time.time() - t, 1); print(f"    {timings['3 render']} s", flush=True)
    if json.load(open(story, encoding="utf-8")).get("audio"): run("3b music + sfx", [sys.executable, "rt_audio.py", story], timings)
    run("4 finish", [sys.executable, "rt_finish.py", story] + (["--preview"] if preview else []), timings)
    json.dump(timings, open(os.path.join(HERE, "build", "timings.json"), "w"), indent=1)
    print("done:", os.path.join(HERE, "build", "preview.mp4" if preview else "FINAL.mp4"))


if __name__ == "__main__":
    main()
