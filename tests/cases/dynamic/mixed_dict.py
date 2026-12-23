config = {
    "name": "server",
    "port": 8080,
    "ratio": 0.75,
    "debug": False,
    "hosts": ["a", "b"],
    "limits": {"cpu": 2, "mem": "4G"},
    "owner": None,
}


def render(value, indent=0):
    pad = "  " * indent
    if isinstance(value, dict):
        return "".join(f"\n{pad}{k}:{render(v, indent + 1)}" for k, v in value.items())
    if isinstance(value, list):
        return " [" + "; ".join(str(v) for v in value) + "]"
    if isinstance(value, bool):
        return " yes" if value else " no"
    if value is None:
        return " -"
    return f" {value!r}"


print(render(config))
config["port"] += 1
config["hosts"].append("c")
config["limits"]["cpu"] *= 4
config["ratio"] = "off"
config["owner"] = ("root", 0)
print(config)
for key, value in config.items():
    print(key, type(value).__name__)
print(config.get("missing", 3.5), config["name"].upper(), config["port"] - 80)
