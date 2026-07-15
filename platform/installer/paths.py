from pathlib import Path

NETWORK_NAME = "data_platform"
DEFAULT_OUTPUT_DIR = Path("data-platform")
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
POSTINSTALL_TEMPLATES_DIR = TEMPLATES_DIR / "postinstall"
README_TEMPLATES_DIR = TEMPLATES_DIR / "readme"
