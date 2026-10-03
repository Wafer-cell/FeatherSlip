from PIL import Image, ImageDraw, ImageGrab, ImageFont
import PIL
import time
import base64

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

def draw_dots(region_img, dot_radius=10, color=(255, 0, 0, 200)):
    img = region_img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = img.size
    d = w // 40
    e = h // 40

    font_size = max(10, int(dot_radius * 1.4))
    try:
        font = ImageFont.truetype("consola.ttf", font_size)
    except OSError:
        font = ImageFont.load_default()

    points = []
    for r in range(e):
        row_points = []
        for c in range(d):
            px = int((c + 0.5) * w / d)
            py = int((r + 0.5) * h / e)

            draw.ellipse(
                [px - dot_radius, py - dot_radius,
                 px + dot_radius, py + dot_radius],
                fill=color
            )

            label = f"{chr(97 + r)}{c + 1}"
            draw.text((px, py), label,
                      fill=(255, 255, 255, 230),
                      anchor="mm", font=font)

            row_points.append((px, py))
        points.append(row_points)

    img = Image.alpha_composite(img, overlay)
    return img.convert("RGB"), points

def debug_entrance():
    full_img = ImageGrab.grab()
    full_img.show()
    full_img.save("./full.png")
    time.sleep(2)
    grided = draw_grid(full_img)
    grided.show()
    grided.save("./grid.png")
    time.sleep(2)
    pos,croped = crop_cell(full_img,"A3")
    croped.show()
    croped.save("./crop.png")
    time.sleep(2)
    dotted,pt = draw_dots(croped)
    dotted.show()
    dotted.save("./dotted.png")
    time.sleep(2)

def screenshot():
    return ImageGrab.grab()

def generate_image_message(img):
    img.save("./image.png")
    with open("./image.png","rb") as f:
        base64_data = base64.b64encode(f.read()).decode("utf-8")
    return {"role":"user","content":[{"type":"text","text":"[tools_user_respond]tool - UI自动化数据返回:"},{"type":"image_url","image_url": {"url": f"data:image/png;base64,{base64_data}"}}]}

if __name__ == "__main__":
    debug_entrance()
