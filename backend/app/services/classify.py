import os
import re

IMAGE_EXTS = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif",
    "webp": "image/webp", "bmp": "image/bmp", "tif": "image/tiff", "tiff": "image/tiff",
    "heic": "image/heic", "heif": "image/heif", "avif": "image/avif",
    "dng": "image/x-adobe-dng", "cr2": "image/x-canon-cr2", "cr3": "image/x-canon-cr3", "crw": "image/x-canon-crw",
    "nef": "image/x-nikon-nef", "nrw": "image/x-nikon-nrw", "arw": "image/x-sony-arw", "srf": "image/x-sony-srf",
    "sr2": "image/x-sony-sr2", "raf": "image/x-fuji-raf", "orf": "image/x-olympus-orf", "rw2": "image/x-panasonic-rw2",
    "rwl": "image/x-leica-rwl", "pef": "image/x-pentax-pef", "srw": "image/x-samsung-srw", "x3f": "image/x-sigma-x3f",
    "3fr": "image/x-hasselblad-3fr", "iiq": "image/x-phaseone-iiq", "erf": "image/x-epson-erf",
    "kdc": "image/x-kodak-kdc", "dcr": "image/x-kodak-dcr", "mos": "image/x-leaf-mos", "mrw": "image/x-minolta-mrw",
    "psd": "image/vnd.adobe.photoshop", "psb": "image/vnd.adobe.photoshop", "exr": "image/x-exr", "hdr": "image/vnd.radiance",
    "jxl": "image/jxl", "svg": "image/svg+xml", "svgz": "image/svg+xml", "tga": "image/x-tga", "dpx": "image/x-dpx",
    "jp2": "image/jp2", "j2k": "image/jp2", "ico": "image/vnd.microsoft.icon",
}
VIDEO_EXTS = {
    "mp4": "video/mp4", "mov": "video/quicktime", "m4v": "video/x-m4v", "webm": "video/webm",
    "mkv": "video/x-matroska", "avi": "video/x-msvideo", "mts": "video/mp2t", "3gp": "video/3gpp",
    "mxf": "application/mxf", "mpeg": "video/mpeg", "mpg": "video/mpeg", "wmv": "video/x-ms-wmv", "flv": "video/x-flv",
    "ogv": "video/ogg", "r3d": "video/x-red-r3d", "braw": "video/x-blackmagic-raw",
}
CAMERA_RAW_VIDEO = {"r3d", "braw"}
RESOURCE_EXTS = {
    "otf": ("font", "font/otf"), "ttf": ("font", "font/ttf"), "woff": ("font", "font/woff"), "woff2": ("font", "font/woff2"),
    "cube": ("lut", "text/plain"), "3dl": ("lut", "text/plain"), "srt": ("caption", "application/x-subrip"),
    "vtt": ("caption", "text/vtt"), "ase": ("palette", "application/octet-stream"), "lottie": ("lottie", "application/zip"),
}
LOTTIE_JSON = ("resource", "application/json", "lottie")
DOCUMENT_EXTS = {
    "pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv",
    "tsv": "text/tab-separated-values", "md": "text/markdown", "markdown": "text/markdown", "txt": "text/plain",
    "rtf": "application/rtf", "idml": "application/vnd.adobe.indesign-idml-package",
}
MODEL_EXTS = {
    "glb": "model/gltf-binary", "gltf": "model/gltf+json", "fbx": "application/octet-stream", "obj": "model/obj",
    "stl": "model/stl", "ply": "application/x-ply", "usd": "model/vnd.usd", "usda": "model/vnd.usda",
    "usdc": "model/vnd.usd", "usdz": "model/vnd.usdz+zip", "abc": "application/x-alembic", "step": "model/step",
    "stp": "model/step", "iges": "model/iges", "igs": "model/iges",
}
SEQUENCE_EXTS = {"exr", "dpx", "png", "tif", "tiff"}
AUDIO_EXTS = {
    "mp3": "audio/mpeg", "m4a": "audio/mp4", "aac": "audio/aac", "wav": "audio/wav", "aiff": "audio/aiff",
    "aif": "audio/aiff", "flac": "audio/flac", "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg",
    "caf": "audio/x-caf", "wma": "audio/x-ms-wma",
}
AUDIO_ONLY_MIMES = {"mp4": "audio/mp4", "m4v": "audio/mp4", "mov": "audio/mp4", "3gp": "audio/3gpp", "webm": "audio/webm",
                    "mkv": "audio/x-matroska"}
TIMED_KINDS = ("video", "audio")
VISUAL_KINDS = ("image", "video")
FILE_KINDS = ("project", "document", "model", "resource", "sequence")
PROJECT_MIME = "application/x-form-project"

SCREENSHOT_NAME = re.compile(r"screen[\s_-]?shot|screenshot", re.IGNORECASE)
SCREENREC_NAME = re.compile(r"screen[\s_-]?record|screenrecording|rpreplay", re.IGNORECASE)


def ext_of(name: str) -> str:
    return os.path.splitext(name)[1].lstrip(".").lower()


def media_kind(name: str):
    ext = ext_of(name)
    if ext in IMAGE_EXTS:
        return "image", IMAGE_EXTS[ext]
    if ext in VIDEO_EXTS:
        return "video", VIDEO_EXTS[ext]
    if ext in AUDIO_EXTS:
        return "audio", AUDIO_EXTS[ext]
    found = file_kind(name)
    if found is not None:
        return found[0], found[1]
    return None, None


def file_kind(name: str):
    from . import formapps

    ext = ext_of(name)
    if ext in DOCUMENT_EXTS:
        return "document", DOCUMENT_EXTS[ext], ext
    if ext in MODEL_EXTS:
        return "model", MODEL_EXTS[ext], ext
    if ext in RESOURCE_EXTS:
        subkind, mime = RESOURCE_EXTS[ext]
        return "resource", mime, subkind

    app = formapps.app_for_name(name)
    if app is not None:
        return "project", PROJECT_MIME, app["id"]
    return None


def is_camera_raw_video(name: str) -> bool:
    return ext_of(name) in CAMERA_RAW_VIDEO


def is_file_kind(kind) -> bool:
    return kind in FILE_KINDS


def subkind_of(name: str):
    found = file_kind(name)
    return found[2] if found else None


def is_timed(kind) -> bool:
    return kind in TIMED_KINDS


def audio_only_mime(name: str) -> str:
    ext = ext_of(name)
    return AUDIO_EXTS.get(ext) or AUDIO_ONLY_MIMES.get(ext) or "audio/mp4"


SCREEN_DIMS = {
    (2560, 1600), (2880, 1800), (3024, 1964), (3456, 2234), (3072, 1920), (3840, 2160),
    (2560, 1440), (1920, 1080), (1470, 956), (1512, 982), (1728, 1117), (1800, 1169),
    (1179, 2556), (1290, 2796), (1170, 2532), (1284, 2778), (1125, 2436), (1242, 2688),
    (828, 1792), (1080, 2340), (1206, 2622), (1320, 2868), (2048, 2732), (1668, 2388),
    (1640, 2360), (1620, 2160), (2064, 2752), (2420, 1668),
}


def looks_screenshot(name: str, mime: str, has_exif_time: bool, width=None, height=None) -> bool:
    if SCREENSHOT_NAME.search(name):
        return True
    if mime != "image/png" or has_exif_time:
        return False
    if not width or not height:
        return False
    return (width, height) in SCREEN_DIMS or (height, width) in SCREEN_DIMS


def looks_screen_recording(name: str, kind: str) -> bool:
    return kind == "video" and bool(SCREENREC_NAME.search(name))
