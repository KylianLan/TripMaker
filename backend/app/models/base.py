from __future__ import annotations

from sqlalchemy import BigInteger, Integer, SmallInteger, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Portable types matching MariaDB UNSIGNED schema while remaining SQLite-testable
BigIntPK = BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql").with_variant(Integer(), "sqlite")
BigIntFK = BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")
IntUnsigned = Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")
SmallIntUnsigned = SmallInteger().with_variant(mysql.SMALLINT(unsigned=True), "mysql")
TinyIntUnsigned = SmallInteger().with_variant(mysql.TINYINT(unsigned=True), "mysql")
LongText = Text().with_variant(mysql.LONGTEXT(), "mysql")
