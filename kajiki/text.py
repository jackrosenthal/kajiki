"""Text template compiler.

Notable in this module are:

* TextTemplate - function building a template from text string or filename.
* _pattern - the regex used to find the beginnings of tags and expressions.
* _Scanner - scans text and generates a stream of tokens.
* _Parser - parses a stream of tokens into the internal representation (IR)
  tree.
* _Parser._parse_<tagname> - consumes the body of a tag and returns an ir.Node.
"""

import codecs
import collections
import io
import re
import shlex
import tokenize
from itertools import chain

import kajiki
from kajiki import ir

_pattern = r"""
\$(?:
    (?P<expr_escaped>\$) |      # Escape $$
    (?P<expr_named>[_a-z][_a-z0-9.]*) | # $foo.bar
    {(?P<expr_braced>) | # ${....
    (?P<expr_invalid>)
) |
^\s*%(?:
    (?P<tag_bare>[a-z]+) | # %for, %end, etc.
    (?P<tag_bare_invalid>)
)|
(?:^\s*|[ \t]*){%-(?P<tag_begin_ljust>[a-z]+)|  # {%-for, {%-end, etc.
{%(?:
    (?P<tag_begin>[a-z]+) | # {%for, {%end, etc.
    (?P<tag_begin_invalid>)
)
"""
_re_pattern = re.compile(_pattern, re.VERBOSE | re.IGNORECASE | re.MULTILINE)


def TextTemplate(  # noqa: N802
    source=None,
    filename=None,
    autoescape=False,  # noqa: FBT002
    encoding="utf-8",
    is_fragment=False,  # noqa: FBT002, ARG001
):
    """*is_fragment* is accepted and ignored, as only XML templates have a doctype to suppress."""
    assert source or filename, (  # noqa: S101
        "You must either provide a *source* argument or a *filename* argument to TextTemplate()."
    )
    if source is None:
        with codecs.open(filename, encoding=encoding) as f:
            source = f.read()
    if filename is None:
        filename = "<string>"
    assert isinstance(  # noqa: S101
        source, str
    ), f"*source* must be a unicode string, not a {type(source)}"
    scanner = _Scanner(filename, source)
    tree = _Parser(scanner, autoescape).parse()
    tree.filename = filename
    return kajiki.template.from_ir(tree)


def _diff_pos(last_pos, new_pos):
    """Compute the number of characters between line/column 2-tuples."""
    if last_pos[0] == new_pos[0]:
        return new_pos[1] - last_pos[1]
    return new_pos[1]


class _Scanner:
    def __init__(self, filename, source):
        self.filename = filename
        self.source = source
        self.lineno = 1
        self.pos = 0

    def __iter__(self):
        source = self.source
        for mo in _re_pattern.finditer(source):
            start = mo.start()
            if start > self.pos:
                yield self.text(source[self.pos : start])
                self.pos = start
            groups = mo.groupdict()
            if groups["expr_braced"] is not None:
                self.pos = mo.end()
                yield self._get_braced_expr()
            elif groups["expr_named"] is not None:
                self.pos = mo.end()
                yield self.expr(groups["expr_named"])
            elif groups["expr_escaped"] is not None:
                self.pos = mo.end()
                yield self.text("$")
            elif groups["tag_bare"] is not None:
                self.pos = mo.end()
                yield self._get_tag_bare(groups["tag_bare"])
            elif groups["tag_begin"] is not None:
                self.pos = mo.end()
                yield self._get_tag(groups["tag_begin"])
            elif groups["tag_begin_ljust"] is not None:
                self.pos = mo.end()
                yield self._get_tag(groups["tag_begin_ljust"])
            elif groups["tag_bare_invalid"] is not None:
                continue
            else:
                msg = f"Syntax error {self.filename}:{self.lineno}"
                for i, line in enumerate(self.source.splitlines(), 1):
                    msg += f"{i:3} {line}\n"
                raise SyntaxError(msg)
        if self.pos != len(source):
            yield self.text(source[self.pos :])

    def _get_pos(self):
        return self._pos

    def _set_pos(self, value):
        assert value >= getattr(self, "_pos", 0)  # noqa: S101
        self._pos = value

    pos = property(_get_pos, _set_pos)

    def text(self, text):
        self.lineno += text.count("\n")
        return _Text(self.filename, self.lineno, text)

    def expr(self, text):
        self.lineno += text.count("\n")
        return _Expr(self.filename, self.lineno, text)

    def tag(self, tagname, body):
        tag = _Tag(self.filename, self.lineno, tagname, body)
        self.lineno += tag.text.count("\n")
        return tag

    def _get_tag_bare(self, tagname):
        end = self.source.find("\n", self.pos)
        if end == -1:
            end = len(self.source)
        body = self.source[self.pos : end]
        self.lineno += 1
        self.pos = end + 1
        return self.tag(tagname, body)

    def _get_tag(self, tagname):
        end = self.source.find("%}", self.pos)
        assert end > 0  # noqa: S101
        body = self.source[self.pos : end]
        self.pos = end + 2
        if body.endswith("-"):
            body = body[:-1]
            while self.source[self.pos] in " \t":
                self.pos += 1
        return self.tag(tagname, body)

    def _get_braced_expr(self):
        braces = 0

        # We start at the brace right before the current scanner's
        # position, as we don't want Python's tokenizer to complain
        # when it sees the closing brace.  In other words, make it
        # always start and finish with balanced braces.
        src_io = io.StringIO(self.source[self.pos - 1 :])
        text_len = -1

        last_end = (1, 0)
        for token in tokenize.generate_tokens(src_io.readline):
            if token.string == "{":
                braces += 1
            if token.string == "}":
                braces -= 1

            text_len += _diff_pos(last_end, token.end)
            last_end = token.end
            if not braces:
                text = self.source[self.pos : self.pos + text_len - 1]
                self.pos += text_len
                return self.expr(text)
        return None


class _Parser:
    def __init__(self, tokenizer, autoescape=False):  # noqa: FBT002
        self.tokenizer = tokenizer
        self.functions = collections.defaultdict(list)
        self.functions["__main__()"] = []
        self.mod_py = []  # module-level python blocks
        self.iterator = iter(self.tokenizer)
        self.autoescape = autoescape
        self._in_def = False
        self._is_child = False

    def parse(self):
        body = list(self._parse_body())
        self.functions["__main__()"] = body[:-1]
        defs = [ir.DefNode(k, *v) for k, v in self.functions.items()]
        return ir.TemplateNode(self.mod_py, defs)

    def text(self, token):
        text = "".join(_unescape_newlines(token.text))
        node = ir.TextNode(text)
        node.filename = token.filename
        node.lineno = token.lineno
        return node

    def expr(self, token):
        node = ir.ExprNode(token.text, safe=not self.autoescape)
        node.filename = token.filename
        node.lineno = token.lineno
        return node

    def push_tok(self, token):
        self.iterator = chain([token], self.iterator)

    def _parse_body(self, *stoptags):
        while True:
            try:
                token = next(self.iterator)
                if isinstance(token, _Text):
                    yield self.text(token)
                elif isinstance(token, _Expr):
                    yield self.expr(token)
                elif isinstance(token, _Tag):
                    if token.tagname in stoptags:
                        yield token
                        break
                    parser = getattr(self, f"_parse_{token.tagname}")
                    yield parser(token)
                else:
                    msg = f"Parse error: {token!r} unexpected"
                    raise SyntaxError(msg)  # noqa: TRY004
            except StopIteration:
                yield None
                break

    def _parse_def(self, token):
        old_in_def, self._in_def = self._in_def, True
        body = list(self._parse_body("end"))
        self._in_def = old_in_def
        if self._in_def:
            return ir.InnerDefNode(token.body, *body[:-1])
        self.functions[token.body.strip()] = body[:-1]
        return None

    def _parse_call(self, token):
        b = token.body.find("(")
        e = token.body.find(")", b)
        assert e > b > -1  # noqa: S101
        arglist = token.body[b : e + 1]
        call = token.body[e + 1 :].strip()
        body = list(self._parse_body("end"))
        return ir.CallNode(f"$caller{arglist}", call.replace("%caller", "$caller"), *body[:-1])

    def _parse_if(self, token):
        body = list(self._parse_body("end", "else", "elif"))
        stoptok = body[-1]
        if stoptok.tagname in ("else", "elif"):
            self.push_tok(stoptok)
        return ir.IfNode(token.body, *body[:-1])

    def _parse_elif(self, token):
        """Parse as an %else whose body is an %if, so the chain shares one %end."""
        body = list(self._parse_body("end", "else", "elif"))
        stoptok = body[-1]
        branches = [ir.IfNode(token.body, *body[:-1])]
        if stoptok.tagname == "else":
            branches.append(self._parse_else(stoptok))
        elif stoptok.tagname == "elif":
            branches.append(self._parse_elif(stoptok))
        return ir.ElseNode(*branches)

    def _parse_for(self, token):
        body = list(self._parse_body("end"))
        return ir.ForNode(token.body, *body[:-1])

    def _parse_switch(self, token):
        body = list(self._parse_body("end"))
        if body and isinstance(body[0], ir.TextNode) and not body[0].text.strip():
            body.pop(0)
        return ir.SwitchNode(token.body, *body[:-1])

    def _parse_case(self, token):
        body = list(self._parse_body("case", "else", "default", "end"))
        stoptok = body[-1]
        self.push_tok(stoptok)
        return ir.CaseNode(token.body, *body[:-1])

    def _parse_else(self, token):  # noqa: ARG002
        body = list(self._parse_body("end"))
        return ir.ElseNode(*body[:-1])

    _parse_default = _parse_else

    def _parse_extends(self, token):
        parts = shlex.split(token.body)
        fn = parts[0]
        assert len(parts) == 1  # noqa: S101
        self._is_child = True
        return ir.ExtendNode(fn)

    def _parse_import(self, token):
        parts = shlex.split(token.body)
        fn = parts[0]
        if len(parts) > 1:
            assert parts[1] == "as"  # noqa: S101
            return ir.ImportNode(fn, parts[2])
        return ir.ImportNode(fn)

    def _parse_include(self, token):
        parts = shlex.split(token.body)
        fn = parts[0]
        assert len(parts) == 1  # noqa: S101
        return ir.IncludeNode(fn)

    def _parse_py(self, token):
        body = token.body.strip()
        body = [ir.TextNode(body), None] if body else list(self._parse_body("end"))
        node = ir.PythonNode(*body[:-1])
        if node.module_level:
            self.mod_py.append(node)
            return None
        return node

    def _parse_block(self, token):
        fname = "_kj_block_" + token.body.strip()
        decl = fname + "()"
        body = list(self._parse_body("end"))[:-1]
        self.functions[decl] = body
        if self._is_child:
            parent_block = "parent." + fname
            body.insert(0, ir.PythonNode(ir.TextNode(f"parent_block={parent_block}")))
            return None
        return ir.ExprNode(decl)


class _Token:
    def __init__(self, filename, lineno, text):
        self.filename = filename
        self.lineno = lineno
        self.text = text

    def __repr__(self):  # pragma no cover
        return f"<{self.__class__.__name__} {self.text!r}>"


class _Expr(_Token):
    pass


class _Text(_Token):
    pass


class _Tag(_Token):
    def __init__(self, filename, lineno, tagname, body):
        self.tagname = tagname
        self.body = body
        text = tagname + " " + body
        super().__init__(filename, lineno, text)


def _unescape_newlines(text):
    i = 0
    while i < len(text):
        if text[i] == "\\":
            if text[i + 1] != "\n":
                yield text[i + 1]
            i += 2
        else:
            yield text[i]
            i += 1
