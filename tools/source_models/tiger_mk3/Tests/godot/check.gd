extends SceneTree
# Loads every imported GLB, walks the node tree and writes facts to
# ../godot_report.json: meshes, surfaces, triangles, materials, textures,
# AABB, pivot transforms.  Then rotates the pivots to prove they are separate
# nodes whose children follow.

const FILES := ["Tiger_MkIII_Master", "Tiger_MkIII_LOD0", "Tiger_MkIII_LOD1", "Tiger_MkIII_LOD2",
	"Tiger_MkIII_Options", "Tiger_MkIII_Options_LOD0", "Tiger_MkIII_Options_LOD1", "Tiger_MkIII_Options_LOD2"]
const PIVOTS := ["MainRotor", "TailRotor", "GunTurret", "GunCradle", "SightAzimuth", "SightElevation",
	"Hardpoint_In_L", "Hardpoint_In_R", "Hardpoint_Out_L", "Hardpoint_Out_R"]

func _walk(n: Node, out: Array) -> void:
	out.append(n)
	for c in n.get_children():
		_walk(c, out)

func _xf(n: Node, root: Node) -> Transform3D:
	# global transform without relying on the scene tree being active
	var t := Transform3D()
	var c := n
	while c != null and c is Node3D:
		t = (c as Node3D).transform * t
		if c == root:
			break
		c = c.get_parent()
	return t

func _init() -> void:
	var report := {"engine": Engine.get_version_info()["string"], "files": {}}
	for f in FILES:
		var path := "res://glb/%s.glb" % f
		if not ResourceLoader.exists(path):
			report["files"][f] = {"error": "not imported"}
			continue
		var ps: PackedScene = load(path)
		var root: Node3D = ps.instantiate()
		var nodes: Array = []
		_walk(root, nodes)
		var tris := 0
		var surfaces := 0
		var meshes := 0
		var mats := {}
		var aabb := AABB()
		var first := true
		var per_mesh := {}
		for n in nodes:
			if n is MeshInstance3D:
				meshes += 1
				var m: Mesh = n.mesh
				var t := 0
				for s in m.get_surface_count():
					surfaces += 1
					var arr := m.surface_get_arrays(s)
					var idx = arr[Mesh.ARRAY_INDEX]
					t += (idx.size() if idx != null and idx.size() > 0 else arr[Mesh.ARRAY_VERTEX].size()) / 3
					var mat := m.surface_get_material(s)
					if mat is BaseMaterial3D:
						var d := {"transparent": mat.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED,
							"albedo": [0, 0], "normal": mat.normal_enabled, "orm": mat.roughness_texture != null,
							"ao": mat.ao_enabled, "cull": mat.cull_mode}
						if mat.albedo_texture != null:
							d["albedo"] = [mat.albedo_texture.get_width(), mat.albedo_texture.get_height()]
						mats[mat.resource_name] = d
				tris += t
				per_mesh[n.name] = t
				var a: AABB = _xf(n, root) * m.get_aabb()
				aabb = a if first else aabb.merge(a)
				first = false
		var piv := {}
		for p in PIVOTS:
			var pn := root.find_child(p, true, false)
			if pn != null:
				var o: Vector3 = _xf(pn, root).origin
				piv[p] = [snappedf(o.x, 0.0001), snappedf(o.y, 0.0001), snappedf(o.z, 0.0001)]
		# pivot behaviour: spin the main rotor 90 deg about +Y and see a blade tip move
		var moved := -1.0
		var mr := root.find_child("MainRotor", true, false) as Node3D
		if mr != null:
			var child: Node3D = null
			for c in mr.get_children():
				if c is Node3D:
					child = c
					break
			if child != null:
				var probe := _xf(child, root) * Vector3(6.0, 0.0, 0.0)
				mr.rotate_y(PI / 2.0)
				moved = probe.distance_to(_xf(child, root) * Vector3(6.0, 0.0, 0.0))
		report["files"][f] = {"nodes": nodes.size(), "meshes": meshes, "surfaces_draw_calls": surfaces,
			"triangles": tris, "materials": mats, "mesh_triangles": per_mesh, "pivots": piv,
			"aabb_position": [aabb.position.x, aabb.position.y, aabb.position.z],
			"aabb_size": [aabb.size.x, aabb.size.y, aabb.size.z], "main_rotor_probe_moved_m": moved}
		print("%-28s nodes %3d meshes %3d surfaces %3d tris %6d size %.2f x %.2f x %.2f" % [f, nodes.size(), meshes,
			surfaces, tris, aabb.size.x, aabb.size.y, aabb.size.z])
		root.free()
	var out := FileAccess.open(ProjectSettings.globalize_path("res://").path_join("../godot_report.json"), FileAccess.WRITE)
	out.store_string(JSON.stringify(report, " "))
	out.close()
	quit()
