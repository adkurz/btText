import unittest
import ctypes
import threading
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from types import SimpleNamespace
from unittest.mock import patch

from platform_support import hotstrings
from platform_support.hotstrings import KeyboardHook


class KeyboardHookSmokeTestCase(unittest.TestCase):
    def test_translation_observes_text_without_changing_keyboard_state(self):
        for native_count, native_text, expected in (
            (-1, "´", None),
            (0, "", None),
            (1, "é", "é"),
            (2, "´x", None),
        ):
            with self.subTest(native_count=native_count):
                def translate_key(key, scan, state, buffer, size, flags, layout):
                    self.assertEqual(flags, 0x04)
                    buffer.value = native_text
                    return native_count

                with (
                    patch.object(
                        hotstrings.user32, "GetKeyboardState", return_value=True
                    ),
                    patch.object(
                        hotstrings.user32, "ToUnicodeEx", side_effect=translate_key
                    ),
                ):
                    self.assertEqual(
                        KeyboardHook._translate(0xDD, 0x0D, keyboard_layout=456),
                        expected,
                    )

    def test_native_german_dead_keys_survive_hook_translation(self):
        get_layouts = hotstrings.user32.GetKeyboardLayoutList
        get_layouts.argtypes = (ctypes.c_int, ctypes.POINTER(wintypes.HKL))
        get_layouts.restype = ctypes.c_int
        layouts = (wintypes.HKL * get_layouts(0, None))()
        count = get_layouts(len(layouts), layouts)
        layout = next(
            (layouts[index] for index in range(count)
             if layouts[index] & 0xFFFFFFFF == 0x04070407),
            None,
        )
        if layout is None:
            self.skipTest("The standard German keyboard layout is not loaded")
        map_key = hotstrings.user32.MapVirtualKeyExW
        map_key.argtypes = (wintypes.UINT, wintypes.UINT, wintypes.HKL)
        map_key.restype = wintypes.UINT

        def translate_sequence(sequence, observe):
            # Keep all state-changing target translations on a disposable
            # thread; do not inject keys or alter the active keyboard layout.
            state = (ctypes.c_ubyte * 256)()
            buffer = ctypes.create_unicode_buffer(8)

            def target_translation(key, scan):
                result = hotstrings.user32.ToUnicodeEx(
                    key, scan, state, buffer, len(buffer), 0, layout
                )
                return result, buffer[:abs(result)]

            results = []
            try:
                with patch.object(
                    hotstrings.user32, "GetKeyboardState", return_value=True
                ):
                    for scan, shift in sequence:
                        key = map_key(scan, 1, layout)
                        self.assertNotEqual(key, 0)
                        state[hotstrings.VK_SHIFT] = 0x80 if shift else 0
                        if observe:
                            KeyboardHook._translate(
                                key, scan, shift_down=shift, keyboard_layout=layout
                            )
                        results.append(target_translation(key, scan))
            finally:
                state[hotstrings.VK_SHIFT] = 0
                # Flush any pending test accent before this thread exits.
                for _attempt in range(4):
                    if target_translation(hotstrings.VK_SPACE, 0x39)[0] >= 0:
                        break
            return results

        for sequence, expected in (
            (((0x0D, False), (0x12, False)), "é"),
            (((0x0D, True), (0x12, False)), "è"),
            (((0x29, False), (0x12, False)), "ê"),
            (((0x0D, False), (0x39, False)), "´"),
            (((0x0D, False), (0x2D, False)), "´x"),
        ):
            with self.subTest(expected=expected):
                with ThreadPoolExecutor(max_workers=1) as executor:
                    baseline = executor.submit(
                        translate_sequence, sequence, False
                    ).result()
                    observed = executor.submit(
                        translate_sequence, sequence, True
                    ).result()
                self.assertLess(baseline[0][0], 0)
                self.assertEqual(baseline[-1][1], expected)
                self.assertEqual(observed, baseline)

    def test_native_hook_can_be_installed_and_removed(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        hook.start()
        self.addCleanup(hook.stop)
        self.assertIsNotNone(hook._handle)
        self.assertIsNotNone(hook._mouse_handle)
        self.assertNotEqual(hook._thread_id, threading.get_native_id())
        hook.stop()
        self.assertIsNone(hook._handle)
        self.assertIsNone(hook._mouse_handle)

    def test_hook_can_be_started_again_after_stop(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        self.addCleanup(hook.stop)

        hook.start()
        first_thread = hook._thread
        hook.stop()
        hook.start()

        self.assertIsNot(hook._thread, first_thread)
        self.assertTrue(hook._thread.is_alive())

    def test_aging_hook_is_replaced_after_user_input_settles(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        hook._handle = 123
        hook._hook_installed_at = 10
        hook._observed_foreground_window = 100

        with (
            patch.object(hotstrings.time, "monotonic", side_effect=(71, 72)),
            patch.object(hook, "_get_foreground_window", return_value=100),
            patch.object(hook, "_is_user_input_idle", return_value=True),
            patch.object(hook, "_install_native_hook", return_value=456),
            patch.object(
                hotstrings.user32,
                "UnhookWindowsHookEx",
                return_value=True,
            ) as unhook,
            self.assertLogs("bttext.hotstrings", level="INFO") as logs,
        ):
            hook._monitor_hook()

        self.assertEqual(hook._handle, 456)
        self.assertEqual(hook._hook_installed_at, 72)
        unhook.assert_called_once_with(123)
        self.assertIn("refreshed (scheduled)", logs.output[0])

    def test_foreground_change_immediately_replaces_hook(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        hook._handle = 123
        hook._hook_installed_at = 10
        hook._observed_foreground_window = 100

        with (
            patch.object(hotstrings.time, "monotonic", side_effect=(11, 12)),
            patch.object(hook, "_get_foreground_window", return_value=200),
            patch.object(hook, "_is_user_input_idle") as idle,
            patch.object(hook, "_install_native_hook", return_value=456),
            patch.object(
                hotstrings.user32,
                "UnhookWindowsHookEx",
                return_value=True,
            ),
            self.assertLogs("bttext.hotstrings", level="INFO") as logs,
        ):
            hook._monitor_hook()

        self.assertEqual(hook._handle, 456)
        self.assertEqual(hook._observed_foreground_window, 200)
        idle.assert_not_called()
        self.assertIn("refreshed (foreground window changed)", logs.output[0])

    def test_active_input_defers_hook_replacement(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        hook._handle = 123
        hook._hook_installed_at = 10
        hook._observed_foreground_window = 100

        with (
            patch.object(hotstrings.time, "monotonic", return_value=71),
            patch.object(hook, "_get_foreground_window", return_value=100),
            patch.object(hook, "_is_user_input_idle", return_value=False),
            patch.object(hook, "_install_native_hook") as install,
        ):
            hook._monitor_hook()

        self.assertEqual(hook._handle, 123)
        install.assert_not_called()

    def test_failed_replacement_keeps_existing_hook_for_retry(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        hook._handle = 123
        hook._hook_installed_at = 10
        hook._observed_foreground_window = 100

        with (
            patch.object(hotstrings.time, "monotonic", return_value=71),
            patch.object(hook, "_get_foreground_window", return_value=100),
            patch.object(hook, "_is_user_input_idle", return_value=True),
            patch.object(
                hook,
                "_install_native_hook",
                side_effect=OSError("installation failed"),
            ),
            self.assertLogs("bttext.hotstrings", level="ERROR"),
        ):
            hook._monitor_hook()

        self.assertEqual(hook._handle, 123)
        self.assertEqual(hook._hook_installed_at, 10)

    def _is_idle_at(self, last_input: int, now: int) -> bool:
        def populate_last_input(info_pointer):
            info_pointer._obj.dwTime = last_input
            return True

        with (
            patch.object(
                hotstrings.user32,
                "GetLastInputInfo",
                side_effect=populate_last_input,
            ),
            patch.object(
                hotstrings.kernel32,
                "GetTickCount64",
                return_value=now,
            ),
        ):
            return KeyboardHook._is_user_input_idle()

    def test_idle_time_uses_session_last_input_tick(self):
        self.assertTrue(self._is_idle_at(8_000, 9_000))

    def test_recent_input_before_tick_wrap_defers_refresh(self):
        self.assertFalse(self._is_idle_at(8_000, 8_999))

    def test_idle_threshold_spans_tick_wrap(self):
        wrap = 1 << 32
        self.assertFalse(self._is_idle_at(wrap - 500, wrap + 499))
        self.assertTrue(self._is_idle_at(wrap - 500, wrap + 500))

    def test_recent_input_after_tick_wrap_defers_refresh(self):
        self.assertFalse(self._is_idle_at(50, (1 << 32) + 60))

    def test_focused_child_change_discards_partial_hotstring(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        hook.update({"hello": object()})
        hook._matcher.character("h")
        hook._input_context = (123, 456, 1)
        event = hotstrings.KBDLLHOOKSTRUCT(ord("E"), 0, 0, 0, 0)

        with (
            patch.object(
                hook,
                "_get_input_context",
                return_value=(123, 789, 1),
            ),
            patch.object(hook, "_translate", return_value="e"),
            patch.object(hotstrings.user32, "GetAsyncKeyState", return_value=0),
            patch.object(hotstrings.user32, "CallNextHookEx", return_value=0),
        ):
            hook._hook_callback(
                hotstrings.HC_ACTION,
                hotstrings.WM_KEYDOWN,
                ctypes.addressof(event),
            )

        self.assertEqual(hook._matcher._buffer, "e")

    def test_callback_failure_is_contained_and_chained(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)

        with (
            patch.object(hook, "_process_hook_event", side_effect=RuntimeError),
            patch.object(
                hotstrings.user32,
                "CallNextHookEx",
                return_value=17,
            ) as call_next,
            self.assertLogs("bttext.hotstrings", level="ERROR"),
        ):
            result = hook._hook_callback(0, 0, 0)

        self.assertEqual(result, 17)
        call_next.assert_called_once()

    def test_shift_key_alone_preserves_partial_hotstring(self):
        for shift_key in (
            hotstrings.VK_SHIFT,
            hotstrings.VK_LSHIFT,
            hotstrings.VK_RSHIFT,
        ):
            with self.subTest(shift_key=shift_key):
                hook = KeyboardHook(lambda snippet, key, checkpoint: False)
                snippet = SimpleNamespace(hotstring="MfG")
                hook.update({"MfG": snippet})
                hook._matcher.character("M")
                event = hotstrings.KBDLLHOOKSTRUCT(
                    shift_key, 0, 0, 0, 0
                )

                with (
                    patch.object(
                        hotstrings.user32,
                        "GetForegroundWindow",
                        return_value=123,
                    ),
                    patch.object(
                        hotstrings.user32,
                        "CallNextHookEx",
                        return_value=0,
                    ),
                ):
                    hook._input_context = (123, None, None)
                    hook._hook_callback(
                        hotstrings.HC_ACTION,
                        hotstrings.WM_KEYDOWN,
                        ctypes.addressof(event),
                    )

                self.assertEqual(hook._matcher._buffer, "M")
                self.assertIsNone(hook._matcher.character("f"))
                self.assertIsNone(hook._matcher.character("G"))
                self.assertIs(hook._matcher.character(" "), snippet)

    def test_shift_state_is_applied_to_following_character(self):
        matches = []
        hook = KeyboardHook(
            lambda snippet, key, checkpoint: matches.append((snippet, key)) or True
        )
        snippet = SimpleNamespace(hotstring="M")
        hook.update({"M": snippet})
        shift_down = hotstrings.KBDLLHOOKSTRUCT(
            hotstrings.VK_LSHIFT, 0, 0, 0, 0
        )
        letter_down = hotstrings.KBDLLHOOKSTRUCT(ord("M"), 0, 0, 0, 0)
        shift_up = hotstrings.KBDLLHOOKSTRUCT(
            hotstrings.VK_LSHIFT, 0, 0, 0, 0
        )
        space_down = hotstrings.KBDLLHOOKSTRUCT(
            hotstrings.VK_SPACE, 0, 0, 0, 0
        )

        with (
            patch.object(
                hotstrings.user32,
                "GetForegroundWindow",
                return_value=123,
            ),
            patch.object(hotstrings.user32, "CallNextHookEx", return_value=0),
            patch.object(
                hotstrings.user32,
                "GetAsyncKeyState",
                side_effect=lambda key: (
                    0x8000
                    if key in hotstrings.SHIFT_KEYS and shift_state["down"]
                    else 0
                ),
            ),
            patch.object(
                hook,
                "_translate",
                side_effect=("M", " "),
            ) as translate,
        ):
            shift_state = {"down": True}
            hook._input_context = (123, None, None)
            hook._hook_callback(
                hotstrings.HC_ACTION,
                hotstrings.WM_KEYDOWN,
                ctypes.addressof(shift_down),
            )
            hook._hook_callback(
                hotstrings.HC_ACTION,
                hotstrings.WM_KEYDOWN,
                ctypes.addressof(letter_down),
            )
            shift_state["down"] = False
            hook._hook_callback(
                hotstrings.HC_ACTION,
                hotstrings.WM_KEYUP,
                ctypes.addressof(shift_up),
            )
            result = hook._hook_callback(
                hotstrings.HC_ACTION,
                hotstrings.WM_KEYDOWN,
                ctypes.addressof(space_down),
            )

        self.assertEqual(
            translate.call_args_list[0].kwargs,
            {
                "shift_down": True,
                "altgr_down": False,
                "keyboard_layout": None,
            },
        )
        self.assertEqual(
            translate.call_args_list[1].kwargs,
            {
                "shift_down": False,
                "altgr_down": False,
                "keyboard_layout": None,
            },
        )
        self.assertEqual(matches, [(snippet, hotstrings.VK_SPACE)])
        self.assertEqual(result, 0)

    def test_all_modifier_events_bypass_matcher_lock_and_are_forwarded(self):
        modifier_keys = (
            hotstrings.VK_SHIFT,
            hotstrings.VK_LSHIFT,
            hotstrings.VK_RSHIFT,
            hotstrings.VK_CONTROL,
            hotstrings.VK_LCONTROL,
            hotstrings.VK_RCONTROL,
            hotstrings.VK_MENU,
            hotstrings.VK_LMENU,
            hotstrings.VK_RMENU,
            hotstrings.VK_LWIN,
            hotstrings.VK_RWIN,
        )
        messages = (
            hotstrings.WM_KEYDOWN,
            hotstrings.WM_KEYUP,
            hotstrings.WM_SYSKEYDOWN,
            hotstrings.WM_SYSKEYUP,
        )
        for modifier_key in modifier_keys:
            for message in messages:
                with self.subTest(modifier_key=modifier_key, message=message):
                    hook = KeyboardHook(lambda snippet, key, checkpoint: False)
                    event = hotstrings.KBDLLHOOKSTRUCT(
                        modifier_key, 0, 0, 0, 0
                    )
                    with (
                        patch.object(
                            hotstrings.user32,
                            "CallNextHookEx",
                            return_value=37,
                        ) as call_next,
                        patch.object(
                            hook,
                            "_process_hook_event_locked",
                        ) as process_locked,
                    ):
                        result = hook._hook_callback(
                            hotstrings.HC_ACTION,
                            message,
                            ctypes.addressof(event),
                        )

                    self.assertEqual(result, 37)
                    call_next.assert_called_once_with(
                        hook._handle,
                        hotstrings.HC_ACTION,
                        message,
                        ctypes.addressof(event),
                    )
                    process_locked.assert_not_called()

    def test_non_text_modifier_chord_discards_partial_hotstring(self):
        for modifier_key in (
            hotstrings.VK_LCONTROL,
            hotstrings.VK_LMENU,
            hotstrings.VK_LWIN,
        ):
            with self.subTest(modifier_key=modifier_key):
                hook = KeyboardHook(lambda snippet, key, checkpoint: False)
                hook.update({"hello": object()})
                hook._matcher.character("h")
                hook._input_context = (123, None, None)
                modifier_down = hotstrings.KBDLLHOOKSTRUCT(
                    modifier_key, 0, 0, 0, 0
                )
                letter_down = hotstrings.KBDLLHOOKSTRUCT(
                    ord("E"),
                    0,
                    (
                        hotstrings.LLKHF_ALTDOWN
                        if modifier_key == hotstrings.VK_LMENU
                        else 0
                    ),
                    0,
                    0,
                )

                with (
                    patch.object(
                        hotstrings.user32,
                        "GetForegroundWindow",
                        return_value=123,
                    ),
                    patch.object(
                        hotstrings.user32,
                        "CallNextHookEx",
                        return_value=0,
                    ),
                    patch.object(
                        hotstrings.user32,
                        "GetAsyncKeyState",
                        side_effect=lambda key: (
                            0x8000 if key == modifier_key else 0
                        ),
                    ),
                    patch.object(hook, "_translate") as translate,
                ):
                    hook._hook_callback(
                        hotstrings.HC_ACTION,
                        hotstrings.WM_KEYDOWN,
                        ctypes.addressof(modifier_down),
                    )
                    hook._hook_callback(
                        hotstrings.HC_ACTION,
                        hotstrings.WM_KEYDOWN,
                        ctypes.addressof(letter_down),
                    )

                self.assertEqual(hook._matcher._buffer, "")
                translate.assert_not_called()

    def test_control_events_are_forwarded_without_persistent_state(self):
        for down_key, up_key in (
            (hotstrings.VK_LCONTROL, hotstrings.VK_LCONTROL),
            (hotstrings.VK_CONTROL, hotstrings.VK_LCONTROL),
            (hotstrings.VK_LCONTROL, hotstrings.VK_CONTROL),
            (hotstrings.VK_RCONTROL, hotstrings.VK_CONTROL),
        ):
            with self.subTest(down_key=down_key, up_key=up_key):
                hook = KeyboardHook(lambda snippet, key, checkpoint: False)
                hook.update({"e": object()})
                hook._input_context = (123, None, None)
                control_down = hotstrings.KBDLLHOOKSTRUCT(
                    down_key, 0, 0, 0, 0
                )
                control_up = hotstrings.KBDLLHOOKSTRUCT(up_key, 0, 0, 0, 0)
                letter_down = hotstrings.KBDLLHOOKSTRUCT(
                    ord("E"), 0, 0, 0, 0
                )

                with (
                    patch.object(
                        hotstrings.user32,
                        "GetForegroundWindow",
                        return_value=123,
                    ),
                    patch.object(
                        hotstrings.user32,
                        "CallNextHookEx",
                        return_value=37,
                    ) as call_next,
                    patch.object(
                        hook,
                        "_translate",
                        return_value="e",
                    ) as translate,
                    patch.object(
                        hotstrings.user32,
                        "GetAsyncKeyState",
                        return_value=0,
                    ),
                ):
                    down_result = hook._hook_callback(
                        hotstrings.HC_ACTION,
                        hotstrings.WM_KEYDOWN,
                        ctypes.addressof(control_down),
                    )
                    up_result = hook._hook_callback(
                        hotstrings.HC_ACTION,
                        hotstrings.WM_KEYUP,
                        ctypes.addressof(control_up),
                    )
                    hook._hook_callback(
                        hotstrings.HC_ACTION,
                        hotstrings.WM_KEYDOWN,
                        ctypes.addressof(letter_down),
                    )

                self.assertEqual(down_result, 37)
                self.assertEqual(up_result, 37)
                self.assertEqual(call_next.call_count, 3)
                self.assertEqual(hook._matcher._buffer, "e")
                translate.assert_called_once_with(
                    ord("E"),
                    0,
                    shift_down=False,
                    altgr_down=False,
                    keyboard_layout=None,
                )

    def test_right_control_copy_discards_partial_input_and_is_forwarded(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        hook.update({"hello": object()})
        hook._matcher.character("h")
        hook._input_context = (123, None, None)
        control_down = hotstrings.KBDLLHOOKSTRUCT(
            hotstrings.VK_RCONTROL, 0, 0, 0, 0
        )
        copy_down = hotstrings.KBDLLHOOKSTRUCT(ord("C"), 0, 0, 0, 0)
        control_up = hotstrings.KBDLLHOOKSTRUCT(
            hotstrings.VK_RCONTROL, 0, 0, 0, 0
        )

        with (
            patch.object(
                hotstrings.user32,
                "GetForegroundWindow",
                return_value=123,
            ),
            patch.object(
                hotstrings.user32,
                "CallNextHookEx",
                return_value=37,
            ) as call_next,
            patch.object(
                hotstrings.user32,
                "GetAsyncKeyState",
                side_effect=lambda key: (
                    0x8000 if key == hotstrings.VK_RCONTROL else 0
                ),
            ),
            patch.object(hook, "_translate") as translate,
        ):
            down_result = hook._hook_callback(
                hotstrings.HC_ACTION,
                hotstrings.WM_KEYDOWN,
                ctypes.addressof(control_down),
            )
            copy_result = hook._hook_callback(
                hotstrings.HC_ACTION,
                hotstrings.WM_KEYDOWN,
                ctypes.addressof(copy_down),
            )
            up_result = hook._hook_callback(
                hotstrings.HC_ACTION,
                hotstrings.WM_KEYUP,
                ctypes.addressof(control_up),
            )

        self.assertEqual((down_result, copy_result, up_result), (37, 37, 37))
        self.assertEqual(call_next.call_count, 3)
        self.assertEqual(hook._matcher._buffer, "")
        translate.assert_not_called()

    def test_altgr_remains_available_for_layout_dependent_text(self):
        hook = KeyboardHook(lambda snippet, key, checkpoint: False)
        hook.update({"a@": object()})
        hook._matcher.character("a")
        hook._input_context = (123, None, 456)
        control_down = hotstrings.KBDLLHOOKSTRUCT(
            hotstrings.VK_LCONTROL, 0, 0, 0, 0
        )
        right_alt_down = hotstrings.KBDLLHOOKSTRUCT(
            hotstrings.VK_RMENU, 0, 0, 0, 0
        )
        character_down = hotstrings.KBDLLHOOKSTRUCT(
            ord("Q"), 0, hotstrings.LLKHF_ALTDOWN, 0, 0
        )

        with (
            patch.object(
                hook,
                "_get_input_context",
                return_value=(123, None, 456),
            ),
            patch.object(hotstrings.user32, "CallNextHookEx", return_value=0),
            patch.object(
                hotstrings.user32,
                "GetAsyncKeyState",
                side_effect=lambda key: (
                    0x8000
                    if key
                    in (hotstrings.VK_LCONTROL, hotstrings.VK_RMENU)
                    else 0
                ),
            ),
            patch.object(hook, "_translate", return_value="@") as translate,
        ):
            for event in (control_down, right_alt_down, character_down):
                hook._hook_callback(
                    hotstrings.HC_ACTION,
                    hotstrings.WM_KEYDOWN,
                    ctypes.addressof(event),
                )

        self.assertEqual(hook._matcher._buffer, "a@")
        translate.assert_called_once_with(
            ord("Q"),
            0,
            shift_down=False,
            altgr_down=True,
            keyboard_layout=456,
        )

    def test_translate_applies_canonical_altgr_keyboard_state(self):
        observed_state = {}

        def translate_key(
            virtual_key,
            scan_code,
            state,
            buffer,
            buffer_size,
            flags,
            keyboard_layout,
        ):
            observed_state.update(
                control=state[hotstrings.VK_CONTROL],
                left_control=state[hotstrings.VK_LCONTROL],
                alt=state[hotstrings.VK_MENU],
                right_alt=state[hotstrings.VK_RMENU],
            )
            buffer.value = "@"
            return 1

        with (
            patch.object(
                hotstrings.user32,
                "GetKeyboardState",
                return_value=True,
            ),
            patch.object(
                hotstrings.user32,
                "ToUnicodeEx",
                side_effect=translate_key,
            ),
        ):
            result = KeyboardHook._translate(
                ord("Q"),
                16,
                altgr_down=True,
                keyboard_layout=456,
            )

        self.assertEqual(result, "@")
        self.assertEqual(
            observed_state,
            {
                "control": 0x80,
                "left_control": 0x80,
                "alt": 0x80,
                "right_alt": 0x80,
            },
        )
