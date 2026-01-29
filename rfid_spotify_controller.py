#!/usr/bin/env python
import os
import socket
import logging
import time
import json
from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyOAuth
from spotipy.cache_handler import CacheFileHandler

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Hardware imports with graceful fallback
try:
    from mfrc522 import SimpleMFRC522
    import RPi.GPIO as GPIO
    HARDWARE_AVAILABLE = True
except ImportError:
    logger.warning("Hardware libraries (mfrc522, RPi.GPIO) not found. Running in simulation mode (or missing dependencies).")
    HARDWARE_AVAILABLE = False
    # Mock classes for testing without hardware
    class SimpleMFRC522:
        def read(self):
            # Simulate a read for testing or blocking
            time.sleep(1)
            return None, None
    class GPIO:
        @staticmethod
        def cleanup():
            pass

class SpotifyRFIDController:
    def __init__(self):
        self.client_id = os.getenv('SPOTIFY_CLIENT_ID')
        self.client_secret = os.getenv('SPOTIFY_CLIENT_SECRET')
        self.device_id = os.getenv('SPOTIFY_DEVICE_ID')
        self.redirect_uri = os.getenv('SPOTIFY_REDIRECT_URI', 'http://localhost:8080')
        self.mac_address = os.getenv('WOL_MAC_ADDRESS')

        if not all([self.client_id, self.client_secret, self.device_id]):
            logger.error("Missing Spotify credentials in environment variables.")
            # We don't raise here to allow import/testing, but run() will fail or warn

        self.sp = None
        if self.client_id and self.client_secret:
            cache_handler = CacheFileHandler(cache_path="spotify_token.json")
            self.sp = spotipy.Spotify(auth_manager=SpotifyOAuth(
                client_id=self.client_id,
                client_secret=self.client_secret,
                redirect_uri=self.redirect_uri,
                scope="user-read-playback-state,user-modify-playback-state",
                open_browser=False,
                cache_handler=cache_handler))

        if HARDWARE_AVAILABLE:
            self.reader = SimpleMFRC522()
        else:
            self.reader = SimpleMFRC522() # Use mock

        self.last_rfid = None

        self.rfid_map_file = "rfid_map.json"
        self.load_rfid_map()

    def load_rfid_map(self):
        try:
            with open(self.rfid_map_file, 'r') as f:
                self.rfid_to_spotify = json.load(f)
            logger.info(f"Loaded {len(self.rfid_to_spotify)} RFID mappings.")
        except FileNotFoundError:
            logger.warning(f"{self.rfid_map_file} not found. Creating a default one.")
            self.rfid_to_spotify = {}
            # Optional: Create a default file
        except json.JSONDecodeError as e:
            logger.error(f"Error decoding {self.rfid_map_file}: {e}. Using empty map.")
            self.rfid_to_spotify = {}

    def wake_on_lan(self):
        if not self.mac_address:
            logger.warning("No MAC address configured for WOL.")
            return

        mac = self.mac_address
        if len(mac) == 17:
            sep = mac[2]
            mac = mac.replace(sep, '')

        try:
            mac_bytes = bytes.fromhex(mac)
            packet = b'\xff' * 6 + mac_bytes * 16
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.sendto(packet, ('<broadcast>', 9))
            logger.info(f"Sent Wake-on-LAN packet to {self.mac_address}")
        except Exception as e:
            logger.error(f"Failed to send WOL: {e}")

    def transfer_playback(self):
        if not self.sp:
            return
        try:
            devices = self.sp.devices()
            active_device = None
            if devices['devices']:
                for device in devices['devices']:
                    if device['is_active']:
                        active_device = device
                        break

            if active_device:
                logger.info(f"Active device found: {active_device['name']}")
            else:
                logger.info("No active device. Transferring playback...")
                self.sp.transfer_playback(device_id=self.device_id, force_play=True)
        except Exception as e:
            logger.error(f"Error transferring playback: {e}")

    def handle_rfid(self, rfid_id):
        # rfid_id is likely an integer from MFRC522, but keys in dict might be strings if manually edited.
        # We try both or convert to string.
        rfid_str = str(rfid_id).strip()

        if rfid_str == str(self.last_rfid):
            logger.info(f"Card {rfid_str} already scanned. Remove to scan again.")
            return

        self.last_rfid = rfid_str
        logger.info(f"New card detected: {rfid_str}")

        self.wake_on_lan()
        self.transfer_playback()

        # Check for string key
        action = self.rfid_to_spotify.get(rfid_str)
        # If not found, check for int key if applicable
        if not action and isinstance(rfid_id, int):
             action = self.rfid_to_spotify.get(rfid_id)

        if not action:
            logger.warning(f"No action defined for RFID: {rfid_str}")
            return

        self.execute_action(action)

    def execute_action(self, action):
        if not self.sp:
            logger.error("Spotify client not initialized.")
            return

        try:
            if action.startswith('control:'):
                self.handle_control(action.split(':')[1])
            elif action.startswith('spotify:'):
                self.handle_spotify_uri(action)
        except Exception as e:
            logger.error(f"Error executing action {action}: {e}")

    def handle_control(self, command):
        if command == 'pause':
            logger.info("Pausing playback...")
            self.sp.pause_playback(device_id=self.device_id)
        elif command == 'resume':
            logger.info("Resuming playback...")
            self.sp.start_playback(device_id=self.device_id)
        elif command == 'skip':
            logger.info("Skipping track...")
            self.sp.next_track(device_id=self.device_id)
        elif command == 'back':
            logger.info("Previous track...")
            self.sp.previous_track(device_id=self.device_id)
        elif command == 'volume_up':
            self.change_volume(10)
        elif command == 'volume_down':
            self.change_volume(-10)

    def change_volume(self, change):
        try:
            current_playback = self.sp.current_playback()
            if current_playback and current_playback['device']:
                current_volume = current_playback['device']['volume_percent']
                new_volume = max(0, min(100, current_volume + change))
                logger.info(f"Changing volume to {new_volume}%")
                self.sp.volume(new_volume, device_id=self.device_id)
        except Exception as e:
            logger.error(f"Error changing volume: {e}")

    def handle_spotify_uri(self, uri):
        try:
            current_playback = self.sp.current_playback()
            if current_playback and current_playback['is_playing'] and current_playback['context']:
                # context is sometimes None
                if current_playback['context'] and current_playback['context']['uri'] == uri:
                    logger.info("Content already playing.")
                    return

            if uri.startswith('spotify:track'):
                logger.info(f"Playing track: {uri}")
                self.sp.start_playback(device_id=self.device_id, uris=[uri])
            else:
                logger.info(f"Playing context: {uri}")
                self.sp.start_playback(device_id=self.device_id, context_uri=uri)
        except spotipy.exceptions.SpotifyException as e:
            logger.error(f"Spotify error: {e}")

    def run(self):
        if not HARDWARE_AVAILABLE:
            logger.error("Hardware not available. Running in simulation/test mode (looping mocks).")
            # In simulation, we might not want to block forever if testing manually, but for 'run' it should loop.
            # However, since the mock returns None, it will just loop and sleep.

        logger.info("Waiting for RFID scan...")
        try:
            while True:
                rfid_id, text = self.reader.read()
                if rfid_id:
                    self.handle_rfid(rfid_id)
                else:
                    # In case mock returns None immediately, sleep to avoid busy loop
                    # Real reader.read() is blocking usually, but SimpleMFRC522.read() is blocking.
                    # If mock read is non-blocking and returns None, we sleep.
                    time.sleep(0.1)

                # If using blocking read in real hardware, the sleep might be unnecessary or shorter.
                # Original code had sleep(0.5)
                time.sleep(0.5)

        except KeyboardInterrupt:
            logger.info("Stopping...")
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
        finally:
            GPIO.cleanup()

if __name__ == "__main__":
    controller = SpotifyRFIDController()
    controller.run()
