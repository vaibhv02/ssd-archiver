"""File classification by extension."""
from pathlib import Path

CATEGORIES: dict = {
    "PDFs":       {".pdf"},
    "Images":     {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".webp",
                   ".heic", ".svg", ".psd", ".ai", ".raw", ".cr2", ".nef"},
    "Videos":     {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".m4v", ".webm", ".flv"},
    "Audio":      {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma", ".opus"},
    "SourceCode": {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".cpp", ".c", ".h",
                   ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".sh", ".zsh", ".bash",
                   ".sql", ".html", ".css", ".scss", ".sass", ".less", ".json", ".yaml",
                   ".yml", ".toml", ".xml", ".env", ".tf", ".lua", ".r", ".m", ".scala"},
    "Datasets":   {".csv", ".tsv", ".parquet", ".feather", ".h5", ".hdf5", ".pkl",
                   ".npy", ".npz", ".db", ".sqlite", ".sqlite3", ".arrow"},
    "Models":     {".pt", ".pth", ".pb", ".onnx", ".tflite", ".bin", ".safetensors",
                   ".gguf", ".ggml", ".mlmodel", ".caffemodel"},
    "Archives":   {".zip", ".tar", ".gz", ".bz2", ".7z", ".rar", ".tgz", ".xz", ".lz4"},
    "Documents":  {".doc", ".docx", ".txt", ".md", ".odt", ".rtf", ".pages", ".tex",
                   ".xlsx", ".xls", ".pptx", ".ppt", ".key", ".numbers"},
}

# Priority order (first match wins; Datasets beats Documents for .csv)
ORDER = ["PDFs", "Images", "Videos", "Audio", "SourceCode", "Datasets",
         "Models", "Archives", "Documents", "Miscellaneous"]


def classify(path: Path) -> str:
    ext = path.suffix.lower()
    for cat in ORDER:
        if cat == "Miscellaneous":
            return "Miscellaneous"
        if ext in CATEGORIES.get(cat, set()):
            return cat
    return "Miscellaneous"
