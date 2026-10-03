from PIL import Image, ImageDraw

def draw_dots(region_img, rows=5, cols=5, dot_radius=4, color=(255, 0, 0, 120)):  
    img = region_img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    w, h = img.size
    points = []
    for r in range(rows):
        row_points = []
        for c in range(cols):
            px = int((c + 0.5) * w / cols)
            py = int((r + 0.5) * h / rows)
            draw.ellipse(
                [px - dot_radius, py - dot_radius,
                 px + dot_radius, py + dot_radius],
                fill=color
            )
            row_points.append((px, py))
        points.append(row_points)

    img = Image.alpha_composite(img, overlay)
    return img.convert("RGB"), points