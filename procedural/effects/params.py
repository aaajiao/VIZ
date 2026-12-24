"""
效果参数表 - Effect Parameters

每个效果从 `params` 读取的参数和默认值。CLI 用它检查参数名，`viz capabilities`
用它列出参数；tests/test_overrides.py 保证它和效果代码一致。
The parameters each effect reads from `params`, with their defaults. The CLI
checks parameter names against this table and `viz capabilities` lists it;
tests/test_overrides.py keeps it in step with the effect code.
"""

from procedural.effects.variants import VARIANT_REGISTRY

EFFECT_PARAMS = {
    "chroma_spiral": {
        "arms": 3, "tightness": 0.5, "speed": 1.0, "chroma_offset": 0.1,
        "distortion": 0.0, "multi_center": 1,
    },
    "cppn": {
        "num_hidden": 3, "layer_size": 8, "use_radial": True, "use_time": True,
        "color_mode": "hsv", "seed": None,
    },
    "donut": {
        "R1": 1.0, "R2": 2.0, "rotation_speed": 1.0,
        "light_x": 0.0, "light_y": 1.0, "light_z": -1.0,
        "surface_noise": 0.0, "asymmetry_x": 1.0, "asymmetry_y": 1.0, "twist": 0.0,
        "count": 1, "ring_offset": 0.3,
    },
    "dyna": {"attractor_count": 4, "frequency": 0.5, "speed": 1.0, "bounce": True},
    "flame": {"intensity": 1.0},
    "game_of_life": {"density": 0.4, "speed": 5.0, "wrap": True},
    "mod_xor": {
        "modulus": 16, "operation": "xor", "layers": 1, "speed": 0.5, "zoom": 1.0,
        "distortion": 0.0,
    },
    "moire": {
        "freq_a": 8.0, "freq_b": 13.0, "speed_a": 0.5, "speed_b": -0.3,
        "offset_a": 0.0, "offset_b": 0.0, "distortion": 0.0, "multi_center": 1,
    },
    "noise_field": {
        "scale": 0.05, "octaves": 4, "lacunarity": 2.0, "gain": 0.5,
        "animate": True, "speed": 0.5, "turbulence": False,
    },
    "plasma": {
        "frequency": 0.05, "speed": 1.0, "color_phase": 0.0,
        "self_warp": 0.0, "noise_injection": 0.0,
    },
    "sand_game": {"spawn_rate": 0.3, "gravity_speed": 2, "particle_types": 2},
    "sdf_shapes": {
        "shape_count": 5, "shape_type": "circle", "radius_min": 0.05,
        "radius_max": 0.15, "smoothness": 0.1, "animate": True, "speed": 1.0,
    },
    "slime_dish": {
        "agent_count": 2000, "sensor_distance": 9, "sensor_angle": 0.4,
        "decay_rate": 0.95, "speed": 3,
    },
    "ten_print": {"cell_size": 6, "probability": 0.5, "speed": 1.0},
    "wave": {
        "wave_count": 5, "frequency": 0.1, "amplitude": 1.0, "speed": 1.0,
        "self_warp": 0.0, "noise_injection": 0.0,
    },
    "wireframe_cube": {
        "rotation_speed_x": 0.7, "rotation_speed_y": 1.0, "rotation_speed_z": 0.3,
        "scale": 0.3, "edge_thickness": 0.015, "vertex_noise": 0.0, "morph": 0.0,
    },
    "wobbly": {"warp_amount": 0.4, "warp_freq": 0.03, "iterations": 2, "speed": 0.5},
}

# 只接受固定取值的参数 - Params that take one of a fixed set of values
PARAM_CHOICES = {
    "color_mode": ("hsv", "rgb"),
    "operation": ("xor", "and", "or"),
    "shape_type": ("circle", "box", "ring", "cross"),
}


def matching_effects(variant=None, params=()):
    """
    找出适用的效果 - Effects that have a variant and read all the given params

    所有效果都不认识的参数会被忽略 - Params that no effect reads are left out

    Returns:
        list: 排好序的效果名 - sorted effect names
    """
    known = {name for table in EFFECT_PARAMS.values() for name in table}
    wanted = known.intersection(params)
    return [
        effect
        for effect, table in sorted(EFFECT_PARAMS.items())
        if wanted <= table.keys()
        and (not variant or any(v["name"] == variant for v in VARIANT_REGISTRY[effect]))
    ]
