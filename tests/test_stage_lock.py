from chordc.desktop import Desktop


class Window:
    toggles = 0

    def toggle_fullscreen(self):
        self.toggles += 1


def test_set_fullscreen_only_toggles_on_a_change(tmp_path):
    desktop = Desktop(None, tmp_path)
    desktop.window = Window()
    for on in (False, True, True, False):
        desktop.set_fullscreen(on)
    assert desktop.window.toggles == 2
