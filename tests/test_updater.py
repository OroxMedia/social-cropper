import io
import json
import unittest
from unittest.mock import patch

from social_cropper import updater


class _Response(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class UpdaterReleaseTests(unittest.TestCase):
    def test_selects_newest_stable_release_and_ignores_drafts_prereleases_and_old_versions(self):
        releases = [
            {"tag_name": "v9.0.0", "draft": True, "assets": []},
            {"tag_name": "v8.0.0", "prerelease": True, "assets": []},
            {"tag_name": "v0.9.9", "assets": []},
            {"tag_name": "v1.12.0", "assets": [
                {"name": "SocialCropper.exe", "browser_download_url": "https://example/app", "digest": "sha256:" + "a" * 64, "size": 50},
                {"name": "SHA256SUMS.txt", "browser_download_url": "https://example/sums"},
            ]},
            {"tag_name": "v1.9.0", "assets": []},
        ]
        response = _Response(json.dumps(releases).encode())
        with patch.object(updater, "REPOSITORY", "owner/repo"), patch.object(updater, "_request", return_value=response):
            result = updater._release_asset()
        self.assertEqual(result, ("https://example/app", "a" * 64, 50))

    def test_does_not_update_when_newest_release_is_not_newer(self):
        releases = [{"tag_name": "v1.0.0", "assets": []}]
        with patch.object(updater, "REPOSITORY", "owner/repo"), patch.object(updater, "_request", return_value=_Response(json.dumps(releases).encode())):
            self.assertIsNone(updater._release_asset())

    def test_rejects_release_without_executable_or_checksums_asset(self):
        releases = [{"tag_name": "v1.1.0", "assets": []}]
        with patch.object(updater, "REPOSITORY", "owner/repo"), patch.object(updater, "_request", return_value=_Response(json.dumps(releases).encode())):
            with self.assertRaises(updater.UpdateError):
                updater._release_asset()


if __name__ == "__main__":
    unittest.main()
