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
            backdrop = -1; // Never sample the active framebuffer: mobile GL forbids feedback loops.
            backdropW = fbW; backdropH = fbH; backdropTex = blurTex;
        }"""
s, count = old2.subn(new2, s, count=1)
if count != 1:
    raise SystemExit("Could not locate NanoVG backdrop sizing block")
nvg.write_text(s, encoding="utf-8")

# Wrap the whole HUD callback: any renderer/native failure disables only the HUD,
# never the connection/world tick.
hud = root / "cc/perly/gui/screen/PerlyHud.java"
s = hud.read_text(encoding="utf-8")
if "private static boolean disabled;" not in s:
    pos = s.find("{", s.find("public final class"))
    if pos < 0: raise SystemExit("Could not find PerlyHud class declaration")
    s = s[:pos + 1] + "\n    private static boolean disabled;\n" + s[pos + 1:]
old = "HudRenderCallback.EVENT.register(PerlyHud::render);"
new = """HudRenderCallback.EVENT.register((ctx, tick) -> {
            if (disabled) return;
            try {
                PerlyHud.render(ctx, tick);
            } catch (Throwable error) {
                disabled = true;
                System.err.println("[Perly GUI] HUD disabled after renderer failure: " + error);
            }
        });"""
if old in s:
    s = s.replace(old, new, 1)
elif "HUD disabled after renderer failure" not in s:
    # Alternative source variants: guard the begin call directly.
    pattern = re.compile(r"(?m)^(\s*)Nvg\.begin\(([^;]+)\);")
    m = pattern.search(s)
    if not m: raise SystemExit("Could not locate HUD render callback or NanoVG.begin")
    indent, args = m.group(1), m.group(2)
    replacement = (
        f"{indent}try {{ Nvg.begin({args}); }} catch (Throwable error) {{\n"
        f"{indent}    disabled = true;\n"
        f"{indent}    System.err.println(\"[Perly GUI] HUD disabled after renderer failure: \" + error);\n"
        f"{indent}    return;\n{indent}}}"
    )
    s = s[:m.start()] + replacement + s[m.end():]
hud.write_text(s, encoding="utf-8")

# A screen renderer failure returns to vanilla title screen rather than crashing.
screen = root / "cc/perly/gui/screen/PerlyScreen.java"
s = screen.read_text(encoding="utf-8")
pattern = re.compile(r"(?m)^(\s*)Nvg\.begin\(([^;]+)\);")
m = pattern.search(s)
if m:
    indent, args = m.group(1), m.group(2)
    replacement = (
        f"{indent}try {{ Nvg.begin({args}); }} catch (Throwable error) {{\n"
        f"{indent}    cc.perly.gui.PerlyGuiClient.disableCustomUi();\n"
        f"{indent}    System.err.println(\"[Perly GUI] Custom screens disabled after renderer failure: \" + error);\n"
        f"{indent}    field_22787.method_1507(new net.minecraft.class_442());\n"
        f"{indent}    return;\n{indent}}}"
    )
    s = s[:m.start()] + replacement + s[m.end():]
elif "Custom screens disabled after renderer failure" not in s:
    raise SystemExit("Could not locate NanoVG.begin call in PerlyScreen")
if "Custom screen render failed; closing safely" not in s:
    old_finally = "        } finally { Nvg.end(); }"
    new_finally = """        } catch (Throwable error) {
            cc.perly.gui.PerlyGuiClient.disableCustomUi();
            System.err.println("[Perly GUI] Custom screen render failed; closing safely: " + error);
            if (mc.field_1724 != null) mc.method_1507(null);
            else mc.method_1507(new net.minecraft.class_442());
        } finally { Nvg.end(); }"""
    if old_finally in s:
        s = s.replace(old_finally, new_finally, 1)
    else:
        raise SystemExit("Could not locate PerlyScreen render cleanup block")
screen.write_text(s, encoding="utf-8")
