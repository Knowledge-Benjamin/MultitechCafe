import html
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

logger = logging.getLogger(__name__)


def _page(title, content):
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} - Multitech Cafe</title>
<style>
:root {{ color-scheme: light; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: #202124; background: #f5f5f7; }}
body {{ max-width: 760px; margin: 0 auto; padding: 24px 16px 48px; }}
header, section {{ background: white; border-radius: 16px; padding: 20px; margin: 0 0 14px;
  box-shadow: 0 2px 12px #1d1d1f0d; }}
h1 {{ margin: 0 0 6px; font-size: 25px; }} h2 {{ margin: 0 0 12px; font-size: 18px; }}
.muted {{ color: #6e6e73; }} .item {{ display: flex; justify-content: space-between; gap: 12px;
  align-items: center; padding: 14px 0; border-top: 1px solid #e8e8ed; }}
.item:first-of-type {{ border-top: 0; }} .item input {{ width: 70px; padding: 10px; }}
label {{ display: block; margin: 12px 0 6px; font-size: 14px; }}
input {{ box-sizing: border-box; border: 1px solid #d2d2d7; border-radius: 9px; padding: 12px;
  font: inherit; }} .wide {{ width: 100%; }}
button {{ border: 0; border-radius: 10px; background: #007aff; color: white; padding: 13px 18px;
  font: inherit; font-weight: 600; width: 100%; margin-top: 16px; }}
.notice {{ background: #e8f5e9; }} .error {{ background: #fff0ef; }}
footer {{ text-align: center; padding: 12px; font-size: 13px; }}
</style>
</head>
<body>
<header><h1>Multitech Cafe</h1>
<div class="muted">Multitech Business School, Kampala</div>
<div class="muted">Choose your items and send your order to our kitchen.</div></header>
{content}
<footer class="muted">+256757534897 / +256764737028 · multitechcafe@gmail.com</footer>
</body></html>""".format(title=html.escape(title), content=content)


class CafeRequestHandler(BaseHTTPRequestHandler):
    service = None

    def log_message(self, format_string, *args):
        logger.info("QR web request: %s", format_string % args)

    def _send(self, status, body):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            self._send(200, _page("Online", "<section class='notice'>QR menu is online.</section>"))
            return
        if path != "/":
            self._send(404, _page("Not found", "<section>Page not found.</section>"))
            return
        try:
            items = self.service.list_menu_items()
            if not items:
                content = "<section>The menu is being prepared. Please check back soon.</section>"
            else:
                rows = []
                for item in items:
                    rows.append(
                        "<div class='item'><div><strong>{}</strong><div class='muted'>{}</div>"
                        "<div>{}</div></div><div><strong>UGX {:,}</strong><br>"
                        "<input aria-label='Quantity for {}' type='number' min='0' max='99' "
                        "value='0' name='item_{}'></div></div>".format(
                            html.escape(item["name"]),
                            html.escape(item["category"]),
                            html.escape(item["description"]),
                            item["unit_price"],
                            html.escape(item["name"]),
                            item["id"],
                        )
                    )
                content = (
                    "<form method='post' action='/orders'><section><h2>Menu</h2>{}</section>"
                    "<section><h2>Your details</h2>"
                    "<label for='customer'>Name</label><input class='wide' id='customer' "
                    "name='customer_name' maxlength='120' autocomplete='name'>"
                    "<label for='table'>Table or pickup name</label><input class='wide' "
                    "id='table' name='table_label' maxlength='40'>"
                    "<button type='submit'>Place order</button></section></form>"
                ).format("".join(rows))
            self._send(200, _page("Menu", content))
        except Exception:
            logger.exception("Could not load the customer menu.")
            self._send(
                503,
                _page("Temporarily unavailable", "<section class='error'>The menu is temporarily "
                     "unavailable. Please ask a staff member for help.</section>"),
            )

    def do_POST(self):
        if urlsplit(self.path).path != "/orders":
            self._send(404, _page("Not found", "<section>Page not found.</section>"))
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length < 1 or content_length > 16_384:
                raise ValueError("The submitted order is too large.")
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/x-www-form-urlencoded":
                raise ValueError("Invalid order form submission.")
            raw_body = self.rfile.read(content_length).decode("utf-8")
            form = parse_qs(raw_body, keep_blank_values=True, max_num_fields=500)
            lines = []
            for key, values in form.items():
                if key.startswith("item_"):
                    item_id = int(key[5:])
                    quantity = int(values[0])
                    if quantity > 0:
                        lines.append((item_id, quantity))
            if not lines:
                raise ValueError("Add at least one item to the order.")
            order_id = self.service.create_order(
                lines,
                source="qr",
                customer_name=form.get("customer_name", [""])[0],
                table_label=form.get("table_label", [""])[0],
            )
            content = (
                "<section class='notice'><h2>Order received</h2><p>Your order number is "
                "<strong>#{}</strong>.</p><p>Please pay at the counter when requested.</p>"
                "</section>"
            ).format(order_id)
            self._send(201, _page("Order received", content))
        except (ValueError, UnicodeDecodeError) as exc:
            content = "<section class='error'><h2>Check your order</h2><p>{}</p>"
            content += "<a href='/'>Return to the menu</a></section>"
            self._send(400, _page("Order not placed", content.format(html.escape(str(exc)))))
        except Exception:
            logger.exception("Could not submit a customer order.")
            self._send(
                503,
                _page("Order not placed", "<section class='error'>We could not submit your "
                     "order right now. Please try again or ask a staff member.</section>"),
            )


class QRMenuServer:
    def __init__(self, service, host, port):
        self._service = service
        self._host = host
        self._port = port
        self._server = None
        self._thread = None

    @property
    def is_running(self):
        return self._server is not None

    def start(self):
        if self._server is not None:
            return
        handler = type(
            "MultitechCafeRequestHandler",
            (CafeRequestHandler,),
            {"service": self._service},
        )
        self._server = ThreadingHTTPServer((self._host, self._port), handler)
        self._server.daemon_threads = True
        self._thread = Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self):
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        self._server = None
        self._thread = None
