"""Exercise Clone Component through the same actions as the main window."""

from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree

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
