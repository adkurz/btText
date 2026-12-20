"""Tree view and transfer commands for hierarchical categories."""

import wx

from core import datamodel
from core.error_messages import format_user_error
from core.events import EventEmitter
from i18n import _
from ui import utils
from ui.drag_drop import CategoryDropTarget, start_internal_drag
from ui.transfer import TransferBuffer, TransferService


class CategoryTree(wx.TreeCtrl):
    """Accessible category tree.

    Ctrl+C/Ctrl+X copy or cut the selected category. Ctrl+V pastes the
    application-local category or selected snippets below the destination.
    """

    def __init__(
        self,
        parent,
        ee: EventEmitter,
        model: datamodel.DataModel,
        transfer_buffer: TransferBuffer,
    ):
        """Build the category tree and subscribe it to model changes."""
        super().__init__(
            parent,
            style=wx.TR_HAS_BUTTONS
            | wx.TR_LINES_AT_ROOT
            | wx.TR_SINGLE
            | wx.TR_HIDE_ROOT,
        )
        self._ee = ee
        self._model = model
        self._transfer_buffer = transfer_buffer
        self._transfer_service = TransferService(model, transfer_buffer)
        self._items = {}
        self._empty_item = None
        self._rebuilding = False
        self._images = wx.ImageList(16, 16)
        self._images.Add(
            wx.ArtProvider.GetBitmap(wx.ART_FOLDER, wx.ART_OTHER, (16, 16))
        )
        self.AssignImageList(self._images)
        # Translators: Root label of the main window's category tree.
        self._root = self.AddRoot(_("Categories"))
        self.SetDropTarget(CategoryDropTarget(self))
        self.Bind(wx.EVT_TREE_SEL_CHANGED, self.selection_changed)
        self.Bind(wx.EVT_TREE_BEGIN_DRAG, self.begin_drag)
        self.Bind(wx.EVT_CONTEXT_MENU, self.context_menu)
        self.Bind(wx.EVT_CHAR_HOOK, self.key_handler)
        for event_name in (
            "category.added",
            "category.edited",
            "category.deleted",
            "snippet.added",
            "snippet.edited",
            "snippets.added",
            "snippets.edited",
            "snippets.deleted",
        ):
            ee.on(event_name, self._on_model_changed)
        self.update()

    def _label(self, summary: datamodel.CategorySummary) -> str:
        """Format a category name with its direct snippet count."""
        # Translators: Category-tree label. {name} is the category name and
        # {count} is the number of snippets directly in it, excluding children.
        return _("{name} ({count})").format(
            name=summary.category.name,
            count=summary.number_of_snippets,
        )

    def update(self, *args):
        """Rebuild the tree while preserving expansion and selection state."""
        # Rebuild after arbitrary model events, preserving visible tree state.
        selected_id = self.get_selected_id()
        expanded_ids = [
            category_id
            for category_id, item in self._items.items()
            if self.IsExpanded(item)
        ]
        self._rebuilding = True
        try:
            with utils.frozen(self):
                # Avoid a native selection change for each deleted ancestor.
                self.Unselect()
                self.DeleteChildren(self._root)
                self._items.clear()
                self._empty_item = None
                summaries_by_parent = {}
                for summary in self._model.get_all_category_summaries():
                    summaries_by_parent.setdefault(
                        summary.category.parent_id,
                        [],
                    ).append(summary)
                for summaries in summaries_by_parent.values():
                    summaries.sort(
                        key=lambda summary: (
                            summary.category.name.casefold(),
                            summary.category.id,
                        )
                    )
                self._append_children(summaries_by_parent)
                if not self._items:
                    self._empty_item = self.AppendItem(
                        self._root,
                        # Translators: Category-tree placeholder shown when no
                        # category has been created yet.
                        _("No categories"),
                    )
                    self.SetItemData(self._empty_item, None)
                    self.SelectItem(self._empty_item)
                # Expand descendants while their parents are still collapsed
                # to avoid repeatedly laying out a long visible branch.
                for category_id in reversed(expanded_ids):
                    item = self._items.get(category_id)
                    if item is not None:
                        self.Expand(item)
                if selected_id is not None:
                    self.focus_id(selected_id)
        finally:
            self._rebuilding = False
        self._ee.emit("category_tree.changed", self.get_selected_id())

    def _append_children(self, summaries_by_parent):
        """Append children in sorted depth-first order without recursive calls."""
        pending = [
            (self._root, summary)
            for summary in reversed(summaries_by_parent.get(None, ()))
        ]
        while pending:
            parent_item, summary = pending.pop()
            category_id = summary.category.id
            item = self.AppendItem(parent_item, self._label(summary), image=0)
            self.SetItemData(item, category_id)
            self._items[category_id] = item
            for child in reversed(summaries_by_parent.get(category_id, ())):
                pending.append((item, child))

    def get_selected_id(self):
        """Return the selected category ID, excluding placeholder items."""
        item = self.GetSelection()
        if not item.IsOk() or item == self._root:
            return None
        return self.GetItemData(item)

    def focus_id(self, category_id: int, select: bool = True):
        """Reveal and optionally select a category by model ID."""
        item = self._items.get(category_id)
        if item is None:
            return False
        parent = self.GetItemParent(item)
        while parent.IsOk() and parent != self._root:
            if not self.IsExpanded(parent):
                self.Expand(parent)
            parent = self.GetItemParent(parent)
        if select:
            self.SelectItem(item)
        self.EnsureVisible(item)
        return True

    def selection_changed(self, event):
        """Publish the selected category for dependent views."""
        # Windows can send selection events while tearing down the native tree.
        if self and not self._rebuilding:
            self._ee.emit("category_tree.changed", self.get_selected_id())
        event.Skip()

    def context_menu(self, event):
        """Show commands valid for the current category and transfer state."""
        menu = wx.Menu()
        new_root = menu.Append(
            wx.ID_ANY,
            # Translators: Category-tree menu command that creates a category at
            # the root level. Keep Ctrl+N after "\t".
            _("New top-level category\tCtrl+N"),
        )
        menu.Bind(wx.EVT_MENU, lambda evt: self.add_category(None), new_root)
        category_id = self.get_selected_id()
        if category_id is not None:
            new_child = menu.Append(
                wx.ID_ANY,
                # Translators: Category-tree menu command that creates a child of
                # the selected category. Keep Ctrl+Shift+N after "\t".
                _("New subcategory\tCtrl+Shift+N"),
            )
            menu.Bind(
                wx.EVT_MENU,
                lambda evt: self.add_category(category_id),
                new_child,
            )
        paste_root = menu.Append(
            wx.ID_ANY,
            # Translators: Category-tree menu command that pastes a copied or cut
            # category at the root level. Keep Ctrl+Shift+V after "\t".
            _("Paste as top-level\tCtrl+Shift+V"),
        )
        paste_root.Enable(self._transfer_buffer.value is not None)
        menu.Bind(wx.EVT_MENU, lambda evt: self.paste(evt, None), paste_root)
        if category_id is not None:
            menu.AppendSeparator()
            # Translators: Category-tree menu command that copies the selected
            # category and its contents. Keep Ctrl+C after "\t".
            copy_item = menu.Append(wx.ID_COPY, _("Copy\tCtrl+C"))
            # Translators: Category-tree menu command that cuts the selected
            # category and its contents. Keep Ctrl+X after "\t".
            cut_item = menu.Append(wx.ID_CUT, _("Cut\tCtrl+X"))
            # Translators: Category-tree menu command that pastes a copied or cut
            # category into the selected category. Keep Ctrl+V after "\t".
            paste_item = menu.Append(wx.ID_PASTE, _("Paste into\tCtrl+V"))
            paste_item.Enable(self._transfer_buffer.value is not None)
            menu.Bind(wx.EVT_MENU, lambda evt: self.copy_or_cut(True), copy_item)
            menu.Bind(wx.EVT_MENU, lambda evt: self.copy_or_cut(False), cut_item)
            menu.Bind(
                wx.EVT_MENU,
                lambda evt: self.paste(evt, category_id),
                paste_item,
            )
            menu.AppendSeparator()
            # Translators: Category-tree menu command that renames the selected
            # category. Keep F2 after "\t".
            edit_item = menu.Append(wx.ID_ANY, _("Rename\tF2"))
            # Translators: Category-tree menu command that deletes the selected
            # category. The second "Delete" after "\t" is the keyboard key.
            delete_item = menu.Append(wx.ID_DELETE, _("Delete\tDelete"))
            menu.Bind(wx.EVT_MENU, self.edit_category, edit_item)
            menu.Bind(wx.EVT_MENU, self.delete_category, delete_item)
        utils.popup_menu(self, menu)

    def key_handler(self, event):
        """Map accessible keyboard commands to category operations."""
        key = event.GetKeyCode()
        if event.ControlDown() and key in (ord("C"), 3, ord("X"), 24):
            self.copy_or_cut(key in (ord("C"), 3))
        elif event.ControlDown() and key in (ord("V"), 22):
            destination_id = None if event.ShiftDown() else self.get_selected_id()
            self.paste(event, destination_id)
        elif event.ControlDown() and key in (ord("N"), 14):
            parent_id = self.get_selected_id() if event.ShiftDown() else None
            self.add_category(parent_id)
        elif key == wx.WXK_F2:
            self.edit_category(event)
        elif key == wx.WXK_DELETE:
            self.delete_category(event)
        else:
            event.Skip()

    def add_category(self, parent_id):
        """Prompt for and create a root category or child category."""
        if parent_id is None:
            # Translators: Prompt asking for the name of a category being created.
            message = _("Enter the name of the new category")
            # Translators: Title of the dialog for creating a category.
            title = _("Add category")
        else:
            try:
                parent_category = self._model.get_category(parent_id)
            except datamodel.DataModelError as error:
                self._show_error(error)
                self.update()
                return
            # Translators: Prompt for a new child category. {parent_name} is its parent.
            message = _(
                "Enter the name of the new subcategory of '{parent_name}'"
            ).format(parent_name=parent_category.name)
            # Translators: Title of the dialog for creating a child category.
            title = _("Add subcategory")
        with utils.managed_dialog(
            wx.TextEntryDialog(
                self,
                message,
                title,
            )
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            name = dialog.GetValue()
        try:
            category = self._model.add_category(
                datamodel.Category(name=name, parent_id=parent_id)
            )
            self.update()
            self.focus_id(category.id)
        except datamodel.DataModelError as error:
            self._show_error(error)

    def edit_category(self, event):
        """Prompt for a new name and update the selected category."""
        category_id = self.get_selected_id()
        if category_id is None:
            return
        try:
            category = self._model.get_category(category_id)
        except datamodel.DataModelError as error:
            self._show_error(error)
            self.update()
            return
        if category.parent_id is None:
            # Translators: Prompt asking for a replacement category name.
            message = _("Enter the new name of the category")
            # Translators: Title of the dialog for renaming a category.
            title = _("Rename category")
        else:
            try:
                parent_category = self._model.get_category(category.parent_id)
            except datamodel.DataModelError as error:
                self._show_error(error)
                self.update()
                return
            # Translators: Rename prompt for a child category. {parent_name} is its parent.
            message = _(
                "Enter the new name of the subcategory of '{parent_name}'"
            ).format(parent_name=parent_category.name)
            # Translators: Title of the dialog for renaming a child category.
            title = _("Rename subcategory")
        with utils.managed_dialog(
            wx.TextEntryDialog(
                self,
                message,
                title,
                value=category.name,
            )
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            category.name = dialog.GetValue()
        try:
            self._model.edit_category(category)
        except datamodel.DataModelError as error:
            self._show_error(error)

    def delete_category(self, event):
        """Confirm and delete the selected category subtree."""
        category_id = self.get_selected_id()
        if category_id is None:
            return
        focus_target_id = self._get_focus_target_after_delete(category_id)
        try:
            category = self._model.get_category(category_id)
            descendants, snippets = self._model.get_category_subtree_stats(category_id)
        except datamodel.DataModelError as error:
            self._show_error(error)
            self.update()
            return
        message = self._get_delete_confirmation(
            category.name,
            descendants,
            snippets,
        )
        if not utils.confirm_yes_no(
            self,
            message,
            # Translators: Title of the confirmation for deleting a category
            # and everything it contains.
            _("Delete category"),
            warning=True,
        ):
            return
        try:
            self._model.delete_category(category_id)
        except datamodel.DataModelError as error:
            self._show_error(error)
            return
        wx.CallAfter(self._focus_after_delete, focus_target_id)

    def _get_focus_target_after_delete(self, category_id):
        """Choose the closest surviving category for post-delete focus."""
        # Keep keyboard users near the removed subtree: sibling before parent.
        item = self._items.get(category_id)
        if item is None:
            return None
        for candidate in (
            self.GetNextSibling(item),
            self.GetPrevSibling(item),
            self.GetItemParent(item),
        ):
            if candidate.IsOk() and candidate != self._root:
                return self.GetItemData(candidate)
        return None

    def _focus_after_delete(self, preferred_category_id):
        """Restore a valid keyboard selection after a tree deletion."""
        if preferred_category_id is not None and self.focus_id(preferred_category_id):
            self.SetFocus()
            return
        root_categories = list(self._model.get_category_children(None))
        if root_categories:
            self.focus_id(root_categories[0].id)
        elif self._empty_item is not None and self._empty_item.IsOk():
            self.SelectItem(self._empty_item)
            self.EnsureVisible(self._empty_item)
        self.SetFocus()

    def copy_or_cut(self, copy):
        """Place the selected category in the local transfer buffer."""
        category_id = self.get_selected_id()
        if category_id is None:
            return
        self._transfer_service.stage("category", category_id, copy)
        if copy:
            # Translators: Status after copying a category; it remains pending
            # until pasted. Category copies omit all snippet hotstrings because
            # each hotstring can belong to only one snippet.
            message = _(
                "Copied category. Its hotstrings will not be included when "
                "pasted. Select a destination and press Ctrl+V."
            )
        else:
            # Translators: Status after cutting a category; it remains pending
            # until the user selects a destination and presses Ctrl+V.
            message = _("Cut category. Select a destination and press Ctrl+V.")
        self._ee.emit(
            "status.changed",
            message,
        )

    def paste(self, event, destination_id):
        """Apply the pending transfer to a category or the tree root."""
        transfer = self._transfer_service.pending
        if transfer is None:
            wx.Bell()
            return
        if destination_id is None and transfer.kind == "snippet":
            wx.MessageBox(
                # Translators: Explains that a snippet cannot be pasted at the
                # category-tree root and requires a destination category.
                _("A snippet must be pasted into a category."),
                # Translators: Title of an informational message explaining that
                # snippets cannot be pasted at the category-tree root.
                _("Paste snippet"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            return
        self._apply_pending_transfer(destination_id)

    def _apply_pending_transfer(self, destination_id):
        """Apply the staged transfer to a destination category."""
        try:
            result = self._transfer_service.apply_pending(destination_id)
            if result is None:
                return False
            if result.category is not None:
                self.update()
                self.focus_id(result.category.id)
            else:
                self.focus_id(destination_id)
        except datamodel.DataModelError as error:
            self._show_error(error)
            return False
        # Translators: Status after a copied or cut category was pasted.
        self._ee.emit("status.changed", _("Transfer completed."))
        return True

    def transfer_to(self, kind, entity_ids, destination_id, copy):
        """Apply an internal drag-and-drop transfer without staging it."""
        try:
            result = self._transfer_service.execute(
                kind,
                entity_ids,
                destination_id,
                copy,
            )
            if result is None:
                return False
            if result.category is not None:
                self.update()
                self.focus_id(result.category.id)
            else:
                self.focus_id(destination_id)
        except datamodel.DataModelError as error:
            self._show_error(error)
            return False
        # Translators: Status after a dragged category or snippet was moved.
        self._ee.emit("status.changed", _("Transfer completed."))
        return True

    def begin_drag(self, event):
        """Capture the dragged category and defer native drag startup."""
        category_id = self.GetItemData(event.GetItem())
        event.Veto()
        # Defer until wx has finished processing the begin-drag event.
        wx.CallAfter(self._start_drag, category_id)

    def _start_drag(self, category_id):
        """Start an internal move drag for a category."""
        start_internal_drag(self, self._transfer_buffer, "category", category_id)

    def _on_model_changed(self, value):
        """Refresh the tree after any relevant model event."""
        self.update()

    def _show_error(self, error):
        """Display a category-operation error."""
        wx.MessageBox(
            format_user_error(error),
            # Translators: Title of an error caused by a category operation.
            _("Category error"),
            wx.OK | wx.ICON_ERROR,
            self,
        )

    @staticmethod
    def _get_delete_confirmation(
        category_name: str,
        descendants: int,
        snippets: int,
    ) -> str:
        """Return a confirmation with correct independent plural forms."""
        parameters = {
            "name": category_name,
            "descendants": descendants,
            "snippets": snippets,
        }
        if descendants == 1 and snippets == 1:
            # Translators: Confirmation before deleting a category and all its
            # contents. {name} is its name; both displayed counts are exactly 1.
            template = _(
                "Delete category '{name}', {descendants} subcategory and {snippets} snippet?"
            )
        elif descendants == 1:
            # Translators: Confirmation before deleting a category and all its
            # contents. {name} is its name; descendants is 1, snippets is not 1.
            template = _(
                "Delete category '{name}', {descendants} subcategory and {snippets} snippets?"
            )
        elif snippets == 1:
            # Translators: Confirmation before deleting a category and all its
            # contents. {name} is its name; descendants is not 1, snippets is 1.
            template = _(
                "Delete category '{name}', {descendants} subcategories and {snippets} snippet?"
            )
        else:
            # Translators: Confirmation before deleting a category and all its
            # contents. {name} is its name; neither displayed count is 1.
            template = _(
                "Delete category '{name}', {descendants} subcategories and {snippets} snippets?"
            )
        return template.format(**parameters)
