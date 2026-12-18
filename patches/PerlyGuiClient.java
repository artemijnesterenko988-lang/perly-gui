package cc.perly.gui;

import cc.perly.gui.screen.DashboardScreen;
import cc.perly.gui.screen.MainMenuScreen;
import cc.perly.gui.screen.PerlyHud;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.keybinding.v1.KeyBindingHelper;
import net.minecraft.class_304;
import net.minecraft.class_3675;
import net.minecraft.class_442;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import org.lwjgl.glfw.GLFW;

/** Perly GUI client entrypoint. Replaces the vanilla title screen and keeps a safe fallback. */
public final class PerlyGuiClient implements ClientModInitializer {
    private static class_304 menu;
    private static volatile boolean customUiDisabled;

    @Override
    public void onInitializeClient() {
        menu = KeyBindingHelper.registerKeyBinding(new class_304(
                "key.perly.menu",
                class_3675.class_307.field_1668,
                GLFW.GLFW_KEY_RIGHT_SHIFT,
                "category.perly"
        ));
        PerlyHud.init();
        ClientTickEvents.END_CLIENT_TICK.register(mc -> {
            if (!customUiDisabled && mc.field_1755 instanceof class_442) {
                mc.method_1507(new MainMenuScreen());
            }
            while (menu.method_1436()) {
                if (!customUiDisabled && mc.field_1724 != null && mc.field_1755 == null) {
                    mc.method_1507(new DashboardScreen(true));
                }
            }
        });
    }

    public static void disableCustomUi() {
        customUiDisabled = true;
    }

    public static int menuKey() {
        return menu == null ? GLFW.GLFW_KEY_RIGHT_SHIFT
                : class_3675.method_15981(menu.method_1428()).method_1444();
    }

    public static void setMenuKey(int code) {
        if (menu == null) return;
        menu.method_1422(code < 0 ? class_3675.field_16237 : class_3675.method_15985(code, 0));
        class_304.method_1426();
    }
}
