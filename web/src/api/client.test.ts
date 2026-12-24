import { describe, expect, it, vi, beforeEach } from "vitest";
import { ApiClient, ApiError, setTransport } from "./client";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("ApiClient", () => {
  beforeEach(() => {
    document.head.innerHTML = "";
    document.body.innerHTML = "";
  });

  it("uses the injected token on writes and not on reads", async () => {
    const meta = document.createElement("meta");
    meta.name = "chordc-token";
    meta.content = "secret-token";
    document.head.appendChild(meta);
    const fetchMock = vi.fn<typeof fetch>(async () =>
      jsonResponse({ folder: "/charts", entries: [], sample: "" }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const client = new ApiClient("");
    await client.tree();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/tree",
      expect.objectContaining({ method: "GET" }),
    );
    const readInit = fetchMock.mock.calls[0][1];
    const readHeaders = (readInit?.headers ?? {}) as Record<string, string>;
    expect(readHeaders).not.toHaveProperty("X-Chordc-Token");

    fetchMock.mockResolvedValueOnce(jsonResponse({ lines: [] }));
    await client.tokens("C");
    const write = fetchMock.mock.calls[1][1] as RequestInit;
    expect((write.headers as Record<string, string>)["X-Chordc-Token"]).toBe("secret-token");
    expect(write.body).toBe(JSON.stringify({ source: "C" }));
  });

  it("fetches a session token when the meta tag is a build placeholder", async () => {
    const meta = document.createElement("meta");
    meta.name = "chordc-token";
    meta.content = "__CHORDC_TOKEN__";
    document.head.appendChild(meta);
    const fetchMock = vi.fn<typeof fetch>(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/session")) return jsonResponse({ token: "dev-token" });
      return jsonResponse({ ok: true });
    });
    vi.stubGlobal("fetch", fetchMock);
    const client = new ApiClient("");
    await client.compile("C", {});
    const compileCall = fetchMock.mock.calls.find(([url]) => String(url) === "/api/compile")!;
    expect(compileCall).toBeTruthy();
    expect((compileCall[1] as RequestInit).headers as Record<string, string>).toMatchObject({
      "X-Chordc-Token": "dev-token",
    });
  });

  it("surfaces server errors as ApiError with status", async () => {
    vi.stubGlobal("fetch", vi.fn<typeof fetch>(async () => jsonResponse({ ok: false, error: "nope" }, 400)));
    const client = new ApiClient("");
    await expect(client.readFile("x.txt")).rejects.toMatchObject({
      name: "ApiError",
      message: "nope",
      status: 400,
    });
    await expect(client.readFile("x.txt")).rejects.toBeInstanceOf(ApiError);
  });

  it("parses export filenames and blobs", async () => {
    const meta = document.createElement("meta");
    meta.name = "chordc-token";
    meta.content = "secret-token";
    document.head.appendChild(meta);
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>(async () =>
        new Response("%PDF", {
          status: 200,
          headers: { "Content-Disposition": 'attachment; filename="song.pdf"' },
        }),
      ),
    );
    const client = new ApiClient("");
    const result = await client.exportFile("C", {}, "pdf", "song.txt");
    expect(result.filename).toBe("song.pdf");
    expect(result.blob.size).toBe(4);
  });

  it("sends sanitized compile options and returns the PDF bytes", async () => {
    const meta = document.createElement("meta");
    meta.name = "chordc-token";
    meta.content = "secret-token";
    document.head.appendChild(meta);
    const payload = {
      ok: true,
      html: "<div/>",
      pdf_base64: "JVBERg==",
      diagnostics: [],
      rows: [],
      pages: 1,
      pageSize: { width: 595, height: 842 },
      metadata: {},
      duration_ms: 1,
    };
    const fetchMock = vi.fn<typeof fetch>(async () => jsonResponse(payload));
    vi.stubGlobal("fetch", fetchMock);
    const client = new ApiClient("");
    const result = await client.compile("C G", {
      transpose: 2,
      title: "",
      custom: "kept",
    });
    expect(result.pdf_base64).toBe("JVBERg==");
    const body = JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string);
    expect(body).toEqual({
      source: "C G",
      options: { transpose: 2, custom: "kept" },
    });
  });

  it("uses a set transport for every call and fetches no token", async () => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);
    const transport = vi.fn(async (_path: string, _init: RequestInit) => jsonResponse({ ok: true }));
    setTransport(transport);
    try {
      const client = new ApiClient("");
      await client.tree();
      await client.writeFile("a.txt", "C");
      await client.exportFile("C", {}, "pdf", "a.txt");
    } finally {
      setTransport(undefined);
    }
    expect(fetchMock).not.toHaveBeenCalled();
    expect(transport.mock.calls.map(([path]) => path)).toEqual(["/api/tree", "/api/file", "/api/export"]);
    for (const [, init] of transport.mock.calls) {
      expect(init.headers).not.toHaveProperty("X-Chordc-Token");
    }
  });
});
