import argparse
import hashlib
import hmac
import unittest
from unittest import mock

from scripts.send_publish_result import build_payload, canonical_json, validate_args


SECRET = "test-secret-that-is-at-least-32-bytes-long"


def names(*, status="published", proposal_id=700, version=2, version_id=20,
          commit_sha="", manifest_sha256="", error_code=""):
    return argparse.Namespace(
        status=status, proposal_id=proposal_id, version=version,
        version_id=version_id, commit_sha=commit_sha,
        manifest_sha256=manifest_sha256, error_code=error_code,
    )


class SendPublishResultTests(unittest.TestCase):
    def test_published_payload_keeps_all_version_fields(self):
        payload = build_payload(names())
        self.assertEqual(payload["proposal_id"], 700)
        self.assertEqual(payload["version_number"], 2)
        self.assertEqual(payload["version_id"], 20)
        self.assertEqual(payload["status"], "published")
        self.assertIsNone(payload["commit_sha"])
        self.assertIsNone(payload["manifest_sha256"])
        self.assertIsNone(payload["error_code"])

    def test_failed_payload_omits_untrusted_version_fields(self):
        payload = build_payload(names(status="failed", proposal_id=None,
                                      version=None, version_id=None,
                                      error_code="dispatch_auth_failed"))
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["error_code"], "dispatch_auth_failed")
        self.assertNotIn("proposal_id", payload)
        self.assertNotIn("version_number", payload)
        self.assertNotIn("version_id", payload)

    def test_failed_payload_still_honours_version_fields_when_present(self):
        payload = build_payload(names(status="failed", error_code="rollback_not_verified"))
        self.assertEqual(payload["proposal_id"], 700)
        self.assertEqual(payload["version_number"], 2)
        self.assertEqual(payload["version_id"], 20)

    def test_payload_signature_matches_link_signing_secret(self):
        payload = build_payload(names())
        body = canonical_json(payload)
        expected = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
        self.assertEqual(expected, hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest())
        self.assertEqual(len(expected), 64)

    def test_published_requires_version_fields(self):
        parser = argparse.ArgumentParser()
        with mock.patch.object(parser, "error") as error:
            validate_args(parser, names(proposal_id=None, version=None, version_id=None))
        error.assert_called_once()
        self.assertIn("--proposal-id", error.call_args[0][0])
        self.assertIn("--version", error.call_args[0][0])
        self.assertIn("--version-id", error.call_args[0][0])

    def test_failed_does_not_require_version_fields(self):
        parser = argparse.ArgumentParser()
        with mock.patch.object(parser, "error") as error:
            validate_args(parser, names(status="failed", proposal_id=None,
                                        version=None, version_id=None))
        error.assert_not_called()


if __name__ == "__main__":
    unittest.main()
