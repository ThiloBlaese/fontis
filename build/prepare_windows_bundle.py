"""Prepares build-time assets for the portable Windows release:
1. Generates multi-resolution build/fontis.ico from fontis_favicon.png.
2. Downloads the local semantic search model into build/models/fastembed
   and verifies it loads cleanly in strict offline mode.
"""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_DIR = os.path.join(ROOT_DIR, "build")
MODEL_DIR = os.path.join(BUILD_DIR, "models", "fastembed")
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def create_windows_icon() -> None:
    from PIL import Image

    src_png = os.path.join(ROOT_DIR, "fontis_favicon.png")
    dst_ico = os.path.join(BUILD_DIR, "fontis.ico")
    os.makedirs(BUILD_DIR, exist_ok=True)

    img = Image.open(src_png).convert("RGBA")
    img.save(
        dst_ico,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"Created Windows icon: {dst_ico}")


def download_and_verify_embedding_model() -> None:
    from fastembed import TextEmbedding

    os.makedirs(MODEL_DIR, exist_ok=True)
    print(f"Downloading {MODEL_NAME} into {MODEL_DIR} ...")
    model = TextEmbedding(model_name=MODEL_NAME, cache_dir=MODEL_DIR)
    sample = list(model.embed(["Archiv Urkunde 1648"]))
    assert len(sample) == 1 and len(sample[0]) > 0, "Embedding verification failed!"

    # Verify strict offline reload
    os.environ["HF_HUB_OFFLINE"] = "1"
    offline_model = TextEmbedding(
        model_name=MODEL_NAME,
        cache_dir=MODEL_DIR,
        local_files_only=True,
    )
    offline_sample = list(offline_model.embed(["Test offline"]))
    assert len(offline_sample) == 1 and len(offline_sample[0]) > 0
    print(f"Verified offline embedding model in {MODEL_DIR}")


if __name__ == "__main__":
    create_windows_icon()
    download_and_verify_embedding_model()
