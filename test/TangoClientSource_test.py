#!/usr/bin/env python
#   This file is part of nexdatas - Tango Server for NeXus data writer
#
#    Copyright (C) 2012-2026 DESY, Jan Kotanski <jkotan@mail.desy.de>
#
#    nexdatas is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.
#
#    nexdatas is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with nexdatas.  If not, see <http://www.gnu.org/licenses/>.
#
""" the client sources of TANGO datasources, i.e. <client source="..."/>,
kept when the datasource is edited in the dialog and checked by merging """

import itertools
import os
import tempfile
import unittest
import xml.etree.ElementTree as et
from unittest.mock import MagicMock, patch

from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtXml import QDomDocument

from nxsconfigtool.DataSource import DataSource
from nxsconfigtool.Merger import Merger
from nxsconfigtool.Component import Component
from nxsconfigtool.Errors import IncompatibleNodeError

#: (:class:`PyQt5.QtWidgets.QApplication`) the application of the tests
app = None

POOL = "haspp08mono:10000/expchan/tangoattributectctrl/35/value"
POOL2 = "haspp08mono:10000/expchan/tangoattributectctrl/36/value"
XML = ("<?xml version='1.0'?><definition>"
       "<datasource type='TANGO' name='temp_ap'>"
       "<device name='p08/pilcscanslave/exp.06' member='attribute' "
       "hostname='haspp08mono' port='10000' group='__CLIENT__'/>"
       "<record name='adc3'/>"
       "%s"
       "</datasource></definition>")
CLIENT = "<client source='%s'/>"


class TangoClientSourceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        global app
        app = QApplication.instance() or QApplication([])

    def setUp(self):
        # no blocking message boxes
        for method in ("warning", "question", "information"):
            patcher = patch.object(QMessageBox, method)
            self.addCleanup(patcher.stop)
            patcher.start()
        self.mergers = []

    def clients(self, ds):
        root = et.fromstring(ds.get().encode("utf-8"))
        return [cl.get("source") for cl in root.iter("client")]

    def datasource(self, clients=(POOL,)):
        ds = DataSource()
        ds.set(XML % "".join(CLIENT % cl for cl in clients))
        ds.createGUI()
        return ds

    def lineEdit(self, ds):
        return ds.dialog.imp["TANGO"].ui.tClientLineEdit

    def test_read(self):
        ds = self.datasource()
        self.assertEqual(ds.var["TANGO"].client, POOL)
        self.assertEqual(ds.var["TANGO"].memberName, "adc3")
        self.assertEqual(self.lineEdit(ds).text(), POOL)

    def test_read_several(self):
        ds = self.datasource((POOL, POOL2))
        self.assertEqual(ds.var["TANGO"].client, "%s %s" % (POOL, POOL2))
        # a client without a source does not hide the other ones
        ds = DataSource()
        ds.set(XML % ("<client/>" + CLIENT % POOL2))
        self.assertEqual(ds.var["TANGO"].client, POOL2)

    def test_apply_keeps_clients(self):
        for clients in ((POOL,), (POOL, POOL2)):
            with self.subTest(clients=clients):
                ds = self.datasource(clients)
                # Apply in the dialog without changes
                ds.apply()
                self.assertEqual(self.clients(ds), list(clients))
                root = et.fromstring(ds.get().encode("utf-8"))
                self.assertEqual(root.find(".//device").get("name"),
                                 "p08/pilcscanslave/exp.06")

    def test_apply_edited_clients(self):
        ds = self.datasource()
        for text, expected in (
                ("  %s  " % POOL2, [POOL2]),
                ("%s\t %s " % (POOL, POOL2), [POOL, POOL2]),
                ("", []),
                ("   ", [])):
            with self.subTest(text=text):
                self.lineEdit(ds).setText(text)
                ds.apply()
                self.assertEqual(self.clients(ds), expected)
                self.assertEqual(ds.var["TANGO"].client, " ".join(expected))

    def test_apply_duplicated_clients(self):
        ds = self.datasource()
        self.lineEdit(ds).setText("%s %s %s %s" % (POOL, POOL2, POOL, POOL2))
        ds.apply()
        self.assertEqual(self.clients(ds), [POOL, POOL2])
        self.assertEqual(ds.var["TANGO"].client, "%s %s" % (POOL, POOL2))

    def test_client_not_pasted_into_tree(self):
        # the client sources only in the line edit: a <client> pasted into
        # the component tree would be dropped by Apply
        from nxsconfigtool.DataSources import TangoSource
        from nxsconfigtool.DataSourceDlg import DataSourceDlg
        self.assertNotIn("client", TangoSource.subItems)
        dlg = DataSourceDlg()
        self.assertNotIn("client", dlg.subItems)
        # the other children as before
        for name in ("device", "record", "doc"):
            self.assertIn(name, dlg.subItems)

    def pasteIntoDataSource(self, xml):
        """ pastes xml into a TANGO datasource of the component tree """
        from nxsconfigtool.DataSourceDlg import DataSourceDlg
        comp = Component()
        comp.document = QDomDocument()
        comp.document.setContent(
            "<definition><group type='NXentry' name='entry'>"
            "<field name='f'>%s</field></group></definition>"
            % XML.split("?>", 1)[1].replace("<definition>", "").replace(
                "</definition>", "") % "")
        node = comp.document.elementsByTagName("datasource").item(0)
        index = MagicMock()
        index.isValid.return_value = True
        index.column.return_value = 0
        index.internalPointer.return_value.node = node
        comp.view = MagicMock()
        comp.view.currentIndex.return_value = index
        widget = DataSourceDlg()
        widget.appendElement = MagicMock(return_value=True)
        comp.dialog = MagicMock()
        comp.dialog.ui.widget = widget
        comp.fetchElements = MagicMock()
        QApplication.clipboard().setText(xml)
        return comp.pasteItem(), widget.appendElement

    def test_client_paste_refused(self):
        # a <client> is not pasted into a TANGO datasource of the tree
        res, append = self.pasteIntoDataSource(CLIENT % POOL2)
        self.assertIsNone(res)
        append.assert_not_called()
        # another child is pasted as before
        res, append = self.pasteIntoDataSource("<doc>a doc</doc>")
        self.assertTrue(res)
        append.assert_called_once()
        self.assertEqual(str(append.call_args[0][0].nodeName()), "doc")

    def test_paste_keeps_name(self):
        ds = self.datasource()
        # a pasted datasource without a name: the name of the datasource
        QApplication.clipboard().setText(
            "<datasource type='TANGO'><device name='a/b/c' "
            "member='attribute'/><record name='v'/></datasource>")
        self.assertTrue(ds.copyFromClipboard())
        self.assertEqual(ds.dataSourceName, "temp_ap")
        # no client source of the previous datasource
        self.assertEqual(ds.var["TANGO"].client, "")
        self.assertEqual(ds.var["TANGO"].deviceName, "a/b/c")
        # a pasted datasource with a name: its name
        QApplication.clipboard().setText(
            "<datasource type='TANGO' name='other'><device name='a/b/c' "
            "member='attribute'/><record name='v'/>"
            "<client source='%s'/></datasource>" % POOL2)
        self.assertTrue(ds.copyFromClipboard())
        self.assertEqual(ds.dataSourceName, "other")
        self.assertEqual(ds.var["TANGO"].client, POOL2)

    def test_source_with_spaces(self):
        QMessageBox.warning.reset_mock()
        ds = self.datasource(("X", "pool/a b"))
        self.assertEqual(ds.var["TANGO"].client, "X pool/a b")
        # not reported when it is read, e.g. on each click in the tree
        ds.createGUI()
        self.assertFalse(QMessageBox.warning.called)
        # reported on Apply, with the split parts only
        ds.apply()
        self.assertEqual(self.clients(ds), ["X", "pool/a", "b"])
        self.assertEqual(QMessageBox.warning.call_count, 1)
        message = QMessageBox.warning.call_args[0][2]
        self.assertIn("'pool/a b'", message)
        self.assertIn("'pool/a', 'b'", message)
        self.assertNotIn("'X'", message)
        # once
        ds.apply()
        self.assertEqual(QMessageBox.warning.call_count, 1)

    def test_spaced_sources_of_previous_datasource(self):
        # the read sources with spaces of a previous datasource are not
        # reported for the next one
        QMessageBox.warning.reset_mock()
        ds = self.datasource(("pool/a b",))
        # a CLIENT datasource, i.e. not read by the TANGO dialog
        ds.set("<?xml version='1.0'?><definition>"
               "<datasource type='CLIENT' name='scan'>"
               "<record name='scan_id'/></datasource></definition>")
        ds.createGUI()
        # the TANGO fields of the dialog applied, e.g. after switching the
        # type to TANGO
        tango = ds.dialog.imp["TANGO"]
        tango.ui.tDevNameLineEdit.setText("a/b/c")
        tango.ui.tMemberNameLineEdit.setText("v")
        tango.ui.tClientLineEdit.setText("pool/a b")
        tango.fromForm(ds)
        self.assertFalse(QMessageBox.warning.called)
        self.assertEqual(ds.var["TANGO"].client, "pool/a b")

    def test_merge_sources_with_spaces(self):
        # a source with a space is one source, as in the writer: not
        # changed by merging
        error, clients = self.merge(("pool/a b",), ("pool/a b",))
        self.assertIsNone(error)
        self.assertEqual(clients, ["pool/a b"])
        error, _ = self.merge(("A B",), ("A",))
        self.assertIsInstance(error, IncompatibleNodeError)
        self.assertIn("'A B' and 'A'", str(error))

    def test_merge_empty_sources(self):
        # empty client sources and duplicates are dropped
        for sources in ((("",), ("A",)), (("A", ""), ("A",)),
                        (("A", "A"), ("A",))):
            with self.subTest(sources=sources):
                error, clients = self.merge(*sources)
                self.assertIsNone(error)
                self.assertEqual(clients, ["A"])

    def test_merge_order_of_sources(self):
        # the order is the priority of the sources: of the datasource with
        # all sources
        for sources in ((("B",), ("A", "B")), (("A", "B"), ("B",)),
                        (("A", "B"), ("A", "B"))):
            with self.subTest(sources=sources):
                error, clients = self.merge(*sources)
                self.assertIsNone(error)
                self.assertEqual(clients, ["A", "B"])
        error, clients = self.merge(("A", "C"), ("A", "B", "C"))
        self.assertIsNone(error)
        self.assertEqual(clients, ["A", "B", "C"])
        # another order
        for sources in ((("A", "B"), ("B", "A")),
                        (("C", "A"), ("A", "B", "C"))):
            with self.subTest(sources=sources):
                error, _ = self.merge(*sources)
                self.assertIsInstance(error, IncompatibleNodeError)

    def test_merge_order_of_datasources(self):
        # the result does not depend on the order of the datasources
        for sources in itertools.permutations((("A", "B"), ("A",), ("B",))):
            with self.subTest(sources=sources):
                error, clients = self.merge(*sources)
                self.assertIsNone(error)
                self.assertEqual(clients, ["A", "B"])
        for sources in itertools.permutations((("A", "B"), ("A",), ("C",))):
            with self.subTest(sources=sources):
                error, _ = self.merge(*sources)
                self.assertIsInstance(error, IncompatibleNodeError)

    def test_merge_selected_client(self):
        # a selected client element: selected in the merged datasource
        for index, source in ((0, "B"), (1, "A"), (2, "B"), (3, None)):
            with self.subTest(index=index):
                error, _ = self.merge(("B",), ("A", "B", ""), select=index)
                self.assertIsNone(error)
                node = self.mergers[-1].selectedNode.toElement()
                if source is None:
                    self.assertEqual(str(node.nodeName()), "datasource")
                else:
                    self.assertEqual(str(node.attribute("source")), source)
                self.assertFalse(node.parentNode().isNull())

    def test_nested_datasource_without_name(self):
        # no endless loop
        ds = DataSource()
        ds.set("<definition><datasource type='PYEVAL' name='calc'>"
               "<datasource type='CLIENT'><record name='x'/></datasource>"
               "<datasource type='CLIENT' name='y'><record name='y'/>"
               "</datasource><result name='result'>ds.result = 1</result>"
               "$datasources.z</datasource></definition>")
        self.assertEqual(list(ds.var["PYEVAL"].dataSources), ["y"])
        self.assertEqual(ds.var["PYEVAL"].input, "ds.z ds.y")

    def test_dialog_error(self):
        # the error of the dialog is shown, with a valid parent widget
        xml = XML % ""
        with tempfile.NamedTemporaryFile(
                "w", suffix=".ds.xml", delete=False) as fl:
            fl.write(xml)
        self.addCleanup(os.unlink, fl.name)
        for name, target in (("set", "createGUI"), ("load", "createGUI"),
                             ("load", "setFromNode")):
            with self.subTest(name=name, target=target):
                ds = DataSource()
                QMessageBox.warning.reset_mock()
                with patch.object(ds, target,
                                  side_effect=RuntimeError("no dialog")):
                    getattr(ds, name)(xml if name == "set" else fl.name)
                parent, title, text = QMessageBox.warning.call_args[0]
                self.assertIs(parent, ds.parent)
                self.assertIsInstance(text, str)
                self.assertIn("no dialog", text)

    def test_load_resets(self):
        ds = self.datasource()
        self.assertEqual(ds.dataSourceName, "temp_ap")
        with tempfile.NamedTemporaryFile(
                "w", suffix=".ds.xml", delete=False) as fl:
            fl.write("<?xml version='1.0'?><definition>"
                     "<datasource type='CLIENT'><record name='v'/>"
                     "</datasource></definition>")
        self.addCleanup(os.unlink, fl.name)
        ds.load(fl.name)
        # no name and client source of the previous datasource
        self.assertEqual(ds.dataSourceName, "")
        self.assertEqual(ds.var["TANGO"].client, "")

    def test_without_client(self):
        ds = self.datasource(())
        self.assertEqual(ds.var["TANGO"].client, "")
        ds.apply()
        self.assertEqual(self.clients(ds), [])

    def test_reused_datasource(self):
        ds = DataSource()
        ds.set(XML % (CLIENT % POOL))
        self.assertEqual(ds.var["TANGO"].client, POOL)
        # another datasource: no client source of the previous one
        ds.set("<?xml version='1.0'?><definition>"
               "<datasource type='CLIENT' name='scan'>"
               "<record name='scan_id'/></datasource></definition>")
        self.assertEqual(ds.var["TANGO"].client, "")
        self.assertEqual(ds.var["TANGO"].deviceName, "")
        # the defaults are not shared
        self.assertIsNot(ds.var["DB"].parameters,
                         DataSource().var["DB"].parameters)
        # no name and doc of the previous datasource
        ds.set(XML % (CLIENT % POOL))
        self.assertEqual(ds.dataSourceName, "temp_ap")
        ds.set("<?xml version='1.0'?><definition>"
               "<datasource type='TANGO'><device name='a/b/c' "
               "member='attribute'/><record name='v'/></datasource>"
               "</definition>")
        self.assertEqual(ds.dataSourceName, "")
        self.assertEqual(ds.var["TANGO"].client, "")

    def merge(self, *sources, select=None):
        fields = "".join(
            "<field name='value'>%s</field>" % (XML % "".join(
                CLIENT % cl for cl in clients)).split("?>", 1)[1].replace(
                    "<definition>", "").replace("</definition>", "")
            for clients in sources)
        doc = QDomDocument()
        doc.setContent("<definition><group type='NXentry' name='entry'>"
                       "%s</group></definition>" % fields)
        merger = Merger(doc)
        if select is not None:
            merger.selectedNode = doc.elementsByTagName(
                "client").item(select)
        self.mergers.append(merger)
        merger.run()
        return merger.exception, [
            str(doc.elementsByTagName("client").item(i).toElement()
                .attribute("source"))
            for i in range(doc.elementsByTagName("client").count())]

    def test_merge(self):
        # different client sources: incompatible
        error, _ = self.merge((POOL,), (POOL2,))
        self.assertIsInstance(error, IncompatibleNodeError)
        self.assertIn("client sources", str(error))
        # the same or only one of them: one client source
        for clients1, clients2 in (((POOL,), (POOL,)), ((POOL,), ()),
                                   ((), (POOL,))):
            with self.subTest(clients=(clients1, clients2)):
                error, clients = self.merge(clients1, clients2)
                self.assertIsNone(error)
                self.assertEqual(clients, [POOL])
        error, clients = self.merge((), ())
        self.assertIsNone(error)
        self.assertEqual(clients, [])
        # one set contains the other one: the union
        for clients1, clients2 in (((POOL, POOL2), (POOL,)),
                                   ((POOL2,), (POOL, POOL2))):
            with self.subTest(clients=(clients1, clients2)):
                error, clients = self.merge(clients1, clients2)
                self.assertIsNone(error)
                self.assertEqual(sorted(clients), sorted([POOL, POOL2]))
        # overlapping, but neither contains the other one
        pool3 = POOL.replace("/35/", "/37/")
        error, _ = self.merge((POOL, POOL2), (POOL, pool3))
        self.assertIsInstance(error, IncompatibleNodeError)


if __name__ == '__main__':
    unittest.main()
