==============
Kajiki Runtime
==============

.. module:: kajiki
    :synopsis: Kajiki Runtime APIs

It's sometimes good to have a mental model of the Python code that Kajiki
creates in order to generate your templates.  This document uses several
examples taken from the text templating language to illustrate the semantics of
Kajiki templates.  If in doubt, you can always view the Python text generated for
a template by examining the py_text attribute of the generated Template class.

.. automethod:: kajiki.xml_template.XMLTemplate

.. autoclass:: kajiki.ir.TemplateNode
    :members:

.. automethod:: kajiki.template.Template

.. autoclass:: kajiki.template._Template
    :members:

.. autoclass:: kajiki.xml_template._Compiler
    :members:

.. autoclass:: kajiki.xml_template._Parser
    :members:

.. autoclass:: kajiki.xml_template._DomTransformer
    :members:

Basic Expressions
=========================

Let's start with a hello world template:

.. code-block:: none

    Hello, World!

This converts to the equivalent Python::

    class template:
        @kajiki.expose
        def __main__():
            yield 'Hello, World!\n'
    template = kajiki.Template(template)

Slightly more verbose "hello_name.txt":

.. code-block:: none

    Hello, $name!

This converts to the equivalent Python::

    class template:
        @kajiki.expose
        def __main__():
            yield 'Hello, '
            yield name
            yield '!\n'
    template = kajiki.Template(template)

By default, the $-syntax picks up any identifiers following it, as well as any
periods.  If you want something more explicit, use the extended expression form
as in "hello_arithmetic.txt":

.. code-block:: none

    Hello, 2 + 2 is ${2+2}!

This converts to::

    class template:
        @kajiki.expose
        def __main__():
            yield 'Hello, 2 + 2 is '
            yield 2+2
            yield '!\n'
    template = kajiki.Template(template)

If you wish to include a literal $, simply prefix it with a backslash.

Control Flow
============

Kajiki provides several tags that affect the rendering of a template.  The
following template "control_flow.txt" illustrates:

.. code-block:: none

    A{%for i in range(5)%}
        {%if i < 2%}Low{%elif i < 4%}Mid{%else%}High{%end%}$i
        {%switch i % 2%}
            {%case 0%}
                even
            {%default%}
                odd
            {%end%}{%end%}{%end%}

This yields the following Python::

    class template:
        @kajiki.expose
        def __main__():
            yield 'A'
            for i in range(5):
                yield '\n    '
                if i < 2:
                    yield 'Low'
                else:
                    if i < 4:
                        yield 'Mid'
                    else:
                        yield 'High'
                yield i
                yield '\n    '
                local.__kj__.push_switch(i % 2)
                if False: pass
                elif local.__kj__.case(0):
                    yield '\n            even\n        '
                else:
                    yield '\n            odd\n        '
                local.__kj__.pop_switch()
            yield '\n'
    template = kajiki.Template(template)

Whitespace between ``{%switch%}`` and its first ``{%case%}`` is always
stripped.  The template generates the following text:

.. code-block:: none

    A
        Low0

                even

        Low1

                odd

        Mid2

                even

        Mid3

                odd

        High4

                even

If you want to strip whitespace before or after a tag, just replace
``{%`` with ``{%-`` (for stripping leading whitespace) or ``%}`` with
``-%}`` (for stripping trailing whitespace).  If you would like to remove
newlines, just end a line with a backslash.  Text on a line of its own keeps
its indentation.  Here is the equivalent template with whitespace removed,
"control_flow_ws.txt":

.. code-block:: none

    A{%-for i in range(5) -%}\
        {%-if i < 2%}Low{%elif i < 4%}Mid{%else%}High{%end%}$i
        {%-switch i % 2%}\
            {%-case 0%}even
            {%-default%}odd
            {%-end%}\
        {%-end%}\
    {%-end%}\

This would generate the following Python::

    @kajiki.expose
    def __call__():
        yield 'A'
        for i in range(10):
            if i < 2:
                yield 'Low'
            elif i < 4:
                yield 'Mid'
            else:
                yield 'High'
            yield i
            yield '\n'
            local.__kj__.push_switch(i % 2)
            if local.__kj__.case(0):
                yield 'even\n'
            else:
                yield 'odd\n'
            local.__kj__.pop_switch()

Which would generate the following text:

.. code-block:: none

    ALow0
    even
    Low1
    odd
    Mid2
    even
    Mid3
    odd
    High4
    even

which is probably closer to what you wanted.  There is also a shorthand syntax
that allows for line-oriented control flow as seen in
"control_flow_ws_short.txt":

.. code-block:: none

    A\
    %for i in range(5)
        %if i < 2
    Low\
        %elif i < 4
    Mid\
        %else
    High\
        {%-end%}$i
        %switch i % 2
            %case 0
    even
            %default
    odd
            %end
        %end
    %end

This syntax yields exactly the same results as "control_flow_ws.txt" above.
Lines with a ``%`` directive produce no output, but the text lines between them
keep their indentation.

Python Blocks
==============

You can insert literal Python code into your template using the following syntax
in "simple_py_block.txt":

.. code-block:: none

    {%py%}\
        yield 'Prefix'
    {%end%}\
    Body

or alternatively:

.. code-block:: none

    %py
        yield 'Prefix'
    %end
    Body

or even more succinctly:

.. code-block:: none

    %py yield 'Prefix'
    Body

all of which will generate the following Python::

    class template:
        @kajiki.expose
        def __main__():
            yield 'Prefix'
            yield 'Body\n'
    template = kajiki.Template(template)

Note in particular that the Python block can have any indentation, as long as it
 is consistent (the amount of leading whitespace in the first non-empty line of
 the block is stripped from all lines within the block).  You can insert
 module-level Python (imports, etc.) by using the %py% directive (or {%py%%}) as in
 "module_py_block.txt":

.. code-block:: none

    %py% import sys
    %py% import re
    Hello
    %py% import os

This yields the following Python::

    import sys
    import re
    import os
    class template:
        @kajiki.expose
        def __main__():
            yield 'Hello\n'
    template = kajiki.Template(template)

Functions and Imports
====================================

Kajiki provides for code reuse via the %def and %import directives.  First, let's
see %def in action in "simple_function.txt":

.. code-block:: none

    %def evenness(n)
        %if n % 2 == 0
            even\
        %else
            odd\
        %end
    %end
    %for i in range(5)
    $i is ${evenness(i)}
    %end

This compiles to the following Python::

    class template:
        @kajiki.expose
        def __main__():
            for i in range(5):
                yield i
                yield ' is '
                yield evenness(i)
                yield '\n'
        @kajiki.expose
        def evenness(n):
            if n % 2 == 0:
                yield '        even'
            else:
                yield '        odd'
    template = kajiki.Template(template)

The %import directive allows you to package up your functions for reuse in
another template file (or even in a Python package).  For instance, consider the
following file "import_test.txt":

.. code-block:: none

    %import "simple_function.txt" as simple_function
    %for i in range(5)
    $i is ${simple_function.evenness(i)}
    %end

This would then compile to the following Python::

    class template:
        @kajiki.expose
        def __main__():
            simple_function = local.__kj__.import_('simple_function.txt', 'simple_function', self.__globals__)
            for i in range(5):
                yield i
                yield ' is '
                yield simple_function.evenness(i)
                yield '\n'
    template = kajiki.Template(template)

Note that when using the %import directive, any "body" in the imported template
is ignored and only functions are imported.  If you actually wanted to insert the
body of the imported template, you would simply call the imported template as a
function itself (e.g. ${simple_function()}).

Sometimes it is convenient to pass the contents of a tag to a function.  In this
case, you can use the %call directive as shown in "call.txt":

.. code-block:: none

    %def quote(caller, speaker)
        %for i in range(5)
    Quoth $speaker, "${caller(i)}."
        %end
    %end
    %call(n) quote(%caller, 'the raven')
    Nevermore $n\
    %end

This results in the following Python::

    class template:
        @kajiki.expose
        def __main__():
            @__kj__.flattener.decorate
            def _kj_(n):
                yield 'Nevermore '
                yield n
                yield ''
            yield quote(_kj_, 'the raven')
        @kajiki.expose
        def quote(caller, speaker):
            for i in range(5):
                yield 'Quoth '
                yield speaker
                yield ', "'
                yield caller(i)
                yield '."\n'
    template = kajiki.Template(template)

Which in turn yields the following output:

.. code-block:: none

    Quoth the raven, "Nevermore 0."
    Quoth the raven, "Nevermore 1."
    Quoth the raven, "Nevermore 2."
    Quoth the raven, "Nevermore 3."
    Quoth the raven, "Nevermore 4."

Includes
===============

Sometimes you just want to pull the text of another template into your template
verbatim.  For this, you use the %include directive as in "include_example.txt":

.. code-block:: none

    This is my story:
    %include "call.txt"
    Isn't it good?

which yields the following Python::

    class template:
        @kajiki.expose
        def __main__():
            yield 'This is my story:\n'
            yield local.__kj__.import_('call.txt', None, self.__globals__).__main__()
            yield "Isn't it good?\n"
    template = kajiki.Template(template)

Which of course yields:

.. code-block:: none

    This is my story:
    Quoth the raven, "Nevermore 0."
    Quoth the raven, "Nevermore 1."
    Quoth the raven, "Nevermore 2."
    Quoth the raven, "Nevermore 3."
    Quoth the raven, "Nevermore 4."
    Isn't it good?

Inheritance
==============

Kajiki supports a concept of inheritance whereby child templates can extend
parent templates, replacing their methods and "blocks" (to be defined below).
For instance, consider the following template "parent.txt":

.. code-block:: none

    %def greet(name)
    Hello, $name!\
    %end
    %def sign(name)
    Sincerely,
    $name\
    %end
    ${greet(to)}

    %block body
    It was good seeing you last Friday.  Thanks for the gift!
    %end

    ${sign(sender)}

This would generate the following Python::

    class template:
        @kajiki.expose
        def __main__():
            yield greet(to)
            yield '\n'
            yield self.__kj__.escape(_kj_block_body())
            yield '\n'
            yield sign(sender)
            yield '\n'
        @kajiki.expose
        def greet(name):
            yield 'Hello, '
            yield name
            yield '!'
        @kajiki.expose
        def sign(name):
            yield 'Sincerely,\n'
            yield name
            yield ''
        @kajiki.expose
        def _kj_block_body():
            yield 'It was good seeing you last Friday.  Thanks for the gift!\n'
    template = kajiki.Template(template)

Here is the corresponding "child.txt":

.. code-block:: none

    %extends "parent.txt"
    %def greet(name)
    Dear $name:\
    %end
    %block body
    ${parent_block()}\

    And don't forget you owe me money!
    %end

This would then yield the following Python::

    class template:
        @kajiki.expose
        def __main__():
            yield local.__kj__.extend('parent.txt').__main__()
        @kajiki.expose
        def greet(name):
            yield 'Dear '
            yield name
            yield ':'
        @kajiki.expose
        def _kj_block_body():
            parent_block=parent._kj_block_body
            yield parent_block()
            yield "\nAnd don't forget you owe me money!\n"
    template = kajiki.Template(template)

The final text would be (assuming context had to='Mark' and sender='Rick'):

.. code-block:: none

    Dear Mark:
    It was good seeing you last Friday.  Thanks for the gift!

    And don't forget you owe me money!

    Sincerely,
    Rick
