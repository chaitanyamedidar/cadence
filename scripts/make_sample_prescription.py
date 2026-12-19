"""Make a MADE-UP prescription as a photo-like PNG and a scanned-style PDF, for testing the reader.

    uv run --with pillow python scripts/make_sample_prescription.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

LINES = [
    "SAMPLE CLINIC (made up for testing)", "Rx                                   Date: 12/12/2026", "",
    "1. Tab. Furosemide 40 mg    1-0-0   after breakfast",
    "2. Tab. Telmisartan 40 mg   0-0-1   at night",
    "3. Tab. Metoprolol 25 mg    1-0-1", "",
    "Advice:", "- Check BP daily. Inform if above 150/95.",
    "- Weigh every morning. Report gain of more than 2 kg in 3 days.",
    "- Watch for breathlessness on lying down and swelling of feet.",
    "- Do not miss medicines. Review after 4 weeks.",
]
out = Path("evals/samples"); out.mkdir(parents=True, exist_ok=True)


def page(font_file: str, ink: str, blur: float) -> Image.Image:
    img = Image.new("RGB", (1100, 700), "#fbfaf5")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(font_file, 28)
    except OSError:
        font = ImageFont.load_default(28)
    for n, line in enumerate(LINES):
        draw.text((50, 40 + n * 50), line, fill=ink, font=font)
    img = img.rotate(2, expand=True, fillcolor="#d9d6cc")   # slightly crooked, like a scan or phone photo
    return img.filter(ImageFilter.GaussianBlur(blur)) if blur else img


hand = page("segoepr.ttf", "#1b2a6b", 0)                # handwriting-style font
hand.save(out / "prescription.png")
hand.save(out / "prescription.pdf")
# A scanned printed page: typed font, grey, low resolution and a little blurred.
scan = page("cour.ttf", "#333333", 1.2).convert("L").resize((825, 553))
scan.save(out / "prescription_scan.pdf")
scan.save(out / "prescription_scan.jpg", quality=40)
print("wrote 4 files in", out)
