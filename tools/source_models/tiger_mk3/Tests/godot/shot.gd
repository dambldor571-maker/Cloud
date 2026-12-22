extends SceneTree
# In-engine screenshot of the three LODs side by side under the 55 deg game camera.
# Needs a GL context: xvfb-run -a godot --path . --rendering-driver opengl3 --resolution 1600x1000 --script res://shot.gd
var frames := 0
var cam: Camera3D

func _initialize() -> void:
	var root3 := Node3D.new()
	get_root().add_child(root3)
	var files := ["Tiger_MkIII_LOD0", "Tiger_MkIII_LOD1", "Tiger_MkIII_LOD2"]
	for i in files.size():
		var inst: Node3D = (load("res://glb/%s.glb" % files[i]) as PackedScene).instantiate()
		inst.position = Vector3(0, 0, (i - 1) * 9.0)
		root3.add_child(inst)
	var ground := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(120, 120)
	ground.mesh = pm
	var gm := StandardMaterial3D.new()
	gm.albedo_color = Color(0.42, 0.41, 0.38)
	gm.roughness = 0.95
	ground.material_override = gm
	root3.add_child(ground)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-48, -35, 0)
	sun.shadow_enabled = true
	sun.light_energy = 1.25
	root3.add_child(sun)
	var env := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color(0.62, 0.70, 0.80)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color(0.62, 0.68, 0.78)
	e.ambient_light_energy = 0.32
	e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.environment = e
	root3.add_child(env)
	cam = Camera3D.new()
	cam.fov = 30.0
	root3.add_child(cam)
	var target := Vector3(-1.9, 1.5, 0)
	var d := 52.0
	var el := deg_to_rad(55.0)
	var az := deg_to_rad(35.0)
	cam.look_at_from_position(target + Vector3(cos(el) * cos(az) * d, sin(el) * d, cos(el) * sin(az) * d), target, Vector3.UP)
	cam.current = true

func _shot(name: String) -> void:
	var img := get_root().get_texture().get_image()
	img.save_png(ProjectSettings.globalize_path("res://").path_join("../" + name))
	print("saved screenshot ", name, " ", img.get_width(), "x", img.get_height())

func _process(_dt: float) -> bool:
	frames += 1
	if frames == 12:
		_shot("godot_lods_55deg.png")
		# close view of LOD0 (the instance at z = -9), same 55 deg elevation
		var t := Vector3(-1.2, 1.6, -9.0)
		var el := deg_to_rad(55.0)
		var az := deg_to_rad(40.0)
		cam.look_at_from_position(t + Vector3(cos(el) * cos(az), sin(el), cos(el) * sin(az)) * 24.0, t, Vector3.UP)
	if frames == 24:
		_shot("godot_lod0_55deg.png")
		return true
	return false
