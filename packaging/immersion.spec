# PyInstaller spec: one-folder, windowed build of Language Immersion Tools.
# Build with:  pyinstaller packaging/immersion.spec --noconfirm
# Only the core app is frozen, including offline translation with downloaded packs. PyTorch and subtitle
# generation (Whisper) are source-install extras and are excluded on purpose.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"

# Screen Miner's text recognition: RapidOCR keeps its models in its own folder and would
# otherwise download them there, which an installed app may not write to.
sys.path.insert(0, str(SRC))
from immersion_app.integrations.ocr_backends import NeuralOcr  # noqa: E402

NeuralOcr().load_all()
ocr_modules = [name for name in collect_submodules("rapidocr", on_error="ignore")
               if not any(engine in name for engine in ("pytorch", "paddle", "openvino", "tensorrt", "mnn"))]

datas = [
    *collect_data_files("rapidocr"),
    (str(SRC / "immersion_app" / "gui" / "fonts"), "immersion_app/gui/fonts"),
    (str(SRC / "immersion_app" / "samples"), "immersion_app/samples"),
    (str(SRC / "immersion_app" / "words"), "immersion_app/words"),
    (str(SRC / "immersion_app" / "gui" / "assets" / "app-icon.png"), "immersion_app/gui/assets"),
    (str(SRC / "immersion_app" / "gui" / "assets" / "controls"), "immersion_app/gui/assets/controls"),
    (str(ROOT / "LICENSE"), "."),
    # Word splitters for Japanese and Chinese; they are imported only when needed.
    *collect_data_files("unidic_lite"),
    *collect_data_files("opencc"),
]
icon = ROOT / "packaging" / "icon.ico"

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    datas=datas,
    binaries=collect_dynamic_libs("fugashi") + collect_dynamic_libs("ctranslate2"),
    hiddenimports=["googletrans", "httpx", "h2", "hyperframe", "hpack", "fugashi", "unidic_lite", "rjieba", "opencc", "ctranslate2", "sentencepiece", *ocr_modules],
    excludes=[
        "torch", "transformers", "whisper", "sacremoses",
        "matplotlib", "spacy", "tkinter", "pytest",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LanguageImmersionTools",
    console=False,
    icon=str(icon) if icon.exists() else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="LanguageImmersionTools")
