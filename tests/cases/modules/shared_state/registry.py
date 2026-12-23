entries = []
counter = 0
settings = {"verbose": False}


def register(name):
    global counter
    counter += 1
    entries.append((counter, name))
    if settings["verbose"]:
        print("registered", name)
    return counter


def reset():
    global entries, counter
    entries = []
    counter = 0
