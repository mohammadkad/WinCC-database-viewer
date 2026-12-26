"""WinCC database viewer. Author: Mohammad Kadkhodaei"""
import csv, datetime as dt, io, os, shutil, tempfile, zipfile
from flask import Flask, Response, abort, render_template_string, request, url_for, redirect
from mdf import MDF

__author__ = "Mohammad Kadkhodaei"
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 ** 3
DBS, CACHE = {}, {}  # single-user, local use: holds the last upload
ALARMS = "* Alarms with texts"
STATES = {1: "Came in", 2: "Went out", 3: "Acknowledged", 16: "System ack"}

def show(v):
    if v is None: return ""
    if isinstance(v, dt.datetime): return v.isoformat(" ", "milliseconds")
    return str(v).rstrip("\x00")

def names(db):
    t = sorted(db.tables)
    has_alarms = "MsArcLong" in t and any(x.startswith("AlgRtTexts") for x in t)
    return ([ALARMS] if has_alarms else []) + t

def load(dbname, table):
    if (dbname, table) not in CACHE:
        db = DBS[dbname]
        if table == ALARMS:
            ac, ar, warn = db.read("MsArcLong")
            tc, tr, warn2 = db.read(next(x for x in sorted(db.tables) if x.startswith("AlgRtTexts")))
            texts = {r[tc.index("Counter")]: dict(zip(tc, r)) for r in tr}
            extra = [c for c in tc if c not in ac]
            rows = []
            for r in ar:
                a = dict(zip(ac, r)); t = texts.get(a["Counter"], {})
                if a.get("DateTime") and a.get("Ms") is not None:
                    a["DateTime"] += dt.timedelta(milliseconds=a["Ms"])
                a["State"] = STATES.get(a["State"], a["State"])
                rows.append([show(a[c]) for c in ac] + [show(t.get(c)) for c in extra])
            CACHE[dbname, table] = (ac + extra, rows, warn or warn2)
        else:
            cols, rows, warn = db.read(table)
            CACHE[dbname, table] = (cols, [[show(v) for v in r] for r in rows], warn)
    return CACHE[dbname, table]

def selection():
    dbname = request.args.get("db") or next(iter(DBS), None)
    if dbname not in DBS: abort(404, "Open a database first.")
    table = request.args.get("table") or next(iter(names(DBS[dbname])), None)
    if table not in names(DBS[dbname]): abort(404, "No such table.")
    return dbname, table

def filtered(cols, rows):
    q = request.args.get("q", "").strip().lower()
    wanted = [(i, request.args.get(f"c{i}", "").strip().lower()) for i in range(len(cols))]
    wanted = [(i, w) for i, w in wanted if w]
    return [r for r in rows
            if (not q or any(q in v.lower() for v in r)) and all(w in r[i].lower() for i, w in wanted)]

PAGE = """<!doctype html><meta charset="utf-8"><meta name="author" content="{{author}}"><title>WinCC database viewer</title>
<style>body{font:13px sans-serif;margin:1.5em}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:3px 6px;text-align:left;vertical-align:top}
th input{width:100%;min-width:7em;box-sizing:border-box}footer{margin-top:2em;color:#666}</style>
<h2>WinCC database viewer</h2>
<form method="post" action="/" enctype="multipart/form-data"><input type="file" name="f" accept=".zip,.mdf" required> <button>Open</button></form>
{% if db %}
<form><p>Database <select name="db" onchange="location='/?db='+encodeURIComponent(this.value)">{% for d in dbs %}<option {% if d==db %}selected{% endif %}>{{d}}</option>{% endfor %}</select>
Table <select name="table" onchange="location='/?db='+encodeURIComponent(this.form.db.value)+'&table='+encodeURIComponent(this.value)">{% for t in tables %}<option {% if t==table %}selected{% endif %}>{{t}}</option>{% endfor %}</select></p>
<p><input name="q" value="{{args.get('q','')}}" placeholder="search all fields" size="40"> <button>Apply filters</button>
<a href="{{url_for('index', db=db, table=table)}}">Clear</a> <a href="{{url_for('export', **args)}}">Export CSV</a></p>
{% if warn %}<p style="color:#b00">{{warn}}</p>{% endif %}
<p>{{total}} matching rows, page {{page}} of {{pages}}
{% if page>1 %}<a href="{{url_for('index', page=page-1, **args)}}">Previous</a>{% endif %}
{% if page<pages %}<a href="{{url_for('index', page=page+1, **args)}}">Next</a>{% endif %}</p>
<table><tr>{% for c in cols %}<th>{{c}}<br><input name="c{{loop.index0}}" value="{{args.get('c%d' % loop.index0,'')}}" list="l{{loop.index0}}">
{% if options[loop.index0] %}<datalist id="l{{loop.index0}}">{% for o in options[loop.index0] %}<option value="{{o}}">{% endfor %}</datalist>{% endif %}</th>{% endfor %}</tr>
{% for r in rows %}<tr>{% for v in r %}<td>{{v}}</td>{% endfor %}</tr>{% endfor %}</table></form>
{% endif %}<footer>Author: {{author}}</footer>"""

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        f = request.files["f"]; found = {}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "db.mdf")
            try:
                if f.filename.lower().endswith(".zip"):
                    with zipfile.ZipFile(f.stream) as z:
                        for m in z.infolist():
                            if not m.filename.lower().endswith(".mdf"): continue
                            if m.file_size > app.config["MAX_CONTENT_LENGTH"]: abort(413)
                            with z.open(m) as src, open(path, "wb") as out: shutil.copyfileobj(src, out)
                            found[os.path.basename(m.filename)] = MDF(path)
                else:
                    f.save(path); found[f.filename] = MDF(path)
            except (zipfile.BadZipFile, ValueError, IndexError, KeyError, RuntimeError) as e:
                abort(400, f"Could not read this file: {e}")
        if not found: abort(400, "No .mdf file found.")
        DBS.clear(); CACHE.clear(); DBS.update(found)
        return redirect(url_for("index"))
    ctx = {"author": __author__, "db": None}
    if DBS:
        db, table = selection()
        cols, rows, warn = load(db, table)
        data = filtered(cols, rows)
        pages = max((len(data) + 99) // 100, 1)
        page = min(max(request.args.get("page", 1, type=int), 1), pages)
        options = []
        for i in range(len(cols)):
            values = set()
            for r in rows:
                values.add(r[i])
                if len(values) > 30: values = set(); break
            options.append(sorted(values - {""}))
        args = {k: v for k, v in request.args.items() if v and k != "page"}
        args.update(db=db, table=table)
        ctx.update(db=db, table=table, dbs=list(DBS), tables=names(DBS[db]), cols=cols, warn=warn, args=args,
                   rows=data[(page - 1) * 100:page * 100], total=len(data), page=page, pages=pages, options=options)
    return render_template_string(PAGE, **ctx)

@app.route("/export")
def export():
    cols, rows, _ = load(*selection())
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(cols)
    safe = lambda v: "'" + v if v[:1] in ("=", "+", "-", "@") else v  # block spreadsheet formulas
    w.writerows([safe(v) for v in r] for r in filtered(cols, rows))
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=export.csv"})

if __name__ == "__main__":
    app.run()
