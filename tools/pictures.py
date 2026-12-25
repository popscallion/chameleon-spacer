"""Draw docs/lanyard/chosen-end.png from the part as it is: assembled, from the side, and alone from above and below.

Run:  uv run --python 3.12 --with pillow==12.0.0 python tools/pictures.py   (needs openscad)
"""
import pathlib
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
W, H = 700, 545
VIEWS = [   # with the boards?, projection, the point looked at and the turn about x, y and z, the distance, how far to stand back
    ("true", "p", "0,-21,1.5,50,0,25", 130, 1),
    ("true", "o", "0,-41.5,1.55,90,0,90", 24, 4),        # near by, the camera would stand inside the part
    ("false", "p", "0,-23,1.5,50,0,25", 135, 1),
    ("false", "p", "0,-23,1.5,130,0,25", 135, 1),
]


def view(job):
    n, (boards, projection, camera, distance, back), folder = job
    out, size = pathlib.Path(folder) / f"{n}.png", (2 * W * back, 2 * H * back)
    subprocess.run(["openscad", "-o", str(out), "-D", f"BOARDS={boards}", f"--imgsize={size[0]},{size[1]}",
                    f"--projection={projection}", f"--camera={camera},{distance * back}", "--colorscheme=Tomorrow",
                    str(ROOT / "tools" / "views.scad")], check=True, stdout=subprocess.DEVNULL)
    x, y = size[0] // 2, size[1] // 2
    return Image.open(out).convert("RGB").crop((x - W, y - H, x + W, y + H)).resize((W, H), Image.LANCZOS)


with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(4) as pool:
    page = Image.new("RGB", (2 * W, 2 * H), "white")
    for n, picture in enumerate(pool.map(view, [(n, v, folder) for n, v in enumerate(VIEWS)])):
        page.paste(picture, (n % 2 * W, n // 2 * H))
    page.save(ROOT / "docs" / "lanyard" / "chosen-end.png", optimize=True)
print("docs/lanyard/chosen-end.png")
