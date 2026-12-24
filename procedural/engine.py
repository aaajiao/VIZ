"""
程序化生成引擎 - Procedural Generation Engine

核心编排器，协调效果层、精灵层和渲染管线，生成动画帧序列并输出 GIF/MP4。

渲染流程::

    1. Effect 层:
       context = Context(...)
       buffer = init_buffer()
       state = effect.pre(context, buffer)
       for y, x: buffer[y][x] = effect.main(x, y, context, state)
       effect.post(context, buffer, state)

    2. Buffer → Image:
       img_low = buffer_to_image(buffer)

    3. Sprite 层:
       for sprite in sprites: sprite.render(img_low, time)

    4. 上采样:
       img_high = upscale_image(img_low, output_size)

    5. 后处理:
       sharpen + contrast enhancement

用法示例::

    from procedural.engine import Engine
    from procedural.effects import get_effect
    from procedural.layers import TextSprite

    engine = Engine(internal_size=(160, 160), output_size=(1080, 1080))
    effect = get_effect('plasma')
    sprites = [TextSprite('HELLO', x=80, y=80, color='#00ff00')]

    # 渲染单帧
    frame = engine.render_frame(effect, sprites, time=0.0, frame=0, seed=42)
    frame.save('single_frame.png')

    # 渲染动画并保存 GIF
    frames = engine.render_video(effect, duration=3.0, fps=15, sprites=sprites, seed=42)
    engine.save_gif(frames, '/workspace/media/output.gif', fps=15)

    # 保存 MP4 (需要系统安装 FFmpeg)
    engine.save_mp4(frames, '/workspace/media/output.mp4', fps=15)
"""

import random
import sys
import time as _time

from PIL import ImageEnhance, ImageFilter

from .types import Context, Cell, Buffer
from .renderer import buffer_to_image, lift_levels, upscale_image

__all__ = [
    "Engine",
    "frame_count",
]


def _log(message):
    """进度输出到 stderr，stdout 只留给 JSON - Progress goes to stderr, stdout carries only JSON"""
    print(message, file=sys.stderr)


def frame_count(duration, fps):
    """时长和帧率换算成帧数，至少 1 帧 - Frames for a duration, at least one"""
    return max(1, round(duration * fps))


class Engine:
    """
    程序化生成引擎 - Procedural Generation Engine

    协调效果渲染、精灵叠加、图像后处理的完整管线。
    支持单帧渲染、多帧序列生成和 GIF 输出。

    属性:
        internal_size: 内部渲染分辨率 (width, height)，如 (160, 160)
        output_size: 最终输出分辨率 (width, height)，如 (1080, 1080)
        char_size: 每个字符单元的像素尺寸 (默认 1，即 1:1 映射)
        gradient_name: ASCII 梯度名称 (传递给 buffer_to_image)
        color_scheme: 颜色方案 (传递给 buffer_to_image)
        sharpen: 是否应用锐化后处理 (默认 True)
        contrast: 对比度增强系数 (默认 1.2，1.0 = 不增强)

    示例::

        engine = Engine(
            internal_size=(160, 160),
            output_size=(1080, 1080),
            sharpen=True,
            contrast=1.4,
        )
    """

    def __init__(
        self,
        internal_size=(160, 160),
        output_size=(1080, 1080),
        char_size=1,
        gradient_name="default",
        color_scheme="heat",
        sharpen=True,
        contrast=1.2,
    ):
        self.internal_size = internal_size
        self.output_size = output_size
        self.char_size = char_size
        self.gradient_name = gradient_name
        self.color_scheme = color_scheme
        self.sharpen = sharpen
        self.contrast = contrast

    def _init_buffer(self, width, height):
        """
        创建空白缓冲区 - Initialize Empty Buffer

        创建 height x width 的 2D Cell 数组，所有单元初始化为
        黑色空格 (char_idx=0, fg=black, bg=None)。

        Args:
            width: 缓冲区宽度
            height: 缓冲区高度

        Returns:
            Buffer (list[list[Cell]])
        """
        return [
            [Cell(char_idx=0, fg=(0, 0, 0), bg=None) for _ in range(width)]
            for _ in range(height)
        ]

    def _postprocess(self, image, spec=None):
        """
        后处理 - Apply Post-Processing Effects

        支持多种滤镜模式: sharpen / blur / detail / none。
        对比度和亮度从 spec 或实例默认值获取。

        Args:
            image: PIL Image 对象
            spec: 可选后处理规格 dict (filter_mode, contrast, brightness_adjust)

        Returns:
            处理后的 PIL Image
        """
        if spec is None:
            spec = {}

        filter_mode = spec.get("filter_mode", "sharpen" if self.sharpen else "none")
        if filter_mode == "sharpen":
            image = image.filter(ImageFilter.SHARPEN)
        elif filter_mode == "blur":
            # 半径按 1080 设计 - The radius is designed for 1080 px
            blur_radius = spec.get("blur_radius", 1.0) * min(image.size) / 1080
            image = image.filter(ImageFilter.GaussianBlur(radius=blur_radius))
        elif filter_mode == "detail":
            image = image.filter(ImageFilter.DETAIL)

        contrast = spec.get("contrast", self.contrast)
        if contrast != 1.0:
            image = ImageEnhance.Contrast(image).enhance(contrast)

        brightness_adjust = spec.get("brightness_adjust", 1.0)
        if brightness_adjust != 1.0:
            image = ImageEnhance.Brightness(image).enhance(brightness_adjust)

        return image

    def render_frame(
        self,
        effect,
        sprites=None,
        time=0.0,
        frame=0,
        seed=42,
        params=None,
    ):
        """
        渲染单帧 - Render Single Frame

        完整的单帧渲染流程:
        1. 创建 Context 和 Buffer
        2. 调用 effect.pre() 预处理
        3. 逐像素调用 effect.main() 填充 Buffer
        4. 调用 effect.post() 后处理
        5. Buffer → 低分辨率图像
        6. 渲染 sprites 到图像
        7. 上采样到最终分辨率
        8. 应用后处理 (sharpen + contrast)
        9. 渲染 on_top 的 sprites (标题、指标等要读的文字)

        Args:
            effect: 效果实例 (实现 Effect Protocol: pre/main/post)
            sprites: 精灵列表 (Sprite 实例，可选)
            time: 当前时间 (秒)
            frame: 当前帧号
            seed: 随机种子
            params: 效果参数字典 (可选)

        Returns:
            PIL Image - 渲染完成的帧图像 (output_size 分辨率)

        示例::

            from procedural.effects import get_effect
            engine = Engine()
            effect = get_effect('plasma')
            img = engine.render_frame(effect, time=1.5, frame=45, seed=42)
            img.save('frame.png')
        """
        if sprites is None:
            sprites = []
        if params is None:
            params = {}

        w, h = self.internal_size

        # 1. 创建渲染上下文
        rng = random.Random(seed)
        ctx = Context(
            width=w,
            height=h,
            time=time,
            frame=frame,
            seed=seed,
            rng=rng,
            params=params,
        )

        # 2. 初始化缓冲区
        buffer = self._init_buffer(w, h)

        # 3. 预处理阶段
        state = effect.pre(ctx, buffer)
        if state is None:
            state = {}

        # 4. 主渲染 - 逐像素填充 buffer
        for y in range(h):
            for x in range(w):
                cell = effect.main(x, y, ctx, state)
                if cell is not None:
                    buffer[y][x] = cell

        # 5. 后处理阶段
        effect.post(ctx, buffer, state)

        # 5b. 后处理特效链 (PostFX)
        postfx_chain = params.get("_postfx_chain", [])
        if postfx_chain:
            from procedural.postfx import POSTFX_REGISTRY
            for fx in postfx_chain:
                fx_type = fx.get("type", "")
                fx_fn = POSTFX_REGISTRY.get(fx_type)
                if fx_fn:
                    fx_kwargs = {k: v for k, v in fx.items() if k != "type"}
                    fx_kwargs["_time"] = ctx.time
                    fx_fn(buffer, **fx_kwargs)

        # 5c-pre. 去除 Cell 别名 (某些效果复用 Cell 对象，直接修改会导致多次缩放)
        for _y in range(h):
            for _x in range(w):
                _c = buffer[_y][_x]
                buffer[_y][_x] = Cell(_c.char_idx, _c.fg, _c.bg)

        # 5c-fill. 第二渲染通道背景填充
        from procedural.bg_fill import bg_fill
        _bg_spec = params.get("_bg_fill_spec", {})
        if not _bg_spec:
            _bg_spec = {
                "effect": "noise_field",
                "effect_params": {},
                "color_mode": "scheme",
                "color_scheme": self.color_scheme,
                "warmth": params.get("warmth", 0.5),
                "saturation": params.get("saturation", 0.9),
                "dim": 0.30,
            }
        _bg_spec.setdefault("color_scheme", self.color_scheme)
        _bg_spec.setdefault("warmth", params.get("warmth", 0.5))
        _bg_spec.setdefault("saturation", params.get("saturation", 0.9))
        if params.get("_palette"):
            _bg_spec.setdefault("palette", params["_palette"])
        _bg_spec["_time"] = ctx.time
        bg_fill(buffer, w, h, seed, _bg_spec)

        # 5c. 情感亮度缩放 (brightness 从 emotion -> pipeline -> engine)
        brightness = params.get("brightness", 1.0)
        saturation = params.get("saturation", 1.0)

        # saturation 仅提供轻微调节 (最多降 15%)，不再大幅压暗
        sat_adjust = 1.0
        if saturation < 0.6:
            sat_adjust = 0.85 + (saturation / 0.6) * 0.15

        base_factor = brightness * sat_adjust

        # 随机抖动: 同一 seed 一致，不同 seed 有变化
        _jitter_rng = random.Random(seed ^ 0xB817)
        dim_factor = base_factor + _jitter_rng.uniform(-0.12, 0.12)
        brightness_floor = max(0.08, params.get("_brightness_floor", 0.20))
        dim_factor = max(brightness_floor, min(1.0, dim_factor))

        if dim_factor < 0.98:
            for row in buffer:
                for cell in row:
                    r, g, b = cell.fg
                    cell.fg = (int(r * dim_factor), int(g * dim_factor), int(b * dim_factor))
                    if cell.bg is not None:
                        br, bg_, bb = cell.bg
                        cell.bg = (int(br * dim_factor), int(bg_ * dim_factor), int(bb * dim_factor))

        # 6. Buffer → 低分辨率图像
        img = buffer_to_image(
            buffer,
            char_size=self.char_size,
            gradient_name=self.gradient_name,
            color_scheme=self.color_scheme,
        )

        # 6b. 几乎全黑的画面拉开到看得见 (后处理会压低对比度时多留一些)
        _pp_spec = params.get("_postprocess_spec", {})
        img = lift_levels(img, loss=min(1.0, _pp_spec.get("contrast", self.contrast)))

        # 7. 上采样到输出分辨率 (精灵坐标在输出空间，必须先上采样)
        img = upscale_image(img, self.output_size)

        # 8. 渲染精灵层到输出分辨率图像
        for sprite in sprites:
            if not sprite.on_top:
                sprite.render(img, time=time)

        # 9. 后处理 (多模式: sharpen/blur/detail/none + contrast + brightness)
        img = self._postprocess(img, spec=_pp_spec)

        # 10. 要读的文字最后画，不被模糊或压低对比度
        #     Text that has to be read comes last, so no filter blurs or fades it
        for sprite in sprites:
            if sprite.on_top:
                sprite.render(img, time=time)

        return img

    def render_video(
        self,
        effect,
        duration=3.0,
        fps=15,
        sprites=None,
        seed=42,
        params=None,
    ):
        """
        渲染多帧序列 - Render Video Frame Sequence

        按指定时长和帧率生成连续帧序列。
        每帧以 frame/fps 计算时间，保证动画连续性。

        Args:
            effect: 效果实例 (实现 Effect Protocol)
            duration: 动画时长 (秒，默认 3.0)
            fps: 帧率 (默认 15)
            sprites: 精灵列表 (可选)
            seed: 随机种子 (所有帧使用相同种子)
            params: 效果参数字典 (可选)

        Returns:
            list[PIL.Image] - 帧图像列表

        示例::

            engine = Engine()
            effect = get_effect('plasma')
            frames = engine.render_video(effect, duration=2.0, fps=15, seed=42)
            engine.save_gif(frames, '/workspace/media/plasma.gif')
        """
        if sprites is None:
            sprites = []
        if params is None:
            params = {}

        total_frames = frame_count(duration, fps)
        frames = []

        _log(f"渲染 {total_frames} 帧 ({duration}s @ {fps}fps)...")
        start_time = _time.time()

        for i in range(total_frames):
            t = i / fps
            frame_img = self.render_frame(
                effect=effect,
                sprites=sprites,
                time=t,
                frame=i,
                seed=seed,
                params=params,
            )
            frames.append(frame_img)

            # 进度打印 (每 30 帧)
            if (i + 1) % 30 == 0 or (i + 1) == total_frames:
                elapsed = _time.time() - start_time
                rate = (i + 1) / elapsed if elapsed > 0 else 0
                _log(
                    f"  进度: {i + 1}/{total_frames} 帧 ({elapsed:.1f}s, {rate:.1f} fps)"
                )

        elapsed = _time.time() - start_time
        _log(
            f"渲染完成: {total_frames} 帧, {elapsed:.1f}s ({total_frames / elapsed:.1f} fps)"
        )

        return frames

    @staticmethod
    def save_gif(frames, output_path, fps=15):
        """
        保存为 GIF - Save Frames as GIF

        使用 Pillow 将帧列表保存为循环 GIF 动画。

        Args:
            frames: PIL Image 列表 (至少 1 帧)
            output_path: 输出文件路径 (如 '/workspace/media/output.gif')
            fps: GIF 帧率 (默认 15)

        Raises:
            ValueError: 如果 frames 为空

        示例::

            Engine.save_gif(frames, '/workspace/media/animation.gif', fps=15)
        """
        if not frames:
            raise ValueError("frames 列表为空，无法保存 GIF")

        duration_ms = int(1000 / fps)

        _log(f"保存 GIF: {output_path} ({len(frames)} 帧, {fps}fps)")

        if len(frames) == 1:
            frames[0].save(output_path, "GIF", optimize=True)
        else:
            frames[0].save(
                output_path,
                save_all=True,
                append_images=frames[1:],
                duration=duration_ms,
                loop=0,
                optimize=True,
            )

        _log(f"GIF 保存完成: {output_path}")

    @staticmethod
    def save_mp4(frames, output_path, fps=15):
        """
        保存为 MP4 - Save Frames as MP4 via FFmpeg subprocess

        先将帧保存为临时 GIF，再用 FFmpeg 转换为 MP4。
        如果 FFmpeg 未安装，静默返回 False（优雅降级）。

        Args:
            frames: PIL Image 列表 (至少 1 帧)
            output_path: 输出文件路径 (如 '/workspace/media/output.mp4')
            fps: 视频帧率 (默认 15)

        Returns:
            bool: True 如果成功, False 如果 FFmpeg 不可用或转换失败

        示例::

            success = Engine.save_mp4(frames, '/workspace/media/animation.mp4', fps=15)
            if not success:
                print("FFmpeg not available, MP4 skipped")
        """
        import os
        import shutil
        import subprocess
        import tempfile

        if not frames:
            return False

        ffmpeg_bin = os.environ.get("FFMPEG_BIN") or shutil.which("ffmpeg")
        if not ffmpeg_bin:
            for p in ("/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
                if os.path.isfile(p) and os.access(p, os.X_OK):
                    ffmpeg_bin = p
                    break
        if not ffmpeg_bin:
            _log("FFmpeg 未安装，跳过 MP4 输出")
            return False

        # Use actual frame dimensions (may not be 1080x1080)
        out_w, out_h = frames[0].size
        # yuv420p requires even dimensions
        out_w = out_w if out_w % 2 == 0 else out_w - 1
        out_h = out_h if out_h % 2 == 0 else out_h - 1

        gif_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".gif", delete=False) as tmp:
                gif_path = tmp.name

            Engine.save_gif(frames, gif_path, fps=fps)

            _log(f"转换 MP4: {output_path}")
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    gif_path,
                    "-movflags",
                    "faststart",
                    "-pix_fmt",
                    "yuv420p",
                    "-vf",
                    f"fps={fps},scale={out_w}:{out_h}:flags=neighbor",
                    output_path,
                ],
                check=True,
                capture_output=True,
                # FFmpeg 会把 stdin 当按键读，吃掉调用方的输入
                # FFmpeg reads stdin as keystrokes and would eat the caller's input
                stdin=subprocess.DEVNULL,
            )
            _log(f"MP4 保存完成: {output_path}")
            return True

        except FileNotFoundError:
            _log("FFmpeg 未安装，跳过 MP4 输出")
            return False
        except subprocess.CalledProcessError as e:
            _log(f"FFmpeg 转换失败: {e.stderr.decode() if e.stderr else str(e)}")
            return False
        finally:
            if gif_path and os.path.exists(gif_path):
                os.remove(gif_path)
