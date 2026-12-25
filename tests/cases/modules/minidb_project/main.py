# The example database project, used as a library and through its command line.
import json
import logging
import os
import random
import tempfile
from pathlib import Path

from minidb.btree import BPlusTree
from minidb.database import Database
from minidb.errors import ConstraintError, CorruptFileError, DatabaseError, SqlSyntaxError
from minidb.shell import main as shell


def trees() -> None:
    rng = random.Random(7)
    for order in (4, 5, 16):
        tree: BPlusTree[int, str] = BPlusTree(order)
        model: dict[int, str] = {}
        for step in range(1500):
            key = rng.randrange(400)
            if rng.random() < 0.6:
                tree[key] = model[key] = f"v{step}"
            elif key in model:
                del tree[key]
                del model[key]
            else:
                try:
                    del tree[key]
                except KeyError as e:
                    assert e.args == (key,)
        assert list(tree.items()) == sorted(model.items())
        assert list(tree.items(100, 200)) == [(k, v) for k, v in sorted(model.items()) if 100 <= k <= 200]
        assert all(tree.get(k) == model.get(k) for k in range(400))
        print(order, len(tree), tree.height, sum(tree), list(tree)[:5])


def transactions(db: Database) -> None:
    db.execute("CREATE TABLE account (id INTEGER PRIMARY KEY, owner TEXT UNIQUE NOT NULL, money INTEGER DEFAULT 0)")
    db.execute("INSERT INTO account (owner, money) VALUES ('ann', 50), ('bob', 10), ('cid', 0)")
    try:
        with db.transaction():
            db.execute("UPDATE account SET money = money - 60 WHERE owner = 'ann'")
            db.execute("INSERT INTO account (owner) VALUES ('dan')")
            if db.execute("SELECT MIN(money) FROM account").scalar() < 0:
                raise ValueError("not enough money")
    except ValueError as e:
        print("rolled back:", e)
    print(db.query("SELECT owner, money FROM account ORDER BY id"))
    with db.transaction():
        db.execute("UPDATE account SET money = money + 5 WHERE money > 0")
        db.execute("DELETE FROM account WHERE owner = 'cid'")
    print(json.dumps(db.query("SELECT * FROM account")))
    for sql in ("INSERT INTO account (owner) VALUES ('bob')", "INSERT INTO account (owner) VALUES (NULL)",
                "SELECT missing FROM account", "SELECT *\nFROM account WHERE", "DROP TABLE nothing", "COMMIT"):
        try:
            db.execute(sql)
        except ConstraintError as e:
            print("constraint:", e.table, e.column, e)
        except SqlSyntaxError as e:
            print(f"syntax: {e.line}:{e.column}", str(e).splitlines())
        except DatabaseError as e:
            print(type(e).__name__, e)


def files(folder: Path) -> None:
    path = folder / "shop.db"
    db = Database(path)
    db.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT, price REAL, added DATE, sold BOOLEAN)")
    rng = random.Random(1)
    for n in range(300):
        day = f"20{rng.randrange(10, 25)}-{rng.randrange(1, 13):02}-{rng.randrange(1, 29):02}"
        name = "NULL" if n % 50 == 7 else f"'thing {n % 17} é'"
        db.execute(f"INSERT INTO item (name, price, added, sold) VALUES ({name}, {rng.randrange(-900, 9000) / 8}, "
                   f"'{day}', {'TRUE' if n % 3 else 'FALSE'})")
    db.execute("CREATE INDEX by_price ON item (price)")
    size = db.save()
    print(size, path.stat().st_size == size, path.read_bytes()[:6])
    again = Database(path)
    sql = "SELECT * FROM item WHERE price BETWEEN 100 AND 140 ORDER BY price, id"
    assert again.query(sql) == db.query(sql)
    print(again.execute("EXPLAIN " + sql).rows)
    for row in again.query(sql)[:3]:
        print(row)
    good = path.read_bytes()
    for label, data in (("cut", good[:-9]), ("changed", good[:400] + b"?" + good[401:]), ("other", b"PNG" + good),
                        ("empty", b""), ("newer", good[:6] + b"\x09\x00" + good[8:])):
        path.write_bytes(data)
        try:
            Database(path)
        except CorruptFileError as e:
            print(f"{label}: {e}")


def command_line(folder: Path) -> None:
    script = folder / "script.sql"
    script.write_text("""CREATE TABLE city (id INTEGER PRIMARY KEY, name TEXT, people INTEGER);
INSERT INTO city (name, people) VALUES ('Brno', 400000), ('Praha', 1300000),
    ('Písek', 30000);
.schema city
SELECT name, people / 1000 AS thousands FROM city ORDER BY people DESC;
.mode json
SELECT COUNT(*), AVG(people) FROM city;
.tables
.nonsense
SELECT oops FROM city;
""", encoding="utf-8")
    os.chdir(folder)
    for argv in (["-f", "script.sql"], ["-vv", "-m", "csv", "-f", "script.sql", "made.db"],
                 ["made.db", "-c", "SELECT * FROM city WHERE id = 2", "-c", "SELECT 1/0"],
                 ["--version"], ["--help"], ["-m", "html"], ["-f", "missing.sql"], ["a", "b", "-x"]):
        print("$ minidb", *argv)
        try:
            print("->", shell(argv))
        except SystemExit as e:
            print("exit", e.code)
    print(sorted(p.name for p in folder.iterdir()))


os.environ["COLUMNS"] = "80"
trees()
transactions(Database())
with tempfile.TemporaryDirectory() as name:
    files(Path(name))
    home = os.getcwd()
    command_line(Path(name))
    os.chdir(home)
print(logging.getLogger("minidb").getEffectiveLevel())
