"""Start an optional temporary HTTPS tunnel for Telegram's web_app button."""
import logging
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

logger = logging.getLogger("realgo.https")


class QuickTunnel:
    def __init__(self, root, port):
        self.port = port
        bundled = Path(root) / ".tools" / "cloudflared"
        self.binary = str(bundled) if bundled.is_file() else shutil.which("cloudflared")
        self.process = None
        self.url = ""
        self.ready = threading.Event()
        self.stopping = False

    def start(self):
        if not self.binary:
            logger.warning("cloudflared topilmadi. Telegram chati ishlaydi. HTTPS uchun README.md ni o‘qing.")
            return
        command = [self.binary, "tunnel", "--no-autoupdate", "--protocol", "http2",
                   "--url", f"http://127.0.0.1:{self.port}"]
        env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "SYSTEMROOT") if k in os.environ}
        try:
            self.process = subprocess.Popen(command, stderr=subprocess.STDOUT, stdout=subprocess.PIPE,
                                            env=env, text=True, errors="replace")
        except OSError as error:
            logger.warning("HTTPS tunnelni ishga tushirib bo‘lmadi (%s).", type(error).__name__)
            return
        threading.Thread(target=self._listen, daemon=True).start()
        logger.info("Mini App uchun vaqtinchalik HTTPS manzil olinmoqda…")

    def _listen(self):
        for line in self.process.stdout:
            match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
            if match:
                self.url = match[0]
            if self.url and "Registered tunnel connection" in line and not self.ready.is_set():
                self.ready.set()
                logger.info("Mini App tayyor. @RealGoUzBot ichida /start yoki /app ni bosing.")
        self.ready.clear()
        if not self.stopping:
            logger.warning("HTTPS tunnel uzildi. Chat ishlaydi. Tunnel uchun qayta ishga tushiring.")

    def close(self):
        self.stopping = True
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
