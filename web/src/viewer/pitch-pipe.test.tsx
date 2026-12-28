import { act, fireEvent, render, screen } from "@testing-library/react";
import { playChord } from "../lib/audio";
import { PitchPipe } from "./PitchPipe";
import { enterStageLock } from "./StageLock";

const oscillators: { frequency: { value: number }; stop: ReturnType<typeof vi.fn> }[] = [];
const param = () => ({
  setValueAtTime: vi.fn(),
  linearRampToValueAtTime: vi.fn(),
  cancelScheduledValues: vi.fn(),
  setTargetAtTime: vi.fn(),
});
const context = {
  currentTime: 0,
  createGain: () => ({ gain: param(), connect: vi.fn(), disconnect: vi.fn() }),
  createOscillator: () => {
    const made = { frequency: { value: 0 }, type: "", connect: vi.fn(), start: vi.fn(), stop: vi.fn() };
    oscillators.push(made);
    return made;
  },
};
vi.mock("../lib/audio", async (actual) => ({
  ...(await actual<typeof import("../lib/audio")>()),
  audioContext: () => context,
  playChord: vi.fn(),
  stopAll: vi.fn(),
}));

const pipe = (metadata: Record<string, string>) => (
  <PitchPipe metadata={metadata} shownKey="G">
    Key G
  </PitchPipe>
);
const button = () => screen.getByRole("button");

beforeEach(() => {
  oscillators.length = 0;
  vi.mocked(playChord).mockClear();
});
afterEach(() => vi.useRealTimers());

it("plays the tonic chord, or the starting note when the chart gives one", () => {
  const view = render(pipe({ tonic: "G" }));
  fireEvent.click(button());
  expect(vi.mocked(playChord).mock.lastCall?.[0]).toEqual([43, 55, 59, 62]);
  view.rerender(pipe({ tonic: "G", start_midi: "64", start_name: "E4" }));
  expect(button()).toHaveAccessibleName("Key G: play the starting note E4");
  fireEvent.click(button());
  expect(vi.mocked(playChord).mock.lastCall?.[0]).toEqual([64]);
});

it("holds a root and fifth after a long press until pressed again, retuning with the key", () => {
  vi.useFakeTimers();
  const view = render(pipe({ tonic: "G" }));
  fireEvent.pointerDown(button(), { isPrimary: true });
  act(() => void vi.advanceTimersByTime(600));
  fireEvent.pointerUp(button());
  fireEvent.click(button()); // the release of the long press is not a second press
  expect(button()).toHaveAttribute("aria-pressed", "true");
  expect(oscillators).toHaveLength(2);
  expect(oscillators[1].frequency.value / oscillators[0].frequency.value).toBeCloseTo(2 ** (7 / 12));
  view.rerender(pipe({ tonic: "A" }));
  expect(oscillators[0].stop).toHaveBeenCalled();
  expect(oscillators).toHaveLength(4);
  fireEvent.pointerDown(button(), { isPrimary: true });
  fireEvent.pointerUp(button());
  fireEvent.click(button());
  expect(button()).toHaveAttribute("aria-pressed", "false");
  expect(oscillators[3].stop).toHaveBeenCalled();
  expect(playChord).not.toHaveBeenCalled();
});

it("ends a drone when full screen hides the button", () => {
  render(pipe({ tonic: "G" }));
  fireEvent.click(button(), { shiftKey: true });
  act(() => enterStageLock());
  expect(button()).toHaveAttribute("aria-pressed", "false");
  expect(oscillators).toHaveLength(2);
  expect(oscillators.every((oscillator) => oscillator.stop.mock.calls.length > 0)).toBe(true);
});

it("is plain text when there is nothing to sound", () => {
  render(pipe({}));
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.getByText("Key G")).toBeInTheDocument();
});
