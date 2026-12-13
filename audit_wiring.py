"""Every interactive element in index.html vs. what app.js actually binds.

Run: python audit_wiring.py
Prints each element whose id is never wired, so a missing listener cannot hide.
"""
import io
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
html = io.open(os.path.join(HERE, "static", "index.html"), encoding="utf-8").read()
js = io.open(os.path.join(HERE, "static", "app.js"), encoding="utf-8").read()

INTERACTIVE = ("button", "input", "select", "textarea", "a", "details", "summary")

# <tag ... id="x" ...>  (attributes may span lines)
elements = []
for m in re.finditer(r"<(button|input|select|textarea|a|details|summary)\b([^>]*)>", html, re.S):
    tag, attrs = m.group(1), m.group(2)
    idm = re.search(r'id="([^"]+)"', attrs)
    if not idm:
        continue
    elements.append((tag, idm.group(1), attrs))

# Handler forms we accept as "wired".
def wired(name: str) -> bool:
    pats = [
        r"els\.%s\s*\.\s*addEventListener" % re.escape(name),
        r'\$\("%s"\)\s*\.\s*addEventListener' % re.escape(name),
        r"els\.%s\s*\.\s*on\w+\s*=" % re.escape(name),
        r"getElementById\(\"%s\"\)\s*\.\s*addEventListener" % re.escape(name),
    ]
    return any(re.search(p, js) for p in pats)

missing, ok, skipped = [], 0, []
for tag, name, attrs in elements:
    if tag == "input" and 'type="file"' in attrs:
        # opened by a button; the change event is what matters
        if re.search(r"els\.%s\s*\.\s*addEventListener" % re.escape(name), js):
            ok += 1
        else:
            missing.append((tag, name, "file input: no change listener"))
        continue
    if wired(name):
        ok += 1
    else:
        missing.append((tag, name, "no listener found"))

print("interactive ids: %d  wired: %d  unwired: %d\n" % (len(elements), ok, len(missing)))
for tag, name, why in missing:
    print("  UNWIRED  <%s id=%r>  (%s)" % (tag, name, why))
