"""Runs a small part of redscript in Python, so tests exercise the shipped text and not a copy of it.

Translates classes, functions and @addMethod methods made of: let, assignment, if/else, for-in, return, calls. Anything it does not
know stops the test (SyntaxError or NameError), it never guesses. Only the compiler says whether the script is valid redscript."""
import re

HEAD = re.compile(r"^(?:@addMethod\((\w+)\) )?((?:(?:public|private|protected|static|final|cb) )*)func (\w+)\((.*)\) -> (.+?)( = .*;| \{)$")


def expression(e):
    parts = re.split(r'(n?"(?:[^"\\]|\\.)*")', e)
    for i in range(0, len(parts), 2):
        p = parts[i]
        p = re.sub(r"\bthis\b", "self", p)
        p = re.sub(r"\bnew (\w+)\(", r"\1(", p)
        p = re.sub(r"\btrue\b", "True", p).replace("&&", " and ").replace("||", " or ")
        p = re.sub(r"\bfalse\b", "False", p)
        p = re.sub(r"\bnull\b", "None", p)
        p = re.sub(r"!(?!=)", " not ", p)
        parts[i] = p
    for i in range(1, len(parts), 2):
        parts[i] = parts[i].lstrip("n")
    return re.sub(r'^([^"]+) as (\w+)$', r"cast(\1, \2)", "".join(parts).strip())


def args(a):
    return [x.split(":")[0].replace("opt ", "").strip() for x in re.split(r",(?![^<(]*[>)])", a) if x.strip()]


def default(t):
    return "[]" if t.startswith("array<") else {"Bool": "False", "Int32": "0", "Float": "0.0", "String": "''", "Vector2": "Vector2()"}.get(t, "None")


def translate(text):
    """Python source of every class, function and @addMethod in the text; other annotated code is skipped."""
    lines, out, depth, skip, cls, fields = [], [], 0, None, None, []
    for l in text.splitlines():
        l = re.sub(r"(^|\s)//.*$", "", l).strip()
        bare = lambda x: re.sub(r'"(?:[^"\\]|\\.)*"', "", x)
        if l and lines and bare(lines[-1]).count("(") > bare(lines[-1]).count(")"):        # a call over several lines
            lines[-1] += " " + l
        elif l:
            lines.append(l)
    lines = "\n".join(lines).replace(")\nprivate func", ") private func").replace(")\nprotected cb", ") protected cb").replace(")\npublic func", ") public func")
    lines = re.sub(r"\[\n[^\]]*\]", lambda m: m[0].replace("\n", " "), lines).splitlines()        # a list over several lines
    base = 0
    for l in lines:
        if skip is not None:
            skip += l.count("{") - l.count("}")
            skip = None if skip <= 0 and "}" in l else skip
            continue
        pad = "    " * depth
        if l.startswith(("@wrapMethod", "@addField")):
            skip = l.count("{") - l.count("}") if l.startswith("@wrap") else None
            continue
        m = HEAD.match(l)
        if m:
            owner, _, name, a, _, end = m.groups()
            static = " static " in " " + m[2]
            a = args(a)
            if cls and not static or owner:
                a = ["self", *a]
            if static:
                out.append(pad + "@staticmethod")
            out.append(f"{pad}def {name}({', '.join(a)}):")
            if end.startswith(" ="):
                out.append(f"{pad}    return {expression(end[3:-1])}")
            else:
                out.append(f"{pad}    pass")
                depth += 1
            if owner:
                out.append(f"#METHOD {name}")
            continue
        if m := re.match(r"^public class (\w+) extends \w+ \{$", l):
            cls, base, fields = m[1], depth, []
            out += [f"{pad}class {cls}:", f"{pad}    def __init__(self):", f"{pad}        pass"]
            depth += 1
            continue
        if cls and depth == base + 1 and (m := re.match(r"^public let (\w+): (.+);$", l)):
            out.append(f"{pad}    self.{m[1]} = {default(m[2])}")
            continue
        if l == "}":
            depth -= 1
            if cls and depth == base:
                cls = None
            continue
        if l in ("} else {",):
            out.append("    " * (depth - 1) + "else:")
            continue
        if m := re.match(r"^if (.*) \{$", l):
            out.append(f"{pad}if {expression(m[1])}:")
        elif m := re.match(r"^for (\w+) in (.*) \{$", l):
            out.append(f"{pad}for {m[1]} in {expression(m[2])}:")
        elif m := re.match(r"^let (\w+): ([^=]+?)(?: = (.*))?;$", l):
            out.append(f"{pad}{m[1]} = {expression(m[3]) if m[3] else default(m[2])}")
            continue
        elif m := re.match(r"^return(?: (.*))?;$", l):
            out.append(f"{pad}return {expression(m[1] or 'null')}")
            continue
        elif m := re.match(r"^([\w.]+) (\+=|=) (.*);$", l):
            out.append(f"{pad}{expression(m[1])} {m[2]} {expression(m[3])}")
            continue
        elif re.match(r"^[\w.]+\(.*\);$", l):
            out.append(pad + expression(l[:-1]))
            continue
        elif l.startswith(("@addField", "public let", "private let")):
            continue
        else:
            raise SyntaxError("reds.py does not know: " + l)
        depth += 1
    if depth:
        raise SyntaxError("reds.py: braces do not match")
    return "\n".join(out)


def load(text, world):
    """{name: function or class} of the script, seeing the names in world. Methods are plain functions with self first."""
    space = dict(world)
    exec(compile(translate(text), "redscript", "exec"), space)
    return space
