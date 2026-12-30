"""Exercise Clone Component through the same actions as the main window."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from PyQt5.QtWidgets import QMessageBox

from nxsconfigtool.ConfigurationServer import ConfigurationServer
from nxsconfigtool.MainWindow import MainWindow


class ComponentCloneTest(unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.window = MainWindow(directory.name, directory.name)
        self.addCleanup(self.window.deleteLater)
        self.components = self.window.componentList
        self.action = self.window.ui.actionCloneComponent

    def test_no_component(self):
        self.assertFalse(self.action.isEnabled())
        self.action.trigger()
        self.assertEqual(self.window.undoStack.count(), 0)
        self.assertFalse(self.components.elements)
        self.window.ui.actionNew.trigger()
        self.assertFalse(self.action.isEnabled())
        self.components.ui.elementListWidget.currentItem().setText("beam")
        self.assertTrue(self.action.isEnabled())
        self.components.ui.elementListWidget.setCurrentRow(-1)
        self.assertFalse(self.action.isEnabled())

    def test_edit_new_component_enables_clone(self):
        self.window.ui.actionNew.trigger()
        source = self.components.currentListElement()
        self.assertFalse(self.action.isEnabled())
        self.window.ui.actionEditComponent.trigger()
        self.assertIs(self.components.currentListElement(), source)
        self.assertTrue(self.action.isEnabled())
        self.action.trigger()
        clone = self.components.currentListElement()
        self.assertEqual(clone.name, "component_copy")
        self.assertEqual(clone.instance.get(), source.instance.get())

    def test_clone_current_document(self):
        self.window.setComponents({
            "beam": '<definition><group name="entry" type="NXentry">'
                    '<field name="value">$datasources.motor</field>'
                    '</group></definition>'})
        source = self.components.currentListElement()
        group = source.instance.document.documentElement().firstChildElement()
        group.setAttribute("name", "unsaved")
        self.assertTrue(self.action.isEnabled())
        self.assertIn(self.action, self.window.ui.menu_Elements.actions())
        self.assertIn(self.action, self.window.componentListMenuActions)
        self.action.trigger()

        clone = self.components.currentListElement()
        self.assertNotEqual(clone.id, source.id)
        self.assertEqual(clone.instance.id, clone.id)
        self.assertEqual(clone.name, "beam_copy")
        self.assertEqual(clone.instance.name, clone.name)
        self.assertTrue(clone.isDirty())
        self.assertTrue(clone.instance.isDirty())
        self.assertEqual(clone.instance.get(), source.instance.get())
        self.assertFalse(list(self.directory.iterdir()))
        self.assertIsNotNone(self.window.subWindow(
            clone.instance, self.window.ui.mdi.subWindowList()))

        root = clone.instance.document.documentElement()
        root.firstChildElement().setAttribute("name", "changed")
        self.assertEqual(group.attribute("name"), "unsaved")
        self.assertTrue(source.instance.isDirty())
        self.assertEqual(source.name, "beam")

    def test_name_collisions_and_undo(self):
        self.window.setComponents({"beam": "<definition/>",
                                   "beam_copy": "<definition/>"})
        source = self.components.currentListElement()
        path = self.directory / "beam_copy2.xml"
        path.write_text("reserved")
        self.action.trigger()
        clone = self.components.currentListElement()
        self.assertEqual(clone.name, "beam_copy3")
        self.assertEqual(self.window.undoStack.count(), 1)

        self.window.undoStack.undo()
        self.assertNotIn(clone.id, self.components.elements)
        self.assertIs(self.components.currentListElement(), source)
        self.assertFalse(self.window.ui.mdi.subWindowList())
        source.instance.document.documentElement().setAttribute("new", "1")

        self.window.undoStack.redo()
        restored = self.components.currentListElement()
        self.assertEqual(restored.id, clone.id)
        self.assertEqual(restored.name, "beam_copy3")
        root = restored.instance.document.documentElement()
        self.assertFalse(root.hasAttribute("new"))
        self.assertIsNotNone(self.window.subWindow(
            restored.instance, self.window.ui.mdi.subWindowList()))
        self.assertEqual(path.read_text(), "reserved")

    def test_server_names_checked_once(self):
        server = self.window.configServer = ConfigurationServer()
        server._proxy = Mock()
        server._proxy.command_inout.return_value = ["beam_copy", "beam_copy3"]
        server.connected = True
        self.window.setComponents({"beam": "<definition/>"})
        (self.directory / "beam_copy2.xml").write_text("reserved")
        self.action.trigger()
        self.assertEqual(self.components.currentListElement().name,
                         "beam_copy4")
        self.window.undoStack.undo()
        self.window.undoStack.redo()
        self.assertEqual(self.components.currentListElement().name,
                         "beam_copy4")
        server._proxy.command_inout.assert_called_once_with(
            "AvailableComponents")

    def test_failed_server_lookup_does_not_create_copy(self):
        server = self.window.configServer = ConfigurationServer()
        server._proxy = Mock()
        server._proxy.command_inout.side_effect = RuntimeError("offline")
        server.connected = True
        self.window.setComponents({"beam": "<definition/>"})
        source = self.components.currentListElement()
        with patch.object(QMessageBox, "warning") as warning:
            self.action.trigger()
            warning.assert_called_once()
        self.assertIs(self.components.currentListElement(), source)
        self.assertEqual(self.window.undoStack.count(), 0)
        server.connected = False
        self.action.trigger()
        self.assertEqual(self.components.currentListElement().name,
                         "beam_copy")
        server._proxy.command_inout.assert_called_once_with(
            "AvailableComponents")

    def test_pending_item_edits(self):
        self.window.setComponents({
            "beam": '<definition><group name="entry" type="NXentry"/>'
                    '</definition>'})
        self.window.ui.actionEditComponent.trigger()
        source = self.components.currentListElement()
        view = source.instance.view
        root = view.model().index(0, 0)
        view.setCurrentIndex(view.model().index(0, 0, root))
        form = source.instance.dialog.ui.widget.ui
        form.nameLineEdit.setText("edited")
        count = self.window.undoStack.count()
        with patch.object(QMessageBox, "question",
                          return_value=QMessageBox.No) as question:
            self.action.trigger()
            question.assert_called_once()
            self.assertEqual(self.window.undoStack.count(), count)
            self.assertIs(self.components.currentListElement(), source)
            self.assertEqual(form.nameLineEdit.text(), "edited")
            question.return_value = QMessageBox.Yes
            self.action.trigger()
            clone = self.components.currentListElement()
            self.assertIsNot(clone, source)
            self.assertIn('name="entry"', clone.instance.get())
            self.window.undoStack.undo()
            self.assertEqual(form.nameLineEdit.text(), "edited")
            form.applyPushButton.click()
            question.reset_mock()
            self.action.trigger()
            question.assert_not_called()
            clone = self.components.currentListElement()
            self.assertIn('name="edited"', clone.instance.get())

    def test_save_clone_after_redo(self):
        path = self.directory / "beam.xml"
        xml = b'<definition><group name="entry" type="NXentry"/></definition>'
        path.write_bytes(xml)
        self.window.loadComponents()
        self.window.ui.actionEditComponent.trigger()
        source = self.components.currentListElement()
        self.action.trigger()
        self.window.undoStack.undo()
        self.window.undoStack.redo()
        clone = self.components.currentListElement()
        root = clone.instance.document.documentElement()
        root.firstChildElement().setAttribute("name", "changed")
        self.window.ui.actionSave.trigger()

        saved = ElementTree.parse(self.directory / "beam_copy.xml")
        self.assertEqual(saved.find("group").get("name"), "changed")
        self.assertEqual(path.read_bytes(), xml)
        self.assertFalse(source.instance.isDirty())
        self.assertFalse(clone.instance.isDirty())
        self.assertFalse(clone.isDirty())
