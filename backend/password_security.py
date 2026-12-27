"""Free Pwned Passwords range lookup (registration only)."""
import hashlib
import re

import requests


class PasswordCheckUnavailable(Exception):
    """The breach check could not be completed safely."""


def is_exposed(password: str) -> bool:
    # SHA-1 is only a lookup identifier here, never password storage.
    digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    try:
        response = requests.get(
            "https://api.pwnedpasswords.com/range/" + prefix,
            headers={"Add-Padding":"true", "User-Agent":"FounderLink/1.0"},
            timeout=(3, 6), allow_redirects=False,
        )
        if response.status_code != 200 or not response.text.strip():
            raise PasswordCheckUnavailable()
        exposed = False
        for line in response.text.splitlines():
            if not line.strip():
                continue
            if not re.fullmatch(r"[0-9A-Fa-f]{35}:[0-9]+", line.strip()):
                raise PasswordCheckUnavailable()
            candidate, count = line.strip().split(":")
            if candidate.upper() == suffix and int(count) > 0:
                exposed = True
        return exposed
    except (requests.RequestException, ValueError):
        raise PasswordCheckUnavailable() from None
