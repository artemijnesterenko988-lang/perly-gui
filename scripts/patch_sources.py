from pathlib import Path
import json
import shutil

root = Path("src/main/java")
patches = Path("patches")
client = root / "cc/perly/gui/PerlyGuiClient.java"
client.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(patches / "PerlyGuiClient.java", client)

# Ensure the rebuilt mod metadata matches the supported game version.
metadata_path = Path("src/main/resources/fabric.mod.json")
metadata_path.parent.mkdir(parents=True, exist_ok=True)
if metadata_path.exists():
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
else:
    metadata = {
        "schemaVersion": 1,
        "id": "perly-gui",
        "name": "Perly GUI",
        "environment": "client",
        "entrypoints": {"client": ["cc.perly.gui.PerlyGuiClient"]},
        "depends": {"fabricloader": ">=0.16.9", "fabric-api": "*", "minecraft": "~1.21.4", "java": ">=21"}
    }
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

# On mobile GPUs, the custom dual-Kawase blur shaders are not consistently
# supported. Sample the already-rendered game framebuffer instead.
nvg = root / "cc/perly/gui/render/Nvg.java"
s = nvg.read_text(encoding="utf-8")
old = """        int blurTex = BlurPass.update(sceneTex, fbW, fbH, 1.8f, blurInterval);"""
new = """        int blurTex = sceneTex; // Mobile-safe glass backdrop: no extra GLSL blur pass."""
if old not in s:
    raise SystemExit("Could not locate NanoVG blur call; source archive layout changed")
s = s.replace(old, new, 1)
old2 = """        if (blurTex != backdropTex || BlurPass.width() != backdropW || BlurPass.height() != backdropH) {
            if (backdrop != -1) nvgDeleteImage(ctx, backdrop); // NODELETE: texture itself is owned by BlurPass
            backdropW = BlurPass.width(); backdropH = BlurPass.height(); backdropTex = blurTex;
            backdrop = nvglCreateImageFromHandle(ctx, blurTex, backdropW, backdropH, NVG_IMAGE_NODELETE | NVG_IMAGE_FLIPY);
        }"""
new2 = """        if (blurTex != backdropTex || fbW != backdropW || fbH != backdropH) {
            if (backdrop != -1) nvgDeleteImage(ctx, backdrop);
            backdropW = fbW; backdropH = fbH; backdropTex = blurTex;
            backdrop = nvglCreateImageFromHandle(ctx, blurTex, backdropW, backdropH, NVG_IMAGE_NODELETE | NVG_IMAGE_FLIPY);
        }"""
if old2 not in s:
    raise SystemExit("Could not locate NanoVG backdrop sizing block")
s = s.replace(old2, new2, 1)
nvg.write_text(s, encoding="utf-8")

# A NanoVG/native failure must never crash the client while joining a world.
hud = root / "cc/perly/gui/screen/PerlyHud.java"
s = hud.read_text(encoding="utf-8")
if "private static boolean disabled;" not in s:
    s = s.replace("    private static Chip fps, ping, server;", "    private static Chip fps, ping, server;\n    private static boolean disabled;")
if "if (disabled) return;" not in s:
    s = s.replace("""        class_310 mc = class_310.method_1551();
        if (mc.field_1690.field_1842""", """        if (disabled) return;
        class_310 mc = class_310.method_1551();
        if (mc.field_1690.field_1842""", 1)
old = """        Nvg.begin(fw, fh, Nvg.autoScale(fw, fh), mc.method_1522().method_30277(), 2, false);
        try {"""
new = """        try {
            Nvg.begin(fw, fh, Nvg.autoScale(fw, fh), mc.method_1522().method_30277(), 2, false);
        } catch (Throwable error) {
            disabled = true;
            System.err.println("[Perly GUI] HUD renderer disabled after initialization failure: " + error);
            return;
        }
        try {"""
if old in s:
    s = s.replace(old, new, 1)
elif "HUD renderer disabled after initialization failure" not in s:
    raise SystemExit("Could not locate PerlyHud render begin block")
hud.write_text(s, encoding="utf-8")

# If NanoVG cannot initialize on a device, fall back to vanilla title screen
# instead of crashing the client.
screen = root / "cc/perly/gui/screen/PerlyScreen.java"
s = screen.read_text(encoding="utf-8")
if "import cc.perly.gui.PerlyGuiClient;" not in s:
    s = s.replace("import cc.perly.gui.anim.Anim;", "import cc.perly.gui.PerlyGuiClient;\nimport cc.perly.gui.anim.Anim;")
if "import net.minecraft.class_442;" not in s:
    s = s.replace("import net.minecraft.class_437;", "import net.minecraft.class_437;\nimport net.minecraft.class_442;")
old = """        Nvg.begin(fw, fh, Nvg.autoScale(fw, fh), mc.method_1522().method_30277(), 1, true);
        try {"""
new = """        try {
            Nvg.begin(fw, fh, Nvg.autoScale(fw, fh), mc.method_1522().method_30277(), 1, true);
        } catch (Throwable error) {
            PerlyGuiClient.disableCustomUi();
            System.err.println("[Perly GUI] Custom screens disabled; returning to vanilla menu: " + error);
            mc.method_1507(new class_442());
            return;
        }
        try {"""
if old in s:
    s = s.replace(old, new, 1)
elif "Custom screens disabled; returning to vanilla menu" not in s:
    raise SystemExit("Could not locate PerlyScreen render begin block")
screen.write_text(s, encoding="utf-8")
