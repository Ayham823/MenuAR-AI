import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.access import authenticate
from backend.database import transaction
from backend.errors import Fault
from scripts.launch_workspace import close_settings, open_settings


class WorkspaceLaunchTests(unittest.TestCase):
    def test_reopen_preserves_scopes_and_revokes_old_browser_grants(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "local"
            initial, tokens = open_settings(root, 8765)
            scopes = (initial.workspace_research.scope, initial.workspace_control.scope)
            self.assertNotEqual(*scopes)
            close_settings(initial, tokens)
            later, later_tokens = open_settings(root, 8766)
            self.assertEqual(
                scopes, (later.workspace_research.scope, later.workspace_control.scope)
            )
            with transaction(later.database) as connection:
                with self.assertRaisesRegex(Fault, "authentication_required"):
                    authenticate(connection, tokens[0], scopes[0])
                self.assertEqual(
                    authenticate(connection, later_tokens[0], scopes[0]).role, "reader"
                )
                self.assertEqual(
                    authenticate(connection, later_tokens[1], scopes[1]).role, "reader"
                )

    def test_foreign_data_root_is_preserved(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / "menuar.sqlite3"
            data.write_text("already here")
            with self.assertRaisesRegex(ValueError, "launcher-owned"):
                open_settings(root, 8765)
            self.assertEqual(data.read_text(), "already here")
