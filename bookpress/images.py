"""Optimize e-book images in their original file format."""

from io import BytesIO

from PIL import Image

from .profiles import PROFILES


def optimize_image(data: bytes, mode: str, *, resize: bool = True) -> bytes:
    if mode == "lossless":
        return data
    profile = PROFILES[mode]
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if getattr(image, "is_animated", False) or image.width * image.height > 48_000_000:
                return data
            if image.mode not in {"RGB", "RGBA", "L", "LA", "P"}:
                return data
            fmt = image.format
            # Avoid re-encoding small UI graphics or altering indexed transparency.
            if max(image.size) < 384 or image.mode == "P" or "transparency" in image.info:
                return data
            options = {
                key: image.info[key]
                for key in ("icc_profile", "exif", "dpi", "xmp")
                if key in image.info
            }
            if resize:
                image.thumbnail((profile.long_edge, profile.long_edge), Image.Resampling.LANCZOS)
            if fmt == "PNG":
                options["optimize"] = True
            else:
                options["quality"] = profile.quality
                if fmt == "JPEG":
                    options["optimize"] = mode != "light"
                    if mode == "light":
                        options["subsampling"] = 0
            output = BytesIO()
            try:
                image.save(output, format=fmt, **options)
            except OSError:
                if fmt != "JPEG" or not options["optimize"]:
                    raise
                # Optimized JPEG encoding can exhaust Pillow's output buffer
                # for large, highly detailed scans. Retry at the same quality.
                output = BytesIO()
                options["optimize"] = False
                image.save(output, format=fmt, **options)
            return output.getvalue() if output.tell() < len(data) else data
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        # A book may contain unsupported or mislabeled images. Keep the original.
        return data
