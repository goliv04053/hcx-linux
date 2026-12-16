"""Headless tests for the HyperTalk interpreter."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hcx.hthost import HostMixin  # noqa: E402
from hcx.model import Stack, Layer, Part, Content  # noqa: E402
from hcx import hypertalk as ht  # noqa: E402


class TestHost(HostMixin):
    def __init__(self, st, source=None):
        self.stack = st
        self.index = 0
        self.history = []
        self.source = source
        self.encoding = "auto"
        self.answers = []
        self.init_host()

    @property
    def card(self):
        return self.stack.cards[self.index] if self.stack.cards else None

    def bg_of(self, card):
        return next((b for b in self.stack.backgrounds if card and b.id == card.bg_id), None)

    def go_index(self, index, effect=None):
        if index != self.index:
            self.history.append(self.index)
        self.index = index
        self.dispatch("openCard")

    def go_back(self, effect=None):
        if self.history:
            self.index = self.history.pop()

    def show_stack_now(self, st, go_first=True):
        self.stack = st
        self.index = 0
        self.dispatch("openStack")

    def answer(self, text, buttons):
        self.answers.append(text)
        return buttons[0]


def make_stack():
    st = Stack()
    st.name = "Test"
    bg = Layer("background")
    bg.id = 2
    st.backgrounds.append(bg)
    f = Part("field")
    f.id = 1
    f.name = "notes"
    bg.parts.append(f)
    for i in range(3):
        c = Layer("card")
        c.id = 100 + i
        c.bg_id = 2
        c.name = "c%d" % (i + 1)
        st.cards.append(c)
        c.bg_contents[1] = Content("text of card %d" % (i + 1))
    b = Part("button")
    b.id = 1
    b.name = "Go"
    st.cards[0].parts.append(b)
    return st, b


def run(host, script, call="test", params=()):
    host.stack.script = script
    ht.Script._cache.clear()
    host.dispatch(call, None, params)
    return host.interp.globals


FAILS = 0


def check(name, got, want):
    global FAILS
    ok = got == want
    if not ok:
        FAILS += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  got %r want %r" % (got, want)))


def main():
    st, btn = make_stack()
    h = TestHost(st)
    g = run(h, '''
on test
  global r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, r13, r14, r15
  put 2 + 3 * 4 into r1
  put "a,b,c" into x
  put item 2 of x into r2
  put the number of items of x into r3
  repeat with i = 1 to 5
    add i to s
  end repeat
  put s into r4
  if r4 > 10 then
    put "big" into r5
  else
    put "small" into r5
  end if
  put fact(5) into r6
  put word 2 to 3 of "the quick brown fox" into r7
  put field "notes" into r8
  put "X" into char 1 of field "notes"
  put line 1 of field 1 into r9
  put (2^3) & " " & 7 div 2 & " " & 7 mod 3 into r10
  put the length of "hello" into r11
  put offset("lo", "hello") into r12
  get the name of card 2
  put it into r13
  put 0 into n
  repeat until n >= 3
    add 1 to n
  end repeat
  put n into r14
  if "abc" contains "b" and not (1 > 2) then put true into r15
end test

function fact n
  if n <= 1 then return 1
  return n * fact(n - 1)
end fact
''')
    check("arith precedence", g.get("r1"), "14")
    check("item", g.get("r2"), "b")
    check("number of items", g.get("r3"), "3")
    check("repeat with", g.get("r4"), "15")
    check("if/else", g.get("r5"), "big")
    check("recursive function", g.get("r6"), "120")
    check("word range", g.get("r7"), "quick brown")
    check("field value", g.get("r8"), "text of card 1")
    check("put into chunk of field", g.get("r9"), "Xext of card 1")
    check("^ div mod", g.get("r10"), "8 3 1")
    check("the length of", g.get("r11"), "5")
    check("offset", g.get("r12"), "4")
    check("name of card", g.get("r13"), 'card "c2"')
    check("repeat until", g.get("r14"), "3")
    check("contains/and/not", g.get("r15"), "true")

    g = run(h, '''
on test
  global t1, t2, t3, t4, t5, t6, t7, t8, t9
  go card 3
  put the number of this card into t1
  go prev
  put the short name of this card into t2
  go to card "c1"
  put the number of this card into t3
  put empty into x
  put "one" into line 3 of x
  put the number of lines in x into t4
  set the itemDelimiter to ":"
  put item 2 of "a:b:c" into t5
  set the itemDelimiter to comma
  send "hello 4,5" to this card
  put the result into t7
  put there is a card "c2" into t8
  put there is not a card "zz" into t9
  delete word 2 of y
end test
on hello a, b
  global t6
  put a + b into t6
end hello
''')
    check("go card 3", g.get("t1"), "3")
    check("go prev", g.get("t2"), "c2")
    check("go to card name", g.get("t3"), "1")
    check("put into line 3", g.get("t4"), "3")
    check("itemDelimiter", g.get("t5"), "b")
    check("send with params", g.get("t6"), "9")
    check("there is a", g.get("t8"), "true")
    check("there is not a", g.get("t9"), "true")

    # message path: button → card → bg → stack, pass
    btn.script = "on mouseUp\n  global p\n  put \"btn\" into p\n  pass mouseUp\nend mouseUp"
    st.cards[0].script = "on mouseUp\n  global p\n  put p & \",card\" into p\nend mouseUp"
    h.index = 0
    st.script = ""
    ht.Script._cache.clear()
    h.dispatch("mouseUp", h.part_obj("cd", btn, st.cards[0]))
    check("pass to card", h.interp.globals.get("p"), "btn,card")

    g = run(h, '''
on test
  global m1, m2, m3
  create menu "Books"
  put "Alpha,Beta" after menu "Books" with menuMsgs "doAlpha,doBeta"
  put the number of menuItems of menu "Books" into m1
  disable menuItem 2 of menu "Books"
  put the enabled of menuItem "Beta" of menu "Books" into m2
  doMenu "Alpha"
end test
on doAlpha
  global m3
  put "alpha!" into m3
end doAlpha
''')
    check("menu items", g.get("m1"), "2")
    check("menuItem enabled", g.get("m2"), "false")
    check("doMenu runs menuMsg", g.get("m3"), "alpha!")

    h.index = 0
    g = run(h, '''
on test
  global o1, o2, o3, o4
  put bg field "notes" into o4
  put word 1 to number of words in bg field "notes" of bg field "notes" into o1
  put char 1 to the number of chars in bg field 1 of bg field 1 into o2
  put word 2 of bg field 1 of card 2 into o3
end test
''')
    check("chunk range up to a number of words in a field", g.get("o1"), g.get("o4"))
    check("chunk range up to a number of chars in a field", g.get("o2"), g.get("o4"))
    check("bg field of card 2", g.get("o3"), "of")

    g = run(h, '''
on test
  global q1, q2, q3, q4
  put "a b c" into x
  repeat with i = the number of words of x down to 1
    put word i of x after q1
  end repeat
  put 10 into z
  repeat while z > 0
    subtract 4 from z
    if z < 5 then exit repeat
  end repeat
  put z into q2
  put 0 into k
  repeat 5 times
    add 1 to k
    if k = 2 then next repeat
  end repeat
  put k into q3
  answer "Hi" with "Yes" or "No"
  put it into q4
end test
''')
    check("repeat down to", g.get("q1"), "cba")
    check("exit repeat", g.get("q2"), "2")
    check("next repeat", g.get("q3"), "5")
    check("answer sets it", g.get("q4"), "Yes")

    # do + value + nested if/else chain
    g = run(h, '''
on test
  global d1, d2, d3
  do "put 6*7 into d1"
  put value("1+2") into d2
  put 5 into v
  if v = 1 then
    put "one" into d3
  else if v = 5 then
    put "five" into d3
  else
    put "other" into d3
  end if
end test
''')
    check("do", g.get("d1"), "42")
    check("value()", g.get("d2"), "3")
    check("else if chain", g.get("d3"), "five")

    g = run(h, '''
on test
  global e1, e2, e3, e4, e5
  if 1 = 2 then put "a" into e1 else put "b" into e1
  if 1 = 2 then put "a" into e2 else if 2 = 2 then put "c" into e2 else put "d" into e2
  if 1 = 1 then if 2 = 3 then put "x" into e3 else put "y" into e3
  put "  hi" into t
  repeat while t is not empty
    if first char of t is space then delete first char of t else exit repeat
  end repeat
  put t into e4
  if 1 = 2 then put "a" into e5 else
    put "multi" into e5
  end if
end test
''')
    check("one-line else", g.get("e1"), "b")
    check("one-line else if", g.get("e2"), "c")
    check("nested one-line else", g.get("e3"), "y")
    check("else exit repeat", g.get("e4"), "hi")
    check("else then block", g.get("e5"), "multi")

    print("\n%d failures" % FAILS)
    return FAILS


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
