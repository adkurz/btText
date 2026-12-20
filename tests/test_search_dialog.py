import unittest
from types import MethodType, SimpleNamespace
from unittest.mock import Mock, patch

import wx

from core.datamodel import Snippet
from ui.search_dialog import SEARCH_DELAY_MS, SearchDialog


class SearchDialogQueryChangeTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = wx.GetApp() or wx.App(False)

    def setUp(self):
        self.model = Mock()
        self.model.search_snippets.return_value = [
            Snippet("Alpha", "First", 1, id=7),
            Snippet("Alpine", "Second", 1, id=8),
        ]
        self.model.get_category_path.return_value = "Category"
        self.dialog = SearchDialog(None, self.model)
        self.addCleanup(self.dialog.Destroy)
        self.dialog.search_input.ChangeValue("Al")
        self.dialog._run_search()
        self.results = self.dialog.result_list
        self.model.search_snippets.reset_mock()

    def test_edit_clears_hits_before_the_next_query_and_selects_first_new_hit(self):
        dialog = self.dialog
        with patch.object(dialog._search_timer, "StartOnce") as start:
            dialog.search_input.SetValue("B")
            self.assertEqual(self.results.GetItemCount(), 0)
            self.assertIsNone(dialog.get_selected_snippet())
            self.assertFalse(dialog.open_button.IsEnabled())
            start.assert_called_once_with(SEARCH_DELAY_MS)
            dialog.search_input.SetValue("Beta")
            self.assertEqual(start.call_count, 2)
            self.model.search_snippets.assert_not_called()

        self.model.search_snippets.return_value = [Snippet("Beta", "New", 1, id=9)]
        dialog._on_search_timer(None)
        self.model.search_snippets.assert_called_once_with("Beta")
        self.assertEqual(self.results.GetFirstSelected(), 0)
        self.assertEqual(dialog._selected_snippet_id, 9)
        self.assertTrue(dialog.open_button.IsEnabled())

    def test_clearing_query_cancels_pending_search(self):
        dialog = self.dialog
        dialog.search_input.SetValue("Beta")
        self.assertTrue(dialog._search_timer.IsRunning())
        dialog.search_input.Clear()
        self.assertFalse(dialog._search_timer.IsRunning())
        self.assertEqual(self.results.GetItemCount(), 0)
        self.assertFalse(dialog.open_button.IsEnabled())
        self.model.search_snippets.assert_not_called()

    def test_stale_events_cannot_accept_an_empty_or_reused_row(self):
        dialog = self.dialog
        old = Mock()
        old.GetIndex.return_value = 0
        old.GetData.return_value = 7
        with patch.object(dialog, "EndModal") as end:
            dialog.search_input.SetValue("Beta")
            dialog._on_result_selected(old)
            dialog._on_result_activated(old)
            dialog._on_open(None)
            self.assertFalse(dialog.open_button.IsEnabled())
            self.assertIsNone(dialog.get_selected_snippet())
            end.assert_not_called()

            dialog._search_timer.Stop()
            self.model.search_snippets.return_value = [
                Snippet("Beta", "New", 1, id=9),
                Snippet("Beta two", "Second", 1, id=8),
            ]
            dialog._run_search()
            dialog._on_result_activated(old)
            old.GetIndex.return_value = 1
            old.GetData.return_value = 8
            dialog._on_result_selected(old)
            dialog._on_result_activated(old)
            self.assertEqual(dialog._selected_snippet_id, 9)
            end.assert_not_called()
            current = Mock()
            current.GetIndex.return_value = 0
            current.GetData.return_value = 9
            dialog._on_result_activated(current)
            end.assert_called_once_with(wx.ID_OK)

    def test_old_selection_check_cannot_restore_a_row_in_new_results(self):
        dialog = self.dialog
        self.results.Select(1)
        self.app.ProcessPendingEvents()
        with patch("ui.search_dialog.wx.CallAfter") as queue:
            self.results.Select(1, False)
            callback, *args = queue.call_args.args
            dialog.search_input.SetValue("a")
            dialog._search_timer.Stop()
            dialog._run_search()
            self.results.Select(0, False)
            current_callback, *current_args = queue.call_args.args
            callback(*args)
            self.assertEqual(self.results.GetFirstSelected(), wx.NOT_FOUND)
            current_callback(*current_args)
            self.assertEqual(self.results.GetFirstSelected(), 0)


class SearchDialogResultListTestCase(unittest.TestCase):
    def test_search_selects_and_focuses_first_result(self):
        snippet = SimpleNamespace(
            id=7,
            category_id=3,
            name="Example",
            weight=1,
            content="Example content",
        )
        result_list = SimpleNamespace(
            Freeze=Mock(),
            Thaw=Mock(),
            DeleteAllItems=Mock(),
            Append=Mock(return_value=0),
            SetItemData=Mock(),
            GetItemCount=Mock(return_value=1),
            GetItemData=Mock(return_value=7),
            Focus=Mock(),
            Select=Mock(),
        )
        dialog = SimpleNamespace(
            search_input=SimpleNamespace(GetValue=Mock(return_value="example")),
            result_list=result_list,
            open_button=SimpleNamespace(Enable=Mock()),
            _selected_snippet_id=None,
            _model=SimpleNamespace(
                search_snippets=Mock(return_value=[snippet]),
                get_category_path=Mock(return_value="Category"),
            ),
        )
        dialog._select_result = MethodType(SearchDialog._select_result, dialog)

        SearchDialog._run_search(dialog)

        result_list.Select.assert_called_once_with(0)
        result_list.Focus.assert_called_once_with(0)
        self.assertEqual(dialog._selected_snippet_id, 7)
        dialog.open_button.Enable.assert_called_with(True)

    def test_deselect_schedules_one_selection_check(self):
        result_list = SimpleNamespace(
            GetItemCount=Mock(return_value=1),
            GetItemData=Mock(return_value=7),
            IsSelected=Mock(return_value=False),
        )
        dialog = SimpleNamespace(
            _updating_results=False,
            _pending_selection_check=None,
            result_list=result_list,
            _ensure_result_selected=Mock(),
        )
        dialog._is_current_result = MethodType(SearchDialog._is_current_result, dialog)
        event = SimpleNamespace(GetIndex=Mock(return_value=0), GetData=Mock(return_value=7))

        with patch("ui.search_dialog.wx.CallAfter") as call_after:
            SearchDialog._on_result_deselected(dialog, event)
            SearchDialog._on_result_deselected(dialog, event)

        call_after.assert_called_once_with(
            dialog._ensure_result_selected, 0, dialog._pending_selection_check
        )

    def test_selection_check_keeps_new_arrow_key_selection(self):
        result_list = SimpleNamespace(
            GetItemCount=Mock(return_value=2),
            GetFirstSelected=Mock(return_value=1),
        )
        dialog = SimpleNamespace(
            _updating_results=False,
            _pending_selection_check=object(),
            result_list=result_list,
            _select_result=Mock(),
        )

        SearchDialog._ensure_result_selected(dialog, 0, dialog._pending_selection_check)

        dialog._select_result.assert_not_called()
        self.assertIsNone(dialog._pending_selection_check)

    def test_selection_check_restores_missing_selection(self):
        result_list = SimpleNamespace(
            GetItemCount=Mock(return_value=1),
            GetFirstSelected=Mock(return_value=-1),
        )
        dialog = SimpleNamespace(
            _updating_results=False,
            _pending_selection_check=object(),
            result_list=result_list,
            _select_result=Mock(),
        )

        SearchDialog._ensure_result_selected(dialog, 0, dialog._pending_selection_check)

        dialog._select_result.assert_called_once_with(0)
        self.assertIsNone(dialog._pending_selection_check)


if __name__ == "__main__":
    unittest.main()
