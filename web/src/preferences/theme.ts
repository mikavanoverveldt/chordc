import { resolvedTokens, APP_FONTS, EDITOR_FONTS, resolvedBase, type Preferences } from "./schema";
import { paintTitleBar } from "../lib/desktop";

/** Apply the resolved theme and typography to `<html>`. */
export function applyTheme(preferences: Preferences, systemDark: boolean): void {
  const root = document.documentElement;
  // Everything changes colour at once, not buttons a beat after the surfaces.
  root.dataset.themeSwitch = "";
  for (const [token, color] of Object.entries(resolvedTokens(preferences, systemDark))) root.style.setProperty(token, color);
  root.dataset.theme = resolvedBase(preferences, systemDark);
  root.dataset.reduceMotion = preferences.reduceMotion ? "true" : "false";
  root.style.setProperty(
    "--font",
    APP_FONTS.find((font) => font.id === preferences.appFont)?.stack ?? APP_FONTS[2].stack,
  );
  root.style.setProperty(
    "--editor-font",
    EDITOR_FONTS.find((font) => font.id === preferences.editorFont)?.stack ??
      EDITOR_FONTS[0].stack,
  );
  root.style.setProperty("--editor-font-size", `${preferences.editorFontSize}px`);
  void root.offsetWidth; // commit the new colours while transitions are off
  delete root.dataset.themeSwitch;
  paintTitleBar();
  // The app's bridge can arrive after the first paint.
  window.addEventListener("pywebviewready", paintTitleBar);
}
