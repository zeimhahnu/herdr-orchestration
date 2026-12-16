"""Convert only the extension's module wrapper for offline Node tests."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def source():
    text = (ROOT / "extensions/guard-rails.ts").read_text()
    text = re.sub(r"^import .*;\n", "", text, flags=re.M)
    text = text.replace("export default function (pi)", "function extension(pi)")
    return (
        'const {readFileSync,realpathSync}=require("node:fs");\n'
        'const {basename,dirname,join,resolve,sep}=require("node:path");\n'
        'const {homedir}=require("node:os");\n'
        'const isToolCallEventType=(name,event)=>event.toolName===name;\n'
        + text
    )


if __name__ == "__main__":
    print(source())
