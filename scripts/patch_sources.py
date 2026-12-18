from pathlib import Path
import json
import re
import shutil

root = Path("src/main/java")
patches = Path("patches")
client = root / "cc/perly/gui/PerlyGuiClient.java"
client.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(patches / "PerlyGuiClient.java", client)

metadata_path = Path("src/main/resources/fabric.mod.json")
metadata_path.parent.mkdir(parents=True, exist_ok=True)
if metadata_path.exists():
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
else:
    metadata = {"schemaVersion": 1, "id": "perly-gui", "name": "Perly GUI", "environment": "client"}
metadata["version"] = "1.0.1"
metadata["id"] = "perly-gui"
metadata["environment"] = "client"
metadata.setdefault("entrypoints", {})["client"] = ["cc.perly.gui.PerlyGuiClient"]
metadata.setdefault("depends", {}).update({
    "fabricloader": ">=0.16.9",
    "fabric-api": "*",
    "minecraft": "~1.21.4",
    "java": ">=21"
})
metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

nvg = root / "cc/perly/gui/render/Nvg.java"
s = nvg.read_text(encoding="utf-8")
s, count = re.subn(
    r"(?m)^\s*int blurTex = BlurPass\.update\(sceneTex,\s*fbW,\s*fbH,\s*1\.8f,\s*blurInterval\);",
    "        int blurTex = sceneTex; // Mobile-safe glass backdrop: no extra GLSL blur pass.",
    s, count=1
)
if count != 1:
    raise SystemExit("Could not locate NanoVG blur call; source archive layout changed")
old2 = re.compile(
    r"(?s)        if \(blurTex != backdropTex \|\| BlurPass\.width\(\) != backdropW \|\| BlurPass\.height\(\) != backdropH\) \{.*?\n        \}"
)
new2 = """        if (blurTex != backdropTex || fbW != backdropW || fbH != backdropH) {
            if (backdrop != -1) nvgDeleteImage(ctx, backdrop);
            backdropW = fbW; backdropH = fbH; backdropTex = blurTex;
            backdrop = nvglCreateImageFromHandle(ctx, blurTex, backdropW, backdropH, NVG_IMAGE_NODELETE | NVG_IMAGE_FLIPY);
        }"""
s, count = old2.subn(new2, s, count=1)
if count != 1:
    raise SystemExit("Could not locate NanoVG backdrop sizing block")
nvg.write_text(s, encoding="utf-8")

def make_renderer_failure_safe(path: Path, label: str, menu_fallback: bool):
    s = path.read_text(encoding="utf-8")
    if "private static boolean disabled;" not in s and not menu_fallback:
        # Add a persistent guard near the class body.
        pos = s.find("{", s.find("public final class"))
        s = s[:pos + 1] + "\n    private static boolean disabled;\n" + s[pos + 1:]
    if not menu_fallback and "if (disabled) return;" not in s:
        m = re.search(r"(?m)^(\s*)private static void render\([^\n]*\)\s*\{", s)
        if m:
            at = m.end()
            s = s[:at] + "\n        if (disabled) return;" + s[at:]
    pattern = re.compile(r"(?m)^(\s*)Nvg\.begin\(([^;]+)\);\s*\n\s*try\s*\{")
    m = pattern.search(s)
    if m:
        indent, args = m.group(1), m.group(2)
        if menu_fallback:
            replacement = (
                f"{indent}try {{\n{indent}    Nvg.begin({args});\n{indent}}} catch (Throwable error) {{\n"
                f"{indent}    cc.perly.gui.PerlyGuiClient.disableCustomUi();\n"
                f"{indent}    System.err.println(\"[Perly GUI] Custom screens disabled; renderer initialization failed: \" + error);\n"
                f"{indent}    field_22787.method_1507(new net.minecraft.class_442());\n"
                f"{indent}    return;\n{indent}}}\n{indent}try {{"
            )
        else:
            replacement = (
                f"{indent}try {{\n{indent}    Nvg.begin({args});\n{indent}}} catch (Throwable error) {{\n"
                f"{indent}    disabled = true;\n"
                f"{indent}    System.err.println(\"[Perly GUI] {label} renderer disabled after initialization failure: \" + error);\n"
                f"{indent}    return;\n{indent}}}\n{indent}try {{"
            )
        s = s[:m.start()] + replacement + s[m.end():]
    elif f"{label} renderer disabled after initialization failure" not in s and menu_fallback and "Custom screens disabled; renderer initialization failed" not in s:
        raise SystemExit(f"Could not locate NanoVG.begin call in {path}")
    path.write_text(s, encoding="utf-8")

make_renderer_failure_safe(root / "cc/perly/gui/screen/PerlyHud.java", "HUD", False)
make_renderer_failure_safe(root / "cc/perly/gui/screen/PerlyScreen.java", "screen", True)
