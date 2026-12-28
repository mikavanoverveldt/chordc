/**
 * Registers the service worker (public-browser/sw.js) that lets the site open
 * without a network, and offers the newer version it downloads.
 */
import { setPendingUpdate } from "../lib/update";
import { readyToReload } from "./google";

/** Start the newest version that has been downloaded. */
export async function reloadNewest(): Promise<void> {
  const sw = navigator.serviceWorker;
  const waiting = (await sw?.getRegistration())?.waiting;
  if (!waiting) return location.reload();
  sw.addEventListener("controllerchange", () => location.reload(), { once: true });
  waiting.postMessage("skipWaiting");
}

async function update(): Promise<boolean> {
  document.body.inert = true;
  try {
    if (await readyToReload()) {
      await reloadNewest();
      return true;
    }
  } catch (error) {
    console.error(error);
  }
  document.body.inert = false;
  return false;
}

export async function installOffline(): Promise<void> {
  const sw = navigator.serviceWorker;
  if (!sw) return; // e.g. a private window
  const registration = await sw.register(new URL("sw.js", document.baseURI));
  const offer = () => {
    // With no controller this is the first install, not an update.
    if (registration.waiting && sw.controller) setPendingUpdate(update);
  };
  const follow = () => registration.installing?.addEventListener("statechange", offer);
  registration.addEventListener("updatefound", follow);
  follow();
  offer();
  // An installed app can stay open for days: look again when it is picked up.
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") registration.update().catch(() => undefined);
  });
}
