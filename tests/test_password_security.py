import hashlib
import unittest
from unittest.mock import Mock, patch

import requests
from fastapi import HTTPException
from backend import accounts, password_security

PASSWORD = "example-password-for-test"
DIGEST = hashlib.sha1(PASSWORD.encode()).hexdigest().upper()
DATA = accounts.Credentials(email="sample@example.invalid",password=PASSWORD)


class PasswordSecurityTests(unittest.TestCase):
    def test_leaked_password_and_prefix_only(self):
        with patch.object(password_security.requests,"get",return_value=Mock(status_code=200,text=DIGEST[5:]+":42")) as get:
            self.assertTrue(password_security.is_exposed(PASSWORD))
            self.assertEqual(get.call_args.args,("https://api.pwnedpasswords.com/range/"+DIGEST[:5],))
            self.assertEqual(get.call_args.kwargs["headers"]["Add-Padding"],"true")
            self.assertNotIn(PASSWORD,str(get.call_args))
            self.assertNotIn(DIGEST,str(get.call_args))

    def test_padding_not_a_leak(self):
        with patch.object(password_security.requests,"get",return_value=Mock(status_code=200,text=DIGEST[5:]+":0")):
            self.assertFalse(password_security.is_exposed(PASSWORD))

    def test_malformed_and_unavailable_fail_closed(self):
        for response in [Mock(status_code=503,text=""),Mock(status_code=200,text="invalid"),Mock(status_code=302,text=DIGEST[5:]+":0")]:
            with patch.object(password_security.requests,"get",return_value=response):
                with self.assertRaises(password_security.PasswordCheckUnavailable):
                    password_security.is_exposed(PASSWORD)
        with patch.object(password_security.requests,"get",side_effect=requests.Timeout):
            with self.assertRaises(password_security.PasswordCheckUnavailable):
                password_security.is_exposed(PASSWORD)

    def test_signup_blocks_leak(self):
        with patch.object(accounts,"config",return_value={"enabled":True}),patch.object(accounts,"is_exposed",return_value=True),patch.object(accounts,"call") as call:
            with self.assertRaises(HTTPException) as e:
                accounts.signup(DATA)
            self.assertEqual(e.exception.status_code,400)
            call.assert_not_called()

    def test_signup_blocks_provider_failure(self):
        with patch.object(accounts,"config",return_value={"enabled":True}),patch.object(accounts,"is_exposed",side_effect=password_security.PasswordCheckUnavailable),patch.object(accounts,"call") as call:
            with self.assertRaises(HTTPException) as e:
                accounts.signup(DATA)
            self.assertEqual(e.exception.status_code,503)
            call.assert_not_called()

    def test_safe_signup_and_login_not_checked(self):
        with patch.object(accounts,"config",return_value={"enabled":True}),patch.object(accounts,"is_exposed",return_value=False) as check,patch.object(accounts,"call",return_value={}):
            accounts.signup(DATA)
            accounts.login(DATA)
            check.assert_called_once_with(PASSWORD)
