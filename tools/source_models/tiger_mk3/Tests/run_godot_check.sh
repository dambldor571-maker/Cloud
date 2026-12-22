#!/bin/sh
# Usage: GODOT=/path/to/Godot_v4.x Tests/run_godot_check.sh
# Copies the exported GLB files into the test project, lets the engine import
# them and runs check.gd (headless).  Result: Tests/godot_report.json
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
GODOT="${GODOT:-godot}"
mkdir -p "$HERE/godot/glb"
cp "$HERE"/../Model/*.glb "$HERE"/../Game/*.glb "$HERE/godot/glb/"
"$GODOT" --headless --path "$HERE/godot" --import
"$GODOT" --headless --path "$HERE/godot" --script res://check.gd
# Optional in-engine screenshots (needs an X display; software OpenGL is enough):
#   SHOTS=1 GODOT=... Tests/run_godot_check.sh
if [ -n "$SHOTS" ]; then
  xvfb-run -a -s "-screen 0 1600x1000x24" "$GODOT" --path "$HERE/godot" --rendering-driver opengl3 \
    --resolution 1600x1000 --script res://shot.gd
  # the same LODs with the alternative paint textures (Textures/*_BaseColor_<Skin>.jpg)
  xvfb-run -a -s "-screen 0 1600x1000x24" "$GODOT" --path "$HERE/godot" --rendering-driver opengl3 \
    --resolution 1600x1000 --script res://skins.gd
fi
