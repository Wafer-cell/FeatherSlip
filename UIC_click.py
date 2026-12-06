from PIL import Image, ImageDraw, ImageGrab, ImageFont, ImageOps
import PIL
import time
import base64
import io
import os

import utils

PNG_SIZE_LIMIT = 4 * 1024 * 1024

def draw_grid(region_img, rows=4, cols=4):
    img = region_img.copy()
    draw = ImageDraw.Draw(img)
    w, h = img.size
    font = ImageFont.truetype("consola.ttf", 36)

    for r in range(1, rows):
        y = int(r * h / rows)
        draw.line([(0, y), (w, y)], fill=(255, 0, 0), width=2)

    for c in range(1, cols):
        x = int(c * w / cols)
        draw.line([(x, 0), (x, h)], fill=(255, 0, 0), width=2)

    for r in range(rows):
        for c in range(cols):
            label = f"{chr(65 + r)}{c + 1}"
            x = int((c + 0.5) * w / cols)
            y = int((r + 0.5) * h / rows)
            draw.text((x, y), label, fill=(255, 0, 0), anchor="mm",font=font)

    return img

def crop_cell(full_img, cell, rows=4, cols=4):
    r = ord(cell[0]) - 65        
    c = int(cell[1:]) - 1         
    w, h = full_img.size
    x0 = int(c * w / cols)
    y0 = int(r * h / rows)
    x1 = int((c + 1) * w / cols)
    y1 = int((r + 1) * h / rows)
    return (x0, y0), full_img.crop((x0, y0, x1, y1))

GRID_STEP = 24      # 目标点间距(px); 比旧的 40px 更密, 靠缩小准星来换清晰度
MAX_LABEL = 26      # 行标签 a..z, 与 tool_defs 里 position 的 ^[a-z]\\d{1,2}$ 对齐
GUTTER = 18         # 上/左侧刻度条宽度
DOT_RADIUS = 3      # 准星外圈半径

def draw_dots(region_img, dot_radius=DOT_RADIUS, color=(255, 0, 0, 255)):
    """在区块图上叠一层可点坐标点。

    输出图比原图大 GUTTER 像素(上、左各留一条刻度条), 但返回的 points 仍然是
    **原图坐标系**下的点击点, 不含刻度条偏移 —— main.click_process 里
    fx + lx 的换算因此不需要改动。
    """
    src = region_img.convert("RGB")
    w, h = src.size

    cols = max(1, min(MAX_LABEL, w // GRID_STEP))
    rows = max(1, min(MAX_LABEL, h // GRID_STEP))

    try:
        font = ImageFont.truetype("consola.ttf", 12)
    except OSError:
        font = ImageFont.load_default()

    canvas = Image.new("RGB", (w + GUTTER, h + GUTTER), (28, 28, 28))
    canvas.paste(src, (GUTTER, GUTTER))

    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle([0, 0, canvas.size[0], GUTTER - 1], fill=(38, 38, 38, 255))
    draw.rectangle([0, 0, GUTTER - 1, canvas.size[1]], fill=(38, 38, 38, 255))

    points = []
    for r in range(rows):
        py = int((r + 0.5) * h / rows)
        row_points = []
        for c in range(cols):
            px = int((c + 0.5) * w / cols)
            cx, cy = px + GUTTER, py + GUTTER
            draw.ellipse([cx - dot_radius, cy - dot_radius,
                          cx + dot_radius, cy + dot_radius],
                         outline=color, width=1)
            draw.ellipse([cx - 1, cy - 1, cx + 1, cy + 1], fill=(255, 255, 255, 255))
            row_points.append((px, py))
        points.append(row_points)

    img = Image.alpha_composite(canvas.convert("RGBA"), overlay)

    # 刻度条最后画, 压住准星也不会被盖掉
    draw = ImageDraw.Draw(img)
    tick = (255, 214, 102, 255)
    for c in range(cols):
        px = int((c + 0.5) * w / cols) + GUTTER
        draw.text((px, GUTTER // 2), str(c + 1), fill=tick, anchor="mm", font=font)
    for r in range(rows):
        py = int((r + 0.5) * h / rows) + GUTTER
        draw.text((GUTTER // 2, py), chr(97 + r), fill=tick, anchor="mm", font=font)

    return img.convert("RGB"), points

def debug_entrance():
    full_img = ImageGrab.grab()
    full_img.show()
    full_img.save(str(utils.rel2abs_convertor("./full.png")))
    time.sleep(2)
    grided = draw_grid(full_img)
    grided.show()
    grided.save(str(utils.rel2abs_convertor("./grid.png")))
    time.sleep(2)
    pos,croped = crop_cell(full_img,"A3")
    croped.show()
    croped.save(str(utils.rel2abs_convertor("./crop.png")))
    time.sleep(2)
    dotted,pt = draw_dots(croped)
    dotted.show()
    dotted.save(str(utils.rel2abs_convertor("./dotted.png")))
    time.sleep(2)

def screenshot():
    return ImageGrab.grab()

def generate_image_message(img):
    _p = str(utils.rel2abs_convertor("./image.png"))
    img.save(_p)
    with open(_p,"rb") as f:
        base64_data = base64.b64encode(f.read()).decode("utf-8")
    return {"role":"user","content":[{"type":"text","text":"[tools_user_respond]tool - UI自动化数据返回:"},{"type":"image_url","image_url": {"url": f"data:image/png;base64,{base64_data}"}}]}


def encode_image_file(path, max_side=1568, prefer_png=True):
    # 读取图片文件, 缩放后编码成 data URL; 返回 (data_url, info, err)
    if not os.path.exists(path):
        return None, '', f'路径不存在: {path}'
    if os.path.isdir(path):
        return None, '', f'{path} 是目录, 不是图片文件'
    try:
        with Image.open(path) as raw:
            src_fmt = raw.format or 'UNKNOWN'
            w0, h0 = raw.size
            img = ImageOps.exif_transpose(raw)
            img.load()
    except Exception as e:
        return None, '', f'无法作为图片打开({type(e).__name__}): {e}'

    # 统一成 RGB: CMYK/YCbCr 直接存 PNG 会失败, P 模式带透明会丢 alpha
    if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
        img = img.convert('RGBA')
        bg = Image.new('RGB', img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    w1, h1 = img.size
    scale = min(1.0, float(max_side) / max(w1, h1))
    if scale < 1.0:
        img = img.resize((max(1, int(w1 * scale)), max(1, int(h1 * scale))), Image.LANCZOS)
    w2, h2 = img.size

    buf = io.BytesIO()
    mime = 'image/png'
    out_fmt = 'PNG'
    if prefer_png:
        img.save(buf, format='PNG', optimize=True)
        if len(buf.getvalue()) > PNG_SIZE_LIMIT:
            buf = io.BytesIO()
            img.save(buf, format='JPEG', quality=92, optimize=True)
            mime = 'image/jpeg'
            out_fmt = 'JPEG(超PNG上限已降级)'
    else:
        img.save(buf, format='JPEG', quality=92, optimize=True)
        mime = 'image/jpeg'
        out_fmt = 'JPEG'

    data = buf.getvalue()
    url = 'data:' + mime + ';base64,' + base64.b64encode(data).decode('ascii')
    info = f'原图 {w0}x{h0} {src_fmt} | 送出 {w2}x{h2} {out_fmt} {len(data) / 1024:.0f}KB'
    if scale < 1.0:
        info += f' | 已按长边 {max_side} 缩放'
    return url, info, ''


if __name__ == "__main__":
    debug_entrance()
