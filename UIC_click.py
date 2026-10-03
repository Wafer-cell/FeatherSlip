from PIL import Image, ImageDraw, ImageGrab
import PIL
import time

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

def crop_cell(full_img, cell, rows=4, cols=4):
    r = ord(cell[0]) - 65        
    c = int(cell[1:]) - 1         
    w, h = full_img.size
    x0 = int(c * w / cols)
    y0 = int(r * h / rows)
    x1 = int((c + 1) * w / cols)
    y1 = int((r + 1) * h / rows)
    return (x0, y0), full_img.crop((x0, y0, x1, y1))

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

def entrance():
    full_img = ImageGrab.grab()
    full_img.show()

    grided = draw_grid(full_img)
    grided.show()
    pos,croped = crop_cell(full_img,"A3")
    croped.show()
    dotted,pt = draw_dots(croped)
    dotted.show()

if __name__ == "__main__":
    entrance()
