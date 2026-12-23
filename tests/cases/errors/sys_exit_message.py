import sys

config: dict[str, str] = {"host": "local", "port": "80"}
for key in ["host", "port", "user"]:
    if key not in config:
        print("checking failed at", key)
        try:
            sys.exit("first attempt")
        except SystemExit as e:
            print("intercepted", e)
        sys.exit(f"missing setting: {key}")
    print(key, "=", config[key])
