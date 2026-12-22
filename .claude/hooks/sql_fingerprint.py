"""Print the two-loop fingerprint of a database command, for a reviewer's verdict.

Save the exact command the supervisor will run to a .txt file (prose files are
not scanned for SQL), then:  python .claude/hooks/sql_fingerprint.py <file.txt>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from two_loop import sql_fingerprint  # noqa: E402

print(sql_fingerprint(Path(sys.argv[1]).read_text(encoding="utf-8-sig").rstrip("\r\n")))
