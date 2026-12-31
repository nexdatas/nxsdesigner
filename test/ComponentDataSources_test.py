"""Saving embedded data sources from the selected component."""

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt5.QtWidgets import QFileDialog, QMessageBox

from nxsconfigtool.ConfigurationServer import ConfigurationServer
from nxsconfigtool.MainWindow import MainWindow


class ComponentDataSourcesTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.window = MainWindow(tmp.name, tmp.name)
        self.addCleanup(self.window.deleteLater)
        self.warning = self.patchDialog(QMessageBox, "warning")
        self.question = self.patchDialog(QMessageBox, "question")
        self.question.return_value = QMessageBox.Yes
        self.choose = self.patchDialog(QFileDialog, "getExistingDirectory")
        self.choose.return_value = tmp.name
        self.save = self.window.ui.actionSaveComponentDataSources
        self.store = self.window.ui.actionStoreComponentDataSourcesServer

    def patchDialog(self, dialog, method):
        patcher = patch.object(dialog, method)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def selectComponent(self, sources):
        self.window.setComponents({
            "scan": "<definition><group>%s</group></definition>" % sources})
        return self.window.componentList.currentListElement().instance

    def test_save(self):
        source = ('<datasource name="motor/x" type="CLIENT">'
                  '<record name="µm"/></datasource>')
        component = self.selectComponent(
            '<field>%s</field><field>%s</field>'
            '<field>$datasources.link</field>' % (source, source))
        self.window.setDataSources({"other": source}, new=True)
        other = self.window.sourceList.currentListElement()
        before = component.get()
        raw = component.getDataSources()
        self.assertEqual(ET.fromstring(raw["motor/x"]).tag, "datasource")
        self.save.trigger()
        self.warning.assert_not_called()
        self.assertEqual(sorted(p.name for p in self.directory.iterdir()),
                         ["motor_x.ds.xml"])
        root = ET.parse(self.directory / "motor_x.ds.xml").getroot()
        self.assertEqual(root.tag, "definition")
        self.assertEqual(root.find("datasource").get("name"), "motor/x")
        self.assertEqual(root.find("datasource/record").get("name"), "µm")
        self.assertEqual(component.get(), before)
        self.assertEqual(component.getDataSources(), raw)
        self.assertEqual(list(self.window.sourceList.elements.values()),
                         [other])
        self.assertTrue(other.instance.isDirty())

    def connectServer(self):
        server = ConfigurationServer()
        server.setServer("localhost:10000/test/server/1")
        server.connected = True
        server._proxy = Mock()
        server._proxy.command_inout.return_value = []
        server.storeDataSource = Mock()
        self.window.configServer = server
        self.window.disableServer(False)
        return server

    def test_store(self):
        self.selectComponent('<datasource name="motor/x" type="CLIENT"/>'
                             '<datasource name="monitor" type="CLIENT"/>')
        self.assertFalse(self.store.isEnabled())
        server = self.connectServer()
        server._proxy.command_inout.return_value = ["monitor", "other"]
        self.question.return_value = QMessageBox.No
        self.store.trigger()
        server.storeDataSource.assert_not_called()
        server._proxy.command_inout.assert_called_once_with(
            "AvailableDataSources")
        message = self.question.call_args[0][2]
        self.assertIn("monitor", message)
        self.assertNotIn("motor/x", message)
        self.assertNotIn("other", message)
        self.question.return_value = QMessageBox.Yes
        self.store.trigger()
        self.warning.assert_not_called()
        calls = server.storeDataSource.call_args_list
        self.assertEqual([args[0] for args, kw in calls],
                         ["motor/x", "monitor"])
        for (name, xml), kw in calls:
            root = ET.fromstring(xml)
            self.assertEqual(root.tag, "definition")
            self.assertEqual(root.find("datasource").get("name"), name)

    def test_store_error(self):
        self.selectComponent('<datasource name="first"/>'
                             '<datasource name="second"/>'
                             '<datasource name="third"/>')
        server = self.connectServer()
        server.storeDataSource.side_effect = [None, RuntimeError("offline")]
        self.store.trigger()
        self.assertEqual(server.storeDataSource.call_count, 2)
        self.warning.assert_called_once()
        message = self.warning.call_args[0][2]
        self.assertIn("1 of 3", message)
        self.assertIn("second", message)
        self.assertIn("offline", message)

    def test_cancel(self):
        self.selectComponent('<datasource name="new"/>'
                             '<datasource name="existing"/>')
        path = self.directory / "existing.ds.xml"
        path.write_text("original")
        self.choose.return_value = ""
        self.save.trigger()
        self.question.assert_not_called()
        self.choose.return_value = str(self.directory)
        self.question.return_value = QMessageBox.No
        self.save.trigger()
        self.question.assert_called_once()
        self.assertEqual(path.read_text(), "original")
        self.assertFalse((self.directory / "new.ds.xml").exists())

    def test_invalid_target(self):
        self.selectComponent('<datasource name="first"/>'
                             '<datasource name="second"/>')
        (self.directory / "second.ds.xml").mkdir()
        self.save.trigger()
        self.warning.assert_called_once()
        self.assertFalse((self.directory / "first.ds.xml").exists())

    def test_colliding_file_names(self):
        self.selectComponent('<datasource name="first"/>'
                             '<datasource name="a:b"/>'
                             '<datasource name="a/b"/>')
        self.save.trigger()
        self.warning.assert_called_once()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_different_definitions_with_the_same_name(self):
        self.selectComponent('<datasource name="x" type="CLIENT"/>'
                             '<datasource name="x" type="TANGO"/>')
        self.save.trigger()
        self.warning.assert_called_once()
        self.choose.assert_not_called()

    def test_no_sources(self):
        self.save.trigger()
        self.warning.assert_called_once()
        self.warning.reset_mock()
        self.selectComponent("<field>$datasources.link</field>")
        self.save.trigger()
        self.warning.assert_called_once()
        self.choose.assert_not_called()

    def test_invalid_names_abort_export(self):
        server = self.connectServer()
        for attr in ['', ' name=" "', ' name=" motor "']:
            self.selectComponent('<datasource name="ok"/>'
                                 '<datasource%s/>' % attr)
            self.save.trigger()
            self.store.trigger()
            self.choose.assert_not_called()
            server.storeDataSource.assert_not_called()
            self.assertEqual(self.warning.call_count, 2)
            self.warning.reset_mock()

    def test_nested_sources(self):
        self.selectComponent('<datasource name="calc" type="PYEVAL">'
                             '<datasource name="m" type="CLIENT"/>'
                             '</datasource>')
        self.save.trigger()
        for name in ["calc", "m"]:
            path = self.directory / (name + ".ds.xml")
            self.assertEqual(ET.parse(path).find("datasource").get("name"),
                             name)
        root = ET.parse(self.directory / "calc.ds.xml")
        self.assertEqual(root.find("datasource/datasource").get("name"), "m")

    def test_open_file(self):
        source = '<datasource name="motor/x" type="CLIENT"/>'
        self.selectComponent(source)
        self.window.setDataSources({"motor/x": source}, new=True)
        path = self.directory / "motor_x.ds.xml"
        path.write_text("original")
        self.save.trigger()
        self.assertIn(path.name, self.warning.call_args[0][2])
        self.question.assert_not_called()
        self.assertEqual(path.read_text(), "original")

    def test_case_conflict(self):
        self.selectComponent('<datasource name="Pos"/>'
                             '<datasource name="pos"/>')
        self.save.trigger()
        self.assertIn("case", self.warning.call_args[0][2])
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_store_new(self):
        self.selectComponent('<datasource name="new"/>')
        server = self.connectServer()
        self.store.trigger()
        self.question.assert_not_called()
        server.storeDataSource.assert_called_once()

    def test_store_list_error(self):
        self.selectComponent('<datasource name="new"/>')
        server = self.connectServer()
        server._proxy.command_inout.side_effect = RuntimeError("offline")
        self.store.trigger()
        self.assertIn("offline", self.warning.call_args[0][2])
        server.storeDataSource.assert_not_called()
