#!/usr/bin/env python
#   This file is part of nexdatas - Tango Server for NeXus data writer
#
#    Copyright (C) 2012-2017 DESY, Jan Kotanski <jkotan@mail.desy.de>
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
# \package nxsconfigtool nexdatas
# \file Merger.py
# Class for merging DOM component trees

""" merger of different configuration trees """


from PyQt5.QtXml import QDomNode


from PyQt5.QtCore import QThread
from PyQt5.QtWidgets import QDialog, QLabel, QVBoxLayout, QPushButton

from .Errors import IncompatibleNodeError
from .DomTools import DomTools


# dialog of the merger
class MergerDlg(QDialog):

    # constructor
    # \param parent dialog
    def __init__(self, parent=None):
        super(MergerDlg, self).__init__(parent)

        # interrupt button
        self.interruptButton = None

    # creates GUI
    # \brief It creates dialog with a merging label
    def createGUI(self):
        label = QLabel(" Please be patient: Component merging...")
        # button to interrupt merging
        self.interruptButton = QPushButton("&Interrupt Merging")
        layout = QVBoxLayout()
        layout.addWidget(label)
        layout.addWidget(self.interruptButton)
        self.setLayout(layout)
        self.setWindowTitle("Merging")


# merges the components
class Merger(QThread):

    # destructor waiting for thread
    def __del__(self):
        self.wait()

    # constructor
    # \param root  DOM root node
    def __init__(self, root):
        QThread.__init__(self)
        # DOM root node
        self._root = root
        # tags which cannot have the same siblings
        self._singles = ['strategy', 'dimensions', 'definition',
                         'record', 'device', 'query', 'database',
                         'selection', 'map']

        # allowed children of the given nodes
        self._children = {
            "attribute": ["datasource", "strategy", "enumeration", "doc",
                          "dimensions"],
            "definition": ["group", "field", "attribute", "link", "component",
                           "doc", "symbols"],
            "dimensions": ["dim", "doc"],
            "field": ["attribute", "datasource", "doc", "dimensions",
                      "enumeration", "strategy"],
            "group": ["group", "field", "attribute", "link", "component",
                      "doc", "vds"],
            "link": ["datasource", "strategy", "doc"],
            "dim": ["datasource", "strategy", "doc"],
            "vds": ["attribute", "datasource", "doc", "dimensions",
                    "enumeration", "strategy", "map"],
            "map": ["dimensions", "selection", "sourceview",
                    "datasource", "doc", "strategy"],
            "selection": ["slice", "slab", "doc"],
            "slab": ["datasource", "strategy", "doc"],
            "slice": ["datasource", "strategy", "doc"],
            "sourceview": ["dimensions", "selection", "doc"],

        }

        # with unique text
        self.uniqueText = ['field', 'attribute', 'query', 'strategy', 'result']

        # required attributes
        self._requiredAttr = {
            "attribute": ["name"],
            "definition": [],
            "dimensions": ["rank"],
            "selection": ["rank"],
            "dim": ["index"],
            "slab": ["index"],
            "slice": ["index"],
            "field": ["name"],
            "group": ["type"],
            "link": ["name"],
            "strategy": ["mode"],
            "datasource": ["type"],
            "record": ["name"],
            "device": ["member", "name"],
            "database": ["dbtype"],
            "query": ["format"],
            "vds": ["name"],
            "map": [],
            "sourceview": [],
        }

        # it contains an exception instance when the exception was raised
        self.exception = None
        # it has to be set on False when we want to break merging
        self.running = True
        # selected node
        self.selectedNode = None

    # fetches node ancestors int the tree
    # \param node the given DOM node
    # \returns string with node ancestors in the tree
    def _getAncestors(self, node):
        res = ""
        attr = node.attributes()

        name = attr.namedItem("name").nodeValue() \
            if attr.contains("name") else ""

        if node.parentNode().nodeName() != '#document':
            res = self._getAncestors(node.parentNode())
        res += "/" + str(node.nodeName())
        if name:
            res += ":" + name
        return res

    # checks if the given node elements are mergeable
    # \param elem1 first node element
    # \param elem2 secound node element
    # \returns True if the given elements are mergeable
    def _areMergeable(self, elem1, elem2):
        if elem1.nodeName() != elem2.nodeName():
            return False
        tagName = str(elem1.nodeName())
        attr1 = elem1.attributes()
        attr2 = elem2.attributes()
        status = True
        tags = []

        name1 = attr1.namedItem("name").nodeValue() \
            if attr1.contains("name") else ""
        name2 = attr2.namedItem("name").nodeValue() \
            if attr2.contains("name") else ""

        if name1 != name2 and name1 and name2:
            if tagName in self._singles:
                raise IncompatibleNodeError(
                    "Incompatible element attributes  %s: " % str(tags),
                    [elem1, elem2])
            return False

        for i1 in range(attr1.count()):
            at1 = attr1.item(i1)
            for i2 in range(attr2.count()):
                at2 = attr2.item(i2)
                if at1.nodeName() == at2.nodeName() and \
                        at1.nodeValue() != at2.nodeValue():
                    status = False
                    tags.append((str(self._getAncestors(at1)),
                                 str(at1.nodeValue()),
                                 str(at2.nodeValue())))

        if not status and (tagName in self._singles
                           or (name1 and name1 == name2)):
            raise IncompatibleNodeError(
                "Incompatible element attributes  %s: " % str(tags),
                [elem1, elem2])

        if tagName in self.uniqueText:
            text1 = str(DomTools.getText(elem1)).strip()
            text2 = str(DomTools.getText(elem2)).strip()

            if text1 != text2 and text1 and text2:
                raise IncompatibleNodeError(
                    "Incompatible \n%s element value\n%s \n%s "
                    % (str(self._getAncestors(elem1)), text1, text2),
                    [elem1, elem2])

        return status

    # provides the client elements of a datasource with their sources
    # \param elem datasource element
    # \returns list of client sources and client elements
    @classmethod
    def _clients(cls, elem):
        clients = []
        client = elem.firstChildElement(str("client"))
        while not client.isNull():
            attr = client.attributes()
            source = str(attr.namedItem("source").nodeValue()).strip() \
                if attr.contains("source") else ""
            clients.append((source, client))
            client = client.nextSiblingElement(str("client"))
        return clients

    # provides the client sources of a datasource
    # \param elem datasource element
    # \returns list of client sources in the order of their priority,
    #          as they are, i.e. a source with a space is one source
    @classmethod
    def _clientSources(cls, elem):
        sources = []
        for source, _ in cls._clients(elem):
            if source and source not in sources:
                sources.append(source)
        return sources

    # provides the client sources of datasources to merge, e.g. of Sardana
    #     pool elements: one datasource has to contain the client sources of
    #     all other ones in the same order, as the first source with a value
    #     is taken
    # \param elems datasource elements, which are not changed
    # \returns list of client sources of the merged datasource
    def _mergedSources(self, elems):
        sources = [self._clientSources(elem) for elem in elems]
        merged = max(sources, key=len)
        for srcs in sources:
            # in the same order, other sources are allowed between them
            rest = iter(merged)
            if not all(src in rest for src in srcs):
                raise IncompatibleNodeError(
                    "Incompatible client sources of %s: %s" % (
                        str(self._getAncestors(elems[0])),
                        " and ".join(
                            ", ".join("'%s'" % src for src in ss)
                            for ss in (merged, srcs))),
                    elems)
        return merged

    # merges datasources
    # \brief All checks are done before the first change of the DOM tree, i.e.
    #        a conflict is also found when the tree is merged again
    # \param elem first datasource element
    # \param others following datasource elements, mergeable with the first one
    def _mergeDataSources(self, elem, others):
        merged = self._mergedSources([elem] + others)
        for other in others:
            self._mergeNodes(elem, other)
        self._mergeClients(elem, merged)

    # orders the client elements of a merged datasource, without duplicates
    #     and empty sources
    # \param elem merged datasource element with all client elements
    # \param merged list of client sources of the merged datasource
    def _mergeClients(self, elem, merged):
        clients = self._clients(elem)
        kept = {}
        for source, client in clients:
            if source and source not in kept:
                kept[source] = client
                continue
            if self.selectedNode is not None and \
                    self.selectedNode == client:
                self.selectedNode = kept.get(source, elem)
            elem.removeChild(client)
        for source in merged:
            # moved to the end, i.e. in the order of the sources
            elem.appendChild(kept[source])

    # merges the given node elements
    # \param elem1 first node element
    # \param elem2 secound node element
    def _mergeNodes(self, elem1, elem2):
        attr2 = elem2.attributes()
        texts = []

        for i2 in range(attr2.count()):
            at2 = attr2.item(i2)
            elem1.setAttribute(at2.nodeName(), at2.nodeValue())

        child1 = elem1.firstChild()
        while not child1.isNull():
            if child1.nodeType() == QDomNode.TextNode:
                texts.append(str(child1.toText().data()).strip())
            child1 = child1.nextSibling()

        toMove = []

        child2 = elem2.firstChild()
        while not child2.isNull():
            if child2.nodeType() == QDomNode.TextNode:
                if str(child2.toText().data()).strip() not in texts:
                    toMove.append(child2)
            else:
                toMove.append(child2)
            child2 = child2.nextSibling()

        for child in toMove:
            elem1.appendChild(child)
        toMove = []

        parent = elem2.parentNode()
        if self.selectedNode == elem2:
            self.selectedNode = elem1
        parent.removeChild(elem2)

    # checks if the nodes has required attributes
    # \param node the given DOM node
    def _hasAttributes(self, node):
        elem1 = node.toElement()
        if elem1 is not None:
            attr1 = elem1.attributes()
            name1 = attr1.namedItem("name").nodeValue() \
                if attr1.contains("name") else ""
            if elem1.nodeName() in self._requiredAttr.keys():
                for at1 in self._requiredAttr[str(elem1.nodeName())]:
                    if not attr1.contains(at1) \
                            or not str(attr1.namedItem(at1).nodeValue()
                                       ).strip():
                        message = "Not defined %s attribute of %s%s " \
                            % (at1, str(elem1.nodeName()),
                               (":" + str(name1))
                               if str(name1).strip() else " ")
                        raise IncompatibleNodeError(message, [elem1])

    # merge all children of the given DOM node
    # \param node the given DOM node
    def _mergeChildren(self, node):
        if node:
            self._hasAttributes(node)

            children = node.childNodes()
            nchildren = children.count()
            c1 = 0
            while c1 < nchildren:
                child1 = children.item(c1)
                elem1 = child1.toElement()
                # datasources are merged when all of them are known, i.e. not
                # dependent on their order
                isds = str(child1.nodeName()) == "datasource"
                dss = []
                c2 = c1 + 1
                while c2 < nchildren:
                    child2 = children.item(c2)
                    if child1 != child2:
                        elem2 = child2.toElement()
                        if elem1 is not None and elem2 is not None:
                            if isds:
                                if all(self._areMergeable(elem, elem2)
                                       for elem in [elem1] + dss):
                                    dss.append(elem2)
                            elif self._areMergeable(elem1, elem2):
                                self._mergeNodes(elem1, elem2)
                                nchildren -= 1
                                c2 -= 1
                    c2 += 1
                if dss:
                    self._mergeDataSources(elem1, dss)
                    nchildren -= len(dss)
                c1 += 1

            child = node.firstChild()
            elem = node.toElement()
            nName = str(elem.nodeName()) if elem else ""

            if elem and nName == 'query':
                if not str(elem.text()).strip():
                    raise IncompatibleNodeError(
                        "Empty content of the query tag: %s"
                        % (self._getAncestors(elem)),
                        [elem])

            if child:
                while not child.isNull() and self.running:
                    if nName and nName in self._children.keys():
                        childElem = child.toElement()
                        cName = str(childElem.nodeName()) \
                            if childElem else ""
                        if cName and cName not in self._children[nName]:
                            raise IncompatibleNodeError(
                                "Not allowed <%s> child of \n < %s > \n parent"
                                % (cName, self._getAncestors(elem)),
                                [childElem])

                    self._mergeChildren(child)
                    child = child.nextSibling()

    # runs thread
    # \brief It runs the mergeChildren with the root node and catches
    #        the exceptions if needed
    def run(self):
        if self._root:
            try:
                self._mergeChildren(self._root)
                if not self.running:
                    raise Exception("Merging Interrupted")
            except Exception as e:
                self.exception = e

        self.finished.emit()


if __name__ == "__main__":
    pass
