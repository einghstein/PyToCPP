print("before import")
import geometry
import textutil
import geometry as geo

print("after import", __name__)
print(textutil.banner("areas"))
for r in [1, 2.5]:
    print(r, geometry.circle_area(r), geometry.UNIT)
print(geo.rect_area(3, 4), geo is geometry)
a, b = geometry.Point(0, 0), geo.Point(3, 4)
print(a.distance(b), isinstance(b, geometry.Point), type(a).__name__)
geometry.UNIT = "mm"
print(geo.UNIT, textutil.banner(geo.UNIT, "="))
