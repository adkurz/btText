"""Native regression checks for deep category trees."""

import unittest
from unittest.mock import patch

import wx

from core.datamodel import Category, DataModel
from core.events import EventEmitter
from ui.category_tree import CategoryTree
from ui.transfer import TransferBuffer


class CategoryTreeTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = wx.GetApp() or wx.App(False)

    def _destroy_frame(self, frame):
        with patch("sys.excepthook") as report_error:
            frame.Destroy()
            self.app.Yield()
            report_error.assert_not_called()

    def test_deep_tree_rebuild_preserves_order_expansion_and_selection(self):
        model = DataModel(EventEmitter(), ":memory:")
        self.addCleanup(model.close)
        with model._connection as connection:
            connection.executemany(
                "INSERT INTO category (id, parent_id, name) VALUES (?, ?, ?)",
                (
                    (i, i - 1 if i > 1 else None, f"Level {i}")
                    for i in range(1, 2001)
                ),
            )
        sibling = model.add_category(Category("alpha", parent_id=1))
        frame = wx.Frame(None)
        self.addCleanup(self._destroy_frame, frame)
        tree = CategoryTree(frame, model.ee, model, TransferBuffer(model))
        self.assertTrue(tree.focus_id(2000))
        tree.update()

        self.assertEqual(tree.get_selected_id(), 2000)
        expanded = sum(tree.IsExpanded(item) for item in tree._items.values())
        self.assertEqual(expanded, 1999)
        first, _ = tree.GetFirstChild(tree._items[1])
        self.assertEqual(tree.GetItemData(first), sibling.id)
        self.assertEqual(tree.GetItemData(tree.GetNextSibling(first)), 2)
        item = tree._items[2000]
        for expected in range(2000, 0, -1):
            self.assertEqual(tree.GetItemData(item), expected)
            item = tree.GetItemParent(item)
        self.assertEqual(item, tree.GetRootItem())
