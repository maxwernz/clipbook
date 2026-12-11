"""Serve the editor's static bundle on loopback. DOCX bytes use Qt WebChannel."""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from PySide6.QtCore import QFile, QIODevice, QUrl
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication


class _EditorAssets(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/qtwebchannel.js":
            content = self.server.webchannel_script
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        else:
            super().do_GET()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def end_headers(self):
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self' data: blob:; script-src 'self' 'wasm-unsafe-eval' blob:; "
            "style-src 'self' 'unsafe-inline'; connect-src 'self' data: blob:; "
            "form-action 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'",
        )
        super().end_headers()

    def log_message(self, format, *args):
        pass


class _EditorPage(QWebEnginePage):
    def __init__(self, parent, port: int):
        super().__init__(parent)
        self.port = port

    def acceptNavigationRequest(self, url, kind, is_main_frame):
        return url.scheme() == "http" and url.host() == "127.0.0.1" and url.port() == self.port


class WordWebView(QWebEngineView):
    def __init__(self, assets: Path, bridge, parent):
        super().__init__(parent)
        script = QFile(":/qtwebchannel/qwebchannel.js")
        if not script.open(QIODevice.OpenModeFlag.ReadOnly):
            raise OSError("Qt WebChannel konnte nicht geladen werden.")
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0), lambda *args: _EditorAssets(*args, directory=str(assets)),
        )
        server.webchannel_script = bytes(script.readAll())
        port = server.server_port
        Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()

        def stop_server():
            server.shutdown()
            server.server_close()

        QApplication.instance().aboutToQuit.connect(stop_server)
        page = _EditorPage(self, port)
        self._page = page
        self.setPage(page)
        self._channel = QWebChannel(page)
        self._channel.registerObject("clipbook", bridge)
        page.setWebChannel(self._channel)
        self.load(QUrl(f"http://127.0.0.1:{port}/"))
