"""Generic read-only reader for SQL Server .mdf files (WinCC archives and runtime databases).
Author: Mohammad Kadkhodaei
Not supported: row/page/columnstore compression, off-row values, encryption, uncommitted .ldf changes."""
import datetime as dt, struct, uuid
from collections import defaultdict
from decimal import Decimal

def num(b, signed=True): return int.from_bytes(b, "little", signed=signed)
def u(fmt, b, o): return struct.unpack_from("<" + fmt, b, o)[0]

def decode(t, b, prec, scale):
    if t in (231, 239, 99): return b.decode("utf-16le", "replace")
    if t in (167, 175, 35): return b.decode("cp1252", "replace")
    if t in (48, 52, 56, 127): return num(b, t != 48)
    if t == 59: return u("f", b, 0)
    if t == 62: return u("d", b, 0)
    if t in (60, 122):
        v = (u("i", b, 0) << 32) + u("I", b, 4) if len(b) == 8 else num(b)
        return Decimal(v).scaleb(-4)
    if t in (106, 108): return Decimal(num(b[1:], False) * (1 if b[0] else -1)).scaleb(-scale)
    base = dt.datetime(1900, 1, 1)
    if t == 61: return base + dt.timedelta(days=u("i", b, 4), seconds=u("I", b, 0) / 300)
    if t == 58: return base + dt.timedelta(days=u("H", b, 2), minutes=u("H", b, 0))
    if t == 40: return dt.date(1, 1, 1) + dt.timedelta(days=num(b, False))
    if t in (41, 42, 43):
        if t == 43: b = b[:-2]  # offset dropped, value shown in UTC
        tb = b if t == 41 else b[:-3]
        span = dt.timedelta(microseconds=num(tb, False) * 10 ** (7 - scale) // 10)
        if t == 41: return str(span)
        return dt.datetime(1, 1, 1) + dt.timedelta(days=num(b[-3:], False)) + span
    if t == 36: return str(uuid.UUID(bytes_le=bytes(b)))
    return "0x" + b.hex()

class MDF:
    def __init__(self, path):
        with open(path, "rb") as fh: self.data = fh.read()
        if len(self.data) < 10 * 8192 or self.data[9 * 8192 + 1] != 13:
            raise ValueError("Not a SQL Server primary data file (.mdf)")
        self.pages = defaultdict(list)
        for o in range(0, len(self.data) - 8191, 8192):
            if self.data[o + 1] == 1 and self.data[o + 3] == 0:
                au = (u("H", self.data, o + 6) << 48) | (u("I", self.data, o + 24) << 16)
                self.pages[au].append(o)
        self._catalog()

    def _records(self, au):
        for o in self.pages.get(au, []):
            p = self.data[o:o + 8192]
            for s in range(u("H", p, 22)):
                r = u("H", p, 8190 - 2 * s)
                if r and (p[r] >> 1) & 7 in (0, 1): yield p[r:]  # skips ghost (deleted) rows

    def _split(self, r):
        end = u("H", r, 2); n = u("H", r, end)
        nulls = r[end + 2:end + 2 + (n + 7) // 8]; q = end + 2 + len(nulls); var = []
        if r[0] & 0x20:
            c = u("H", r, q); start = q + 2 + 2 * c
            for i in range(c):
                e = u("H", r, q + 2 + 2 * i)
                var.append((r[start:e & 0x7FFF], bool(e & 0x8000))); start = e & 0x7FFF
        return r[:end], n, nulls, var

    def _catalog(self):
        sys_au = lambda oid: (1 << 48) | (oid << 16)
        self.tables, self.columns, self.rowsets = {}, defaultdict(list), defaultdict(list)
        for r in self._records(sys_au(34)):
            f, _, _, v = self._split(r)
            if f[17:19] == b"U ": self.tables[v[0][0].decode("utf-16le")] = u("i", f, 4)
        for r in self._records(sys_au(41)):
            f, _, _, v = self._split(r)
            if u("h", f, 8) == 0:
                self.columns[u("i", f, 4)].append((u("i", f, 10), v[0][0].decode("utf-16le"), f[14], u("h", f, 19), f[21], f[22]))
        for r in self._records(5 << 16):
            f = self._split(r)[0]
            if u("i", f, 17) < 2:  # heap or clustered index
                self.rowsets[u("i", f, 13)].append((u("q", f, 4), u("q", f, 31), f[39]))
        self.alloc, self.layout = {}, {}
        for r in self._records(7 << 16):
            f = self._split(r)[0]
            if f[12] == 1: self.alloc[u("q", f, 13)] = u("q", f, 4)
        for au in list(self.pages):
            if (au >> 16) & 0xFFFFFFFF == 3:
                for r in self._records(au):
                    f = self._split(r)[0]
                    self.layout[u("q", f, 4), u("i", f, 12)] = (u("h", f, 44), u("i", f, 48) & 0xFFFF, u("h", f, 52))

    def read(self, table):
        """Return (column names, rows, warning or '')."""
        oid = self.tables[table]; cols = sorted(self.columns[oid]); rows = []; expected = 0
        for rowset, count, compression in self.rowsets[oid]:
            expected += count
            if compression: return [c[1] for c in cols], [], "Compressed table: not supported, use SQL Server."
            for r in self._records(self.alloc.get(rowset)):
                f, n, nulls, var = self._split(r); row = []
                for cid, _, t, length, prec, scale in cols:
                    off, bit, bitpos = self.layout.get((rowset, cid), (0, 0, 0)); i = bit - 1; val = None
                    if 0 <= i < n and not nulls[i // 8] >> (i % 8) & 1:
                        try:
                            if off < 0:
                                if -off - 1 < len(var):
                                    b, off_row = var[-off - 1]
                                    val = "<off-row value>" if off_row else decode(t, b, prec, scale)
                                else: val = ""
                            elif t == 104: val = f[off] >> bitpos & 1
                            else: val = decode(t, f[off:off + length], prec, scale)
                        except Exception:
                            val = "<unreadable>"
                    row.append(val)
                rows.append(row)
        warn = "" if len(rows) == expected else f"Read {len(rows)} rows but the database reports {expected}."
        return [c[1] for c in cols], rows, warn
