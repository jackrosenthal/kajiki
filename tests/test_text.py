import os
from unittest import TestCase

import pytest

from kajiki import FileLoader, MockLoader, TextTemplate


class TestBasic(TestCase):
    def test_auto_escape(self):
        tpl = TextTemplate(source="${'<h1>'}", autoescape=True)
        rsp = tpl().render()
        assert rsp == "&lt;h1&gt;", rsp

    def test_auto_escape_disable(self):
        tpl = TextTemplate(source="${literal('<h1>')}")
        rsp = tpl().render()
        assert rsp == "<h1>", rsp
        tpl = TextTemplate(source="${'<h1>'}", autoescape=False)
        rsp = tpl().render()
        assert rsp == "<h1>", rsp

    def test_expr_brace(self):
        tpl = TextTemplate(source="Hello, ${name}\n")
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "Hello, Rick\n", rsp

    def test_expr_none(self):
        tpl = TextTemplate(source="Hello, ${name}\n")
        rsp = tpl({"name": None}).render()
        assert rsp == "Hello, \n", rsp

    def test_expr_brace_complex(self):
        tpl = TextTemplate(source="Hello, ${{'name':name}['name']}\n")
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "Hello, Rick\n", rsp

    def test_expr_name(self):
        tpl = TextTemplate(source="Hello, $name\n")
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "Hello, Rick\n", rsp
        tpl = TextTemplate(source="Hello, $obj.name\n")

        class Empty:
            pass

        Empty.name = "Rick"
        rsp = tpl({"obj": Empty}).render()
        assert rsp == "Hello, Rick\n", rsp

    def test_expr_multiline(self):
        tpl = TextTemplate(
            source="""Hello, ${{'name': 'Rick',
                                               'age': 26}['name']}"""
        )
        rsp = tpl().render()
        assert rsp == "Hello, Rick", (rsp, "Hello, Rick")


class TestIf(TestCase):
    def test_elif(self):
        tpl = TextTemplate(source="{%if i == 1%}One{%elif i == 2%}Two{%elif i == 3%}Three{%else%}Many{%end%}")
        rsp = [tpl({"i": i}).render() for i in range(1, 5)]
        assert rsp == ["One", "Two", "Three", "Many"], rsp

    def test_elif_without_else(self):
        tpl = TextTemplate(source="{%if i == 1%}One{%elif i == 2%}Two{%end%}.")
        rsp = [tpl({"i": i}).render() for i in range(1, 4)]
        assert rsp == ["One.", "Two.", "."], rsp

    def test_elif_short(self):
        tpl = TextTemplate(
            """%for i in range(3)
%if i == 0
zero
%elif i == 1
one
%else
other
%end
%end
"""
        )
        rsp = tpl().render()
        assert rsp == "zero\none\nother\n", rsp


class TestSwitch(TestCase):
    def test_switch(self):
        tpl = TextTemplate(
            """%for i in range(2)
$i is {%switch i % 2 %}{%case 0%}even\n{%else%}odd\n{%end%}\\
%end"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "0 is even\n1 is odd\n", rsp

    def test_default(self):
        tpl = TextTemplate(
            """{%switch i%}
    {%case 0%}zero{%case 1%}one{%default%}other{%end%}{%end%}"""
        )
        rsp = [tpl({"i": i}).render() for i in range(3)]
        assert rsp == ["zero", "one", "other"], rsp

    def test_ljust(self):
        tpl = TextTemplate(
            """     %for i in range(2)
$i is {%switch i % 2 %}{%case 0%}even\n{%else%}odd\n{%end%}\\
%end"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "0 is even\n1 is odd\n", rsp
        tpl = TextTemplate(
            """     {%-for i in range(2)%}\\
$i is {%switch i % 2 %}{%case 0%}even{%else%}odd{%end%}
    {%-end%}"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "0 is even\n1 is odd\n", rsp

    def test_ljust_midline(self):
        tpl = TextTemplate("A{%-if True%}B{%end%} \t{%-if True%}C{%end%}\n")
        rsp = tpl().render()
        assert rsp == "ABC\n", rsp

    def test_rstrip(self):
        tpl = TextTemplate(
            """     %for i in range(2)
$i is {%switch i % 2 %}{%case 0-%}    even\n{%else%}odd\n{%end%}\\
%end"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "0 is even\n1 is odd\n", rsp


class TestFunction(TestCase):
    def test_function(self):
        tpl = TextTemplate(
            """%def evenness(n)
{%if n % 2 == 0 %}even{%else%}odd{%end%}\\
%end
%for i in range(2)
$i is ${evenness(i)}
%end
"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "0 is even\n1 is odd\n", rsp


class TestCall(TestCase):
    def test_call(self):
        tpl = TextTemplate(
            """%def quote(caller, speaker)
    %for i in range(2)
Quoth $speaker, "${caller(i)}."
    %end
%end
%call(n) quote(%caller ,'the raven')
Nevermore $n\\
%end"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == 'Quoth the raven, "Nevermore 0."\nQuoth the raven, "Nevermore 1."\n', rsp


class TestImport(TestCase):
    def test_import_simple(self):
        lib = TextTemplate(
            """%def evenness(n)
%if n % 2 == 0
even\\
%else
odd\\
%end
%end
%def half_evenness(n)
 half of $n is ${evenness(n/2)}\\
%end"""
        )
        tpl = TextTemplate(
            """%import "lib.txt" as simple_function
%for i in range(4)
$i is ${simple_function.evenness(i)}${simple_function.half_evenness(i)}
%end"""
        )
        loader = MockLoader({"lib.txt": lib, "tpl.txt": tpl})
        tpl = loader.import_("tpl.txt")
        rsp = tpl({"name": "Rick"}).render()
        assert (
            rsp == "0 is even half of 0 is even\n"
            "1 is odd half of 1 is odd\n"
            "2 is even half of 2 is odd\n"
            "3 is odd half of 3 is odd\n"
        ), rsp

    def test_import_auto(self):
        lib = TextTemplate(
            """%def evenness(n)
%if n % 2 == 0
even\\
%else
odd\\
%end
%end
%def half_evenness(n)
 half of $n is ${evenness(n/2)}\\
%end"""
        )
        tpl = TextTemplate(
            """%import "lib.txt"
%for i in range(4)
$i is ${lib.evenness(i)}${lib.half_evenness(i)}
%end"""
        )
        loader = MockLoader({"lib.txt": lib, "tpl.txt": tpl})
        tpl = loader.import_("tpl.txt")
        rsp = tpl({"name": "Rick"}).render()
        assert (
            rsp == "0 is even half of 0 is even\n"
            "1 is odd half of 1 is odd\n"
            "2 is even half of 2 is odd\n"
            "3 is odd half of 3 is odd\n"
        ), rsp

    def test_include(self):
        loader = MockLoader(
            {
                "hdr.txt": TextTemplate("# header\n"),
                "tpl.txt": TextTemplate(
                    """a
%include "hdr.txt"
b
"""
                ),
            }
        )
        tpl = loader.import_("tpl.txt")
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "a\n# header\nb\n", rsp


def test_include_and_import_with_file_loader(tmp_path):
    (tmp_path / "hdr.txt").write_text("# header\n")
    (tmp_path / "lib.txt").write_text(
        """%def greet(name)
hello, $name\\
%end
"""
    )
    (tmp_path / "tpl.txt").write_text(
        """%import "lib.txt" as lib
%include "hdr.txt"
${lib.greet("world")}
"""
    )

    tpl = FileLoader(str(tmp_path)).import_("tpl.txt")

    assert tpl({}).render() == "# header\nhello, world\n"


class TestExtends(TestCase):
    def test_basic(self):
        parent = TextTemplate(
            """
%def header()
# Header name=$name
%end
%def footer()
# Footer
%end
%def body()
## Parent Body
id() = ${id()}
local.id() = ${local.id()}
self.id() = ${self.id()}
child.id() = ${child.id()}
%end
%def id()
parent\\
%end
${header()}${body()}${footer()}"""
        )
        mid = TextTemplate(
            """%extends "parent.txt"
%def id()
mid\\
%end
"""
        )
        child = TextTemplate(
            """%extends "mid.txt"
%def id()
child\\
%end
%def body()
## Child Body
${parent.body()}\\
%end
"""
        )
        loader = MockLoader({"parent.txt": parent, "mid.txt": mid, "child.txt": child})
        tpl = loader.import_("child.txt")
        rsp = tpl({"name": "Rick"}).render()
        assert (
            rsp == "# Header name=Rick\n"
            "## Child Body\n"
            "## Parent Body\n"
            "id() = child\n"
            "local.id() = parent\n"
            "self.id() = child\n"
            "child.id() = mid\n"
            "# Footer\n"
        ), rsp

    def test_dynamic(self):
        loader = MockLoader(
            {
                "parent0.txt": TextTemplate("Parent 0"),
                "parent1.txt": TextTemplate("Parent 1"),
                "child.txt": TextTemplate(
                    """%if p == 0
%extends "parent0.txt"
%else
%extends "parent1.txt"
%end
"""
                ),
            }
        )
        tpl = loader.import_("child.txt")
        rsp = tpl({"p": 0}).render()
        assert rsp == "Parent 0", rsp
        rsp = tpl({"p": 1}).render()
        assert rsp == "Parent 1", rsp

    def test_block(self):
        loader = MockLoader(
            {
                "parent.txt": TextTemplate(
                    """%def greet(name)
Hello, $name!\\
%end
%def sign(name)
Sincerely,
$name\\
%end
${greet(to)}

%block body
It was good seeing you last Friday.  Thanks for the gift!
%end

${sign(from_)}
"""
                ),
                "child.txt": TextTemplate(
                    """%extends "parent.txt"
%def greet(name)
Dear $name:\\
%end
%block body
${parent_block()}\\

And don't forget you owe me money!
%end
"""
                ),
            }
        )
        child = loader.import_("child.txt")
        rsp = child({"to": "Mark", "from_": "Rick"}).render()
        assert (
            rsp
            == """Dear Mark:
It was good seeing you last Friday.  Thanks for the gift!

And don't forget you owe me money!

Sincerely,
Rick
"""
        ), rsp


class TestClosure(TestCase):
    def test(self):
        tpl = TextTemplate(
            """%def add(x)
%def inner(y)
${x+y}\\
%end
${inner(x*2)}\\
%end
${add(5)}
"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "15\n", rsp


class TestPython(TestCase):
    def test_basic(self):
        tpl = TextTemplate(
            """%py
import os
%end
${os.path.join('a','b','c')}"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "a/b/c"

    def test_indent(self):
        tpl = TextTemplate(
            """%py
    import os
    import re
%end
${os.path.join('a','b','c')}"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "a/b/c"

    def test_short(self):
        tpl = TextTemplate(
            """%py import os
${os.path.join('a','b','c')}"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "a/b/c"

    def test_mod(self):
        tpl = TextTemplate(
            """%py% import os
%def test()
${os.path.join('a','b','c')}\\
%end
${test()}"""
        )
        rsp = tpl({"name": "Rick"}).render()
        assert rsp == "a/b/c"


class TestDebug(TestCase):
    def test_debug(self):
        loader = FileLoader(path=os.path.join(os.path.dirname(__file__), "data"))
        tpl = loader.import_("debug.txt")

        with pytest.raises(ValueError, match="Test error") as exc_info:
            tpl().render()

        # Verify we have stack trace entries in the template
        for tb_entry in exc_info.traceback:
            if tb_entry.path.name == "debug.txt":
                break
        else:
            pytest.fail("Stacktrace is all python")
