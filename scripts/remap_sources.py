from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: remap_sources.py mappings.tiny")

lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
header = lines[0].split("\t")
if header[0] != "tiny" or header[1] != "2":
    raise SystemExit("Unsupported Tiny mapping format")
namespaces = header[3:]
try:
    src_idx = namespaces.index("intermediary")
    dst_idx = namespaces.index("named")
except ValueError:
    raise SystemExit(f"Expected intermediary and named namespaces, got {namespaces}")

classes = {}
class_paths = {}
members = {}
for line in lines[1:]:
    if not line:
        continue
    parts = line.split("\t")
    if parts[0] == "c":
        names = parts[1:]
        if len(names) <= max(src_idx, dst_idx):
            continue
        src, dst = names[src_idx], names[dst_idx]
        if src and dst and dst != "-":
            class_paths[src.replace("/", ".").replace("$", ".")] = dst.replace("/", ".").replace("$", ".")
            classes[src.rsplit("/", 1)[-1].split("$")[-1]] = dst.rsplit("/", 1)[-1].split("$")[-1]
    elif line.startswith("\tf") or line.startswith("\tm"):
        row = parts[1:]
        # Tiny v2 member rows: [kind, descriptor, intermediaryName, namedName]
        names = row[2:]
        if len(names) <= max(src_idx, dst_idx):
            continue
        src, dst = names[src_idx], names[dst_idx]
        if src and dst and dst != "-":
            members[src] = dst

if not classes:
    raise SystemExit("No class mappings were parsed")

tokens = {}
tokens.update(classes)
tokens.update(members)
token_pattern = re.compile(r"\b(class_\d+|field_\d+|method_\d+)\b")
java_root = Path("src/main/java")
count = 0
for path in java_root.rglob("*.java"):
    source = path.read_text(encoding="utf-8")
    # First remap fully-qualified imports, then simple class/member identifiers.
    for src, dst in sorted(class_paths.items(), key=lambda item: len(item[0]), reverse=True):
        source = source.replace(src, dst)
    updated = token_pattern.sub(lambda m: tokens.get(m.group(0), m.group(0)), source)
    if updated != path.read_text(encoding="utf-8"):
        path.write_text(updated, encoding="utf-8")
        count += 1

print(f"Remapped intermediary names to Yarn named mappings in {count} Java files ({len(classes)} classes, {len(members)} members).")
