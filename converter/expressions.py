"""Tokenizer, syntax tree and recursive-descent parser for the Informatica expression language.

Operator precedence, lowest first (PowerCenter 10.5 Transformation Language Reference,
"Operator Precedence"; equal precedence evaluates left to right):

    OR
    AND
    =  <>  !=  ^=
    <  <=  >  >=
    ||
    +  -
    *  /  %
    unary +  -  NOT

Unlike SQL, NOT binds tighter than comparisons: NOT A = B means (NOT A) = B.

The parser only checks syntax. Which functions exist and what they mean is decided by
the translator.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from converter.report import Unsupported


class ExpressionError(Unsupported):
    """The expression cannot be parsed."""


@dataclass(frozen=True)
class Number:
    text: str


@dataclass(frozen=True)
class String:
    value: str


@dataclass(frozen=True)
class Null:
    pass


@dataclass(frozen=True)
class Name:
    name: str


@dataclass(frozen=True)
class Param:
    name: str


@dataclass(frozen=True)
class Star:
    """The `*` of COUNT(*)."""


@dataclass(frozen=True)
class Unary:
    op: str
    operand: Node


@dataclass(frozen=True)
class Binary:
    op: str
    left: Node
    right: Node


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[Node, ...]


Node = Number | String | Null | Name | Param | Star | Unary | Binary | Call

_TOKEN = re.compile(
    r"""
    (?P<space>\s+|--[^\r\n]*|//[^\r\n]*)
  | (?P<num>\d+(?:\.\d*)?|\.\d+)
  | (?P<str>'[^']*')
  | (?P<param>\$\$[A-Za-z0-9_]+)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>\|\||<>|!=|\^=|<=|>=|[=<>+\-*/%(),])
    """,
    re.VERBOSE,
)
_LEVELS = [
    {"=", "<>", "!=", "^="},
    {"<", "<=", ">", ">="},
    {"||"},
    {"+", "-"},
    {"*", "/", "%"},
]


@dataclass(frozen=True)
class _Token:
    kind: str
    text: str
    pos: int


def _tokenize(text: str) -> list[_Token]:
    tokens: list[_Token] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m is None:
            if text[pos] == "'":
                raise ExpressionError(f"unterminated string at position {pos}")
            raise ExpressionError(f"unexpected character {text[pos]!r} at position {pos}")
        if m.lastgroup != "space":
            kind = m.lastgroup
            if kind == "name" and m.group().upper() in ("AND", "OR", "NOT", "NULL"):
                kind = "keyword"
            tokens.append(_Token(kind, m.group(), pos))
        pos = m.end()
    tokens.append(_Token("end", "", pos))
    return tokens


def parse_expression(text: str) -> Node:
    """Parse one expression; raise ExpressionError on any syntax problem."""
    if not text.strip():
        raise ExpressionError("empty expression")
    parser = _Parser(_tokenize(text))
    node = parser.expression()
    if parser.peek().kind != "end":
        token = parser.peek()
        raise ExpressionError(f"unexpected {token.text!r} at position {token.pos}")
    return node


class _Parser:
    def __init__(self, tokens: list[_Token]) -> None:
        self.tokens = tokens
        self.i = 0

    def peek(self) -> _Token:
        return self.tokens[self.i]

    def take(self) -> _Token:
        token = self.tokens[self.i]
        self.i += 1
        return token

    def at_keyword(self, word: str) -> bool:
        token = self.peek()
        return token.kind == "keyword" and token.text.upper() == word

    def at_op(self, ops: set[str] | str) -> bool:
        token = self.peek()
        return token.kind == "op" and token.text in ops

    def expect(self, op: str) -> None:
        if not self.at_op(op):
            token = self.peek()
            found = "end of expression" if token.kind == "end" else repr(token.text)
            raise ExpressionError(f"expected {op!r} at position {token.pos}, found {found}")
        self.take()

    def expression(self) -> Node:
        return self.logical("OR")

    def logical(self, word: str) -> Node:
        lower = (lambda: self.logical("AND")) if word == "OR" else (lambda: self.binary(0))
        node = lower()
        while self.at_keyword(word):
            self.take()
            node = Binary(word, node, lower())
        return node

    def binary(self, level: int) -> Node:
        if level == len(_LEVELS):
            return self.unary()
        node = self.binary(level + 1)
        while self.at_op(_LEVELS[level]):
            op = self.take().text
            op = "<>" if op in ("!=", "^=") else op
            node = Binary(op, node, self.binary(level + 1))
        return node

    def unary(self) -> Node:
        if self.at_op({"+", "-"}):
            return Unary(self.take().text, self.unary())
        if self.at_keyword("NOT"):
            self.take()
            return Unary("NOT", self.unary())
        return self.primary()

    def primary(self) -> Node:
        token = self.take()
        if token.kind == "num":
            return Number(token.text)
        if token.kind == "str":
            return String(token.text[1:-1])
        if token.kind == "param":
            return Param(token.text)
        if token.kind == "keyword" and token.text.upper() == "NULL":
            return Null()
        if token.kind == "name":
            if self.at_op("("):
                return Call(token.text.upper(), self.arguments())
            return Name(token.text)
        if token.kind == "op" and token.text == "(":
            node = self.expression()
            self.expect(")")
            return node
        if token.kind == "end":
            raise ExpressionError("unexpected end of expression")
        raise ExpressionError(f"unexpected {token.text!r} at position {token.pos}")

    def arguments(self) -> tuple[Node, ...]:
        self.expect("(")
        if self.at_op(")"):
            self.take()
            return ()
        if self.at_op("*") and self.tokens[self.i + 1].text == ")":
            self.take()
            self.take()
            return (Star(),)
        args = [self.expression()]
        while self.at_op(","):
            self.take()
            args.append(self.expression())
        self.expect(")")
        return tuple(args)
