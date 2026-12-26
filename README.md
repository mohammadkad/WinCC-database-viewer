# WinCC Database Viewer

A small Flask web app that opens Siemens WinCC database files (SQL Server `.mdf`) in your browser, without WinCC or SQL Server installed.

**Author:** Mohammad Kadkhodaei

## Features

- Upload an `.mdf`, or a `.zip` containing one or more `.mdf` files
- Discovers user tables and columns automatically
- Joins alarm events (`MsArcLong`) with message texts (`AlgRtTexts*`) in an "Alarms with texts" view
- Search across all fields, and filter each column
- Export the filtered rows to CSV
- Warns when a table is compressed or its row count doesn't match the database

## Requirements

- Python 3
- Flask
- A modern web browser

## Installation and running

```bash
git clone https://github.com/mohammadkad/WinCC-database-viewer.git
cd WinCC-database-viewer

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>.

## Usage

1. Choose an `.mdf` or `.zip` file and click **Open**.
2. Pick the database and table.
3. Type in the search box or under any column, then press Enter or click **Apply filters**. Filters are case-insensitive "contains" matches, and they combine.
4. Click **Export CSV** to download the matching rows (apply your filters first).

## Project structure

| File | Purpose |
|---|---|
| `app.py` | Web interface, filtering and CSV export |
| `mdf.py` | Read-only `.mdf` parser |
| `requirements.txt` | Python dependencies |

## Compatibility

Tested with **one** WinCC alarm logging archive in SQL Server 2014 database format. Other WinCC versions and database types may work but are untested.

| Case | Status |
|---|---|
| Alarm logging archive (tables and texts) | Tested |
| Runtime / configuration databases | Untested |
| Tag logging archives | Compressed process values are **not** decoded |
| Row, page or columnstore compression | Not supported |
| Values stored off-row | Shown as a placeholder |
| Encrypted databases | Not supported |
| Uncommitted changes in `.ldf` | Ignored |

## Notes

- Times are shown as stored. WinCC normally archives in UTC.
- Verify important results against WinCC. This tool is not intended for safety-critical decisions.
- Files are loaded fully into memory, so large databases are slow and need plenty of RAM. The upload limit is 1 GB.

## Security and privacy

The app is meant for **local, single-user use**. It has no login or CSRF protection, and all visitors share the last uploaded database. Don't expose it to a network or the internet.

Plant databases can contain sensitive information. Don't commit them to this repository. A suggested `.gitignore`:

```gitignore
*.mdf
*.ldf
*.zip
*.csv
.venv/
__pycache__/
```

## Support

Please open a [GitHub issue](https://github.com/mohammadkad/WinCC-database-viewer/issues) with:

- your WinCC version and the database type (alarm, tag logging, runtime)
- your Python version and operating system
- what you did, what you expected and what happened, including any error text

**Do not attach real plant data** to a public issue.

## Contributing

Pull requests are welcome, especially support for more WinCC versions, data types and compression. Please describe what you tested against, using only data you're allowed to share.

## License

GNU General Public License v2.0. See [LICENSE](LICENSE).

## Disclaimer

This is an independent project, not affiliated with or endorsed by Siemens. SIMATIC and WinCC are trademarks of Siemens AG. SQL Server is a trademark of Microsoft.
