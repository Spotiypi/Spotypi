import unittest
from unittest.mock import MagicMock, patch
import os
import sys

# Ensure we can import the module
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

class TestSpotifyRFIDController(unittest.TestCase):

    @patch.dict(os.environ, {
        'SPOTIFY_CLIENT_ID': 'fake_id',
        'SPOTIFY_CLIENT_SECRET': 'fake_secret',
        'SPOTIFY_DEVICE_ID': 'fake_device',
        'WOL_MAC_ADDRESS': '00:11:22:33:44:55'
    })
    @patch('rfid_spotify_controller.spotipy.Spotify')
    @patch('rfid_spotify_controller.SimpleMFRC522')
    @patch('rfid_spotify_controller.GPIO')
    def test_initialization(self, mock_gpio, mock_reader, mock_spotify):
        from rfid_spotify_controller import SpotifyRFIDController
        controller = SpotifyRFIDController()
        self.assertIsNotNone(controller.sp)
        # Check that we are using the mock
        # Note: If HARDWARE_AVAILABLE is False (which it is in this environment),
        # rfid_spotify_controller.SimpleMFRC522 will refer to the mock class defined inside the except block or the one we patched?
        # Since we patch 'rfid_spotify_controller.SimpleMFRC522', it should replace whatever is there.
        self.assertIsNotNone(controller.reader)

    @patch.dict(os.environ, {
        'SPOTIFY_CLIENT_ID': 'fake_id',
        'SPOTIFY_CLIENT_SECRET': 'fake_secret',
        'SPOTIFY_DEVICE_ID': 'fake_device',
        'WOL_MAC_ADDRESS': '00:11:22:33:44:55'
    })
    @patch('rfid_spotify_controller.spotipy.Spotify')
    @patch('rfid_spotify_controller.SimpleMFRC522')
    @patch('rfid_spotify_controller.GPIO')
    def test_handle_rfid_track(self, mock_gpio, mock_reader, mock_spotify):
        from rfid_spotify_controller import SpotifyRFIDController
        controller = SpotifyRFIDController()

        # Mock Spotify client methods
        mock_sp_instance = mock_spotify.return_value
        mock_sp_instance.devices.return_value = {'devices': [{'id': 'fake_device', 'is_active': True, 'name': 'Speaker'}]}
        mock_sp_instance.current_playback.return_value = None # Not playing

        # Test a track ID
        controller.rfid_to_spotify = {'123': 'spotify:track:test_track'}
        controller.handle_rfid('123')

        mock_sp_instance.start_playback.assert_called_with(device_id='fake_device', uris=['spotify:track:test_track'])

    @patch.dict(os.environ, {
        'SPOTIFY_CLIENT_ID': 'fake_id',
        'SPOTIFY_CLIENT_SECRET': 'fake_secret',
        'SPOTIFY_DEVICE_ID': 'fake_device',
        'WOL_MAC_ADDRESS': '00:11:22:33:44:55'
    })
    @patch('rfid_spotify_controller.spotipy.Spotify')
    @patch('rfid_spotify_controller.SimpleMFRC522')
    @patch('rfid_spotify_controller.GPIO')
    def test_handle_rfid_control_pause(self, mock_gpio, mock_reader, mock_spotify):
        from rfid_spotify_controller import SpotifyRFIDController
        controller = SpotifyRFIDController()

        mock_sp_instance = mock_spotify.return_value
        mock_sp_instance.devices.return_value = {'devices': [{'id': 'fake_device', 'is_active': True, 'name': 'Speaker'}]}

        controller.rfid_to_spotify = {'456': 'control:pause'}
        controller.handle_rfid('456')

        mock_sp_instance.pause_playback.assert_called_with(device_id='fake_device')

    @patch.dict(os.environ, {
        'SPOTIFY_CLIENT_ID': 'fake_id',
        'SPOTIFY_CLIENT_SECRET': 'fake_secret',
        'SPOTIFY_DEVICE_ID': 'fake_device',
        'WOL_MAC_ADDRESS': '00:11:22:33:44:55'
    })
    @patch('rfid_spotify_controller.spotipy.Spotify')
    @patch('rfid_spotify_controller.SimpleMFRC522')
    @patch('rfid_spotify_controller.GPIO')
    def test_duplicate_scan_ignored(self, mock_gpio, mock_reader, mock_spotify):
        from rfid_spotify_controller import SpotifyRFIDController
        controller = SpotifyRFIDController()
        mock_sp_instance = mock_spotify.return_value
        mock_sp_instance.devices.return_value = {'devices': [{'id': 'fake_device', 'is_active': True, 'name': 'Speaker'}]}

        controller.rfid_to_spotify = {'123': 'spotify:track:test'}

        # First scan
        controller.handle_rfid('123')
        self.assertEqual(mock_sp_instance.start_playback.call_count, 1)

        # Second scan (same ID)
        controller.handle_rfid('123')
        # Should not call again
        self.assertEqual(mock_sp_instance.start_playback.call_count, 1)

        # Different ID
        controller.rfid_to_spotify['999'] = 'spotify:track:test2'
        controller.handle_rfid('999')
        self.assertEqual(mock_sp_instance.start_playback.call_count, 2)

if __name__ == '__main__':
    unittest.main()
