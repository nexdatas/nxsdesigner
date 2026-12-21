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
# \package test nexdatas
""" pytest configuration: one QApplication for all the tests, created
before the test modules and their widgets, as by test/__main__.py
"""

from PyQt5.QtWidgets import QApplication

#: (:class:`PyQt5.QtWidgets.QApplication`) the application of the tests
APP = QApplication.instance() or QApplication([])


def pytest_configure(config):
    """ ignores the helper classes named Test*, e.g. TestView, with their
    constructors, which are not test classes

    :param config: pytest configuration
    :type config: :class:`pytest.Config`
    """
    config.addinivalue_line(
        "filterwarnings",
        "ignore:cannot collect test class:pytest.PytestCollectionWarning")


def pytest_collection_modifyitems(session, config, items):
    """ sets the application to the app variables of the test modules,
    as test/__main__.py does

    :param session: pytest session
    :type session: :class:`pytest.Session`
    :param config: pytest configuration
    :type config: :class:`pytest.Config`
    :param items: collected tests
    :type items: :obj:`list` <:class:`pytest.Item`>
    """
    for module in {getattr(item, "module", None) for item in items}:
        if module is not None and getattr(module, "app", 0) is None:
            module.app = APP
