"""Tokens -> syntax tree: a recursive descent parser with a table of operator strengths."""
from __future__ import annotations

from typing import Callable, Optional, TypeVar

from . import nodes as n
from .errors import SqlSyntaxError
from .lexer import Token, TokenKind, tokenize
from .values import ColumnType, Value

T = TypeVar("T")

BINARY_STRENGTH: dict[str, int] = {
    "OR": 1, "AND": 2,
    "=": 4, "<>": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
    "||": 5, "+": 6, "-": 6, "*": 7, "/": 7, "%": 7,
}
NOT_STRENGTH = 3
SIGN_STRENGTH = 8


class Parser:
    def __init__(self, sql: str):
        self.sql = sql
        self.tokens = list(tokenize(sql))
        self.index = 0

    # -- small steps -------------------------------------------------------
    @property
    def current(self) -> Token:
        return self.tokens[self.index]

    def advance(self) -> Token:
        token = self.current
        if token.kind is not TokenKind.END:
            self.index += 1
        return token

    def fail(self, expected: str) -> SqlSyntaxError:
        return SqlSyntaxError(f"expected {expected}, found {self.current}", self.sql, self.current.position)

    def accept(self, *words: str) -> Optional[str]:
        """Step over one of the keywords or operators ``words``."""
        token = self.current
        if token.kind in (TokenKind.KEYWORD, TokenKind.OPERATOR) and token.text in words:
            self.advance()
            return token.text
        return None

    def expect(self, *words: str) -> None:
        for word in words:
            if not self.accept(word):
                raise self.fail(word)

    def name(self, what: str = "a name") -> str:
        if self.current.kind is not TokenKind.NAME:
            raise self.fail(what)
        return self.advance().text

    def comma_list(self, read: Callable[[], T]) -> list[T]:
        found = [read()]
        while self.accept(","):
            found.append(read())
        return found

    def in_brackets(self, read: Callable[[], T]) -> list[T]:
        self.expect("(")
        found = self.comma_list(read)
        self.expect(")")
        return found

    # -- statements ----------------------------------------------------------
    def script(self) -> list[n.Statement]:
        statements = []
        while True:
            while self.accept(";"):
                pass
            if self.current.kind is TokenKind.END:
                return statements
            statements.append(self.statement())
            if self.current.kind is not TokenKind.END:
                self.expect(";")

    def statement(self) -> n.Statement:
        token = self.current
        handlers = {
            "SELECT": self.select,
            "INSERT": self.insert,
            "UPDATE": self.update,
            "DELETE": self.delete,
            "CREATE": self.create,
            "DROP": self.drop,
        }
        if token.kind is TokenKind.KEYWORD:
            if token.text in handlers:
                return handlers[token.text]()
            if self.accept("EXPLAIN"):
                return n.Explain(self.select())
            if action := self.accept("BEGIN", "COMMIT", "ROLLBACK"):
                return n.Transaction(action)
        raise self.fail("a statement")

    def create(self) -> n.Statement:
        self.expect("CREATE")
        if self.accept("TABLE"):
            quiet = bool(self.accept("IF"))
            if quiet:
                self.expect("NOT", "EXISTS")
            return n.CreateTable(self.name("a table name"), self.in_brackets(self.column_def), quiet)
        unique = self.accept("UNIQUE") is not None
        self.expect("INDEX")
        name = self.name("an index name")
        self.expect("ON")
        table = self.name("a table name")
        self.expect("(")
        column = self.name("a column name")
        self.expect(")")
        return n.CreateIndex(name, table, column, unique=unique)

    def column_def(self) -> n.ColumnDef:
        column = n.ColumnDef(self.name("a column name"), ColumnType.parse(self.name("a type")))
        if self.accept("("):                    # VARCHAR(20): the size is not used
            self.whole_number()
            self.expect(")")
        while True:
            if self.accept("NOT"):
                self.expect("NULL")
                column.not_null = True
            elif self.accept("UNIQUE"):
                column.unique = True
            elif self.accept("PRIMARY"):
                self.expect("KEY")
                column.primary_key = column.not_null = column.unique = True
            elif self.accept("DEFAULT"):
                column.default = self.literal()
            else:
                return column

    def drop(self) -> n.DropTable:
        self.expect("DROP", "TABLE")
        quiet = False
        if self.accept("IF"):
            self.expect("EXISTS")
            quiet = True
        return n.DropTable(self.name("a table name"), quiet)

    def insert(self) -> n.Insert:
        self.expect("INSERT", "INTO")
        table = self.name("a table name")
        columns = []
        if self.current.text == "(":
            columns = self.in_brackets(self.name)
        self.expect("VALUES")
        return n.Insert(table, columns, self.comma_list(lambda: self.in_brackets(self.expression)))

    def update(self) -> n.Update:
        self.expect("UPDATE")
        table = self.name("a table name")
        self.expect("SET")
        changes = dict(self.comma_list(self.assignment))
        return n.Update(table, changes, self.optional_where())

    def assignment(self) -> tuple[str, n.Expression]:
        name = self.name("a column name")
        self.expect("=")
        return name, self.expression()

    def delete(self) -> n.Delete:
        self.expect("DELETE", "FROM")
        return n.Delete(self.name("a table name"), self.optional_where())

    def optional_where(self) -> Optional[n.Expression]:
        return self.expression() if self.accept("WHERE") else None

    # -- queries -------------------------------------------------------------
    def select(self) -> n.Select:
        self.expect("SELECT")
        distinct = self.accept("DISTINCT", "ALL") == "DISTINCT"
        query = n.Select(self.comma_list(self.select_item), distinct=distinct)
        if self.accept("FROM"):
            query.source = self.table_ref()
            while (join := self.join()) is not None:
                query.joins.append(join)
        query.where = self.optional_where()
        if self.accept("GROUP"):
            self.expect("BY")
            query.group_by = self.comma_list(self.expression)
        if self.accept("HAVING"):
            query.having = self.expression()
        if self.accept("ORDER"):
            self.expect("BY")
            query.order_by = self.comma_list(self.order_item)
        if self.accept("LIMIT"):
            query.limit = self.whole_number()
        if self.accept("OFFSET"):
            query.offset = self.whole_number()
        return query

    def select_item(self) -> n.SelectItem:
        if self.accept("*"):
            return n.SelectItem(n.Star())
        expression = self.expression()
        if self.accept("AS"):
            return n.SelectItem(expression, self.name("an alias"))
        if self.current.kind is TokenKind.NAME:
            return n.SelectItem(expression, self.name())
        return n.SelectItem(expression)

    def table_ref(self) -> n.TableRef:
        name = self.name("a table name")
        if self.accept("AS") or self.current.kind is TokenKind.NAME:
            return n.TableRef(name, self.name("an alias"))
        return n.TableRef(name, name)

    def join(self) -> Optional[n.Join]:
        if self.accept(","):
            return n.Join("CROSS", self.table_ref(), None)
        kind = self.accept("INNER", "LEFT", "CROSS", "JOIN")
        if kind is None:
            return None
        if kind == "LEFT":
            self.accept("OUTER")
        if kind == "JOIN":
            kind = "INNER"
        else:
            self.expect("JOIN")
        table = self.table_ref()
        if kind == "CROSS":
            return n.Join(kind, table, None)
        self.expect("ON")
        return n.Join(kind, table, self.expression())

    def order_item(self) -> n.OrderItem:
        expression = self.expression()
        return n.OrderItem(expression, self.accept("ASC", "DESC") == "DESC")

    def whole_number(self) -> int:
        token = self.current
        if token.kind is not TokenKind.NUMBER or not token.text.isdigit():
            raise self.fail("a whole number")
        return int(self.advance().text)

    # -- expressions -----------------------------------------------------------
    def expression(self, strength: int = 0) -> n.Expression:
        left = self.prefix()
        while True:
            token = self.current
            if token.is_keyword("IS", "IN", "NOT", "LIKE", "BETWEEN"):
                if strength >= 4:
                    return left
                left = self.predicate(left)
                continue
            power = BINARY_STRENGTH.get(token.text, 0)
            if token.kind not in (TokenKind.KEYWORD, TokenKind.OPERATOR) or power <= strength:
                return left
            self.advance()
            left = n.Binary(token.text, left, self.expression(power))

    def predicate(self, left: n.Expression) -> n.Expression:
        if self.accept("IS"):
            negated = self.accept("NOT") is not None
            self.expect("NULL")
            return n.IsNull(left, negated)
        negated = self.accept("NOT") is not None
        if self.accept("IN"):
            return n.InList(left, tuple(self.in_brackets(self.expression)), negated)
        if self.accept("LIKE"):
            found: n.Expression = n.Binary("LIKE", left, self.expression(4))
        elif self.accept("BETWEEN"):
            low = self.expression(4)
            self.expect("AND")
            found = n.Binary("AND", n.Binary(">=", left, low), n.Binary("<=", left, self.expression(4)))
        else:
            raise self.fail("IN, LIKE or BETWEEN")
        return n.Unary("NOT", found) if negated else found

    def prefix(self) -> n.Expression:
        if self.accept("NOT"):
            return n.Unary("NOT", self.expression(NOT_STRENGTH))
        if self.accept("-"):
            operand = self.expression(SIGN_STRENGTH)
            match operand:
                case n.Literal(value=int() | float() as number):
                    return n.Literal(-number)
                case _:
                    return n.Unary("-", operand)
        if self.accept("("):
            inside = self.expression()
            self.expect(")")
            return inside
        if self.accept("CASE"):
            return self.case()
        if self.current.kind is TokenKind.NAME:
            return self.name_or_call()
        return n.Literal(self.literal())

    def literal(self) -> Value:
        negative = self.accept("-") is not None
        token = self.advance()
        if token.kind is TokenKind.NUMBER:
            number = int(token.text) if token.text.isdigit() else float(token.text)
            return -number if negative else number
        if token.kind is TokenKind.STRING:
            return token.text
        constants = {"NULL": None, "TRUE": True, "FALSE": False}
        if token.kind is TokenKind.KEYWORD and token.text in constants:
            return constants[token.text]
        if token.kind is not TokenKind.END:
            self.index -= 1
        raise self.fail("an expression")

    def case(self) -> n.Case:
        branches = []
        while self.accept("WHEN"):
            test = self.expression()
            self.expect("THEN")
            branches.append((test, self.expression()))
        if not branches:
            raise self.fail("WHEN")
        otherwise = self.expression() if self.accept("ELSE") else None
        self.expect("END")
        return n.Case(tuple(branches), otherwise)

    def name_or_call(self) -> n.Expression:
        name = self.name()
        if self.accept("("):
            if self.accept(")"):
                return n.Call(name, ())
            if self.accept("*"):
                self.expect(")")
                return n.Call(name, (n.Star(),))
            distinct = self.accept("DISTINCT") is not None
            arguments = self.comma_list(self.expression)
            self.expect(")")
            return n.Call(name, tuple(arguments), distinct)
        if self.accept("."):
            if self.accept("*"):
                return n.Star(name)
            return n.ColumnRef(self.name("a column name"), name)
        return n.ColumnRef(name)


def parse(sql: str) -> list[n.Statement]:
    return Parser(sql).script()
