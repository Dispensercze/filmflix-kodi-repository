from pathlib import Path
import compileall, shutil, zipfile, hashlib, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
SRC = ROOT / "src"
ADDON_ID = "plugin.video.websharecinema"
VERSION = "1.8.1"
addon_src = SRC / ADDON_ID
addon_out = ROOT / ADDON_ID
if addon_out.exists():
    shutil.rmtree(addon_out)
shutil.copytree(addon_src, addon_out)

# Fail the release if Python syntax checks or helper unit tests fail.
if not compileall.compile_dir(addon_out, quiet=1, force=True):
    raise SystemExit('Python compilation failed')
subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
               cwd=ROOT, check=True)

font_candidates = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
font_path = next((p for p in font_candidates if Path(p).exists()), None)
font = ImageFont.truetype(font_path, 72) if font_path else ImageFont.load_default()
for name, size in [("icon.png", (512, 512)), ("fanart.jpg", (1280, 720))]:
    im = Image.new("RGB", size, (4, 4, 8))
    d = ImageDraw.Draw(im)
    w, h = size
    d.polygon([(0, h), (int(w * .22), 0), (int(w * .43), 0), (int(w * .15), h)], fill=(30, 0, 4))
    d.polygon([(int(w * .72), 0), (w, 0), (w, h), (int(w * .88), h)], fill=(16, 0, 5))
    d.rectangle((int(w * .04), int(h * .12), int(w * .96), int(h * .88)), fill=(0, 0, 0))
    label = "FILMFLIX"
    bbox = d.textbbox((0, 0), label, font=font)
    d.text(((w - (bbox[2] - bbox[0])) / 2, (h - (bbox[3] - bbox[1])) / 2), label, fill=(229, 9, 20), font=font)
    if name.endswith(".png"):
        im.save(addon_out / "resources" / name, optimize=True)
    else:
        im.save(addon_out / "resources" / name, quality=88, optimize=True)

addon_zip_path = addon_out / f"{ADDON_ID}-{VERSION}.zip"
with zipfile.ZipFile(addon_zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(addon_out.rglob("*")):
        if p.is_file() and p != addon_zip_path:
            z.write(p, p.relative_to(ROOT).as_posix())

repo_out = ROOT / "repository.filmflix"
repo_out.mkdir(exist_ok=True)
shutil.copy2(SRC / "repository.filmflix" / "addon.xml", repo_out / "addon.xml")
with zipfile.ZipFile(repo_out / "repository.filmflix-1.0.0.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.write(repo_out / "addon.xml", "repository.filmflix/addon.xml")

addon_xml = (addon_out / "addon.xml").read_text(encoding="utf-8")
addon_xml = addon_xml.split("?>", 1)[1].strip()

repo_xml = (repo_out / "addon.xml").read_text(encoding="utf-8")
repo_xml = repo_xml.split("?>", 1)[1].strip()

addons_xml = '<?xml version="1.0" encoding="UTF-8"?>\n<addons>\n' + addon_xml + '\n' + repo_xml + '\n</addons>\n'
(ROOT / "addons.xml").write_text(addons_xml, encoding="utf-8")
(ROOT / "addons.xml.md5").write_text(hashlib.md5(addons_xml.encode("utf-8")).hexdigest(), encoding="ascii")
