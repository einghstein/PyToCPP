import json

record = {
    "name": "Zoë",
    "age": 31,
    "score": 9.5,
    "active": True,
    "nothing": None,
    "tags": ["a", "b\n\"c\""],
    "nested": {"empty": [], "obj": {}},
}
text = json.dumps(record)
print(text)
print(json.dumps(record, indent=2, sort_keys=True))
print(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
back = json.loads(text)
print(back == record, back["name"], back["tags"][1], type(back["age"]).__name__, type(back["score"]).__name__)
print(json.loads("[1, 2.0, -3e2, true, false, null, \"\\u0041\"]"))
print(json.dumps([1, (2, 3), {4: "int key"}, float("inf")]))
inventory = json.loads('{"items": [{"id": 1, "qty": 4}, {"id": 2, "qty": 0}]}')
print([item["id"] for item in inventory["items"] if item["qty"]])
for bad in ["{", "[1,]", "'x'", ""]:
    try:
        json.loads(bad)
    except json.JSONDecodeError:
        print("bad json:", repr(bad))
    except ValueError:
        print("other")
