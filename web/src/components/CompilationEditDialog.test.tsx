import { fireEvent, render, screen } from "@testing-library/react";
import { CompilationEditDialog } from "./CompilationEditDialog";

const view = (busy = false) => {
  const props = { onClose: vi.fn(), onOriginal: vi.fn(), onCopy: vi.fn() };
  render(<CompilationEditDialog song="Coda" compilation="Gig" busy={busy} {...props} />);
  return props;
};
const button = (name: string) => screen.getByRole("button", { name });

it("names the song and compilation and offers both choices and Cancel", () => {
  const props = view();
  expect(screen.getByRole("dialog")).toHaveTextContent("Coda is in the compilation Gig.");
  expect(button("Edit original")).toHaveFocus();
  fireEvent.click(button("Edit original"));
  fireEvent.click(button("Create a copy"));
  fireEvent.click(button("Cancel"));
  fireEvent.keyDown(document, { key: "Escape" });
  expect(props.onOriginal).toHaveBeenCalledTimes(1);
  expect(props.onCopy).toHaveBeenCalledTimes(1);
  expect(props.onClose).toHaveBeenCalledTimes(2);
});

it("cannot be closed or used again while the copy is being written", () => {
  const props = view(true);
  for (const name of ["Edit original", "Create a copy", "Cancel"]) expect(button(name)).toBeDisabled();
  fireEvent.keyDown(document, { key: "Escape" });
  fireEvent.click(button("Close dialog"));
  expect(props.onClose).not.toHaveBeenCalled();
});
