/** The screen lives in the URL hash, so back and forward work. */
export type Route =
  | { screen: "home" }
  | { screen: "editor" }
  /** `in`: the compilation the song is being read from. */
  | { screen: "view"; path: string; in?: string };

export function parseRoute(hash: string): Route {
  if (hash === "#/home") return { screen: "home" };
  const match = /^#\/view\/(.+?)(?:\?in=([^?]+))?$/.exec(hash);
  if (match) {
    try {
      const path = decodeURIComponent(match[1]);
      return match[2]
        ? { screen: "view", path, in: decodeURIComponent(match[2]) }
        : { screen: "view", path };
    } catch {
      /* a mangled link is an unknown one */
    }
  }
  return { screen: "editor" };
}

export function routeHash(route: Route): string {
  if (route.screen !== "view") return `#/${route.screen}`;
  const from = route.in ? `?in=${encodeURIComponent(route.in)}` : "";
  return `#/view/${encodeURIComponent(route.path)}${from}`;
}
