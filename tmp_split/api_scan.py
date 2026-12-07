import re, collections, pathlib
src = pathlib.Path("webui/api.py").read_text(encoding="utf-8").splitlines()
# class body = lines 307..end (1-based 307 = index 306)
body = src[306:]
defs = []
classlevel = []
for i, line in enumerate(body, start=307):
    m = re.match(r"^    def (\w+)", line)
    if m:
        defs.append((i, m.group(1)))
    elif re.match(r"^    \S", line) and not line.lstrip().startswith("#"):
        # 4-space statement that is not a def -> class-level statement
        if not re.match(r"^    (def |@)", line):
            classlevel.append((i, line))
names = [n for _, n in defs]
dups = [n for n, c in collections.Counter(names).items() if c > 1]
print("methods:", len(defs), "dups:", dups)
print("class-level stmts:")
for i, l in classlevel:
    print(i, l)
# sections
sec = [(i, l) for i, l in enumerate(body, start=307) if re.match(r"^    # -+", l) or re.match(r"^    # =+", l)]
print("\nsection banners:")
for i, l in sec:
    print(i, l.strip("#").strip())
