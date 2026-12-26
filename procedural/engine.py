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

    2. PostFX 链和背景填充:
       params["_postfx_chain"] 逐个改 buffer，bg_fill() 填上 bg=None 的格子

    3. Buffer → Image:
       buffer_to_image() → 按情绪调亮度，画面不低于亮度下限 → lift_levels() → upscale_image()
       (给了 char_size 时，亮度之后改用 draw_characters() 直接画出输出分辨率的图像)

    4. Sprite 层 (坐标是输出图像的像素):
       for sprite in sprites: sprite.render(img, time)

    5. 后处理:
       filter + contrast + brightness

    6. on_top 的精灵最后画，不受滤镜影响

用法示例::

    from procedural.engine import Engine
    from procedural.effects import get_effect
    from procedural.layers import TextSprite

    engine = Engine(internal_size=(160, 160), output_size=(1080, 1080))
    effect = get_effect('plasma')
    sprites = [TextSprite('HELLO', x=540, y=540, color='#00ff00', font_size=96)]

    # 渲染单帧
    frame = engine.render_frame(effect, sprites, time=0.0, frame=0, seed=42)
    frame.save('single_frame.png')

    # 渲染动画并保存 GIF
    frames = engine.render_video(effect, duration=3.0, fps=15, sprites=sprites, seed=42)
    engine.save_gif(frames, '/workspace/media/output.gif', fps=15)

    # 保存 MP4 (需要系统安装 FFmpeg，直接编码原始帧，不经过 GIF)
    engine.save_mp4(frames, '/workspace/media/output.mp4', fps=15)
"""

import os
import random
import shutil
import subprocess
import sys
import tempfile
import time as _time

from PIL import ImageEnhance, ImageFilter

from .types import Context, Cell
from .renderer import (
    buffer_to_image,
    draw_characters,
    lift_levels,
    picture_level,
    upscale_image,
)

# 画面亮度的默认下限 (见 picture_level)，和暗场景最多提亮几倍
# Default lower limit for the brightness of a picture (see picture_level), and the
# most a dark scene is brightened to reach it
_BRIGHTNESS_FLOOR = 0.14
_MAX_LIFT = 3.0

__all__ = [
    "Engine",
    "Mp4Writer",
    "frame_count",
    "gif_timing",
]


def _log(message):
    """进度输出到 stderr，stdout 只留给 JSON - Progress goes to stderr, stdout carries only JSON"""
    print(message, file=sys.stderr)


def frame_count(duration, fps):
    """时长和帧率换算成帧数，至少 1 帧 - Frames for a duration, at least one"""
    return max(1, round(duration * fps))


# 浏览器把更短的 GIF 延迟放慢到 100 毫秒 - Browsers slow shorter GIF delays down to 100 ms
_MIN_GIF_DELAY = 2


def gif_timing(count, fps):
    """
    GIF 显示哪些帧、各停多久 - Which frames a GIF shows, and for how long

    GIF 的延迟只能是整数个 1/100 秒。逐帧取整会越差越多，所以取整的是每帧的
    开始时间，长短交替，总时长不变。每帧至少 2/100 秒，因此超过 50 fps 时要跳帧。
    GIF delays are whole hundredths of a second. Rounding each delay would add
    up, so the start times are rounded instead: delays alternate and the total
    stays right. A frame lasts at least 2 hundredths, so above 50 fps some are
    skipped.

    Returns:
        list[(帧编号, 毫秒)]
    """
    step = max(_MIN_GIF_DELAY, 100 / fps)
    shown = max(1, round(count * 100 / fps / step))
    starts = [round(i * step) for i in range(shown + 1)]
    return [
        (min(count - 1, int(i * step * fps / 100 + 1e-6)), (end - start) * 10)
        for i, (start, end) in enumerate(zip(starts, starts[1:]))
    ]


class Engine:
    """
    程序化生成引擎 - Procedural Generation Engine

    协调效果渲染、精灵叠加、图像后处理的完整管线。
    支持单帧渲染、多帧序列生成和 GIF 输出。

    属性:
        internal_size: 内部渲染分辨率 (width, height)，如 (160, 160)
        output_size: 最终输出分辨率 (width, height)，如 (1080, 1080)
        char_size: 背景字符在输出图像里的高度 (像素)。默认 None：每格放大成一个色块，看不出字形
        gradient_name: ASCII 梯度名称 (传递给 buffer_to_image)
        color_scheme: 只用于背景填充，_bg_fill_spec 没写 color_scheme、也没有调色板时才起作用；
            不改变效果的颜色，要给效果上色，在 params 里给 _palette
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
        char_size=None,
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
        5. PostFX 链，再用 bg_fill 填背景
        6. Buffer → 图像，按情绪调亮度并守住亮度下限
        7. 上采样到最终分辨率 (有 char_size 时直接画字符)
        8. 渲染 sprites，坐标是输出图像的像素
        9. 滤镜、对比度、亮度，最后渲染 on_top 的 sprites (标题、指标等要读的文字)

        Args:
            effect: 效果实例 (实现 Effect Protocol: pre/main/post)
            sprites: 精灵列表 (Sprite 实例，可选)
            time: 当前时间 (秒)
            frame: 当前帧号
            seed: 随机种子
            params: 效果参数字典 (可选)，也放引擎自己的设置:
                warmth, saturation, brightness: 情绪推出的颜色和亮度 (0-1)
                _palette: 颜色列表，效果按它上色。cppn 默认用自己的颜色，再给 _palette_forced: True 才按它上色
                _postfx_chain: [{"type": "vignette", "strength": 0.5}, ...]
                _bg_fill_spec: 背景填充规格，见 bg_fill()。不给时填一层 noise_field
                _postprocess_spec: {"filter_mode", "contrast", "blur_radius", "brightness_adjust"}，
                    写了的项优先于 Engine 的 sharpen 和 contrast
                _brightness_floor: 画面亮度的下限，见 picture_level()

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

        # 5c. 去除 Cell 别名 (某些效果复用 Cell 对象，bg_fill 会改 cell.bg，共用的只会按第一个像素填充)
        #     Some effects reuse Cell objects. bg_fill sets cell.bg, so a shared cell
        #     would keep the fill of its first pixel
        for _y in range(h):
            for _x in range(w):
                _c = buffer[_y][_x]
                buffer[_y][_x] = Cell(_c.char_idx, _c.fg, _c.bg)

        # 5d. 第二渲染通道背景填充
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
        texture = bg_fill(buffer, w, h, seed, _bg_spec)

        # 6. Buffer → 低分辨率图像
        img = buffer_to_image(
            buffer,
            char_size=1,
            gradient_name=self.gradient_name,
            color_scheme=self.color_scheme,
        )

        # 6a. 情感亮度缩放 (brightness 从 emotion -> pipeline -> engine)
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
        dim_factor = max(0.0, min(1.0, dim_factor))

        # 下限管的是画面，不是系数：场景本身有多亮差别很大，同一个系数会让其中一些接近全黑
        # The floor is on the picture, not on the factor. Scenes differ a lot in how
        # bright they are to begin with, so the same factor leaves some almost black
        _pp_spec = params.get("_postprocess_spec", {})
        level = picture_level(img)
        if level > 0:
            # 后处理的 brightness_adjust 还会压暗，先补回来
            # Make up for the brightness_adjust that post-processing applies later
            loss = max(0.1, min(1.0, _pp_spec.get("brightness_adjust", 1.0)))
            brightness_floor = params.get("_brightness_floor", _BRIGHTNESS_FLOOR) / loss
            dim_factor = max(dim_factor, min(_MAX_LIFT, brightness_floor / level))

        # 后处理会压低对比度时，画面先多留一些 - Make up for contrast that post-processing takes away
        contrast_loss = min(1.0, _pp_spec.get("contrast", self.contrast))
        if self.char_size:
            # 6b-7. 直接在输出分辨率画出字符，上面的小图只用来定亮度。精灵盖住的格子留空，
            #       字符和脸不会混在一起
            #       Draw real characters at the output resolution; the small image above
            #       only sets the brightness. Cells under a sprite stay blank, so
            #       characters and faces do not run into each other
            if texture and not any(cell.char_idx for row in buffer for cell in row):
                # 主效果整个是空的，就用背景纹理的字符，画面里总有字符可看
                # The main effect is blank all over: show the texture's characters instead
                for row, texture_row in zip(buffer, texture):
                    for cell, strength in zip(row, texture_row):
                        cell.char_idx, cell.fg = strength.char_idx, cell.bg
            boxes = [sprite.box(self.output_size, time) for sprite in sprites]
            img = draw_characters(
                buffer,
                self.output_size,
                self.char_size,
                gradient_name=self.gradient_name,
                covered=[box for box in boxes if box is not None],
                brightness=dim_factor,
                contrast_loss=contrast_loss,
            )
            if _pp_spec.get("filter_mode") == "blur":
                _pp_spec = {**_pp_spec, "filter_mode": "none"}
        else:
            if not 0.98 <= dim_factor <= 1.0:
                img = img.point([min(255, int(v * dim_factor)) for v in range(256)] * 3)

            # 6b. 几乎全黑的画面拉开到看得见
            img = lift_levels(img, loss=contrast_loss)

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
    def save_gif(frames, output_path, fps=15, count=None):
        """
        保存为 GIF - Save Frames as GIF

        使用 Pillow 将帧列表保存为循环 GIF 动画，总时长和 帧数 / fps 一致。
        超过 50 fps 时会跳过一部分帧，见 gif_timing()。

        Args:
            frames: PIL Image 列表，或逐帧产出的迭代器 (至少 1 帧)
            output_path: 输出文件路径 (如 '/workspace/media/output.gif')
            fps: GIF 帧率 (默认 15)
            count: 帧数。frames 是迭代器时给出，就不用把所有帧留在内存里

        Raises:
            ValueError: 如果 frames 为空

        示例::

            Engine.save_gif(frames, '/workspace/media/animation.gif', fps=15)
        """
        if count is None:
            frames = list(frames)
            count = len(frames)
        if not count:
            raise ValueError("frames 列表为空，无法保存 GIF")

        delays = dict(gif_timing(count, fps))
        # 走完整个迭代器：被跳过的帧可能还要写进 MP4
        # Run through every frame: the skipped ones may still go into an MP4
        shown = (frame for i, frame in enumerate(frames) if i in delays)
        first = next(shown)

        _log(f"保存 GIF: {output_path} ({count} 帧, {fps}fps)")
        # 自己打开文件：Pillow 被 Ctrl-C 打断时不会关，Windows 上就删不掉半个文件
        # Open the file here: Pillow leaves it open on Ctrl-C, and Windows cannot
        # delete a file that is open
        with open(output_path, "wb") as f:
            first.save(
                f,
                "GIF",
                save_all=True,
                append_images=shown,
                duration=list(delays.values()),
                loop=0,
                optimize=True,
            )
        _log(f"GIF 保存完成: {output_path}")

    @staticmethod
    def save_mp4(frames, output_path, fps=15):
        """
        保存为 MP4 - Save Frames as MP4 via FFmpeg subprocess

        FFmpeg 未安装或编码失败时返回 False，原因写到 stderr（优雅降级）。
        要拿到原因，或者一边渲染一边编码，用 Mp4Writer。

        Args:
            frames: PIL Image 列表或迭代器
            output_path: 输出文件路径 (如 '/workspace/media/output.mp4')
            fps: 视频帧率 (默认 15)

        Returns:
            bool: True 如果成功, False 如果 FFmpeg 不可用或转换失败

        示例::

            success = Engine.save_mp4(frames, '/workspace/media/animation.mp4', fps=15)
            if not success:
                print("FFmpeg not available, MP4 skipped")
        """
        with Mp4Writer(output_path, fps=fps) as mp4:
            for frame in frames:
                mp4.write(frame)
        return mp4.error is None


def _find_ffmpeg():
    """FFmpeg 的路径，找不到时为 None - Path of FFmpeg, None if there is none"""
    return (
        os.environ.get("FFMPEG_BIN")
        or shutil.which("ffmpeg")
        or shutil.which("ffmpeg", path="/usr/local/bin:/usr/bin")
    )


class Mp4Writer:
    """
    把帧直接送进 FFmpeg - Feed frames straight into FFmpeg

    原始像素逐帧写进 FFmpeg 的标准输入，颜色、帧数和时长都不经过 GIF。
    编码出错不会抛异常，也不影响正在进行的渲染，原因留在 error 里。
    Raw pixels go to FFmpeg one frame at a time, so colors, frame count and
    duration do not pass through a GIF. A failed encode does not raise or stop
    the render; the reason is left in `error`.

    示例::

        with Mp4Writer('/workspace/media/animation.mp4', fps=15) as mp4:
            Engine.save_gif(mp4.tee(frames), '/workspace/media/animation.gif', fps=15)
        if mp4.error:
            print(mp4.error)
    """

    def __init__(self, output_path, fps=15):
        self.output_path = output_path
        self.fps = fps
        self.error = None
        self._process = None
        self._log_file = None
        self._closed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None and self._process is not None:
            self._process.kill()
        self.close()

    def _start(self, size):
        """第一帧到了才知道尺寸，这时启动 FFmpeg - Start FFmpeg once the first frame gives the size"""
        ffmpeg = _find_ffmpeg()
        if ffmpeg is None:
            self.error = "FFmpeg not found; install it or set FFMPEG_BIN"
            return
        command = [
            ffmpeg, "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{size[0]}x{size[1]}", "-r", str(self.fps), "-i", "-",
            # yuv420p 要求宽高为偶数。HD 播放器按 bt709 解码，所以按 bt709 编码并写明
            # yuv420p needs even sides. Players decode HD as bt709, so encode and tag it as that
            "-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2,scale=out_color_matrix=bt709:out_range=tv",
            "-pix_fmt", "yuv420p",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart",
            self.output_path,
        ]  # fmt: skip
        self._log_file = tempfile.TemporaryFile()
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=self._log_file,
            )
        except OSError as e:
            self.error = f"FFmpeg could not be started: {e}"

    def write(self, frame):
        """写一帧，出错之后的帧直接忽略 - Write a frame; ignored once an error has occurred"""
        if self.error:
            return
        if self._process is None:
            self._start(frame.size)
            if self.error:
                return
        try:
            self._process.stdin.write(frame.convert("RGB").tobytes())
        except OSError as e:  # FFmpeg 提前退出 - FFmpeg has quit
            self.error = f"it stopped reading early ({e})"
            self.close()

    def tee(self, frames):
        """逐帧写入并原样传下去 - Write each frame and pass it on"""
        for frame in frames:
            self.write(frame)
            yield frame

    def close(self):
        """收尾并检查结果，失败时删掉残缺的文件 - Finish, and remove the file if it is incomplete"""
        if self._closed:
            return
        self._closed = True
        if self._process is not None:
            try:
                self._process.stdin.close()
            except OSError as e:  # 缓冲区里剩下的数据写不进去 - The rest of the buffer had no reader
                self.error = f"it stopped reading early ({e})"
            code = self._process.wait()
            if code:
                self.error = f"exit code {code}"
            elif not self.error and not os.path.isfile(self.output_path):
                self.error = "it wrote no file"
            if self.error:
                self._log_file.seek(0)
                details = self._log_file.read().decode(errors="replace").strip()
                self.error = f"FFmpeg failed: {details or self.error}"
                if os.path.isfile(self.output_path):
                    os.remove(self.output_path)
        elif self.error is None:
            self.error = "there are no frames"
        if self._log_file is not None:
            self._log_file.close()
        if self.error:
            _log(f"未生成 MP4: {self.error}")
        else:
            _log(f"MP4 保存完成: {self.output_path}")
