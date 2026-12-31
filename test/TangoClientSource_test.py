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

import unittest
import xml.etree.ElementTree as et
from unittest.mock import patch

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

    def test_client_only_in_tango(self):
        doc = QDomDocument()
        doc.setContent("<definition>"
                       "<datasource type='TANGO' name='a'/>"
                       "<datasource type='PYEVAL' name='b'/>"
                       "<datasource type='CLIENT' name='c'/>"
                       "<field name='f'/></definition>")
        nodes = doc.elementsByTagName("datasource")
        tango, pyeval, client = [nodes.item(i) for i in range(3)]
        field = doc.elementsByTagName("field").item(0)
        allowed = Component._isAllowedChild
        self.assertTrue(allowed("client", tango))
        for node in (pyeval, client, field, None):
            self.assertFalse(allowed("client", node))
        # the other children as before
        for node in (tango, pyeval, client):
            self.assertTrue(allowed("record", node))
            self.assertTrue(allowed("doc", node))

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

    def merge(self, clients1, clients2):
        field = ("<field name='value'>%s</field>" % (XML % "".join(
            CLIENT % cl for cl in clients1)).split("?>", 1)[1].replace(
                "<definition>", "").replace("</definition>", ""))
        field2 = ("<field name='value'>%s</field>" % (XML % "".join(
            CLIENT % cl for cl in clients2)).split("?>", 1)[1].replace(
                "<definition>", "").replace("</definition>", ""))
        doc = QDomDocument()
        doc.setContent("<definition><group type='NXentry' name='entry'>"
                       "%s%s</group></definition>" % (field, field2))
        merger = Merger(doc)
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
