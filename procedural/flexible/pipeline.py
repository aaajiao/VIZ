"""
柔性管线 - Flexible Pipeline

编排所有 flexible 模块，实现从文本输入到千变万化输出的完整流程。

流程::

    text / emotion_name / EmotionVector
        ↓
    EmotionVector (VAD 连续空间)
        ↓
    to_visual_params() (连续参数)
        ↓  + modulate_visual_params (参数漂移)
    VisualGrammar.generate() (文法组合)
        ↓
    SceneSpec (完整渲染规格)
        ↓
    Engine.render_frame/render_video (渲染)
        ↓
    PNG / GIF 输出

用法::

    from procedural.flexible.pipeline import FlexiblePipeline

    pipe = FlexiblePipeline(seed=42)

    # 方式 1: 从文本生成
    img = pipe.generate(text="market crash fears rising")

    # 方式 2: 从情绪名称生成
    img = pipe.generate(emotion="euphoria")

    # 方式 3: 从 VAD 向量生成
    from procedural.flexible.emotion import EmotionVector
    ev = EmotionVector(valence=-0.5, arousal=0.8, dominance=-0.3)
    img = pipe.generate(emotion_vector=ev)

    # 方式 4: 生成动画
    frames = pipe.generate_video(text="volatile market", duration=3.0, fps=15)

    # 方式 5: 批量生成不同变体
    for i in range(10):
        img = pipe.generate(text="hope", seed=i)
        img.save(f"variant_{i}.png")
"""

from __future__ import annotations

import copy
import math
import os
import random
import sys
from collections.abc import Iterator
from typing import Any, cast

from PIL import Image

from lib.kaomoji import pick_kaomoji
from lib.text import fit_text, keep_inside, text_box
from procedural.engine import Engine, frame_count
from procedural.effects import get_effect
from procedural.effects.params import matching_effects
from procedural.compositor import CompositeEffect, MaskedCompositeEffect, BlendMode
from procedural.transforms import TransformedEffect, TRANSFORM_REGISTRY
from procedural.masks import MASK_REGISTRY
from procedural.palette import ensure_contrast, value_to_color
from procedural.layouts import (
    random_scatter,
    grid_with_jitter,
    spiral_layout,
    force_directed_layout,
    LAYOUT_PRESETS,
)
from procedural.layers import TextSprite, KaomojiSprite

from .emotion import (
    EmotionVector,
    text_to_emotion,
    emotion_from_name,
)
from .color_space import ContinuousColorSpace, palette_from_colors
from .modulator import modulate_visual_params
from .grammar import COMPOSITION_MASKS, VisualGrammar, SceneSpec
from .cppn import CPPNEffect
from .decorations import CHAR_DECORATIONS, build_decoration_sprites

# 下面的尺寸都以 1080 px 的短边为准，其他画布按比例缩放
# Sizes below are for a canvas whose short side is 1080 px; other canvases scale them
_DESIGN_SIZE = 1080
_MARGIN = 40
_MIN_FONT_SIZE = 8  # 像素，再小就读不出来 - Pixels; smaller text cannot be read
_TEXT_SIZE = 32  # 文字元素 size=1.0 的字号 - Font size of a text element with size 1.0

# 用户给的内容必须读得清；其余文字只是氛围
# Text that comes from the user must be readable; other words are only atmosphere
_CONTENT_ROLES = frozenset({"title", "headline", "metric", "timestamp"})


def _overlap(a: tuple[float, ...], b: tuple[float, ...], gap: float) -> bool:
    """两个 (left, top, right, bottom) 范围是否靠得比 gap 更近 - Whether two boxes are closer than `gap`"""
    return (
        a[0] < b[2] + gap
        and b[0] < a[2] + gap
        and a[1] < b[3] + gap
        and b[1] < a[3] + gap
    )


class FlexiblePipeline:
    """
    柔性管线 - 编排所有模块实现千变万化输出

    属性:
        seed: 管线种子。generate() 等方法不给 seed 时，用它派生出每张图的种子，所以连续两次
            调用得到两张不同的图，也和 `viz generate --seed` 同一个数的图不同。要画指定的种子，
            把 seed 传给 generate()。generate_variants() 默认直接从这个种子开始数
        internal_size: 内部渲染分辨率，不会跟着 output_size 变。CLI 用 output_size ÷ 6.75 (最小 40)
        output_size: 输出分辨率
        drift_amount: 参数漂移强度 (0=无漂移, 1=最大)
        warnings: 上一次生成时画不好的内容 - What the last image could not show properly
    """

    def __init__(
        self,
        seed: int | None = None,
        internal_size: tuple[int, int] = (160, 160),
        output_size: tuple[int, int] = (1080, 1080),
        drift_amount: float = 0.2,
    ):
        if seed is None:
            seed = random.randint(0, 999999)
        self.seed = seed
        self.internal_size = internal_size
        self.output_size = output_size
        self.drift_amount = drift_amount

        self._rng = random.Random(seed)
        self._color_space = ContinuousColorSpace()
        self.warnings: list[str] = []

    def generate(
        self,
        text: str | None = None,
        emotion: str | None = None,
        emotion_vector: EmotionVector | None = None,
        seed: int | None = None,
        title: str | None = None,
        output_path: str | None = None,
        content: dict[str, Any] | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> Image.Image:
        """
        生成单帧可视化

        输入 (都给时 emotion_vector 优先，其次 emotion，再次 text):
            text: 文本 (自动推断情绪)
            emotion: 情绪名称 (如 'joy', 'fear', 'bull')，不认识的名称按 neutral 处理，不报错
            emotion_vector: 直接提供 VAD 向量

        其他参数:
            seed: 这张图的种子 (不同种子 → 不同变体)
            title: 显示标题文字
            output_path: 自动保存路径
            content: 要画的内容，键为 headline / metrics / timestamp / vocabulary，见 docs/flexible.md 第 7 节
            overrides: 覆盖文法的选择。键名和 JSON 输入不完全相同::

                effect, variant, params, layout, decoration, gradient, color_scheme, palette   同 JSON
                char_size           同 JSON，按 1080 的画布设计，随画布缩放
                overlay             {"effect", "blend", "mix"}，blend 用大写 ("SCREEN")
                domain_transforms   JSON 的 transforms，写成 [{"type": "kaleidoscope", "segments": 6}]
                postfx_chain        JSON 的 postfx，写成 [{"type": "vignette", "strength": 0.5}]
                composition_mode    JSON 的 composition
                mask_type           JSON 的 mask 的类型
                mask_params         遮罩参数，键名带 mask_ 前缀 ({"mask_radius": 0.3})

        这里不校验 overrides：不认识的键被忽略，不会有警告；校验只在 viz.py 里。
        没有 style 键。procedural.style_presets.resolve_style(name, seed, overrides) 只返回风格补上的几项，
        要和自己的合并: overrides={**overrides, **resolve_style(name, seed, overrides)}，seed 用这张图的种子。

        返回:
            PIL Image
        """
        if seed is None:
            seed = self._rng.randint(0, 999999)

        engine, frame_args = self._build_scene(
            text, emotion, emotion_vector, seed, title, content, overrides
        )
        img = engine.render_frame(time=0.0, frame=0, **frame_args)

        if output_path:
            os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
            img.save(output_path, quality=95)
            print(f"已保存: {output_path}", file=sys.stderr)

        return img

    def iter_video(
        self,
        text: str | None = None,
        emotion: str | None = None,
        emotion_vector: EmotionVector | None = None,
        seed: int | None = None,
        title: str | None = None,
        duration: float = 3.0,
        fps: int = 15,
        content: dict[str, Any] | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> Iterator[Image.Image]:
        """
        逐帧生成动画，不保留已经产出的帧 - Yield an animation frame by frame

        参数同 generate_video()。共 frame_count(duration, fps) 帧。长视频边渲染边保存时用它::

            frames = pipe.iter_video(emotion="joy", duration=30, fps=30)
            Engine.save_gif(frames, "output.gif", fps=30, count=frame_count(30, 30))
        """
        if seed is None:
            seed = self._rng.randint(0, 999999)

        engine, frame_args = self._build_scene(
            text, emotion, emotion_vector, seed, title, content, overrides
        )
        base_params = frame_args.pop("params")
        overrides = overrides or {}
        fixed = frozenset(overrides.get("params") or ()) | frozenset(
            overrides.get("mask_params") or ()
        )

        # 参数从第 0 帧开始漂移，所以第 0 帧就是同一种子的 PNG
        # Parameters drift from frame 0, so frame 0 is the PNG of the same seed
        for i in range(frame_count(duration, fps)):
            t = i / fps
            yield engine.render_frame(
                time=t,
                frame=i,
                params=self._drift_params(base_params, t, seed, fixed),
                **frame_args,
            )

    def generate_video(
        self,
        text: str | None = None,
        emotion: str | None = None,
        emotion_vector: EmotionVector | None = None,
        seed: int | None = None,
        title: str | None = None,
        duration: float = 3.0,
        fps: int = 15,
        output_path: str | None = None,
        content: dict[str, Any] | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> list[Image.Image]:
        """
        生成动画序列

        参数同 generate()，额外:
            duration: 时长 (秒)
            fps: 帧率
            output_path: GIF 保存路径

        返回:
            帧列表
        """
        frames = list(
            self.iter_video(
                text, emotion, emotion_vector, seed, title, duration, fps, content, overrides
            )
        )

        if output_path:
            os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
            Engine.save_gif(frames, output_path, fps=fps)

        return frames

    def generate_variants(
        self,
        text: str | None = None,
        emotion: str | None = None,
        emotion_vector: EmotionVector | None = None,
        count: int = 5,
        base_seed: int | None = None,
        content: dict[str, Any] | None = None,
    ) -> list[Image.Image]:
        """
        生成多个不同变体

        每个变体使用不同种子，但基于相同情感输入，
        展示同一情绪的不同视觉诠释。

        参数:
            count: 变体数量
            base_seed: 基础种子 (默认使用管线种子)

        返回:
            Image 列表
        """
        if base_seed is None:
            base_seed = self.seed

        variants = []
        for i in range(count):
            img = self.generate(
                text=text,
                emotion=emotion,
                emotion_vector=emotion_vector,
                seed=base_seed + i,
                content=content,
            )
            variants.append(img)

        return variants

    # === 内部方法 ===

    def _build_scene(
        self,
        text: str | None,
        emotion: str | None,
        emotion_vector: EmotionVector | None,
        seed: int,
        title: str | None,
        content: dict[str, Any] | None,
        overrides: dict[str, Any] | None,
    ) -> tuple[Engine, dict[str, Any]]:
        """
        构建场景 - Build the scene that both PNG and GIF render

        返回:
            (engine, 传给 Engine.render_frame 的 effect/sprites/seed/params)
        """
        self.warnings = []

        # === 1. 情感向量 → 连续视觉参数 ===
        ev = self._resolve_emotion(text, emotion, emotion_vector)
        visual_params = ev.to_visual_params()

        # === 2. 噪声调制 (按种子偏移情绪参数) ===
        if self.drift_amount > 0:
            visual_params = modulate_visual_params(
                visual_params,
                t=0.0,
                drift_amount=self.drift_amount,
                seed=seed,
            )

        # === 3. 文法生成场景规格 ===
        grammar = VisualGrammar(seed=seed)
        spec = grammar.generate(
            energy=visual_params.get("energy", 0.5),
            warmth=visual_params.get("warmth", 0.5),
            structure=visual_params.get("structure", 0.5),
            intensity=visual_params.get("intensity", 0.5),
            valence=visual_params.get("valence", 0.0),
            arousal=visual_params.get("arousal", 0.0),
            dominance=visual_params.get("dominance", 0.0),
        )
        if content:
            grammar.place_content(spec, content, visual_params)
            if (
                (content.get("vocabulary") or {}).get("decoration_chars")
                and spec.decoration_style not in CHAR_DECORATIONS
            ):
                # 换成会画这些字符的样式 - Switch to a style that draws the given characters
                spec.decoration_style = random.Random(f"{seed}:char-style").choice(
                    CHAR_DECORATIONS
                )
        if overrides:
            self._apply_overrides(spec, overrides, seed, visual_params)

        # === 4. 构建效果、精灵和引擎 ===
        effect = self._build_effect(spec, seed)
        sprites = self._build_sprites(spec, visual_params, seed, title)
        engine = Engine(
            internal_size=self.internal_size,
            output_size=self.output_size,
            gradient_name=spec.gradient_name,
            color_scheme=spec.color_scheme,
            sharpen=spec.sharpen,
            contrast=spec.contrast,
            char_size=self._char_pixels(spec.char_size),
        )

        # === 5. 渲染参数 ===
        shared: dict[str, Any] = {
            "warmth": visual_params.get("warmth", 0.5),
            "saturation": visual_params.get("saturation", 0.9),
            "brightness": visual_params.get("brightness", 0.8),
        }
        if spec.palette:
            shared["_palette"] = spec.palette
        if spec.palette_forced:
            shared["_palette_forced"] = True

        params = {**spec.bg_params, **spec.mask_params, **shared}
        # 叠加效果只看自己的参数 - The overlay effect sees only its own parameters
        params["_overlay_params"] = {**spec.overlay_params, **shared}
        params["_postfx_chain"] = spec.postfx_chain
        params["_bg_fill_spec"] = spec.bg_fill_spec
        params["_postprocess_spec"] = spec.postprocess_spec
        params["_brightness_floor"] = spec.brightness_floor

        return engine, {
            "effect": effect,
            "sprites": sprites,
            "seed": seed,
            "params": params,
        }

    def _char_pixels(self, char_size: int | None) -> int | None:
        """1080 设计尺寸的字符高度换算成像素 - Character height from the 1080 design size to pixels"""
        if not char_size:
            return None
        unit = min(self.output_size) / _DESIGN_SIZE
        pixels = round(char_size * unit)
        if pixels < _MIN_FONT_SIZE:
            self.warnings.append(
                f"char_size {char_size} raised to {math.ceil(_MIN_FONT_SIZE / unit)}: "
                f"on this canvas smaller characters cannot be read"
            )
            return _MIN_FONT_SIZE
        return pixels

    def _drift_params(
        self, params: dict[str, Any], t: float, seed: int, fixed: frozenset[str]
    ) -> dict[str, Any]:
        """动画里让参数缓慢漂移 - Let parameters drift slowly over an animation"""
        if self.drift_amount <= 0:
            return params

        def drift(values: dict[str, Any], keep: frozenset[str]) -> dict[str, Any]:
            return modulate_visual_params(
                values,
                t=t,
                drift_amount=self.drift_amount * 0.5,
                seed=seed,
                origin=0.0,
                fixed=keep,
            )

        drifted = drift(params, fixed)
        drifted["_overlay_params"] = drift(params["_overlay_params"], frozenset())
        return drifted

    def _apply_overrides(
        self,
        spec: SceneSpec,
        overrides: dict[str, Any],
        seed: int | None = None,
        visual_params: dict[str, Any] | None = None,
    ) -> None:
        """
        用户覆盖应用 - Apply user overrides to SceneSpec

        Supported keys: effect, variant, params, layout, decoration, gradient,
        char_size, color_scheme, palette, overlay, domain_transforms, postfx_chain,
        composition_mode, mask_type, mask_params.

        seed 是当前这张图的种子 (默认用管线种子)，visual_params 是情绪推出的视觉参数
        seed is the image's own seed; visual_params come from its emotion
        """
        if seed is None:
            seed = self.seed
        visual_params = visual_params or {}
        energy = visual_params.get("energy", 0.5)
        structure = visual_params.get("structure", 0.5)

        if overrides.get("layout"):
            spec.layout_type = overrides["layout"]
        if overrides.get("decoration"):
            spec.decoration_style = overrides["decoration"]
        if overrides.get("gradient"):
            spec.gradient_name = overrides["gradient"]
        if overrides.get("char_size"):
            spec.char_size = overrides["char_size"]
        # 空列表表示不要变换/后处理 - An empty list means none at all
        if overrides.get("domain_transforms") is not None:
            spec.domain_transforms = overrides["domain_transforms"]
        if overrides.get("postfx_chain") is not None:
            spec.postfx_chain = overrides["postfx_chain"]

        self._override_effect(spec, overrides, seed, energy, structure)
        self._override_colors(spec, overrides)
        self._override_composition(spec, overrides, seed, energy, structure)

    def _override_effect(
        self,
        spec: SceneSpec,
        overrides: dict[str, Any],
        seed: int,
        energy: float,
        structure: float,
    ) -> None:
        """覆盖主效果、变体和参数 - Override the main effect, its variant and its params"""
        # 每类覆盖用自己的随机流，互不影响 - Each kind of override draws from its own stream
        grammar = VisualGrammar(seed=f"{seed}:effect")
        effect = overrides.get("effect")
        variant = overrides.get("variant")
        params = overrides.get("params") or {}

        if not effect:
            # 没指定效果时，换到适用这个变体和这些参数的效果
            # With no explicit effect, move to one the variant and params apply to
            matching = matching_effects(variant, params)
            if variant and not matching:
                matching = matching_effects(variant)
            if matching and spec.bg_effect not in matching:
                effect = grammar.rng.choice(matching)

        if variant or (effect and effect != spec.bg_effect):
            # 原来的参数属于文法选的效果，要重新生成
            # The old params belong to the effect the grammar picked
            spec.bg_effect = effect or spec.bg_effect
            spec.bg_params = grammar._generate_effect_params(
                spec.bg_effect, energy, structure, variant
            )
        spec.bg_params.update(params)

    def _override_colors(self, spec: SceneSpec, overrides: dict[str, Any]) -> None:
        """覆盖配色 - Override the colors; `palette` wins over `color_scheme`"""
        palette = overrides.get("palette")
        scheme = overrides.get("color_scheme")
        if not palette and scheme and scheme != "default":
            # 各效果都按调色盘上色，所以把命名方案采样成调色盘
            # Every effect colors from a palette, so sample the scheme into one
            palette = [value_to_color(i / 15, scheme) for i in range(16)]
            spec.color_scheme = scheme
        if palette:
            spec.palette = palette
            spec.palette_forced = True
            if spec.bg_fill_spec:
                spec.bg_fill_spec["palette"] = palette

    def _override_composition(
        self,
        spec: SceneSpec,
        overrides: dict[str, Any],
        seed: int,
        energy: float,
        structure: float,
    ) -> None:
        """覆盖叠加层、合成模式和遮罩 - Override the overlay, composition mode and mask"""
        grammar = VisualGrammar(seed=f"{seed}:composition")
        overlay = overrides.get("overlay") or {}
        mode = overrides.get("composition_mode")
        mask_type = overrides.get("mask_type")
        blends = overlay.get("blend") is not None or overlay.get("mix") is not None

        if mask_type and mode is None:
            mode = next(m for m, masks in COMPOSITION_MASKS.items() if mask_type in masks)
        elif blends and mode is None:
            # 遮罩合成不用混合模式和混合比 - Masked modes use neither blend nor mix
            mode = "blend"

        if mode is not None and mode != spec.composition_mode:
            composition = grammar._generate_composition(mode, energy)
            spec.composition_mode = mode
            spec.mask_type = composition.get("mask_type")
            spec.mask_params = composition.get("mask_params", {})
        if mask_type and mode != "blend":
            # 指定了遮罩时，没写的参数用文档里的默认值
            # With an explicit mask, params left out take their documented defaults
            spec.mask_type = mask_type
            spec.mask_params = {}
        if overrides.get("mask_params"):
            spec.mask_params.update(overrides["mask_params"])

        # === 叠加层 ===
        effect = overlay.get("effect")
        # 单独的随机流：换遮罩不影响叠加层的参数
        # A stream of its own, so changing the mask leaves the overlay's params alone
        grammar = VisualGrammar(seed=f"{seed}:overlay")
        if effect is None and spec.overlay_effect is None and (
            blends or mode is not None or spec.composition_mode != "blend"
        ):
            effect = grammar._choose_overlay_effect(spec.bg_effect, energy)
        if effect and effect != spec.overlay_effect:
            spec.overlay_effect = effect
            spec.overlay_params = grammar._generate_effect_params(
                effect, energy * 0.7, structure
            )
        if overlay.get("blend"):
            spec.overlay_blend = overlay["blend"]
        if overlay.get("mix") is not None:
            spec.overlay_mix = max(0.0, min(1.0, float(overlay["mix"])))

    def _resolve_emotion(
        self,
        text: str | None,
        emotion: str | None,
        emotion_vector: EmotionVector | None,
    ) -> EmotionVector:
        """解析情感输入为 EmotionVector"""
        if emotion_vector is not None:
            return emotion_vector
        if emotion is not None:
            return emotion_from_name(emotion)
        if text is not None:
            return text_to_emotion(text)
        return EmotionVector(0.0, 0.0, 0.0)

    def _build_effect(self, spec: SceneSpec, seed: int) -> Any:
        """根据 SceneSpec 构建效果 (可能是复合/变换/遮罩效果)"""

        def make(name: str, params: dict[str, Any], default_seed: int) -> Any:
            if name == "cppn":
                return CPPNEffect.from_params(params, default_seed)
            return get_effect(name)

        bg_effect = make(spec.bg_effect, spec.bg_params, seed)

        # 如果有叠加效果，创建复合效果: 遮罩合成 or 传统混合
        if spec.overlay_effect is not None:
            overlay_effect = make(spec.overlay_effect, spec.overlay_params, seed + 1000)
            if spec.composition_mode != "blend" and spec.mask_type:
                bg_effect = MaskedCompositeEffect(
                    effect_a=bg_effect,
                    effect_b=overlay_effect,
                    mask=MASK_REGISTRY[spec.mask_type](),
                    threshold=spec.mask_params.get("mask_threshold", 0.5),
                    softness=spec.mask_params.get("mask_softness", 0.2),
                )
            else:
                bg_effect = CompositeEffect(
                    effect_a=bg_effect,
                    effect_b=overlay_effect,
                    mode=BlendMode[spec.overlay_blend],
                    mix=spec.overlay_mix,
                )

        # 域变换包装 - Wrap with domain transforms
        if spec.domain_transforms:
            transform_chain = []
            for t in spec.domain_transforms:
                t_type = t.get("type", "")
                t_fn = TRANSFORM_REGISTRY.get(t_type)
                if t_fn:
                    kwargs = {k: v for k, v in t.items() if k != "type"}
                    transform_chain.append((t_fn, kwargs))
            if transform_chain:
                bg_effect = TransformedEffect(
                    inner_effect=bg_effect,
                    transforms=transform_chain,
                )

        return bg_effect

    def _build_sprites(
        self,
        spec: SceneSpec,
        visual_params: dict[str, Any],
        seed: int,
        title: str | None,
    ) -> list[Any]:
        """根据 SceneSpec 构建精灵列表"""
        # 每一部分用自己的随机流，换掉其中一部分时其余的不变
        # Each part draws from its own stream, so replacing one leaves the others alone
        rng = random.Random(seed)
        mood_rng = random.Random(f"{seed}:mood")
        face_rng = random.Random(f"{seed}:kaomoji")
        sprites: list[Any] = []
        w, h = self.output_size
        unit = min(w, h) / _DESIGN_SIZE
        margin = round(_MARGIN * unit)

        # 生成调色板
        palette = self._color_space.generate_palette(
            warmth=spec.warmth,
            saturation=spec.saturation,
            brightness=spec.brightness,
        )
        if spec.palette_forced and spec.palette:
            palette = palette_from_colors(spec.palette)

        # === 布局 ===
        positions = self._generate_positions(
            spec.layout_type, spec.layout_count, w, h, rng
        )

        # === 从 grammar 动画配置构建动画模板 ===
        anim_templates = (
            spec.animations
            if spec.animations
            else [
                {"type": "floating", "amp": spec.float_amp, "speed": 1.0},
                {"type": "breathing", "amp": spec.breath_amp, "speed": 2.0},
            ]
        )

        # === 颜文字精灵 ===
        outline = palette["outline"]
        # Override moods from vocabulary if present
        if spec.kaomoji_mood_overrides:
            mood_options: list[str] = spec.kaomoji_mood_overrides
        else:
            mood_options = self._mood_from_valence_arousal(
                float(visual_params.get("valence", 0.0)),
                float(visual_params.get("arousal", 0.0)),
            )
        for i, pos in enumerate(positions[: spec.kaomoji_count]):
            if len(pos) == 3:
                px, py, size = pos
            else:
                px, py = pos
                size = rng.randint(*spec.kaomoji_size_range)

            mood = mood_rng.choice(mood_options)
            phase = i * 0.5  # 错开相位

            # 从文法动画配置构建精灵动画 (注入每个精灵的相位)
            sprite_anims = []
            for tmpl in anim_templates:
                anim = dict(tmpl)
                if anim["type"] == "floating":
                    anim["amp"] = float(anim.get("amp", 0.0)) * unit
                    anim["phase"] = phase
                    anim["speed"] = float(anim.get("speed", 1.0)) + mood_rng.random() * 0.5
                elif anim["type"] == "breathing":
                    anim["speed"] = float(anim.get("speed", 2.0)) + mood_rng.random()
                sprite_anims.append(anim)

            sprites.append(
                KaomojiSprite(
                    mood=mood,
                    x=px,
                    y=py,
                    color=ensure_contrast(palette["primary"], outline, 4.5),
                    outline_color=outline,
                    scale=size / 25 * unit,
                    animations=sprite_anims,
                    art=pick_kaomoji(mood, face_rng),
                    margin=margin // 2,
                )
            )

        # === 中心颜文字 ===
        occupied = []
        if spec.has_central_kaomoji:
            central_mood = random.Random(f"{seed}:central").choice(mood_options)
            sprites.append(
                KaomojiSprite(
                    mood=central_mood,
                    x=w / 2,
                    y=h / 2,
                    color=ensure_contrast(palette["accent"], outline, 4.5),
                    outline_color=outline,
                    scale=spec.central_size / 20 * unit,
                    animations=[
                        {"type": "breathing", "amp": spec.breath_amp * 1.5, "speed": 1.5},
                    ],
                    art=pick_kaomoji(central_mood, face_rng),
                    margin=margin // 2,
                )
            )
            center_box = self._face_box(sprites[-1], w / 2 / unit, h / 2 / unit)
            self._push_away(sprites[:-1], center_box)
            occupied.append(center_box)

        if spec.decoration_style != "none":
            deco_sprites = build_decoration_sprites(
                style=spec.decoration_style,
                spec=spec,
                palette=palette,
                width=w,
                height=h,
                rng=random.Random(f"{seed}:decoration"),
                margin=margin,
                font_size=max(_MIN_FONT_SIZE, round(_TEXT_SIZE * unit)),
            )
            sprites.extend(deco_sprites)

        # === 粒子文字 ===
        if spec.particle_chars:
            particle_rng = random.Random(f"{seed}:particles")
            particle_sprites = self._build_particle_sprites(spec, palette, w, h, particle_rng)
            sprites.extend(particle_sprites)

        # === 标题、内容和氛围文字 ===
        sprites.extend(
            self._build_text_sprites(
                spec, palette, w, h, random.Random(f"{seed}:text"), title, occupied
            )
        )

        return sprites

    def _face_box(self, face: Any, x: float, y: float) -> tuple[float, ...]:
        """
        脸的中心放在 (x, y) 时占的范围 - Box of a face centred on (x, y)

        坐标都按 1080 设计尺寸，不随画布取整。
        All coordinates are at the 1080 design size, so no canvas rounds them differently.
        """
        unit = min(self.output_size) / _DESIGN_SIZE
        width, height = (side / unit for side in self.output_size)
        face = copy.copy(face)
        face.scale /= unit
        face.margin = _MARGIN // 2
        text, size = face.layout((width, height))
        box = text_box(text, max(1, round(size)), "left")
        x, y = keep_inside(x, y, box, width, height, face.margin)
        return x + box[0], y + box[1], x + box[2], y + box[3]

    def _push_away(self, faces: list[Any], center_box: tuple[float, ...]) -> None:
        """
        把压住中心脸的小脸往外推 - Push faces outward until they clear the central one

        中心脸很宽时，左右的小脸推到画布边缘还是会压住，这时改为上下移。
        Beside a wide central face the edge of the canvas comes first; such a face
        moves up or down instead.

        参数:
            faces: 周围的颜文字精灵
            center_box: 中心脸占的范围，见 _face_box()
        """
        unit = min(self.output_size) / _DESIGN_SIZE
        width, height = (side / unit for side in self.output_size)
        step = _DESIGN_SIZE * 0.02
        for i, face in enumerate(faces):
            start_x, start_y = face.x / unit, face.y / unit
            dx, dy = start_x - width / 2, start_y - height / 2
            distance = math.hypot(dx, dy)
            if distance < 1:
                # 正好在中心，按序号分散方向 - Exactly at the centre: spread out by index
                dx, dy, distance = math.cos(i * 2.4 + 1.2), math.sin(i * 2.4 + 1.2), 1.0
            headings = ((dx / distance, dy / distance), (0, 1 if dy > 0 else -1))
            spots = (
                (start_x + heading_x * step * n, start_y + heading_y * step * n)
                for heading_x, heading_y in headings
                for n in range(40)
            )
            for x, y in spots:
                if not _overlap(self._face_box(face, x, y), center_box, _MARGIN // 2):
                    face.x, face.y = x * unit, y * unit
                    break

    def _build_text_sprites(
        self,
        spec: SceneSpec,
        palette: dict[str, Any],
        w: int,
        h: int,
        rng: random.Random,
        title: str | None,
        occupied: list[tuple[float, ...]],
    ) -> list[Any]:
        """
        生成标题、内容和氛围文字 - Build the title, the content text and the ambient words

        内容文字断行、缩小、挪开，保证完整可读，画在氛围文字上面。
        Content text is wrapped, shrunk and moved apart so all of it can be read,
        and it is drawn on top of the ambient words.

        排版按 1080 设计尺寸计算，最后才换算成像素，所以小预览图的布局和大图一样。
        The layout is worked out at the 1080 design size and only then turned into
        pixels, so a small preview is laid out like the full image.

        参数:
            occupied: 内容文字要避开的范围，例如中心脸，见 _face_box()
        """
        unit = min(w, h) / _DESIGN_SIZE
        width, height = w / unit, h / unit
        # 小画布上字号不能低于 8 像素 - Small canvases still get fonts of at least 8 px
        min_size = max(1, math.ceil(_MIN_FONT_SIZE / unit))
        elements = list(spec.text_elements)
        if title:
            elements.append(
                {"text": title, "position": (0.5, 0.05), "size": 1.8, "role": "title"}
            )

        ambient: list[Any] = []
        content: list[Any] = []
        taken = list(occupied)
        for elem in elements:
            role = elem.get("role")
            is_content = role in _CONTENT_ROLES
            wanted = round(_TEXT_SIZE * elem.get("size", 1.0))
            ex, ey = elem["position"]
            while True:
                text, size = fit_text(
                    elem["text"], wanted, max_width=width - 2 * _MARGIN, min_size=min_size
                )
                box = text_box(text, size)
                x, y = keep_inside(ex * width, ey * height, box, width, height, _MARGIN)
                if not is_content:
                    break
                spot = self._free_spot(x, y, box, taken, height, _MARGIN)
                if spot is not None:
                    y = spot
                elif size > min_size:
                    # 没有空位，缩小再找 - No free spot: try again with smaller text
                    wanted = max(min_size, int(size * 0.85))
                    continue
                else:
                    self.warnings.append(
                        f"{role} overlaps other text: too much text for a {w}x{h} image"
                    )
                taken.append((x + box[0], y + box[1], x + box[2], y + box[3]))
                break

            # 通过降低颜色亮度模拟透明度；内容文字再提亮到读得清
            # Dimming stands in for opacity; content text is lightened again until readable
            base = palette["primary" if role in ("title", "headline") else "secondary"]
            dim_factor = max(0.2, elem.get("opacity", 1.0))
            color = tuple(int(c * dim_factor) for c in base)
            if is_content:
                color = ensure_contrast(color, palette["bg"], 4.5)

            # 小字周围是暗晕，亮的发光会盖住笔画
            # Small text gets a dark halo, because a bright glow would drown its thin strokes
            glow = palette["glow" if role in ("title", "headline") else "bg"]
            sprite = TextSprite(
                text=text,
                x=x * unit,
                y=y * unit,
                color=color,
                font_size=max(_MIN_FONT_SIZE, int(size * unit)),
                outline_color=palette["bg"],
                glow_color=glow if is_content else None,
                margin=round(_MARGIN * unit) // 2,
                on_top=is_content,
                animations=[
                    {
                        "type": "floating",
                        "amp": 2.0 * unit,
                        "speed": 0.3,
                        "phase": rng.uniform(0, 6.28),
                    },
                ],
            )
            (content if is_content else ambient).append(sprite)

        return ambient + content

    @staticmethod
    def _free_spot(
        x: float,
        y: float,
        box: tuple[int, int, int, int],
        taken: list[tuple[float, ...]],
        height: float,
        margin: int,
    ) -> float | None:
        """
        上下挪动，避开已经放好的内容文字 - Move text up or down until it clears the content placed before it

        没有空位时返回 None - Returns None when there is no free spot
        """
        gap = max(2, margin // 4)

        def is_free(at: float) -> bool:
            if at + box[1] < margin or at + box[3] > height - margin:
                return False
            here = (x + box[0], at + box[1], x + box[2], at + box[3])
            return not any(_overlap(here, other, gap) for other in taken)

        # 候选位置：原处，以及紧贴每个已放文字的上方和下方，近的优先，一样近就往下
        # Candidates: where it is, then right above or below each placed text.
        # The nearest wins, and the lower one when two are equally near
        spots = [y]
        for _, top, _, bottom in taken:
            spots += [top - gap - box[3] - 1, bottom + gap - box[1] + 1]
        spots.sort(key=lambda at: (round(abs(at - y) / gap), at < y))
        return next((at for at in spots if is_free(at)), None)

    def _build_particle_sprites(
        self,
        spec: SceneSpec,
        palette: dict[str, Any],
        w: int,
        h: int,
        rng: random.Random,
    ) -> list[Any]:
        """生成粒子字符精灵"""
        particles: list[Any] = []
        chars = spec.particle_chars
        unit = min(w, h) / _DESIGN_SIZE
        margin = round(_MARGIN * unit / 2)
        count = rng.randint(10, 25)

        for _ in range(count):
            particles.append(
                TextSprite(
                    text=rng.choice(chars),
                    x=rng.uniform(margin, w - margin),
                    y=rng.uniform(margin, h - margin),
                    color=palette["dim"],
                    font_size=max(_MIN_FONT_SIZE, round(_TEXT_SIZE * unit)),
                    margin=margin,
                    animations=[
                        {
                            "type": "floating",
                            "amp": rng.uniform(2, 6) * unit,
                            "speed": rng.uniform(0.2, 0.8),
                            "phase": rng.uniform(0, 6.28),
                        }
                    ],
                )
            )

        return particles

    def _generate_positions(
        self,
        layout_type: str,
        count: int,
        width: int,
        height: int,
        rng: random.Random,
    ) -> list[Any]:
        """根据布局类型生成位置"""
        if layout_type == "random_scatter":
            return random_scatter(width, height, count, rng)
        elif layout_type == "grid_jitter":
            jitter = 30 * min(width, height) / _DESIGN_SIZE
            return grid_with_jitter(width, height, count, rng, jitter=jitter)
        elif layout_type == "spiral":
            return spiral_layout(width, height, count, rng)
        elif layout_type == "force_directed":
            return force_directed_layout(width, height, count, rng, iterations=30)
        elif layout_type == "preset":
            preset = rng.choice(LAYOUT_PRESETS)
            places = cast(list[tuple[int, int, int]], preset["positions"])
            sx, sy = width / _DESIGN_SIZE, height / _DESIGN_SIZE
            return [(x * sx, y * sy, size) for x, y, size in places[:count]]
        else:
            return random_scatter(width, height, count, rng)

    def _mood_from_valence_arousal(
        self, valence: float, arousal: float = 0.0
    ) -> list[str]:
        """
        从效价+唤醒推导颜文字情绪列表

        使用 valence 确定正/负方向，arousal 确定能量级别，
        避免 panic(高唤醒)和 sadness(低唤醒) 使用相同颜文字。
        """
        high_arousal = arousal > 0.3
        low_arousal = arousal < -0.3

        if valence > 0.7:
            if high_arousal:
                return ["euphoria", "excitement", "proud"]
            else:
                return ["love", "relaxed", "happy", "proud"]
        elif valence > 0.3:
            if high_arousal:
                return ["excitement", "happy", "euphoria"]
            else:
                return ["relaxed", "love", "happy"]
        elif valence > 0.0:
            if high_arousal:
                return ["surprised", "excited", "happy"]
            elif low_arousal:
                return ["sleepy", "relaxed", "bored"]
            else:
                return ["neutral", "thinking", "relaxed"]
        elif valence > -0.3:
            if high_arousal:
                return ["confused", "surprised", "anxiety"]
            elif low_arousal:
                return ["bored", "sleepy", "disappointed"]
            else:
                return ["confused", "thinking", "disappointed"]
        elif valence > -0.6:
            if high_arousal:
                return ["anxiety", "fear", "angry"]
            else:
                return ["sad", "lonely", "disappointed"]
        else:
            if high_arousal:
                return ["panic", "fear", "angry"]
            else:
                return ["sad", "lonely", "disappointed", "fear"]
