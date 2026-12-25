import { useEffect, useState } from "react";
import { api } from "./api/client";
import type { Compilation, LibraryResponse } from "./api/types";
import { parseRoute, routeHash, type Route } from "./app/route";
import { useEditor } from "./app/store";
import { replaceHash } from "./lib/backClose";
import { inRunningOrder } from "./lib/setBreaks";
import { isTouch } from "./lib/touch";
import { browserHost } from "./lib/host";
import { errorMessage } from "./app/toasts";
import { HomeScreen } from "./components/HomeScreen";
import { useLibraryProgress } from "./components/home/parts";
import { ToastHost } from "./components/ToastHost";
import { TopBar } from "./components/TopBar";
import { SplitView } from "./components/SplitView";
import { StatusBar } from "./components/StatusBar";
import { AppSettingsWindow } from "./components/AppSettingsWindow";
import { NewChartDialog } from "./components/NewChartDialog";
import { ConflictDialog } from "./components/ConflictDialog";
import { QuickSwitcher } from "./components/QuickSwitcher";
import { DriveDialogs, DriveFatalActions } from "./components/StorageDialog";
import { CompilationEditDialog } from "./components/CompilationEditDialog";
import { CommandPalette } from "./components/CommandPalette";
import { SongViewer } from "./viewer/SongViewer";
import type { SongSet } from "./viewer/types";
import { wrapShift } from "./viewer/useSong";

const readRoute = () => parseRoute(window.location.hash);

/** The set for a reload or a direct link: the song's folder, by title. */
function folderSet(library: LibraryResponse, path: string): SongSet {
  const folder = library.charts.find((chart) => chart.path === path)?.folder ?? "";
  return {
    label: library.folders.find((item) => item.path === folder)?.name ?? "All charts",
    charts: library.charts
      .filter((chart) => chart.folder === folder)
      .sort((a, b) => a.title.localeCompare(b.title)),
  };
}

/** The set for a reload or a direct link into a compilation, in its set order. */
function compilationSet(library: LibraryResponse, book: Compilation): SongSet {
  const members = new Set(book.charts);
  return {
    label: book.name,
    compilation: book.id,
    order: book.charts,
    charts: inRunningOrder(library.charts.filter((chart) => members.has(chart.path)), book.charts),
    breaks: book.breaks,
  };
}

/** A song about to be edited from a compilation that only refers to it. */
type EditQuestion = { path: string; title: string; id: string; name: string };

/** Blank for a moment so a fast start never flashes; explains itself if slow. */
function LoadingScreen() {
  const [stage, setStage] = useState(0);
  const progress = useLibraryProgress();
  useEffect(() => {
    const timers = [setTimeout(() => setStage(1), 300), setTimeout(() => setStage(2), 8000)];
    return () => timers.forEach(clearTimeout);
  }, []);

  return (
    <div className="loading-screen" data-testid="app-loading" role="status">
      {stage > 0 && (
        <div className="loading-content">
          <p className="wordmark">chordc</p>
          <p className="muted">{progress || "Opening your library…"}</p>
          {stage > 1 && !progress && (
            <div className="loading-slow">
              <p className="muted">
                This is taking longer than usual.{" "}
                {browserHost ? "Reload to try again." : "Check that chordc is still running, then reload."}
              </p>
              <button type="button" className="button" onClick={() => window.location.reload()}>
                Reload
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function FatalScreen({ message, status, onRetry }: {
  message: string;
  status: number;
  onRetry: () => void;
}) {
  // The browser build has no server to lose.
  const unreachable = !browserHost && /fetch|network/i.test(message);
  return (
    <div className="fatal-screen" role="alert" data-testid="fatal-screen">
      <div className="fatal-body">
        <h1>{unreachable ? "Cannot reach the editor server" : "The editor could not start"}</h1>
        <p>
          {unreachable ? "Start chordc again" : "Fix the problem below"}, then choose Try again.
          Your unsaved drafts are kept.
        </p>
        {unreachable && (
          <p className="muted">
            In a terminal, run <code>chordc serve</code>. In the desktop app, close the window and
            open it again.
          </p>
        )}
        <pre>{message}</pre>
        <DriveFatalActions status={status} onRetry={onRetry} />
        <div className="row">
          <button type="button" className="button primary" onClick={onRetry}>
            Try again
          </button>
          <button type="button" className="button" onClick={() => window.location.reload()}>
            Reload
          </button>
        </div>
      </div>
    </div>
  );
}

function Shell() {
  const editor = useEditor();
  const [route, setRoute] = useState<Route>(readRoute);
  const [songSet, setSongSet] = useState<SongSet | null>(null);
  const [shifts, setShifts] = useState<Record<string, number>>({});
  const [asked, setAsked] = useState<EditQuestion | null>(null);
  const [copying, setCopying] = useState(false);
  // Makes the library reload when a copy was made but not opened.
  const [copies, setCopies] = useState(0);
  const viewPath = route.screen === "view" ? route.path : null;
  const viewIn = route.screen === "view" ? route.in : undefined;
  const { ready, toast } = editor;

  const show = (next: Route) => {
    setRoute(next);
    const hash = routeHash(next);
    if (window.location.hash !== hash) window.location.hash = hash;
  };

  useEffect(() => {
    const sync = () => {
      setRoute(readRoute());
      setAsked(null);
    };
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  // Bring the set up to date with the folder or compilation, and leave a song that is gone.
  useEffect(() => {
    if (!ready || viewPath === null) return;
    let alive = true;
    api.library().then(
      (library) => {
        if (!alive) return;
        const fresh = new Map(library.charts.map((chart) => [chart.path, chart]));
        if (!fresh.has(viewPath)) {
          toast(`${viewPath} is no longer in your library`, "warn");
          window.location.replace("#/home");
          return;
        }
        const book = library.compilations.find((item) => item.id === viewIn);
        const member = book?.charts.includes(viewPath) ? book : undefined;
        setSongSet((set) => {
          // The set in hand keeps its order, if it is the one the route names.
          const kept =
            set?.compilation === member?.id && set?.charts.some((c) => c.path === viewPath);
          if (!set || !kept) {
            return member ? compilationSet(library, member) : folderSet(library, viewPath);
          }
          const members = member && new Set(member.charts);
          return {
            label: member?.name ?? set.label,
            compilation: set.compilation,
            order: member?.charts,
            breaks: set.breaks && member?.breaks,
            charts: set.charts.flatMap((c) =>
              members && !members.has(c.path) ? [] : (fresh.get(c.path) ?? []),
            ),
          };
        });
        if (viewIn && !member) {
          window.location.replace(routeHash({ screen: "view", path: viewPath }));
        }
      },
      (error) => {
        if (!alive) return;
        toast("Could not load the library: " + errorMessage(error), "error");
        window.location.replace("#/home");
      },
    );
    return () => {
      alive = false;
    };
  }, [ready, viewPath, viewIn, toast]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const mod = event.ctrlKey || event.metaKey;
      if (!mod) return;
      // The viewer has no visible tab: never save, compile or create behind it.
      const key = event.key.toLowerCase();
      if (viewPath !== null && ["s", "n", "enter"].includes(key)) {
        event.preventDefault();
        return;
      }
      if (key === "s") {
        event.preventDefault();
        void editor.save();
      } else if (key === "n") {
        event.preventDefault();
        editor.setNewChartOpen(true);
      } else if (event.key === "Enter") {
        event.preventDefault();
        void editor.compileNow();
      } else if (key === "b" && route.screen === "editor" && !event.defaultPrevented) {
        event.preventDefault();
        if (!document.querySelector('[role="menu"], [role="dialog"], dialog[open]')) editor.toggleSidebar();
      } else if (event.key === ",") {
        event.preventDefault();
        editor.setOptionsOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [editor, viewPath, route.screen]);

  useEffect(() => {
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      if (!editor.shouldWarnOnUnload()) return;
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [editor]);

  if (editor.fatal) {
    return (
      <FatalScreen message={editor.fatal} status={editor.fatalStatus} onRetry={editor.retry} />
    );
  }
  if (!editor.ready) return <LoadingScreen />;

  const editSong = async (path: string) => {
    const opened = await editor.openFile(path);
    if (opened) show({ screen: "editor" });
    return opened;
  };

  /** Every Edit from a compilation comes through here. */
  const editFromCompilation = async (path: string, set: SongSet) => {
    const from = window.location.hash;
    let library: LibraryResponse;
    try {
      library = await api.library();
    } catch (error) {
      toast("Could not load the library: " + errorMessage(error), "error");
      return;
    }
    if (window.location.hash !== from) return;
    setSongSet(set);
    const book = library.compilations.find((item) => item.id === set.compilation);
    // Gone from the compilation, or already its own copy: nothing to ask.
    if (!book?.charts.includes(path) || book.copies.includes(path)) {
      await editSong(path);
      return;
    }
    const chart = library.charts.find((item) => item.path === path);
    setAsked({ path, title: chart?.title || path, id: book.id, name: book.name });
  };

  const createCopy = async ({ path, title, id, name }: EditQuestion) => {
    setCopying(true);
    let copy: string;
    let library: LibraryResponse | null = null;
    try {
      // What the viewer shows: an open tab's text, else the file.
      const source =
        editor.tabs.find((tab) => tab.path === path)?.source ?? (await api.readFile(path)).source;
      copy = (await api.copyIntoCompilation(id, path, source)).path;
      library = await api.library().catch(() => null);
    } catch (error) {
      toast("Could not create the copy: " + errorMessage(error), "error");
      setCopying(false);
      setAsked(null);
      return;
    }
    const overrides = editor.preferences.chartOverrides;
    if (overrides[path]) {
      editor.updatePreferences({ chartOverrides: { ...overrides, [copy]: overrides[path] } });
    }
    setShifts((all) => (path in all ? { ...all, [copy]: all[path] } : all));
    const made = library?.charts.find((chart) => chart.path === copy);
    setSongSet(
      (set) =>
        set && {
          ...set,
          charts: set.charts.map((chart) =>
            chart.path === path ? (made ?? { ...chart, path: copy, name: copy }) : chart,
          ),
        },
    );
    await editor.refreshTree(true);
    setCopying(false);
    setAsked(null);
    setCopies((count) => count + 1);
    toast(`Created a copy of ${title} for ${name}`, "success");
    if (!(await editSong(copy)) && viewPath !== null) {
      show({ screen: "view", path: copy, in: id });
    }
  };

  const editDialog = asked && (
    <CompilationEditDialog
      song={asked.title}
      compilation={asked.name}
      busy={copying}
      onClose={() => setAsked(null)}
      onOriginal={() => {
        setAsked(null);
        void editSong(asked.path);
      }}
      onCopy={() => void createCopy(asked)}
    />
  );

  /** A song found with Ctrl+K: from a sheet it stays in the set it belongs to. */
  const openFound = (path: string, edit: boolean, library: LibraryResponse) => {
    const set = viewPath !== null && songSet?.charts.some((c) => c.path === path) ? songSet : null;
    if (edit) {
      return void (set?.compilation ? editFromCompilation(path, set) : editSong(path));
    }
    // Set here, so the viewer is not swapped for a loading screen.
    if (!set) setSongSet(folderSet(library, path));
    const to: Route = { screen: "view", path, in: set?.compilation };
    if (viewPath === null || !isTouch()) return show(to);
    setRoute(to);
    replaceHash(routeHash(to));
  };
  const switcher = <QuickSwitcher onPick={openFound} />;

  if (route.screen === "view") {
    const { path } = route;
    return (
      <div className="app app-viewer" data-testid="app-viewer">
        {songSet?.charts.some((chart) => chart.path === path) ? (
          <SongViewer
            path={path}
            set={songSet}
            shift={shifts[path] ?? 0}
            shifts={shifts}
            onShift={(next) => setShifts((all) => ({ ...all, [path]: wrapShift(next) }))}
            onSelect={(next) => {
              const to: Route = { screen: "view", path: next, in: route.in };
              if (!isTouch()) return show(to);
              // By finger, Back returns to the library, not through every song.
              setRoute(to);
              replaceHash(routeHash(to));
            }}
            onBack={() => show({ screen: "home" })}
            onEdit={() =>
              void (songSet.compilation ? editFromCompilation(path, songSet) : editSong(path))
            }
          />
        ) : (
          <LoadingScreen />
        )}
        {editDialog}
        {switcher}
        <AppSettingsWindow />
        <ConflictDialog />
        <DriveDialogs />
        <ToastHost />
      </div>
    );
  }

  if (route.screen === "home") {
    return (
      <div className="app app-home" data-testid="app-home">
        <HomeScreen
          key={copies}
          onOpenEditor={() => show({ screen: "editor" })}
          onOpenChart={(path, set) => {
            setSongSet(set);
            show({ screen: "view", path, in: set.compilation });
          }}
          onEditInCompilation={(path, set) => void editFromCompilation(path, set)}
        />
        {editDialog}
        {switcher}
        <AppSettingsWindow />
        <NewChartDialog />
        <ConflictDialog />
        <DriveDialogs />
        <ToastHost offerUpdate />
      </div>
    );
  }

  return (
    <div className="app" data-testid="app">
      <TopBar
        onHome={() => show({ screen: "home" })}
        onView={(path) => {
          const inSet = songSet?.charts.some((chart) => chart.path === path);
          show({ screen: "view", path, in: inSet ? songSet?.compilation : undefined });
        }}
      />
      <SplitView />
      <StatusBar />
      <CommandPalette />
      {switcher}
      <AppSettingsWindow />
      <NewChartDialog />
      <ConflictDialog />
      <DriveDialogs />
      <ToastHost offerUpdate />
    </div>
  );
}

export function App() {
  return <Shell />;
}
