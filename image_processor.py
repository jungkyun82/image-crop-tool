import os
from PIL import Image

SUPPORTED_EXT = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff', '.tif', '.webp'}


def get_image_files(folder_path: str) -> list[str]:
    return sorted(
        f for f in os.listdir(folder_path)
        if os.path.splitext(f)[1].lower() in SUPPORTED_EXT
    )


def crop_image(image_path: str, top_pct: float, bottom_pct: float,
               left_pct: float, right_pct: float) -> Image.Image:
    img = Image.open(image_path)
    w, h = img.size
    left   = int(w * left_pct   / 100)
    right  = int(w * (1 - right_pct  / 100))
    top    = int(h * top_pct    / 100)
    bottom = int(h * (1 - bottom_pct / 100))
    if left >= right or top >= bottom:
        raise ValueError("크롭 영역이 유효하지 않습니다. 비율 합계가 100%를 초과합니다.")
    return img.crop((left, top, right, bottom))


def process_folder(folder_path: str, top_pct: float, bottom_pct: float,
                   left_pct: float, right_pct: float,
                   on_progress=None) -> str:
    files = get_image_files(folder_path)
    crop_dir = os.path.join(folder_path, 'crop')
    os.makedirs(crop_dir, exist_ok=True)

    for i, name in enumerate(files):
        src = os.path.join(folder_path, name)
        dst = os.path.join(crop_dir, 'C' + name)
        cropped = crop_image(src, top_pct, bottom_pct, left_pct, right_pct)
        cropped.save(dst)
        if on_progress:
            on_progress(i + 1, len(files), cropped)

    return crop_dir
