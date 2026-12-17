"""Find candidate decision lines. Run from the project root."""
from pathlib import Path
import sys


def sources(root):
    config = root / ".decision-check"
    if not config.exists():
        return ["docs/adr", "DECISIONS.md"]
    paths = [line.strip() for line in config.read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    if not paths:
        raise ValueError("Empty .decision-check")
    return paths


def local(root, path):
    try:
        path.resolve().relative_to(root)
    except ValueError:
        raise ValueError(f"Outside the project: {path}")
    return path


def files(root, path, gaps, nested=False):
    try:
        local(root, path)
        if path.is_symlink():
            raise ValueError(f"Check linked source manually: {path}")
        if path.is_dir():
            for child in sorted(path.iterdir()):
                yield from files(root, child, gaps, True)
        elif not path.is_file():
            raise ValueError(f"Missing decision source: {path.relative_to(root)}")
        elif not nested or path.suffix.lower() == ".md":
            yield path
    except (OSError, ValueError, RuntimeError) as error:
        gaps.append(str(error))


def search(root, terms):
    root = root.resolve()
    local(root, root / ".decision-check")
    seen = set()
    gaps = []
    for name in sources(root):
        if Path(name).is_absolute():
            gaps.append(f"Expected a relative path: {name}")
            continue
        for path in files(root, root / name, gaps):
            if path.resolve() in seen:
                continue
            seen.add(path.resolve())
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, ValueError) as error:
                gaps.append(f"{path}: {error}")
                continue
            for number, line in enumerate(lines, 1):
                if any(term.casefold() in line.casefold() for term in terms):
                    yield f"{path.relative_to(root)}:{number}:{line}"
    if gaps:
        raise ValueError("\n".join(gaps))


def main(terms):
    if not terms:
        print("Usage: python3 lookup.py TERM [TERM ...]", file=sys.stderr)
        return 2
    try:
        for hit in search(Path.cwd(), terms):
            print(hit)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Incomplete search: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
