import { parseRoute, routeHash, type Route } from "./route";

it("round-trips every screen", () => {
  const routes: Route[] = [
    { screen: "home" },
    { screen: "editor" },
    { screen: "view", path: "Saturday set/100% #1?.txt" },
    { screen: "view", path: "Saturday set/why?in=x #2.txt", in: "a&b ?#%" },
  ];
  for (const route of routes) expect(parseRoute(routeHash(route))).toEqual(route);
});

it("reads an old link without a compilation", () => {
  expect(parseRoute("#/view/a%3Fb.txt")).toEqual({ screen: "view", path: "a?b.txt" });
});

it("treats empty, unknown, old play and mangled hashes as before: the editor", () => {
  for (const hash of ["", "#/", "#/nope", "#/play/a.txt", "#/view/", "#/view/%E0%A4"]) {
    expect(parseRoute(hash)).toEqual({ screen: "editor" });
  }
});
