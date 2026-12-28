"""Escreve scenes/car.tscn (o corpo de colisão é um casco convexo do chassi).

    python3 tools/gen_scenes.py
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def car() -> None:
    # (z, meia largura, fundo, topo): chassi chanfrado; o fundo fica acima das rodas apoiadas
    sections = [(-2.22, 0.66, 0.34, 0.56), (-1.75, 0.92, 0.24, 0.74), (-0.75, 0.93, 0.24, 0.92),
                (-0.20, 0.78, 0.24, 1.28), (0.65, 0.78, 0.24, 1.28), (1.35, 0.94, 0.24, 0.98),
                (2.18, 0.82, 0.36, 0.92)]
    points = []
    for z, w, lo, hi in sections:
        for x, y in ((w * 0.88, lo), (w, lo + 0.1), (w, min(hi, 0.9)), (w * 0.86, hi)):
            points += [(x, y, z), (-x, y, z)]
    flat = ", ".join(f"{v:.4g}" for p in points for v in p)
    (ROOT / "scenes" / "car.tscn").write_text(f"""[gd_scene load_steps=5 format=3]

[ext_resource type="Script" path="res://scripts/car/car.gd" id="1_car"]
[ext_resource type="Script" path="res://scripts/car/car_visual.gd" id="2_visual"]

[sub_resource type="ConvexPolygonShape3D" id="chassis"]
points = PackedVector3Array({flat})

[sub_resource type="PhysicsMaterial" id="body_material"]
friction = 0.25
bounce = 0.12

[node name="Car" type="RigidBody3D"]
collision_layer = 2
collision_mask = 1
physics_material_override = SubResource("body_material")
script = ExtResource("1_car")

[node name="Chassis" type="CollisionShape3D" parent="."]
shape = SubResource("chassis")

[node name="Visual" type="Node3D" parent="."]
script = ExtResource("2_visual")
""")


if __name__ == "__main__":
    car()
