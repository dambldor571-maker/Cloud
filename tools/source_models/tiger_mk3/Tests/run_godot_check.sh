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
