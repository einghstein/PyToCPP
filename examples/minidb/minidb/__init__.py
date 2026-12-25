"""minidb: a small SQL database that lives in memory and can be saved to one file."""
from .database import Database, Result
from .errors import DatabaseError, SqlSyntaxError

__all__ = ["Database", "DatabaseError", "Result", "SqlSyntaxError"]
__version__ = "1.0"
