import importlib.util
import sys
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch


class FakeCanvas:
    instances = []

    def __init__(self, root, **kwargs):
        self.root = root
        self.items = {}
        self.calls = []
        self.next_item_id = 1
        self.instances.append(self)

    def pack(self, **kwargs):
        self.calls.append(("pack", kwargs))

    def pack_forget(self):
        self.calls.append(("pack_forget", {}))

    def destroy(self):
        self.calls.append(("destroy", {}))

    def create_text(self, *args, **kwargs):
        return self._create_item(kwargs)

    def create_image(self, *args, **kwargs):
        return self._create_item(kwargs)

    def _create_item(self, options):
        item_id = self.next_item_id
        self.next_item_id += 1
        self.items[item_id] = dict(options)
        return item_id

    def itemconfig(self, item_id, **kwargs):
        self.items[item_id].update(kwargs)
        self.calls.append(("itemconfig", {"item_id": item_id, **kwargs}))

    def delete(self, item_id):
        self.calls.append(("delete", {"item_id": item_id}))

    def move(self, item_id, *coords):
        self.calls.append(("move", {"item_id": item_id, "coords": coords}))

    def bbox(self, item_id):
        return None

    def coords(self, item_id, *coords):
        self.calls.append(("coords", {"item_id": item_id, "coords": coords}))


class FakeRoot:
    def __init__(self):
        self.after_calls = []

    def title(self, value):
        pass

    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080

    def geometry(self, value):
        pass

    def attributes(self, *args):
        pass

    def overrideredirect(self, value):
        pass

    def update_idletasks(self):
        pass

    def after(self, delay, callback):
        self.after_calls.append((delay, callback))

    def mainloop(self):
        pass


def load_app_module():
    fake_tkinter = types.ModuleType("tkinter")
    fake_tkinter.Tk = FakeRoot
    fake_tkinter.Canvas = FakeCanvas
    module_path = Path(__file__).with_name("azanv40.py")
    spec = importlib.util.spec_from_file_location("azanv40_tested", module_path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"tkinter": fake_tkinter}):
        with patch("threading.Thread.start"):
            spec.loader.exec_module(module)
    return module


class CountdownScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app_module()

    def setUp(self):
        FakeCanvas.instances.clear()
        self.app.root.after_calls.clear()

    def create_countdown_screen(self, now, next_prayer, prayer_sequence=None):
        self.app.datetime = type(
            "FrozenDateTime",
            (datetime,),
            {
                "now_value": now,
                "now": classmethod(lambda cls: cls.now_value),
            },
        )
        self.get_next_prayer = patch.object(
            self.app, "get_next_prayer", return_value=next_prayer
        )
        self.get_next_prayer.start()
        self.addCleanup(self.get_next_prayer.stop)
        if prayer_sequence is not None:
            self.app.get_next_prayer.side_effect = prayer_sequence

        image_patches = (
            patch.object(self.app.ImageTk, "PhotoImage", return_value=object()),
            patch.object(
                self.app,
                "prerender_tamil_text",
                return_value={"Zuhar": object(), "Asar": object()},
            ),
            patch.object(
                self.app, "prerender_marquee", side_effect=OSError("no font")
            ),
            patch.object(self.app, "get_todays_times", return_value={}),
        )
        for image_patch in image_patches:
            image_patch.start()
            self.addCleanup(image_patch.stop)

        self.app.setup_main_ui(object(), object())
        self.main_canvas, self.countdown_canvas = FakeCanvas.instances[-2:]

    def test_prayer_start_shows_countdown_with_remaining_iqama_time(self):
        prayer_time = datetime(2026, 12, 25, 12, 0)
        self.create_countdown_screen(
            datetime(2026, 12, 25, 12, 5), ("Zuhar", prayer_time)
        )

        self.assertIn(("pack_forget", {}), self.main_canvas.calls)
        self.assertIn(
            ("pack", {"fill": "both", "expand": True}),
            self.countdown_canvas.calls,
        )
        countdown_values = [
            options.get("text")
            for options in self.countdown_canvas.items.values()
        ]
        self.assertIn("ZUHAR - COUNTDOWN", countdown_values)
        self.assertIn("10:00", countdown_values)

    def test_countdown_expiry_returns_to_main_screen(self):
        prayer_time = datetime(2026, 12, 25, 12, 0)
        next_prayer_time = prayer_time + timedelta(hours=3)
        self.create_countdown_screen(
            datetime(2026, 12, 25, 12, 5),
            ("Zuhar", prayer_time),
            [
                ("Zuhar", prayer_time),
                ("Zuhar", prayer_time),
                ("Asar", next_prayer_time),
            ],
        )

        update_clock = self.app.root.after_calls[0][1]
        self.app.datetime.now_value = prayer_time + timedelta(minutes=15)
        update_clock()

        self.assertIn(("pack_forget", {}), self.countdown_canvas.calls)
        self.assertIn(
            ("pack", {"fill": "both", "expand": True}),
            self.main_canvas.calls,
        )


if __name__ == "__main__":
    unittest.main()
