"""xml.etree.ElementTree."""
from __future__ import annotations

import io
import os
import tempfile
import xml.etree.ElementTree as ET
from xml.etree.ElementTree import Element, SubElement

TEXT = """<?xml version="1.0"?>
<!-- the countries -->
<data xmlns:real="http://people.example.com">
    <country name="Liechtenstein">
        <rank updated="yes">2</rank><year>2008</year>
        <neighbor name="Austria" direction="E"/><neighbor name="Switzerland" direction="W"/>
    </country>
    <country name="Singapore &amp; co">
        <rank>5</rank><year>2011</year>
        <neighbor name="Malaysia" direction="N"/>
    </country>
    <real:actor role="A &#233; &lt;">Eric <b>the</b> <![CDATA[<half>]]> bee</real:actor>
</data>
"""
root = ET.fromstring(TEXT)
print(root.tag, root.attrib, len(root), root[0].tag, root[0].get("name"), root[1].attrib["name"])
for child in root:
    print(child.tag, child.attrib)
print([n.attrib for n in root.iter("neighbor")], root[0][1].text, root.find("nothing"))
for country in root.findall("country"):
    rank = country.find("rank")
    if rank is not None and rank.text:
        print(country.get("name"), int(rank.text) + 1, rank.get("updated", "-"), country.findtext("year"))
actor = root.find("{http://people.example.com}actor")
assert actor is not None
print(repr("".join(actor.itertext())), actor.get("role"), repr(actor[0].tail), actor.text)
print(root.find("p:actor", {"p": "http://people.example.com"}) is actor)
for path in ("./country/neighbor", ".//year/..", ".//*[@name='Singapore']/year", ".//neighbor[2]", "country[year='2011']",
             ".//neighbor[last()]", "*", ".//rank[@updated]", "country[@name!='x']", ".//{*}actor", "country/rank[.='5']"):
    print(path, [(e.tag, e.get("name")) for e in root.findall(path)])

for country in root.findall("country"):
    year = country.find("year")
    assert year is not None and year.text is not None
    year.text = str(int(year.text) + 1)
    year.set("changed", "yes")
    if int(year.text) > 2010:
        root.remove(country)
print(ET.tostring(root, encoding="unicode"))

page = Element("page", {"lang": "en"}, id="1")
page.text = "a < b & c"
item = SubElement(page, "item", kind='say "hi"')
item.text = "é\n"
item.tail = "after"
SubElement(page, "empty")
page.append(ET.Comment(" a comment "))
page.insert(0, ET.Element("first"))
print(ET.tostring(page), ET.tostring(page, encoding="utf-8", xml_declaration=True))
print(ET.tostring(page, encoding="unicode", short_empty_elements=False), len(page), page.keys(), page.items())
ET.indent(page)
ET.dump(page)
del page[0]
page[0] = ET.Element("new")
page.extend([ET.Element("x"), ET.Element("y")])
print(len(page), page[0].tag, page.findtext("x"), page.findtext("z", "default"))
page.remove(page[2])
print([e.tag for e in page], [e.tag for e in page.iter()], repr(page[0])[:16])
page.clear()
print(len(page), page.text, page.attrib)

ET.register_namespace("own", "http://own.example")
spaced = ET.fromstring('<a xmlns="http://default.example" xmlns:o="http://own.example"><o:b o:k="1" l="2"/><c/></a>')
print(spaced.tag, [c.tag for c in spaced], spaced[0].attrib)
print(ET.tostring(spaced, "unicode"))
print(ET.tostring(ET.fromstring('<a xmlns="u:d"><b/></a>'), encoding="unicode", default_namespace="u:d"))

with tempfile.TemporaryDirectory() as folder:
    name = os.path.join(folder, "t.xml")
    tree = ET.ElementTree(ET.fromstring("<r><s>é</s><s/></r>"))
    tree.write(name, encoding="utf-8", xml_declaration=True)
    print(open(name, encoding="utf-8").read())
    again = ET.parse(name)
    print(again.getroot().tag, [e.text for e in again.findall("s")], again.find("s") is not None, len(list(again.iter())))
    with open(name, "rb") as f:
        print(ET.parse(f).getroot()[0].text)
    out = io.BytesIO()
    tree.write(out)
    print(out.getvalue())

for bad in ("", "<a>", "<a></b>", "<a/><b/>", "<a b=1/>", '<a b="1" b="2"/>', "<a>&foo;</a>", "<a>\n <b></a>", "<x:a/>", "words",
            "<a><?p: q?></a>", "<a><?XML x?></a>", "<a><?p", '<?xml encoding="utf-8"?><a/>', '<?xml version="1.0" standalone="maybe"?><a/>'):
    try:
        ET.fromstring(bad)
    except ET.ParseError as e:
        print(type(e).__name__, e, e.position, e.code)
for path in ("/a", "a[", "a[0]", "a[f()]"):
    try:
        print(root.findall(path))
    except (SyntaxError, TypeError):
        print("cannot read", path)
