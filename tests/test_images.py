from io import BytesIO

from PIL import Image

from shadowcover.images import inspect_raster, prepare_slot, to_dds


def _png(w, h, color=(10, 20, 30)):
    buf = BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "PNG")
    return buf.getvalue()


def test_prepare_icon_resizes():
    prep = prepare_slot("icon0", _png(800, 400))
    assert prep["info"]["width"] == 512
    assert prep["info"]["height"] == 512
    assert any("Resized" in n for n in prep["notes"])
    info = inspect_raster(prep["png"])
    assert (info["width"], info["height"]) == (512, 512)


def test_prepare_background():
    prep = prepare_slot("pic0", _png(1920, 1080, (1, 2, 3)))
    assert (prep["info"]["width"], prep["info"]["height"]) == (3840, 2160)


def test_to_dds_dxt5():
    png = _png(64, 64)
    src = BytesIO()
    Image.open(BytesIO(png)).save(src, "DDS", pixel_format="DXT5")
    out = to_dds(png, src.getvalue())
    assert out[:4] == b"DDS "
