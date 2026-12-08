#!/usr/bin/env node
// chinese-dreamcore: the 中式梦核 photo / video grade, and its Claude skill.
//
//   npx github:vladasanadev/chinese-dreamcore                       install the skill -> ~/.claude/skills
//   npx github:vladasanadev/chinese-dreamcore install [--project | --dir PATH] [--setup]
//   npx github:vladasanadev/chinese-dreamcore setup [--reel]         build the Python env once (NumPy, Pillow, ffmpeg)
//   npx github:vladasanadev/chinese-dreamcore grade photo.jpg --look neon-fog
//   npx github:vladasanadev/chinese-dreamcore looks|ladder|video|lut|learn|stats|list|reel ...
//
// or install it once:  npm i -g github:vladasanadev/chinese-dreamcore   then   dreamcore grade photo.jpg
"use strict";
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawnSync } = require("child_process");

const NAME = "chinese-dreamcore";
const SRC = path.join(__dirname, "..", "skills", NAME);
const SKILLS = path.join(os.homedir(), ".claude", "skills");
const INSTALLED = path.join(SKILLS, NAME);
const CACHE_VENV = path.join(process.env.XDG_CACHE_HOME || path.join(os.homedir(), ".cache"), NAME, "venv");
const WIN = process.platform === "win32";
const ENGINE = new Set(["grade", "photo", "looks", "ladder", "video", "lut", "learn", "stats", "list"]);

const HELP = `chinese-dreamcore: turn photos and clips into 中式梦核 · Chinese dreamcore

  install [--project | --dir PATH] [--setup]   copy the Claude skill to ~/.claude/skills (default command)
  setup [--reel]                              build the Python env once (--reel adds voiceover timing)

  grade IN... [-o OUT] [--look L] [--strength 0-100] [--stamp "03 08 '01"]   photos or folders
  looks IN [-o sheet.jpg]                     the photo in every look, side by side
  ladder IN [-o sheet.jpg] [--look L]         strength 0 / 25 / 50 / 75 / 100
  video IN.mp4 [-o OUT.mp4] [--look L]        grades every frame, keeps the sound
  lut [--look L] [-o L.cube]                  33^3 LUT for CapCut, Premiere, DaVinci...
  learn REFS... -o my-look.json [--base neon-fog] [--test PHOTOS...]   a look from your own moodboard
  stats IMAGES...                             tone / colour numbers
  list                                        the looks
  reel spec.json [--stills | --times]         the "fake memory 0 -> 100" reel (see examples/reel_spec.json)

looks: neon-fog (default), pink-fog, blue-hour, capsule, memory, ccd, or a path to a look .json
env: DREAMCORE_PYTHON=/path/to/python to use your own Python with numpy, pillow, imageio-ffmpeg`;

const args = process.argv.slice(2);
const cmd = args[0] && !args[0].startsWith("-") ? args[0] : "install";
const rest = cmd === args[0] ? args.slice(1) : args;

function die(msg) {
  console.error(msg);
  process.exit(1);
}

function venvPython(dir) {
  return WIN ? path.join(dir, "Scripts", "python.exe") : path.join(dir, "bin", "python");
}

function homeVenv() {
  // the installed skill keeps its own .venv; without one, a shared cache env
  return fs.existsSync(path.join(INSTALLED, "SKILL.md")) ? path.join(INSTALLED, ".venv") : CACHE_VENV;
}

function findSystemPython() {
  const tries = WIN ? [["py", ["-3"]], ["python", []], ["python3", []]] : [["python3", []], ["python", []]];
  for (const [exe, pre] of tries) {
    const r = spawnSync(exe, [...pre, "-c", "import sys; print(sys.version_info >= (3, 9))"], { encoding: "utf8" });
    if (r.status === 0 && r.stdout.trim() === "True") return [exe, pre];
  }
  return null;
}

function setup(venv, reel) {
  const py = venvPython(venv);
  if (!fs.existsSync(py)) {
    const sys = findSystemPython();
    if (!sys) die("needs Python 3.9+ (https://www.python.org/downloads/), then run: npx github:vladasanadev/chinese-dreamcore setup");
    console.log(`creating Python env -> ${venv}`);
    fs.mkdirSync(path.dirname(venv), { recursive: true });
    const r = spawnSync(sys[0], [...sys[1], "-m", "venv", venv], { stdio: "inherit" });
    if (r.status !== 0) die("could not create the venv");
  }
  const reqs = ["requirements.txt"].concat(reel ? ["requirements-reel.txt"] : []);
  for (const req of reqs) {
    console.log(`installing ${req} ...`);
    const r = spawnSync(py, ["-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", path.join(SRC, req)],
      { stdio: "inherit" });
    if (r.status !== 0) die(`pip install -r ${req} failed`);
  }
  console.log(`ready: ${py}`);
  return py;
}

function python() {
  if (process.env.DREAMCORE_PYTHON) return process.env.DREAMCORE_PYTHON;
  for (const v of [path.join(INSTALLED, ".venv"), path.join(SRC, ".venv"), CACHE_VENV]) {
    if (fs.existsSync(venvPython(v))) return venvPython(v);
  }
  console.log("first run: setting up the Python env (NumPy, Pillow, ffmpeg; about a minute)");
  return setup(homeVenv(), false);
}

function run(script, argv) {
  const r = spawnSync(python(), ["-I", path.join(SRC, "scripts", script), ...argv], { stdio: "inherit" });
  process.exit(r.status ?? 1);
}

function install() {
  let base = SKILLS;
  if (rest.includes("--project")) base = path.join(process.cwd(), ".claude", "skills");
  const di = rest.indexOf("--dir");
  if (di !== -1) {
    if (!rest[di + 1]) die("--dir needs a path");
    base = path.resolve(rest[di + 1]);
  }
  const dest = path.join(base, NAME);
  if (fs.existsSync(dest) && fs.lstatSync(dest).isSymbolicLink() && !rest.includes("--force")) {
    die(`${dest} is a symlink (a development checkout?); not overwriting it. Pass --force to replace its files.`);
  }
  const SKIP = new Set([".venv", ".cache", "out", "work", "__pycache__", ".DS_Store", "LOCAL.md"]);
  const skip = (p) => path.relative(SRC, p).split(path.sep).some((part) => SKIP.has(part));
  fs.mkdirSync(base, { recursive: true });
  fs.cpSync(SRC, dest, { recursive: true, force: true, filter: (p) => !skip(p) });
  for (const f of ["setup.sh", "scripts/dreamcore.py", "scripts/reel.py"]) {
    const p = path.join(dest, f);
    if (fs.existsSync(p) && !WIN) fs.chmodSync(p, 0o755);
  }
  console.log(`installed ${NAME} -> ${dest}`);
  if (rest.includes("--setup")) {
    setup(path.join(dest, ".venv"), rest.includes("--reel"));
  } else {
    console.log(`next: npx github:vladasanadev/${NAME} setup   (or just ask Claude: it runs setup on first use)`);
  }
}

if (cmd === "help" || (["install", "setup"].includes(cmd) && (rest.includes("-h") || rest.includes("--help")))) {
  console.log(HELP);
} else if (cmd === "install") {
  install();
} else if (cmd === "setup") {
  setup(rest.includes("--dir") ? path.resolve(rest[rest.indexOf("--dir") + 1]) : homeVenv(), rest.includes("--reel"));
} else if (cmd === "reel") {
  run("reel.py", rest);
} else if (ENGINE.has(cmd)) {
  run("dreamcore.py", [cmd, ...rest]);
} else {
  console.error(`unknown command: ${cmd}\n`);
  console.log(HELP);
  process.exit(2);
}
