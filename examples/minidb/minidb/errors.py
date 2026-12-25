"""Everything that can go wrong."""


class DatabaseError(Exception):
    """Base class of every error raised by minidb."""


class SqlSyntaxError(DatabaseError):
    """The SQL text could not be read; knows the place."""

    def __init__(self, message: str, sql: str, position: int):
        super().__init__(message)
        self.message = message
        self.sql = sql
        self.position = position

    @property
    def line(self) -> int:
        return self.sql.count("\n", 0, self.position) + 1

    @property
    def column(self) -> int:
        return self.position - self.sql.rfind("\n", 0, self.position)

    def __str__(self) -> str:
        lines = self.sql.split("\n")
        return (f"{self.message} at line {self.line}, column {self.column}\n"
                f"    {lines[self.line - 1]}\n"
                f"    {'^':>{self.column}}")


class SchemaError(DatabaseError):
    """A table, column or index does not exist, or exists already."""


class ConstraintError(DatabaseError):
    def __init__(self, table: str, column: str, problem: str):
        super().__init__(f"{table}.{column}: {problem}")
        self.table = table
        self.column = column


class TypeMismatchError(DatabaseError, TypeError):
    """An operation got a value of the wrong type."""


class TransactionError(DatabaseError):
    pass


class CorruptFileError(DatabaseError):
    pass
