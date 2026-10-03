from PIL import Image, ImageDraw

def draw_grid(region_img, rows=4, cols=4):
    img = region_img.copy()
    draw = ImageDraw.Draw(img)
    w, h = img.size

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
            draw.text((x, y), label, fill=(255, 0, 0), anchor="mm")

    return img

def draw_dots(region_img, dot_radius=4, color=(255, 0, 0, 120)):  
    img = region_img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = img.size
    l = w // 16
    points = []
    for r in range(l):
        row_points = []
        for c in range(l):
            px = int((c + 0.5) * w / l)
            py = int((r + 0.5) * h / l)
            draw.ellipse(
                [px - dot_radius, py - dot_radius,
                 px + dot_radius, py + dot_radius],
                fill=color
            )
            row_points.append((px, py))
        points.append(row_points)

    img = Image.alpha_composite(img, overlay)
    return img.convert("RGB"), points