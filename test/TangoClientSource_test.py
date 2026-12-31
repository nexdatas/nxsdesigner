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
""" the client source of TANGO datasources, i.e. <client source="..."/>,
kept when the datasource is edited in the dialog """

import unittest
import xml.etree.ElementTree as et

from PyQt5.QtWidgets import QApplication

from nxsconfigtool.DataSource import DataSource

#: (:class:`PyQt5.QtWidgets.QApplication`) the application of the tests
app = None

POOL = "haspp08mono:10000/expchan/tangoattributectctrl/35/value"
XML = ("<?xml version='1.0'?><definition>"
       "<datasource type='TANGO' name='temp_ap'>"
       "<device name='p08/pilcscanslave/exp.06' member='attribute' "
       "hostname='haspp08mono' port='10000' group='__CLIENT__'/>"
       "<record name='adc3'/>"
       "<client source='%s'/>"
       "</datasource></definition>" % POOL)


class TangoClientSourceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        global app
        app = QApplication.instance() or QApplication([])

    def clients(self, ds):
        root = et.fromstring(ds.get().encode("utf-8"))
        return [cl.get("source") for cl in root.iter("client")]

    def test_read(self):
        ds = DataSource()
        ds.set(XML)
        ds.createGUI()
        self.assertEqual(ds.var["TANGO"].client, POOL)
        self.assertEqual(ds.var["TANGO"].memberName, "adc3")

    def test_apply_keeps_client(self):
        ds = DataSource()
        ds.set(XML)
        ds.createGUI()
        # the datasource rebuilt from the dialog, as on Apply
        ds.updateNode()
        self.assertEqual(self.clients(ds), [POOL])
        root = et.fromstring(ds.get().encode("utf-8"))
        self.assertEqual(root.find(".//device").get("name"),
                         "p08/pilcscanslave/exp.06")

    def test_change_and_remove_client(self):
        ds = DataSource()
        ds.set(XML)
        ds.createGUI()
        ds.var["TANGO"].client = "haspp08mono:10000/motor/omsvme58_exp/4/" \
            "position"
        ds.updateNode()
        self.assertEqual(
            self.clients(ds),
            ["haspp08mono:10000/motor/omsvme58_exp/4/position"])
        ds.var["TANGO"].client = ""
        ds.updateNode()
        self.assertEqual(self.clients(ds), [])

    def test_without_client(self):
        ds = DataSource()
        ds.set(XML.replace("<client source='%s'/>" % POOL, ""))
        ds.createGUI()
        self.assertEqual(ds.var["TANGO"].client, "")
        ds.updateNode()
        self.assertEqual(self.clients(ds), [])


if __name__ == '__main__':
    unittest.main()
