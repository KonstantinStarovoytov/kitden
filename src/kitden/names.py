"""Name rules shared by the catalog code and the Kit file, with no other imports."""

import re

# A skill's or a plugin's folder name.
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
