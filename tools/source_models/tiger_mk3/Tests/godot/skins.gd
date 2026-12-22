extends SceneTree
# In-engine check of the alternative paint textures: every LOD GLB is loaded three
# times and its base-colour texture is replaced by Textures/*_BaseColor_<Skin>.jpg.
# Columns: default olive camouflage, NatoOlive, Sand.  Rows: LOD0, LOD1, LOD2.
# Needs a GL context: xvfb-run -a godot --path . --rendering-driver opengl3 --resolution 1600x1000 --script res://skins.gd
const SKINS := ["", "NatoOlive", "Sand"]
var frames := 0
var cam: Camera3D

func _texture(lod: String, skin: String) -> ImageTexture:
	var p := ProjectSettings.globalize_path("res://").path_join("../../Textures/Tiger_MkIII_%s_BaseColor_%s.jpg" % [lod, skin])
	var img := Image.load_from_file(p)
	if img == null:
		push_error("missing texture " + p)
		return null
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)

func _apply(node: Node, tex: Texture2D, mat_name: String, cache: Dictionary) -> int:
	var n := 0
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		for s in mi.mesh.get_surface_count():
			var m := mi.mesh.surface_get_material(s) as BaseMaterial3D
			if m != null and m.resource_name == mat_name:
				if not cache.has(m):
					var d := m.duplicate() as BaseMaterial3D
					d.albedo_texture = tex
					cache[m] = d
				mi.set_surface_override_material(s, cache[m])
				n += 1
	for c in node.get_children():
		n += _apply(c, tex, mat_name, cache)
	return n

func _initialize() -> void:
	var root3 := Node3D.new()
	get_root().add_child(root3)
	for li in 3:
		var lod := "LOD%d" % li
		var scene := load("res://glb/Tiger_MkIII_%s.glb" % lod) as PackedScene
		for si in SKINS.size():
			var inst: Node3D = scene.instantiate()
			inst.position = Vector3((si - 1) * 18.0, 0, (li - 1) * 14.0)
			root3.add_child(inst)
			if SKINS[si] != "":
				var n := _apply(inst, _texture(lod, SKINS[si]), "Tiger_" + lod, {})
				print("skin %-9s on %s: %d surfaces re-textured" % [SKINS[si], lod, n])
	var ground := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(200, 200)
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
	_look(Vector3(-1.0, 1.5, 0), 104.0, 90.0)
	cam.current = true

func _look(target: Vector3, d: float, az_deg: float) -> void:
	var el := deg_to_rad(55.0)
	var az := deg_to_rad(az_deg)
	cam.look_at_from_position(target + Vector3(cos(el) * cos(az) * d, sin(el) * d, cos(el) * sin(az) * d), target, Vector3.UP)

func _shot(name: String) -> void:
	var img := get_root().get_texture().get_image()
	img.save_png(ProjectSettings.globalize_path("res://").path_join("../" + name))
	print("saved screenshot ", name, " ", img.get_width(), "x", img.get_height())

func _process(_dt: float) -> bool:
	frames += 1
	if frames == 12:
		_shot("godot_skins_lods_55deg.png")
		_look(Vector3(-1.0, 1.5, -14.0), 66.0, 90.0)      # the LOD0 row
	if frames == 24:
		_shot("godot_skins_lod0_55deg.png")
		return true
	return false
