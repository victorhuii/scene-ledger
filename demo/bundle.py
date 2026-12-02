import argparse
from pathlib import Path

FILES = ("index.html", "style.css", "app.js", "recorded.json", "benchmark.json", "_headers")


def bundle(destination):
    assets = Path(__file__).resolve().parent
    content = {name: (assets / name).read_bytes() for name in FILES}
    destination.mkdir(parents=True, exist_ok=False)
    for name, data in content.items():
        (destination / name).write_bytes(data)
    return tuple(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print("Staged " + ", ".join(bundle(args.output)))
